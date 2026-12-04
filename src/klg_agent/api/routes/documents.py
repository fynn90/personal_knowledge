"""文档管理接口（v1 占位）。"""

from __future__ import annotations

from fastapi import APIRouter

from klg_agent.core.errors import FeatureNotAvailableError

router = APIRouter(prefix="/documents", tags=["documents"])


def _unavailable() -> None:
    """抛出统一的“功能未开放”错误。"""
    raise FeatureNotAvailableError("文档管理")


@router.get("")
async def list_documents() -> None:
    """列出文档（v1 占位）。"""
    _unavailable()


@router.post("")
async def upload_document() -> None:
    """上传文档（v1 占位）。"""
    _unavailable()


@router.get("/{document_id}")
async def get_document(document_id: str) -> None:
    """查看文档详情（v1 占位）。"""
    _unavailable()


@router.delete("/{document_id}")
async def delete_document(document_id: str) -> None:
    """删除文档（v1 占位）。"""
    _unavailable()


@router.post("/{document_id}/reindex")
async def reindex_document(document_id: str) -> None:
    """重建索引（v1 占位）。"""
    _unavailable()


@router.get("/{document_id}/chunks")
async def list_chunks(document_id: str) -> None:
    """查看切片（v1 占位）。"""
    _unavailable()


@router.get("/{document_id}/outline")
async def get_outline(document_id: str) -> None:
    """查看文档目录（v1 占位）。"""
    _unavailable()
