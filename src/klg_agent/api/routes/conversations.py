"""会话接口（v1 占位）。"""

from __future__ import annotations

from fastapi import APIRouter

from klg_agent.core.errors import FeatureNotAvailableError

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.get("")
async def list_conversations() -> None:
    """列出会话（v1 占位）。"""
    raise FeatureNotAvailableError("会话管理")


@router.get("/{conversation_id}/messages")
async def list_messages(conversation_id: str) -> None:
    """查看历史消息（v1 占位）。"""
    raise FeatureNotAvailableError("会话管理")
