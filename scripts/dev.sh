#!/usr/bin/env bash
# 本地开发一键启动脚本。
#
# 用途：
#   按依赖顺序启动本地开发环境。前端 Vite 通过 /api 代理访问后端，
#   因此必须先启动后端并等待健康检查通过，再启动前端。
#
# 能力：
#   - 从 ~/.klgagent 配置解析后端监听地址，修改端口后无需改脚本
#   - 后端已在运行时直接复用，退出时不会误停外部启动的进程
#   - 由本脚本启动的后端会在脚本退出（含 Ctrl+C）时自动停止
#   - 自动切换到 frontend/.nvmrc 指定的 Node 版本并校验 pnpm
#
# 用法：
#   ./scripts/dev.sh

set -u

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FRONTEND_DIR="$ROOT_DIR/frontend"
# macOS 的 TMPDIR 结尾带 /，去掉后再拼接，避免路径出现双斜杠
TMP_ROOT="${TMPDIR:-/tmp}"
BACKEND_LOG_FILE="${TMP_ROOT%/}/klgagent-dev-backend.log"
HEALTH_TIMEOUT_SECONDS=60

BACKEND_PID=""
STARTED_BACKEND=0
HEALTH_URL=""

# 输出统一前缀的提示信息。
# 参数：$* 消息内容。返回：无。
log() {
  printf '[dev] %s\n' "$*"
}

# 输出错误信息并退出；EXIT trap 随后会清理已启动的后端。
# 参数：$* 错误内容。返回：无（进程退出）。
fail() {
  printf '[dev] 错误：%s\n' "$*" >&2
  exit 1
}

# 脚本退出时停止由本脚本启动的后端；复用已有后端时不处理。
# 参数：无。返回：无（进程以原退出码结束）。
cleanup() {
  local exit_code=$?
  trap - EXIT INT TERM
  if [ "$STARTED_BACKEND" = "1" ]; then
    log "正在停止后端服务..."
    ( cd "$ROOT_DIR" && uv run klg stop ) >/dev/null 2>&1 || true
    # 兜底结束 uv 包装进程，避免遗留
    if [ -n "$BACKEND_PID" ] && kill -0 "$BACKEND_PID" 2>/dev/null; then
      kill "$BACKEND_PID" 2>/dev/null || true
      wait "$BACKEND_PID" 2>/dev/null || true
    fi
  fi
  exit "$exit_code"
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# 校验命令是否可用。
# 参数：$1 命令名。返回：无；命令缺失时退出。
require_command() {
  command -v "$1" >/dev/null 2>&1 || fail "未找到命令 $1，请先安装"
}

# 切换到 frontend/.nvmrc 要求的 Node 22，并确保 pnpm 可用。
# 参数：无。返回：无；Node 版本不满足要求时退出。
ensure_frontend_toolchain() {
  local major
  export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
  if [ -s "$NVM_DIR/nvm.sh" ]; then
    # nvm 内部存在未定义变量，加载期间临时关闭 -u
    set +u
    # shellcheck source=/dev/null
    . "$NVM_DIR/nvm.sh"
    set -u
  fi

  major="$(node -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo 0)"
  if [ "$major" -ge 22 ] 2>/dev/null; then
    return 0
  fi

  if command -v nvm >/dev/null 2>&1; then
    log "切换 Node 到 .nvmrc 指定版本（当前 $(node -v 2>/dev/null || echo 未知)）"
    pushd "$FRONTEND_DIR" >/dev/null || fail "找不到前端目录：$FRONTEND_DIR"
    # nvm use 会读取当前目录的 .nvmrc 并更新 PATH，必须在当前 shell 执行
    set +u
    nvm use >/dev/null 2>&1 || nvm use 22 >/dev/null 2>&1 || true
    set -u
    popd >/dev/null || true
    major="$(node -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo 0)"
    if [ "$major" -ge 22 ] 2>/dev/null; then
      return 0
    fi
  fi

  fail "Node 版本需 >= 22，当前 $(node -v 2>/dev/null || echo 未安装)；可在 frontend 目录执行 nvm use"
}

# 从应用配置读取后端监听地址，并生成健康检查 URL。
# 参数：无。返回：无；配置不可读时回退到 127.0.0.1:8765。
resolve_backend_addr() {
  local output host port health_host
  output="$(
    cd "$ROOT_DIR" && uv run python - <<'PY' 2>/dev/null
from klg_agent.core.config import SettingsStore
from klg_agent.core.paths import AppPaths

settings = SettingsStore(AppPaths.resolve()).load()
print(f"{settings.app.host} {settings.app.port}")
PY
  )" || output=""

  if [[ "$output" =~ ^([^[:space:]]+)[[:space:]]+([0-9]+)$ ]]; then
    host="${BASH_REMATCH[1]}"
    port="${BASH_REMATCH[2]}"
  else
    host="127.0.0.1"
    port="8765"
    log "无法从配置解析监听地址，回退到 ${host}:${port}"
  fi

  # 0.0.0.0 / :: 表示监听所有网卡，健康检查应走本机回环地址
  health_host="$host"
  case "$health_host" in
    0.0.0.0|::|"") health_host="127.0.0.1" ;;
  esac
  if [[ "$health_host" == *:* ]]; then
    HEALTH_URL="http://[${health_host}]:${port}/api/v1/health"
  else
    HEALTH_URL="http://${health_host}:${port}/api/v1/health"
  fi
}

# 判断后端健康检查是否可访问，并校验确为本应用的响应。
# 参数：无。返回：0 已就绪；1 不可用或响应不是 klgAgent。
backend_ready() {
  local body
  body="$(curl -s --max-time 2 "$HEALTH_URL" 2>/dev/null)" || return 1
  [[ "$body" == *'"version"'* && "$body" == *'"database"'* ]]
}

# 轮询等待后端健康检查通过。
# 参数：无。返回：0 就绪；1 超时或后端进程提前退出。
wait_for_backend() {
  local waited=0
  while [ "$waited" -lt $((HEALTH_TIMEOUT_SECONDS * 2)) ]; do
    if backend_ready; then
      return 0
    fi
    # 后端进程已退出则无需继续等待
    if [ -n "$BACKEND_PID" ] && ! kill -0 "$BACKEND_PID" 2>/dev/null; then
      return 1
    fi
    sleep 0.5
    waited=$((waited + 1))
  done
  return 1
}

# 后台启动后端并等待就绪，失败时输出日志尾部。
# 参数：无。返回：无；启动失败时退出。
start_backend() {
  log "启动后端：uv run klg start"
  (
    cd "$ROOT_DIR" || exit 1
    exec uv run klg start
  ) >"$BACKEND_LOG_FILE" 2>&1 &
  BACKEND_PID=$!
  STARTED_BACKEND=1

  log "等待后端就绪（最长 ${HEALTH_TIMEOUT_SECONDS}s）：$HEALTH_URL"
  if wait_for_backend; then
    log "后端已就绪，日志：$BACKEND_LOG_FILE"
    return 0
  fi

  printf '[dev] 错误：后端启动失败或超时\n' >&2
  if [ -f "$BACKEND_LOG_FILE" ]; then
    printf -- '--- 后端日志（末尾 40 行）---\n' >&2
    tail -n 40 "$BACKEND_LOG_FILE" >&2 || true
  fi
  exit 1
}

# 按 工具链检查 -> 后端 -> 前端 的顺序启动开发环境。
# 参数：无。返回：无；任一步失败时以非零码退出。
main() {
  require_command uv
  require_command curl
  ensure_frontend_toolchain
  require_command node
  require_command pnpm

  [ -d "$FRONTEND_DIR/node_modules" ] || fail "未安装前端依赖，请先在 frontend 目录执行 pnpm install"

  resolve_backend_addr

  if backend_ready; then
    log "检测到后端已在运行：$HEALTH_URL"
    log "退出脚本不会停止该后端进程"
  else
    start_backend
  fi

  log "启动前端：pnpm dev（访问地址以 Vite 输出为准）"
  (
    cd "$FRONTEND_DIR" || exit 1
    exec pnpm dev
  )
}

main
