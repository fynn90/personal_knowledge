"""业务异常到 HTTP / JSON 的映射。"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from klg_agent.api.schemas.documents import to_document_view
from klg_agent.core.errors import KlgAgentError

logger = logging.getLogger(__name__)


def register_error_handlers(app: FastAPI) -> None:
    """注册统一错误响应处理器。

    Args:
        app: FastAPI 应用实例。
    """

    @app.exception_handler(KlgAgentError)
    async def _klg_agent_error_handler(request: Request, exc: KlgAgentError) -> JSONResponse:
        """把业务异常转换为统一错误结构。"""
        if exc.status_code >= 500:
            logger.error("请求处理失败：%s", exc.message)
        details = dict(exc.details)
        # 重复/活动任务冲突需要在 details 中返回完整文档视图。
        document = getattr(exc, "document", None)
        if document is not None:
            details["document"] = to_document_view(document).model_dump(mode="json")
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "details": details,
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error_handler(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        """把请求参数校验错误转换为统一错误结构。"""
        errors = [
            {
                "loc": ".".join(str(part) for part in item["loc"]),
                "msg": item["msg"],
                "type": item["type"],
            }
            for item in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "请求参数校验失败",
                    "details": {"errors": errors},
                }
            },
        )
