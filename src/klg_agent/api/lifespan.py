"""FastAPI 生命周期：启动/关闭容器资源。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """在应用启动时初始化容器，退出时释放资源。

    Args:
        app: FastAPI 应用，``app.state.container`` 必须已装配。

    Yields:
        None: 应用运行期间。
    """
    container = app.state.container
    await container.startup()
    try:
        yield
    finally:
        await container.shutdown()
