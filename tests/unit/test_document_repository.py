"""SQLite 文档仓储：状态迁移、查询与启动恢复测试。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import timedelta
from pathlib import Path

import pytest

from klg_agent.domain.document import (
    Document,
    DocumentStatus,
    ImportStep,
    StepStatus,
    TitleSource,
    utcnow,
)
from klg_agent.domain.importing import import_failure
from klg_agent.storage.sqlite.document_repository import SqliteDocumentRepository
from klg_agent.storage.sqlite.engine import Database


@pytest.fixture()
async def repository(tmp_path: Path) -> AsyncIterator[SqliteDocumentRepository]:
    """创建临时数据库与仓储。"""
    database = Database(f"sqlite+aiosqlite:///{tmp_path / 'app.db'}")
    await database.configure()
    yield SqliteDocumentRepository(database)
    await database.dispose()


def _document(
    document_id: str,
    *,
    status: DocumentStatus = DocumentStatus.PROCESSING,
    name: str = "文档",
    fingerprint: str = "a" * 64,
    text_fingerprint: str | None = None,
    created_at=None,
) -> Document:
    """构造测试文档。"""
    return Document(
        id=document_id,
        name=name,
        original_filename=f"{name}.pdf",
        file_path=f"documents/{document_id}/original.pdf",
        file_size=100,
        file_fingerprint=fingerprint,
        status=status,
        title_source=TitleSource.FILENAME,
        text_fingerprint=text_fingerprint,
        created_at=created_at or utcnow(),
        updated_at=created_at or utcnow(),
        current_step=ImportStep.PARSING,
        step_status=StepStatus.RUNNING,
    )


async def test_create_get_and_list_excludes_duplicates(
    repository: SqliteDocumentRepository,
) -> None:
    """创建后可读取；列表按创建时间倒序且隐藏内部 duplicate。"""
    now = utcnow()
    await repository.create(_document("doc-1", created_at=now - timedelta(minutes=2)))
    await repository.create(_document("doc-2", created_at=now))
    duplicate = _document("doc-3", status=DocumentStatus.DUPLICATE, created_at=now)
    duplicate.duplicate_of_id = "doc-1"
    await repository.create(duplicate)

    fetched = await repository.get("doc-1")
    assert fetched is not None and fetched.name == "文档"

    items = await repository.list_documents()
    assert [item.id for item in items] == ["doc-2", "doc-1"]

    duplicates = await repository.list_duplicates()
    assert [item.id for item in duplicates] == ["doc-3"]


async def test_find_active_and_fingerprints(
    repository: SqliteDocumentRepository,
) -> None:
    """活动任务、文件指纹与正文指纹查询符合口径。"""
    await repository.create(_document("processing", fingerprint="f" * 64))
    await repository.create(
        _document(
            "failed",
            status=DocumentStatus.FAILED,
            fingerprint="f" * 64,
        )
    )
    await repository.create(
        _document(
            "completed",
            status=DocumentStatus.COMPLETED,
            fingerprint="c" * 64,
            text_fingerprint="t" * 64,
        )
    )

    active = await repository.find_active()
    assert active is not None and active.id == "processing"

    file_hits = await repository.find_by_file_fingerprint("f" * 64)
    assert {item.id for item in file_hits} == {"processing", "failed"}

    text_hit = await repository.find_by_text_fingerprint("t" * 64)
    assert text_hit is not None and text_hit.id == "completed"


async def test_state_transitions_and_confirm_name(
    repository: SqliteDocumentRepository,
) -> None:
    """待确认、失败、完成与名称确认字段正确持久化。"""
    await repository.create(_document("doc"))

    await repository.mark_pending(
        "doc", ["other"], "内容相似", "相似检测失败说明"
    )
    pending = await repository.get("doc")
    assert pending is not None
    assert pending.status == DocumentStatus.PENDING_CONFIRMATION
    assert pending.similar_document_ids == ["other"]
    assert pending.similarity_reason == "内容相似"

    failure = import_failure("EMBEDDING_AUTH")
    await repository.mark_failed("doc", failure)
    failed = await repository.get("doc")
    assert failed is not None
    assert failed.status == DocumentStatus.FAILED
    assert failed.error_code == "EMBEDDING_AUTH"
    assert failed.retryable is True
    assert failed.failed_step == ImportStep.EMBEDDING

    await repository.mark_completed(
        "doc", chunk_count=3, embedding_model="m", embedding_dimension=8
    )
    completed = await repository.get("doc")
    assert completed is not None
    assert completed.status == DocumentStatus.COMPLETED
    assert completed.error_code is None
    assert completed.chunk_count == 3
    assert completed.completed_at is not None

    await repository.confirm_name("doc", "新名称")
    confirmed = await repository.get("doc")
    assert confirmed is not None
    assert confirmed.name == "新名称"
    assert confirmed.title_source == TitleSource.USER
    assert confirmed.name_confirmed_at is not None


async def test_mark_unfinished_as_failed(
    repository: SqliteDocumentRepository,
) -> None:
    """处理中与待确认记录统一转为可重试失败。"""
    await repository.create(_document("processing"))
    await repository.create(
        _document("pending", status=DocumentStatus.PENDING_CONFIRMATION)
    )
    await repository.create(
        _document("completed", status=DocumentStatus.COMPLETED)
    )

    count = await repository.mark_unfinished_as_failed("服务中断导致导入失败，请重试。")

    assert count == 2
    for document_id in ("processing", "pending"):
        document = await repository.get(document_id)
        assert document is not None
        assert document.status == DocumentStatus.FAILED
        assert document.error_code == "SERVICE_INTERRUPTED"
        assert document.retryable is True
    completed = await repository.get("completed")
    assert completed is not None and completed.status == DocumentStatus.COMPLETED


async def test_similarity_candidates_only_completed(
    repository: SqliteDocumentRepository,
) -> None:
    """相似候选只包含其他已完成文档。"""
    await repository.create(
        _document("completed", status=DocumentStatus.COMPLETED)
    )
    await repository.create(_document("failed", status=DocumentStatus.FAILED))

    candidates = await repository.list_similarity_candidates("current", 10)

    assert [item.id for item in candidates] == ["completed"]
