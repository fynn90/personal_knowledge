"""文档相关端口：服务层依赖的仓储、解析、存储与模型能力接口。

本模块只定义 Protocol 与纯类型，不包含任何具体实现。
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol

from klg_agent.domain.document import (
    Chunk,
    CleanedDocument,
    Document,
    EmbeddingCacheEntry,
    ExtractedArtifact,
    ImportStep,
    ModelConfigSnapshot,
    ParsedDocument,
    SavedFile,
    ServiceConfig,
    StepStatus,
    VectorPoint,
)
from klg_agent.domain.importing import ImportFailure, SimilarityDocument, SimilarityResult


class UploadSource(Protocol):
    """上传文件的最小结构；FastAPI ``UploadFile`` 结构上满足该协议。"""

    filename: str | None

    async def read(self, size: int = -1) -> bytes:
        """读取最多 ``size`` 字节；结束时返回空字节串。"""
        ...


class DocumentRepository(Protocol):
    """文档记录的持久化读写。"""

    async def create(self, document: Document) -> Document: ...

    async def get(self, document_id: str) -> Document | None: ...

    async def get_many(self, document_ids: Sequence[str]) -> dict[str, Document]: ...

    async def list_documents(self) -> list[Document]: ...

    async def find_active(self) -> Document | None: ...

    async def find_by_file_fingerprint(self, fingerprint: str) -> list[Document]: ...

    async def find_by_text_fingerprint(self, fingerprint: str) -> Document | None: ...

    async def update_progress(
        self,
        document_id: str,
        *,
        step: ImportStep,
        step_status: StepStatus,
        done: int | None = None,
        total: int | None = None,
    ) -> None: ...

    async def update_metadata(self, document_id: str, **fields: Any) -> None: ...

    async def mark_pending(
        self,
        document_id: str,
        similar_ids: Sequence[str],
        reason: str | None,
        note: str | None,
    ) -> None: ...

    async def mark_failed(self, document_id: str, failure: ImportFailure) -> None: ...

    async def mark_completed(self, document_id: str, **fields: Any) -> None: ...

    async def mark_duplicate(self, document_id: str, duplicate_of_id: str) -> None: ...

    async def mark_deleting(self, document_id: str) -> None: ...

    async def mark_delete_failed(self, document_id: str, message: str) -> None: ...

    async def delete(self, document_id: str) -> None: ...

    async def mark_unfinished_as_failed(self, message: str) -> int: ...

    async def mark_interrupted_deletions_as_failed(self, message: str) -> int: ...

    async def list_similarity_candidates(
        self, exclude_id: str, limit: int
    ) -> list[Document]: ...

    async def confirm_name(self, document_id: str, name: str) -> None: ...

    async def delete_duplicates(self, older_than_seconds: int | None = None) -> int: ...

    async def list_duplicates(
        self, older_than_seconds: int | None = None
    ) -> list[Document]: ...


class DocumentParser(Protocol):
    """PDF 解析与主标题识别。"""

    def parse(self, file_path: Path) -> ParsedDocument: ...


class TextCleaner(Protocol):
    """清洗页眉页脚、页码与噪声文本。"""

    def clean(self, parsed: ParsedDocument) -> CleanedDocument: ...


class Chunker(Protocol):
    """结构感知递归分块，生成带上下文前缀的 Chunk。"""

    def chunk(
        self, cleaned: CleanedDocument, document_name: str, document_id: str
    ) -> list[Chunk]: ...


class EmbeddingProvider(Protocol):
    """文本向量化能力。"""

    @property
    def dimension(self) -> int: ...

    async def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class EmbeddingProviderFactory(Protocol):
    """按配置快照创建 Embedding Provider。"""

    def create(self, config: ServiceConfig) -> EmbeddingProvider: ...


class VectorStore(Protocol):
    """本地向量库的写入、删除与计数。"""

    def ensure_collection(self, collection: str, dimension: int) -> None: ...

    def upsert(self, collection: str, points: Sequence[VectorPoint]) -> None: ...

    def delete_document(self, collection: str, document_id: str) -> None: ...

    def count_document(
        self, collection: str, document_id: str, index_version: str
    ) -> int: ...

    def close(self) -> None: ...


class SimilarityChecker(Protocol):
    """疑似重复语义检测。"""

    async def check(
        self,
        new_document: SimilarityDocument,
        candidates: Sequence[SimilarityDocument],
    ) -> SimilarityResult: ...


class SimilarityCheckerFactory(Protocol):
    """按 LLM 配置创建相似检测器。"""

    def create(self, config: ServiceConfig) -> SimilarityChecker: ...


class FileStorage(Protocol):
    """原始文件与解析/缓存产物的本地存储。"""

    async def save_upload(
        self, source: UploadSource, document_id: str, max_bytes: int
    ) -> SavedFile: ...

    def original_path(self, document_id: str) -> Path: ...

    def relative_original_path(self, document_id: str) -> str: ...

    def reassign_original(self, source_id: str, target_id: str) -> str: ...

    def delete_document_files(self, document_id: str) -> None: ...

    def write_extracted(self, document_id: str, payload: ExtractedArtifact) -> None: ...

    def read_extracted(self, document_id: str) -> ExtractedArtifact | None: ...

    def delete_extracted(self, document_id: str) -> None: ...

    def append_embedding_cache(
        self,
        document_id: str,
        entries: Sequence[EmbeddingCacheEntry],
        *,
        model: str,
        dimension: int,
    ) -> None: ...

    def read_embedding_cache(
        self, document_id: str, model: str, dimension: int
    ) -> dict[str, tuple[str, list[float]]]: ...

    def delete_embedding_cache(self, document_id: str) -> None: ...


class ModelConfigProvider(Protocol):
    """提供任务创建时的模型配置快照。"""

    def snapshot(self) -> ModelConfigSnapshot: ...


class SimilarityDecisionGate(Protocol):
    """待确认任务等待用户继续或取消的同步点。"""

    async def wait(self) -> bool:
        """等待决策；True 表示继续导入，False 表示取消。"""
        ...
