"""SQLite 文档仓储：领域对象与 ORM 模型之间的读写转换。"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select, update

from klg_agent.domain.document import (
    Document,
    DocumentStatus,
    ImportStep,
    StepStatus,
    TitleSource,
    utcnow,
)
from klg_agent.domain.importing import ImportFailure
from klg_agent.storage.sqlite.engine import Database
from klg_agent.storage.sqlite.orm import DocumentModel

# 允许通过 update_metadata 写入的列，避免调用方意外覆盖主键或时间戳。
_UPDATABLE_FIELDS = {
    "name",
    "title_source",
    "original_filename",
    "file_path",
    "file_size",
    "file_fingerprint",
    "text_fingerprint",
    "page_count",
    "character_count",
    "chunk_count",
    "status",
    "current_step",
    "step_status",
    "progress_done",
    "progress_total",
    "error_code",
    "error_message",
    "failed_step",
    "retryable",
    "duplicate_of_id",
    "similar_document_ids",
    "similarity_reason",
    "similarity_check_status",
    "similarity_check_note",
    "embedding_model",
    "embedding_dimension",
    "collection_name",
    "index_version",
    "chunk_size",
    "chunk_overlap",
    "summary_excerpt",
    "name_confirmed_at",
    "created_at",
    "completed_at",
}


def _as_utc(value: datetime | None) -> datetime | None:
    """把 SQLite 返回的 naive 时间标注为 UTC。"""
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _to_document(model: DocumentModel) -> Document:
    """把 ORM 行转换为领域实体。"""
    return Document(
        id=model.id,
        name=model.name,
        title_source=TitleSource(model.title_source),
        original_filename=model.original_filename,
        file_path=model.file_path,
        file_size=model.file_size,
        file_fingerprint=model.file_fingerprint,
        text_fingerprint=model.text_fingerprint,
        page_count=model.page_count,
        character_count=model.character_count,
        chunk_count=model.chunk_count,
        status=DocumentStatus(model.status),
        current_step=ImportStep(model.current_step) if model.current_step else None,
        step_status=StepStatus(model.step_status) if model.step_status else None,
        progress_done=model.progress_done,
        progress_total=model.progress_total,
        error_code=model.error_code,
        error_message=model.error_message,
        failed_step=ImportStep(model.failed_step) if model.failed_step else None,
        retryable=model.retryable,
        duplicate_of_id=model.duplicate_of_id,
        similar_document_ids=list(model.similar_document_ids or []),
        similarity_reason=model.similarity_reason,
        similarity_check_status=model.similarity_check_status,
        similarity_check_note=model.similarity_check_note,
        embedding_model=model.embedding_model,
        embedding_dimension=model.embedding_dimension,
        collection_name=model.collection_name,
        index_version=model.index_version,
        chunk_size=model.chunk_size,
        chunk_overlap=model.chunk_overlap,
        summary_excerpt=model.summary_excerpt,
        name_confirmed_at=_as_utc(model.name_confirmed_at),
        created_at=_as_utc(model.created_at) or utcnow(),
        updated_at=_as_utc(model.updated_at) or utcnow(),
        completed_at=_as_utc(model.completed_at),
    )


def _to_model(document: Document) -> DocumentModel:
    """把领域实体转换为 ORM 行。"""
    return DocumentModel(
        id=document.id,
        name=document.name,
        title_source=document.title_source.value,
        original_filename=document.original_filename,
        file_path=document.file_path,
        file_size=document.file_size,
        file_fingerprint=document.file_fingerprint,
        text_fingerprint=document.text_fingerprint,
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
        duplicate_of_id=document.duplicate_of_id,
        similar_document_ids=list(document.similar_document_ids),
        similarity_reason=document.similarity_reason,
        similarity_check_status=document.similarity_check_status,
        similarity_check_note=document.similarity_check_note,
        embedding_model=document.embedding_model,
        embedding_dimension=document.embedding_dimension,
        collection_name=document.collection_name,
        index_version=document.index_version,
        chunk_size=document.chunk_size,
        chunk_overlap=document.chunk_overlap,
        summary_excerpt=document.summary_excerpt,
        name_confirmed_at=document.name_confirmed_at,
        created_at=document.created_at,
        updated_at=document.updated_at,
        completed_at=document.completed_at,
    )


def _normalize_fields(fields: dict[str, Any]) -> dict[str, Any]:
    """把枚举转换为数据库字符串并过滤未知字段。"""
    normalized: dict[str, Any] = {}
    for key, value in fields.items():
        if key not in _UPDATABLE_FIELDS:
            continue
        if isinstance(value, ImportStep | StepStatus | DocumentStatus | TitleSource):
            normalized[key] = value.value
        else:
            normalized[key] = value
    normalized["updated_at"] = utcnow()
    return normalized


class SqliteDocumentRepository:
    """基于 SQLite 的文档仓储实现。"""

    def __init__(self, database: Database) -> None:
        """绑定数据库会话工厂。

        Args:
            database: 已配置的数据库封装。
        """
        self._database = database

    async def create(self, document: Document) -> Document:
        """插入一条文档记录。"""
        async with self._database.connected() as session:
            session.add(_to_model(document))
        return document

    async def get(self, document_id: str) -> Document | None:
        """按 ID 读取文档。"""
        async with self._database.connected() as session:
            model = await session.get(DocumentModel, document_id)
            return _to_document(model) if model else None

    async def get_many(self, document_ids: Sequence[str]) -> dict[str, Document]:
        """批量读取文档，返回 ID 到实体的映射。"""
        unique_ids = list(dict.fromkeys(document_ids))
        if not unique_ids:
            return {}
        async with self._database.connected() as session:
            result = await session.execute(
                select(DocumentModel).where(DocumentModel.id.in_(unique_ids))
            )
            return {model.id: _to_document(model) for model in result.scalars()}

    async def list_documents(self) -> list[Document]:
        """按创建时间倒序列出文档；内部 duplicate 状态不展示。"""
        async with self._database.connected() as session:
            result = await session.execute(
                select(DocumentModel)
                .where(DocumentModel.status != DocumentStatus.DUPLICATE.value)
                .order_by(DocumentModel.created_at.desc(), DocumentModel.id.desc())
            )
            return [_to_document(model) for model in result.scalars()]

    async def find_active(self) -> Document | None:
        """查找处理中或待确认的文档。"""
        async with self._database.connected() as session:
            result = await session.execute(
                select(DocumentModel)
                .where(
                    DocumentModel.status.in_(
                        [
                            DocumentStatus.PROCESSING.value,
                            DocumentStatus.PENDING_CONFIRMATION.value,
                        ]
                    )
                )
                .order_by(DocumentModel.created_at.desc())
                .limit(1)
            )
            model = result.scalar_one_or_none()
            return _to_document(model) if model else None

    async def find_by_file_fingerprint(self, fingerprint: str) -> list[Document]:
        """返回文件指纹相同的全部记录，按创建时间倒序。"""
        async with self._database.connected() as session:
            result = await session.execute(
                select(DocumentModel)
                .where(DocumentModel.file_fingerprint == fingerprint)
                .order_by(DocumentModel.created_at.desc())
            )
            return [_to_document(model) for model in result.scalars()]

    async def find_by_text_fingerprint(self, fingerprint: str) -> Document | None:
        """返回正文指纹相同的已完成文档。"""
        async with self._database.connected() as session:
            result = await session.execute(
                select(DocumentModel)
                .where(
                    DocumentModel.text_fingerprint == fingerprint,
                    DocumentModel.status == DocumentStatus.COMPLETED.value,
                )
                .order_by(DocumentModel.created_at.desc())
                .limit(1)
            )
            model = result.scalar_one_or_none()
            return _to_document(model) if model else None

    async def update_progress(
        self,
        document_id: str,
        *,
        step: ImportStep,
        step_status: StepStatus,
        done: int | None = None,
        total: int | None = None,
    ) -> None:
        """更新当前步骤与可量化进度。"""
        async with self._database.connected() as session:
            await session.execute(
                update(DocumentModel)
                .where(DocumentModel.id == document_id)
                .values(
                    current_step=step.value,
                    step_status=step_status.value,
                    progress_done=done,
                    progress_total=total,
                    updated_at=utcnow(),
                )
            )

    async def update_metadata(self, document_id: str, **fields: Any) -> None:
        """更新文档元数据；未知字段被忽略。"""
        values = _normalize_fields(fields)
        async with self._database.connected() as session:
            await session.execute(
                update(DocumentModel)
                .where(DocumentModel.id == document_id)
                .values(**values)
            )

    async def mark_pending(
        self,
        document_id: str,
        similar_ids: Sequence[str],
        reason: str | None,
        note: str | None,
    ) -> None:
        """把文档转为待确认状态，保存相似文档与检查说明。"""
        await self.update_metadata(
            document_id,
            status=DocumentStatus.PENDING_CONFIRMATION,
            similar_document_ids=list(similar_ids),
            similarity_reason=reason,
            similarity_check_status="completed",
            similarity_check_note=note,
            current_step=ImportStep.DUPLICATE_CHECK,
            step_status=StepStatus.RUNNING,
            progress_done=None,
            progress_total=None,
        )

    async def mark_failed(self, document_id: str, failure: ImportFailure) -> None:
        """把文档转为失败状态并保存错误信息。"""
        await self.update_metadata(
            document_id,
            status=DocumentStatus.FAILED,
            error_code=failure.code,
            error_message=failure.message,
            failed_step=failure.step,
            retryable=failure.retryable,
            step_status=StepStatus.FAILED,
            current_step=failure.step,
            progress_done=None,
            progress_total=None,
        )

    async def mark_completed(self, document_id: str, **fields: Any) -> None:
        """把文档标记为已完成并清理失败/进度字段。"""
        await self.update_metadata(
            document_id,
            **{
                **fields,
                "status": DocumentStatus.COMPLETED,
                "current_step": None,
                "step_status": None,
                "progress_done": None,
                "progress_total": None,
                "error_code": None,
                "error_message": None,
                "failed_step": None,
                "retryable": None,
                "similar_document_ids": [],
                "similarity_reason": None,
                # 保留相似检测状态与降级说明，便于用户了解是否做过相似检查。
                "completed_at": utcnow(),
            },
        )

    async def mark_duplicate(self, document_id: str, duplicate_of_id: str) -> None:
        """标记正文指纹命中的内部瞬态重复记录。"""
        await self.update_metadata(
            document_id,
            status=DocumentStatus.DUPLICATE,
            duplicate_of_id=duplicate_of_id,
            current_step=ImportStep.DUPLICATE_CHECK,
            step_status=StepStatus.COMPLETED,
            progress_done=None,
            progress_total=None,
        )

    async def mark_deleting(self, document_id: str) -> None:
        """标记文档进入删除清理流程。"""
        await self.update_metadata(document_id, status=DocumentStatus.DELETING)

    async def mark_delete_failed(self, document_id: str, message: str) -> None:
        """标记删除失败，保留记录以便重试。"""
        await self.update_metadata(
            document_id,
            status=DocumentStatus.DELETE_FAILED,
            error_code="DELETE_FAILED",
            error_message=message,
        )

    async def delete(self, document_id: str) -> None:
        """删除文档记录。"""
        async with self._database.connected() as session:
            await session.execute(
                delete(DocumentModel).where(DocumentModel.id == document_id)
            )

    async def mark_unfinished_as_failed(self, message: str) -> int:
        """把所有处理中/待确认记录转为可重试失败，返回影响行数。"""
        async with self._database.connected() as session:
            result = await session.execute(
                update(DocumentModel)
                .where(
                    DocumentModel.status.in_(
                        [
                            DocumentStatus.PROCESSING.value,
                            DocumentStatus.PENDING_CONFIRMATION.value,
                        ]
                    )
                )
                .values(
                    status=DocumentStatus.FAILED.value,
                    error_code="SERVICE_INTERRUPTED",
                    error_message=message,
                    retryable=True,
                    step_status=StepStatus.FAILED.value,
                    progress_done=None,
                    progress_total=None,
                    updated_at=utcnow(),
                )
            )
            return int(getattr(result, "rowcount", 0) or 0)

    async def mark_interrupted_deletions_as_failed(self, message: str) -> int:
        """把遗留的 deleting 记录转为可重试的删除失败。"""
        async with self._database.connected() as session:
            result = await session.execute(
                update(DocumentModel)
                .where(DocumentModel.status == DocumentStatus.DELETING.value)
                .values(
                    status=DocumentStatus.DELETE_FAILED.value,
                    error_code="DELETE_FAILED",
                    error_message=message,
                    updated_at=utcnow(),
                )
            )
            return int(getattr(result, "rowcount", 0) or 0)

    async def list_similarity_candidates(
        self, exclude_id: str, limit: int
    ) -> list[Document]:
        """列出用于相似检测的已完成文档候选。"""
        async with self._database.connected() as session:
            result = await session.execute(
                select(DocumentModel)
                .where(
                    DocumentModel.status == DocumentStatus.COMPLETED.value,
                    DocumentModel.id != exclude_id,
                )
                .order_by(DocumentModel.created_at.desc())
                .limit(limit)
            )
            return [_to_document(model) for model in result.scalars()]

    async def confirm_name(self, document_id: str, name: str) -> None:
        """保存用户确认/修正后的名称。"""
        await self.update_metadata(
            document_id,
            name=name,
            title_source=TitleSource.USER,
            name_confirmed_at=utcnow(),
        )

    async def delete_duplicates(self, older_than_seconds: int | None = None) -> int:
        """删除内部 duplicate 记录；可按更新时间设置保留窗口。"""
        condition = [DocumentModel.status == DocumentStatus.DUPLICATE.value]
        if older_than_seconds is not None:
            cutoff = utcnow() - timedelta(seconds=older_than_seconds)
            condition.append(DocumentModel.updated_at < cutoff)
        async with self._database.connected() as session:
            result = await session.execute(delete(DocumentModel).where(*condition))
            return int(getattr(result, "rowcount", 0) or 0)

    async def list_duplicates(
        self, older_than_seconds: int | None = None
    ) -> list[Document]:
        """列出内部 duplicate 记录；可按更新时间设置保留窗口。"""
        condition = [DocumentModel.status == DocumentStatus.DUPLICATE.value]
        if older_than_seconds is not None:
            cutoff = utcnow() - timedelta(seconds=older_than_seconds)
            condition.append(DocumentModel.updated_at < cutoff)
        async with self._database.connected() as session:
            result = await session.execute(
                select(DocumentModel)
                .where(*condition)
                .order_by(DocumentModel.created_at.desc())
            )
            return [_to_document(model) for model in result.scalars()]
