# klgAgent

本地优先的个人知识库 Agentic。原始 PDF、SQLite 元数据、解析产物与 Qdrant 向量默认保存在本机；导入时仅把必要文本发送到用户配置的 Embedding / LLM 服务。

## 当前能力（v4）

- PDF 单文件导入（≤50MB、≤650 页），首页正文主标题识别，失败回退文件名。
- 文件 SHA-256 与清洗后正文指纹拦截完全重复；LLM 对相似文档给出提醒并等待确认。
- 后台导入任务、步骤进度、取消、失败重试、服务重启状态恢复。
- 文档列表、页数/字数展示、名称即时搜索、删除与导入成功确认。
- 未配置 Embedding 时阻止导入；只缺 LLM 时降级为仅内容指纹查重。

文档对话、检索问答、OCR、Markdown/DOCX/DOC 导入与重索引不在本版本范围。

## 环境

- Python 3.12+，使用 `uv` 管理
- Node.js 22+，使用 `pnpm` 管理

```bash
uv sync
cd frontend && pnpm install
```

## 启动

```bash
# 初始化本地目录与默认配置
uv run klg init

# 前台启动服务（默认 127.0.0.1:8765）
uv run klg start
```

打开 <http://127.0.0.1:8765>，先在“配置”中填写 Embedding（必填）与 LLM（用于相似检测）服务。

前端开发模式：

```bash
cd frontend
pnpm dev   # http://localhost:5173，/api 代理到 8765
```

构建前端静态资源（输出到 `src/klg_agent/api/static`）：

```bash
cd frontend
pnpm build
```

## 测试与检查

```bash
uv run pytest
uv run ruff check
uv run mypy
uv run lint-imports

cd frontend
pnpm type-check
pnpm test
pnpm build
```

## 数据目录

默认位于 `~/.klgagent`（可通过 `KLG_AGENT_HOME` 覆盖）：

```text
~/.klgagent/
├── config/config.yaml
├── data/app.db
├── data/documents/<document_id>/original.pdf
├── data/extracted/<document_id>.json
├── data/qdrant/
└── data/tmp/
```

删除文档时会同步清理原始文件、解析产物与向量数据。Qdrant Local 目录同一时间只能由一个进程使用。

## 文档

- 产品需求：`PRD/v4.md`
- 工程说明：`PRD/v1.md`
- v4 技术方案：`agent_docs/v4_2026-12-08_PDF导入技术方案.md`
