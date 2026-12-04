"""FastAPI 应用工厂。"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from klg_agent import __version__
from klg_agent.api.errors import register_error_handlers
from klg_agent.api.lifespan import lifespan
from klg_agent.api.routes import (
    chat,
    conversations,
    documents,
    evaluations,
    health,
    settings,
)
from klg_agent.container import AppContainer, build_container

_DEV_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]


def create_app(container: AppContainer | None = None) -> FastAPI:
    """创建 FastAPI 应用。

    Args:
        container: 可注入的应用容器；为空时按默认目录创建。

    Returns:
        FastAPI: 已完成路由、异常处理与静态资源注册的应用。
    """
    app_container = container or build_container()
    app = FastAPI(title="klgAgent", version=__version__, lifespan=lifespan)
    app.state.container = app_container

    app.add_middleware(
        CORSMiddleware,
        allow_origins=_DEV_ORIGINS,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)

    api_router = APIRouter(prefix="/api/v1")
    api_router.include_router(health.router)
    api_router.include_router(settings.router)
    api_router.include_router(documents.router)
    api_router.include_router(chat.router)
    api_router.include_router(conversations.router)
    api_router.include_router(evaluations.router)
    app.include_router(api_router)

    _mount_frontend(app, app_container.paths.static_dir)
    return app


def _mount_frontend(app: FastAPI, static_dir: Path) -> None:
    """挂载构建后的 Vue 静态资源。

    Args:
        app: FastAPI 应用。
        static_dir: 前端构建产物目录；不存在 ``index.html`` 时只暴露 API。
    """
    index_file = static_dir / "index.html"
    if not index_file.exists():

        @app.get("/", include_in_schema=False)
        async def api_root() -> JSONResponse:
            """未构建前端时返回 API 入口信息。"""
            return JSONResponse(
                {
                    "name": "klgAgent",
                    "version": __version__,
                    "docs": "/docs",
                }
            )

        return

    assets_dir = static_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str) -> FileResponse:
        """为 Vue History 路由回退到 index.html。"""
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        candidate = (static_dir / full_path).resolve()
        if candidate.is_file() and static_dir.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index_file)
