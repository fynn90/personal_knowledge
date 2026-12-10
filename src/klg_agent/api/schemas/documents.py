"""文档 API 的请求/响应模型与领域对象映射。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from klg_agent.core.limits import MAX_TITLE_LENGTH
from klg_agent.domain.document import Document


class DocumentRef(BaseModel):
    """其他文档的最小引用，用于重复/相似文档展示。"""

    id: str
    name: str
    page_count: int | None = None
    created_at: datetime


class DocumentView(BaseModel):
    """文档详情/列表项的统一响应。"""

    id: str
    name: str
    title_source: str
    original_filename: str
    file_size: int
    page_count: int | None = None
    character_count: int | None = None
    chunk_count: int | None = None
    status: str
    current_step: str | None = None
    step_status: str | None = None
    progress_done: int | None = None
    progress_total: int | None = None
    error_code: str | None = None
    error_message: str | None = None
    failed_step: str | None = None
    retryable: bool | None = None
    duplicate_of: DocumentRef | None = None
    similar_documents: list[DocumentRef] = Field(default_factory=list)
    similarity_reason: str | None = None
    similarity_check_status: str | None = None
    similarity_check_note: str | None = None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None
    name_confirmed_at: datetime | None = None


class DocumentListResponse(BaseModel):
    """文档列表响应。"""

    items: list[DocumentView]
    total: int
    active_import_id: str | None = None


class SimilarityDecisionRequest(BaseModel):
    """待确认任务的继续/取消请求。"""

    action: Literal["continue", "cancel"]


class ConfirmDocumentRequest(BaseModel):
    """成功确认中的名称修正请求。"""

    name: str = Field(min_length=1, max_length=MAX_TITLE_LENGTH)

    @field_validator("name")
    @classmethod
    def _strip_and_validate(cls, value: str) -> str:
        """先去除首尾空白，再校验 1–120 字符。"""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("文档名称不能为空")
        if len(cleaned) > MAX_TITLE_LENGTH:
            raise ValueError(f"文档名称不能超过 {MAX_TITLE_LENGTH} 字")
        return cleaned


def to_document_ref(document: Document) -> DocumentRef:
    """把领域实体转换为文档引用。"""
    return DocumentRef(
        id=document.id,
        name=document.name,
        page_count=document.page_count,
        created_at=document.created_at,
    )


def to_document_view(
    document: Document, related: dict[str, Document] | None = None
) -> DocumentView:
    """把领域实体转换为 API 视图。

    Args:
        document: 文档实体。
        related: 重复/相似文档的实体映射，用于补齐引用名称与页数。

    Returns:
        DocumentView: 可直接序列化的响应模型。
    """
    related = related or {}
    duplicate_of = None
    if document.duplicate_of_id and document.duplicate_of_id in related:
        duplicate_of = to_document_ref(related[document.duplicate_of_id])
    similar = [
        to_document_ref(related[doc_id])
        for doc_id in document.similar_document_ids
        if doc_id in related
    ]
    return DocumentView(
        id=document.id,
        name=document.name,
        title_source=document.title_source.value,
        original_filename=document.original_filename,
        file_size=document.file_size,
        page_count=document.page_count,
        character_count=document.character_count,
        chunk_count=document.chunk_count,
        status=document.status.value,
        current_step=document.current_step.value if document.current_step else None,
        step_status=document.step_status.value if document.step_status else None,
        progress_done=document.progress_done,
        progress_total=document.progress_total,
        error_code=document.error_code,
        error_message=document.error_message,
        failed_step=document.failed_step.value if document.failed_step else None,
        retryable=document.retryable,
        duplicate_of=duplicate_of,
        similar_documents=similar,
        similarity_reason=document.similarity_reason,
        similarity_check_status=document.similarity_check_status,
        similarity_check_note=document.similarity_check_note,
        created_at=document.created_at,
        updated_at=document.updated_at,
        completed_at=document.completed_at,
        name_confirmed_at=document.name_confirmed_at,
    )
