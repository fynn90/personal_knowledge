"""FastAPI 依赖访问。"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from klg_agent.container import AppContainer


def get_container(request: Request) -> AppContainer:
    """从应用状态取出组合根容器。

    Args:
        request: 当前 HTTP 请求。

    Returns:
        AppContainer: 应用启动时装配好的依赖容器。
    """
    return request.app.state.container


ContainerDep = Annotated[AppContainer, Depends(get_container)]
"""路由中使用的容器依赖类型别名，避免在参数默认值中调用 Depends。"""
