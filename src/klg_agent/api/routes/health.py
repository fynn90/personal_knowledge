"""健康检查路由。"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Response

from klg_agent import __version__
from klg_agent.api.dependencies import ContainerDep
from klg_agent.api.schemas.health import HealthResponse
from klg_agent.core.security import is_secret_configured

logger = logging.getLogger(__name__)
router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
async def health(
    response: Response,
    container: ContainerDep,
) -> HealthResponse:
    """报告服务、数据库与模型配置状态。

    Args:
        response: 用于在数据库异常时返回 503。
        container: 应用组合根。

    Returns:
        HealthResponse: 当前健康状态；不包含 API Key。
    """
    database_status = "ok"
    status = "ok"
    try:
        await container.database.ping()
    except Exception:
        logger.exception("数据库健康检查失败")
        database_status = "error"
        status = "degraded"
        response.status_code = 503

    settings = container.settings_service.get()
    return HealthResponse(
        status=status,
        version=__version__,
        database=database_status,
        config_path=str(container.paths.config_file),
        embedding_configured=is_secret_configured(settings.embedding.api_key),
        llm_configured=is_secret_configured(settings.llm.api_key),
    )
