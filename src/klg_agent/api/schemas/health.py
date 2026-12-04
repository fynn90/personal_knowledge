"""健康检查响应 Schema。"""

from __future__ import annotations

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """健康检查响应；不包含任何密钥。"""

    status: str
    version: str
    database: str
    config_path: str
    embedding_configured: bool
    llm_configured: bool
