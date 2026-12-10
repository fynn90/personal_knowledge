"""Qdrant Local 向量存储适配器。

Qdrant Local 单进程独占同一目录；所有同步调用由服务层放入线程执行，本类
内部再用线程锁串行化，避免本地存储并发写入问题。
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Sequence
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from klg_agent.domain.document import VectorPoint
from klg_agent.domain.importing import ImportFailure, import_failure

logger = logging.getLogger(__name__)


class QdrantVectorStore:
    """本地向量库实现。"""

    def __init__(self, path: Path) -> None:
        """打开本地向量目录。

        Args:
            path: Qdrant Local 持久化目录。

        Raises:
            ImportFailure: 本地目录无法打开（例如被其他进程占用）。
        """
        self._lock = threading.Lock()
        try:
            self._client = QdrantClient(path=str(path))
        except Exception as exc:  # noqa: BLE001 - Qdrant 异常类型较多
            logger.error("向量库打开失败：%s", exc.__class__.__name__)
            raise import_failure("VECTOR_STORE_UNAVAILABLE") from exc

    def ensure_collection(self, collection: str, dimension: int) -> None:
        """确保集合存在且维度一致。"""
        with self._lock:
            try:
                exists = self._client.collection_exists(collection)
                if not exists:
                    self._client.create_collection(
                        collection_name=collection,
                        vectors_config=qmodels.VectorParams(
                            size=dimension,
                            distance=qmodels.Distance.COSINE,
                        ),
                    )
                    return
                current = self._collection_dimension(collection)
                if current is not None and current != dimension:
                    raise import_failure(
                        "VECTOR_STORE_WRITE_FAILED",
                        message="向量集合维度与当前配置不一致，请检查本地数据或配置。",
                    )
            except ImportFailure:
                raise
            except Exception as exc:
                logger.error("向量集合初始化失败：%s", exc.__class__.__name__)
                raise import_failure("VECTOR_STORE_UNAVAILABLE") from exc

    def _collection_dimension(self, collection: str) -> int | None:
        """读取集合当前向量维度。"""
        info = self._client.get_collection(collection)
        vectors = info.config.params.vectors
        if isinstance(vectors, dict):
            first = next(iter(vectors.values()), None)
            return getattr(first, "size", None)
        return getattr(vectors, "size", None)

    def upsert(self, collection: str, points: Sequence[VectorPoint]) -> None:
        """批量写入向量点。"""
        if not points:
            return
        with self._lock:
            try:
                self._client.upsert(
                    collection_name=collection,
                    points=[
                        qmodels.PointStruct(
                            id=point.id,
                            vector=point.vector,
                            payload=point.payload,
                        )
                        for point in points
                    ],
                    wait=True,
                )
            except Exception as exc:  # noqa: BLE001
                logger.error("向量写入失败：%s", exc.__class__.__name__)
                raise import_failure("VECTOR_STORE_WRITE_FAILED") from exc

    def delete_document(self, collection: str, document_id: str) -> None:
        """删除某个文档的全部向量点；集合不存在视为成功。"""
        with self._lock:
            try:
                if not self._client.collection_exists(collection):
                    return
                self._client.delete(
                    collection_name=collection,
                    points_selector=qmodels.FilterSelector(
                        filter=self._document_filter(document_id)
                    ),
                    wait=True,
                )
            except Exception as exc:  # noqa: BLE001
                logger.error("向量删除失败：%s", exc.__class__.__name__)
                raise import_failure("VECTOR_STORE_UNAVAILABLE") from exc

    def count_document(
        self, collection: str, document_id: str, index_version: str
    ) -> int:
        """统计某个文档当前索引版本的向量数量。"""
        with self._lock:
            try:
                if not self._client.collection_exists(collection):
                    return 0
                result = self._client.count(
                    collection_name=collection,
                    count_filter=qmodels.Filter(
                        must=[
                            qmodels.FieldCondition(
                                key="document_id",
                                match=qmodels.MatchValue(value=document_id),
                            ),
                            qmodels.FieldCondition(
                                key="index_version",
                                match=qmodels.MatchValue(value=index_version),
                            ),
                        ]
                    ),
                    exact=True,
                )
                return int(result.count)
            except Exception as exc:  # noqa: BLE001
                logger.error("向量计数失败：%s", exc.__class__.__name__)
                raise import_failure("VECTOR_STORE_UNAVAILABLE") from exc

    def close(self) -> None:
        """关闭本地客户端。"""
        with self._lock:
            try:
                self._client.close()
            except Exception:  # noqa: BLE001 - 关闭失败不影响退出
                logger.warning("向量库关闭失败")

    @staticmethod
    def _document_filter(document_id: str) -> qmodels.Filter:
        """构造按文档 ID 过滤的条件。"""
        return qmodels.Filter(
            must=[
                qmodels.FieldCondition(
                    key="document_id",
                    match=qmodels.MatchValue(value=document_id),
                )
            ]
        )
