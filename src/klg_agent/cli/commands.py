"""klgAgent CLI 命令集合（v1 骨架）。"""

from __future__ import annotations

import os
import time
import urllib.error
import urllib.request
import webbrowser

import typer

from klg_agent import __version__
from klg_agent.api.app import create_app
from klg_agent.cli import process
from klg_agent.container import build_container
from klg_agent.core.config import SettingsStore
from klg_agent.core.errors import KlgAgentError
from klg_agent.core.paths import AppPaths

app = typer.Typer(
    help="klgAgent 本地个人知识库（v1 工程骨架）",
    no_args_is_help=True,
)
eval_app = typer.Typer(help="RAG 评估命令（占位）")
app.add_typer(eval_app, name="eval")


def _paths() -> AppPaths:
    """解析并确保本地目录存在。"""
    paths = AppPaths.resolve()
    paths.ensure()
    return paths


@app.command()
def init() -> None:
    """初始化本地目录与默认配置。"""
    paths = _paths()
    try:
        SettingsStore(paths).load()
    except KlgAgentError as exc:
        typer.secho(f"初始化失败：{exc.message}", fg=typer.colors.RED)
        raise typer.Exit(code=1) from exc

    typer.echo("klgAgent 已初始化")
    typer.echo(f"数据目录：{paths.home}")
    typer.echo(f"配置文件：{paths.config_file}")
    typer.echo("下一步：uv run klg start")


@app.command()
def start(
    host: str | None = typer.Option(None, "--host", help="监听地址"),
    port: int | None = typer.Option(None, "--port", help="监听端口"),
) -> None:
    """前台启动本地服务（Ctrl+C 停止）。"""
    import uvicorn

    paths = _paths()
    try:
        container = build_container(paths)
    except KlgAgentError as exc:
        typer.secho(f"启动失败：{exc.message}", fg=typer.colors.RED)
        raise typer.Exit(code=1) from exc

    settings = container.settings_store.get()
    bind_host = host or settings.app.host
    bind_port = port or settings.app.port

    if process.is_port_in_use(bind_host, bind_port):
        typer.secho(f"端口 {bind_host}:{bind_port} 已被占用", fg=typer.colors.RED)
        raise typer.Exit(code=1)

    existing = process.read_pid(paths.pid_file)
    if existing and process.is_process_alive(existing) and process.is_klg_process(existing):
        typer.secho(f"klgAgent 似乎已在运行（PID {existing}）", fg=typer.colors.YELLOW)
        raise typer.Exit(code=1)

    process.write_pid(paths.pid_file, os.getpid())
    typer.echo(f"klgAgent 正在启动：http://{bind_host}:{bind_port}")
    try:
        uvicorn.run(create_app(container), host=bind_host, port=bind_port, log_level="info")
    finally:
        process.remove_pid(paths.pid_file, os.getpid())


@app.command()
def status() -> None:
    """查看本地服务状态。"""
    paths = _paths()
    pid = process.read_pid(paths.pid_file)
    if not pid or not process.is_process_alive(pid):
        typer.echo("klgAgent 未运行")
        return

    typer.echo(f"PID：{pid}")
    if not process.is_klg_process(pid):
        typer.secho("警告：PID 文件指向的进程不是 klgAgent", fg=typer.colors.YELLOW)
        return

    try:
        settings = SettingsStore(paths).load()
    except KlgAgentError as exc:
        typer.secho(f"配置读取失败：{exc.message}", fg=typer.colors.RED)
        return

    url = f"http://{settings.app.host}:{settings.app.port}/api/v1/health"
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            typer.echo(response.read().decode("utf-8"))
    except (OSError, urllib.error.URLError) as exc:
        typer.secho(f"服务进程存在，但健康检查失败：{exc}", fg=typer.colors.YELLOW)


@app.command()
def stop() -> None:
    """停止由 ``klg start`` 启动的本地服务。"""
    paths = _paths()
    pid = process.read_pid(paths.pid_file)
    if not pid or not process.is_process_alive(pid):
        typer.echo("klgAgent 未运行")
        process.remove_pid(paths.pid_file)
        return

    if not process.is_klg_process(pid):
        typer.secho("拒绝停止：PID 文件指向的进程不是 klgAgent", fg=typer.colors.RED)
        raise typer.Exit(code=1)

    process.terminate_process(pid)
    if process.wait_for_exit(pid):
        process.remove_pid(paths.pid_file, pid)
        typer.echo("klgAgent 已停止")
    else:
        typer.secho("停止超时，请手动检查进程", fg=typer.colors.YELLOW)


@app.command()
def logs(
    follow: bool = typer.Option(False, "--follow", "-f", help="持续输出新日志"),
    lines: int = typer.Option(100, "--lines", "-n", min=1, help="显示最后 N 行"),
) -> None:
    """查看本地服务日志。"""
    paths = _paths()
    if not paths.log_file.exists():
        typer.echo("暂无日志")
        return

    content = paths.log_file.read_text(encoding="utf-8", errors="replace").splitlines()
    for line in content[-lines:]:
        typer.echo(line)

    if not follow:
        return

    typer.echo("--- 持续输出中，Ctrl+C 退出 ---")
    try:
        with paths.log_file.open("r", encoding="utf-8", errors="replace") as handle:
            handle.seek(0, os.SEEK_END)
            while True:
                line = handle.readline()
                if line:
                    typer.echo(line, nl=False)
                else:
                    time.sleep(0.3)
    except KeyboardInterrupt:
        return


def open_ui() -> None:
    """在浏览器中打开本地 UI。"""
    paths = _paths()
    try:
        settings = SettingsStore(paths).load()
    except KlgAgentError as exc:
        typer.secho(f"配置读取失败：{exc.message}", fg=typer.colors.RED)
        raise typer.Exit(code=1) from exc

    url = f"http://{settings.app.host}:{settings.app.port}"
    typer.echo(f"打开 {url}")
    webbrowser.open(url)


app.command("open")(open_ui)


@app.command()
def reindex(
    document_id: str | None = typer.Argument(None, help="仅重建指定文档；省略表示全部"),
) -> None:
    """重建索引（v1 占位）。"""
    target = document_id or "全部文档"
    typer.secho(f"reindex（{target}）将在文档索引链路版本中提供。", fg=typer.colors.YELLOW)
    raise typer.Exit(code=1)


@eval_app.command("run")
def eval_run(
    dataset: str = typer.Option(..., "--dataset", help="数据集名称"),
) -> None:
    """运行本地 RAG 评估（v1 占位）。"""
    typer.secho(f"评估数据集 {dataset} 将在评估模块版本中支持。", fg=typer.colors.YELLOW)
    raise typer.Exit(code=1)


@eval_app.command("report")
def eval_report(
    latest: bool = typer.Option(False, "--latest", help="查看最新报告"),
) -> None:
    """查看评估报告（v1 占位）。"""
    typer.secho("评估报告将在评估模块版本中提供。", fg=typer.colors.YELLOW)
    raise typer.Exit(code=1)


@app.command()
def version() -> None:
    """显示版本号。"""
    typer.echo(f"klgAgent {__version__}")
