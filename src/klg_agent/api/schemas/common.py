"""API 通用响应模型。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    """统一错误详情。"""

    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    """所有接口共用的错误响应外壳。"""

    error: ErrorDetail
