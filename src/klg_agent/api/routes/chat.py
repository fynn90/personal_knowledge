"""文档对话接口（v1 占位）。"""

from __future__ import annotations

from fastapi import APIRouter

from klg_agent.core.errors import FeatureNotAvailableError

router = APIRouter(prefix="/documents", tags=["chat"])


@router.post("/{document_id}/chat")
async def chat_with_document(document_id: str) -> None:
    """发起文档对话（v1 占位）。

    Args:
        document_id: 文档 ID；后续版本由服务端校验文档状态与索引版本。

    Raises:
        FeatureNotAvailableError: 对话功能尚未开放。
    """
    raise FeatureNotAvailableError("文档对话")
