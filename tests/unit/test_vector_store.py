"""Qdrant Local 适配器：集合、写入、计数与删除测试。"""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest

from klg_agent.domain.document import VectorPoint
from klg_agent.domain.importing import ImportFailure
from klg_agent.storage.qdrant.vector_store import QdrantVectorStore


def _point(document_id: str, index_version: str, index: int, vector: list[float]) -> VectorPoint:
    """构造向量点。"""
    return VectorPoint(
        id=str(uuid.uuid4()),
        vector=vector,
        payload={
            "document_id": document_id,
            "index_version": index_version,
            "chunk_index": index,
            "content": f"内容 {index}",
        },
    )


def test_upsert_count_and_delete(tmp_path: Path) -> None:
    """写入、按文档计数与删除串行执行。"""
    store = QdrantVectorStore(tmp_path / "qdrant")
    try:
        store.ensure_collection("chunks", 4)
        store.upsert(
            "chunks",
            [
                _point("doc-1", "idx-1", 0, [0.1, 0.2, 0.3, 0.4]),
                _point("doc-1", "idx-1", 1, [0.2, 0.3, 0.4, 0.5]),
                _point("doc-2", "idx-1", 0, [0.5, 0.5, 0.5, 0.5]),
            ],
        )

        assert store.count_document("chunks", "doc-1", "idx-1") == 2

        store.delete_document("chunks", "doc-1")

        assert store.count_document("chunks", "doc-1", "idx-1") == 0
        assert store.count_document("chunks", "doc-2", "idx-1") == 1
    finally:
        store.close()


def test_collection_dimension_mismatch_is_rejected(tmp_path: Path) -> None:
    """已有集合维度与配置不一致时拒绝写入。"""
    store = QdrantVectorStore(tmp_path / "qdrant")
    try:
        store.ensure_collection("chunks", 4)

        with pytest.raises(ImportFailure) as info:
            store.ensure_collection("chunks", 8)

        assert info.value.code == "VECTOR_STORE_WRITE_FAILED"
    finally:
        store.close()


def test_delete_missing_collection_is_idempotent(tmp_path: Path) -> None:
    """删除不存在的集合视为成功。"""
    store = QdrantVectorStore(tmp_path / "qdrant")
    try:
        store.delete_document("missing", "doc")
    finally:
        store.close()
