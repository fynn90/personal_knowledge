"""导入流水线编排：解析 → 清洗 → 重复检测 → 分块 → 向量化 → 入库。

流水线只依赖端口，使用任务创建时的配置快照；失败时保留原始文件与可复用
产物，成功后才把文档标记为已完成。
"""

from __future__ import annotations

import asyncio
import errno
import logging
import uuid
from collections.abc import Mapping, Sequence

from klg_agent.core.errors import FileWriteFailedError
from klg_agent.core.limits import (
    CHUNK_OVERLAP_TOKENS,
    CHUNK_SIZE_TOKENS,
    CHUNKER_VERSION,
    EMBEDDING_BATCH_SIZE,
    PARSER_VERSION,
    VECTOR_UPSERT_BATCH_SIZE,
)
from klg_agent.domain.document import (
    Chunk,
    CleanedDocument,
    Document,
    DocumentStatus,
    EmbeddingCacheEntry,
    ExtractedArtifact,
    ImportStep,
    ModelConfigSnapshot,
    ParsedDocument,
    SimilarityCheckStatus,
    StepStatus,
    TitleSource,
    VectorPoint,
    build_collection_name,
    fingerprint_text,
    utcnow,
)
from klg_agent.domain.importing import ImportFailure, import_failure
from klg_agent.ports.document import (
    Chunker,
    DocumentParser,
    DocumentRepository,
    EmbeddingProviderFactory,
    FileStorage,
    SimilarityDecisionGate,
    TextCleaner,
    VectorStore,
)
from klg_agent.services.duplicate_service import DuplicateService

logger = logging.getLogger(__name__)


class IndexingService:
    """执行单个文档的完整导入流水线。"""

    def __init__(
        self,
        repository: DocumentRepository,
        parser: DocumentParser,
        cleaner: TextCleaner,
        chunker: Chunker,
        embedding_factory: EmbeddingProviderFactory,
        vector_store: VectorStore,
        duplicate_service: DuplicateService,
        file_storage: FileStorage,
    ) -> None:
        """绑定流水线依赖。

        Args:
            repository: 文档仓储。
            parser: PDF 解析器。
            cleaner: 文本清洗器。
            chunker: 结构感知分块器。
            embedding_factory: 按配置创建向量化客户端。
            vector_store: 本地向量库。
            duplicate_service: 重复检测编排。
            file_storage: 原始文件与产物存储。
        """
        self._repository = repository
        self._parser = parser
        self._cleaner = cleaner
        self._chunker = chunker
        self._embedding_factory = embedding_factory
        self._vector_store = vector_store
        self._duplicate_service = duplicate_service
        self._file_storage = file_storage

    async def run(
        self,
        document_id: str,
        snapshot: ModelConfigSnapshot,
        gate: SimilarityDecisionGate,
    ) -> None:
        """执行导入任务；所有可预期失败都转为文档失败状态。

        Args:
            document_id: 文档 ID。
            snapshot: 任务创建时的模型配置快照。
            gate: 待确认任务的决策同步点。
        """
        document = await self._repository.get(document_id)
        if document is None or document.status != DocumentStatus.PROCESSING:
            return
        index_version = f"idx-{uuid.uuid4().hex[:12]}"
        try:
            await self._pipeline(document, snapshot, gate, index_version)
        except ImportFailure as failure:
            await self._handle_failure(document_id, failure)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - 未预期异常统一转为失败，不泄漏细节
            logger.exception("导入任务异常 document_id=%s", document_id)
            await self._handle_failure(document_id, import_failure("UNKNOWN"))

    async def _pipeline(
        self,
        document: Document,
        snapshot: ModelConfigSnapshot,
        gate: SimilarityDecisionGate,
        index_version: str,
    ) -> None:
        """按阶段推进流水线，并尽可能复用重试产物。"""
        artifact = self._file_storage.read_extracted(document.id)
        reusable = self._is_reusable(artifact, document)

        if reusable and artifact is not None and artifact.chunks:
            cleaned = CleanedDocument(
                pages=artifact.pages,
                plain_text=artifact.cleaned_text,
                character_count=artifact.character_count,
                outline=artifact.outline,
            )
            await self._mark_steps_completed(
                document.id,
                [
                    ImportStep.PARSING,
                    ImportStep.CLEANING,
                    ImportStep.DUPLICATE_CHECK,
                    ImportStep.CHUNKING,
                ],
            )
            chunks = artifact.chunks
            await self._repository.update_metadata(
                document.id, chunk_count=len(chunks)
            )
        else:
            if reusable and artifact is not None:
                cleaned = CleanedDocument(
                    pages=artifact.pages,
                    plain_text=artifact.cleaned_text,
                    character_count=artifact.character_count,
                    outline=artifact.outline,
                )
                await self._mark_steps_completed(
                    document.id, [ImportStep.PARSING, ImportStep.CLEANING]
                )
                title, title_source = artifact.title, artifact.title_source
            else:
                parsed = await self._parse(document)
                cleaned = await self._clean(document, parsed)
                title, title_source = parsed.title, parsed.title_source

            if not await self._duplicate_check(document, cleaned, snapshot, gate):
                return
            chunks = await self._chunk(document.id, cleaned, title, title_source)

        await self._embed_and_store(document.id, chunks, snapshot, index_version)

    async def _parse(self, document: Document) -> ParsedDocument:
        """解析 PDF 并立即写入页数与识别出的名称。"""
        await self._step(document.id, ImportStep.PARSING, StepStatus.RUNNING)
        path = self._file_storage.original_path(document.id)
        if not path.exists():
            raise import_failure("FILE_MISSING")
        parsed = await asyncio.to_thread(self._parser.parse, path)
        name = parsed.title or document.name
        title_source = (
            TitleSource.MAIN_TITLE if parsed.title else document.title_source
        )
        await self._repository.update_metadata(
            document.id,
            name=name,
            title_source=title_source,
            page_count=parsed.page_count,
        )
        await self._step(document.id, ImportStep.PARSING, StepStatus.COMPLETED)
        return parsed

    async def _clean(
        self, document: Document, parsed: ParsedDocument
    ) -> CleanedDocument:
        """清洗正文并写入字数、摘要与正文指纹。"""
        await self._step(document.id, ImportStep.CLEANING, StepStatus.RUNNING)
        cleaned = await asyncio.to_thread(self._cleaner.clean, parsed)
        excerpt = cleaned.plain_text[:600]
        await self._repository.update_metadata(
            document.id,
            character_count=cleaned.character_count,
            summary_excerpt=excerpt,
            text_fingerprint=fingerprint_text(cleaned.plain_text),
        )
        self._write_artifact(
            document.id,
            document.file_fingerprint,
            parsed.page_count,
            cleaned,
            [],
            parsed.title,
            parsed.title_source,
            excerpt,
        )
        await self._step(document.id, ImportStep.CLEANING, StepStatus.COMPLETED)
        return cleaned

    async def _duplicate_check(
        self,
        document: Document,
        cleaned: CleanedDocument,
        snapshot: ModelConfigSnapshot,
        gate: SimilarityDecisionGate,
    ) -> bool:
        """执行正文指纹与相似检测。

        Returns:
            bool: True 表示继续后续步骤；False 表示已判重或用户取消。
        """
        await self._step(document.id, ImportStep.DUPLICATE_CHECK, StepStatus.RUNNING)
        current = await self._repository.get(document.id)
        if current is None:
            return False

        existing = await self._duplicate_service.find_text_duplicate(
            current.text_fingerprint or ""
        )
        if existing is not None:
            await self._repository.mark_duplicate(document.id, existing.id)
            self._cleanup_document_files(document.id)
            return False

        result = await self._duplicate_service.check_similarity(
            current,
            cleaned.outline,
            cleaned.plain_text[:1500],
            snapshot,
        )
        await self._repository.update_metadata(
            document.id,
            similarity_check_status=result.status,
            similarity_check_note=result.note,
            similarity_reason=result.matches[0].reason if result.matches else None,
        )

        if result.matches and result.status == SimilarityCheckStatus.COMPLETED:
            ids = [match.document_id for match in result.matches]
            await self._repository.mark_pending(
                document.id, ids, result.matches[0].reason, result.note
            )
            if not await gate.wait():
                return False

        await self._step(
            document.id, ImportStep.DUPLICATE_CHECK, StepStatus.COMPLETED
        )
        return True

    async def _chunk(
        self,
        document_id: str,
        cleaned: CleanedDocument,
        title: str | None,
        title_source: TitleSource,
    ) -> list[Chunk]:
        """按最终文档名称分块并保存可复用产物。"""
        await self._step(document_id, ImportStep.CHUNKING, StepStatus.RUNNING)
        document = await self._repository.get(document_id)
        name = document.name if document else (title or "未命名文档")
        chunks = await asyncio.to_thread(
            self._chunker.chunk, cleaned, name, document_id
        )
        await self._repository.update_metadata(document_id, chunk_count=len(chunks))
        self._write_artifact(
            document_id,
            document.file_fingerprint if document else "",
            len(cleaned.pages),
            cleaned,
            chunks,
            title,
            title_source,
            (document.summary_excerpt if document else None)
            or cleaned.plain_text[:600],
        )
        await self._step(document_id, ImportStep.CHUNKING, StepStatus.COMPLETED)
        return chunks

    async def _embed_and_store(
        self,
        document_id: str,
        chunks: Sequence[Chunk],
        snapshot: ModelConfigSnapshot,
        index_version: str,
    ) -> None:
        """分批向量化并写入本地向量库，最后校验数量。"""
        document = await self._repository.get(document_id)
        if document is None:
            return
        collection = build_collection_name(snapshot.embedding)
        dimension = snapshot.embedding.dimension or 0
        await self._repository.update_metadata(
            document_id,
            index_version=index_version,
            collection_name=collection,
            embedding_model=snapshot.embedding.model,
            embedding_dimension=dimension,
            chunk_size=CHUNK_SIZE_TOKENS,
            chunk_overlap=CHUNK_OVERLAP_TOKENS,
        )
        await asyncio.to_thread(
            self._vector_store.ensure_collection, collection, dimension
        )
        vectors = await self._embed_chunks(document_id, chunks, snapshot, dimension)
        await self._store_chunks(
            document_id,
            document,
            chunks,
            vectors,
            collection,
            index_version,
            snapshot.embedding.model,
            dimension,
        )
        total = len(chunks)
        await self._repository.mark_completed(
            document_id,
            chunk_count=total,
            embedding_model=snapshot.embedding.model,
            embedding_dimension=dimension,
            collection_name=collection,
            index_version=index_version,
            chunk_size=CHUNK_SIZE_TOKENS,
            chunk_overlap=CHUNK_OVERLAP_TOKENS,
        )
        self._file_storage.delete_embedding_cache(document_id)
        logger.info(
            "导入完成 document_id=%s chunks=%s model=%s",
            document_id,
            total,
            snapshot.embedding.model,
        )

    async def _embed_chunks(
        self,
        document_id: str,
        chunks: Sequence[Chunk],
        snapshot: ModelConfigSnapshot,
        dimension: int,
    ) -> dict[str, list[float]]:
        """按批向量化，命中缓存的分块不重复请求。"""
        total = len(chunks)
        cache = self._file_storage.read_embedding_cache(
            document_id, snapshot.embedding.model, dimension
        )
        vectors: dict[str, list[float]] = {}
        pending: list[Chunk] = []
        for chunk in chunks:
            cached = cache.get(chunk.id)
            # 缓存必须同时匹配 chunk_id 与 embedding_text 哈希，避免改名/改块后误用旧向量。
            if cached is not None and cached[0] == chunk.embedding_text_hash:
                vectors[chunk.id] = cached[1]
            else:
                pending.append(chunk)
        done = total - len(pending)
        await self._step(
            document_id, ImportStep.EMBEDDING, StepStatus.RUNNING, done, total
        )
        provider = self._embedding_factory.create(snapshot.embedding)
        for batch in _batches(pending, EMBEDDING_BATCH_SIZE):
            embedded = await provider.embed([chunk.embedding_text for chunk in batch])
            entries = [
                EmbeddingCacheEntry(
                    chunk_id=chunk.id,
                    embedding_text_hash=chunk.embedding_text_hash,
                    vector=vector,
                )
                for chunk, vector in zip(batch, embedded, strict=True)
            ]
            self._file_storage.append_embedding_cache(
                document_id,
                entries,
                model=snapshot.embedding.model,
                dimension=dimension,
            )
            for chunk, vector in zip(batch, embedded, strict=True):
                vectors[chunk.id] = vector
            done += len(batch)
            await self._step(
                document_id, ImportStep.EMBEDDING, StepStatus.RUNNING, done, total
            )
        await self._step(
            document_id, ImportStep.EMBEDDING, StepStatus.COMPLETED, total, total
        )
        return vectors

    async def _store_chunks(
        self,
        document_id: str,
        document: Document,
        chunks: Sequence[Chunk],
        vectors: Mapping[str, list[float]],
        collection: str,
        index_version: str,
        embedding_model: str,
        dimension: int,
    ) -> None:
        """分批写入向量点并校验文档向量总数。"""
        total = len(chunks)
        await self._step(document_id, ImportStep.STORING, StepStatus.RUNNING, 0, total)
        done = 0
        for batch in _batches(chunks, VECTOR_UPSERT_BATCH_SIZE):
            points = [
                VectorPoint(
                    id=str(
                        uuid.uuid5(
                            uuid.NAMESPACE_URL,
                            f"point:{document_id}:{index_version}:{chunk.index}",
                        )
                    ),
                    vector=vectors[chunk.id],
                    payload=self._payload(
                        document,
                        chunk,
                        index_version,
                        embedding_model,
                        dimension,
                    ),
                )
                for chunk in batch
            ]
            await asyncio.to_thread(self._vector_store.upsert, collection, points)
            done += len(batch)
            await self._step(
                document_id, ImportStep.STORING, StepStatus.RUNNING, done, total
            )
        stored = await asyncio.to_thread(
            self._vector_store.count_document, collection, document_id, index_version
        )
        if stored != total:
            raise import_failure("VECTOR_STORE_COUNT_MISMATCH")
        await self._step(
            document_id, ImportStep.STORING, StepStatus.COMPLETED, total, total
        )

    @staticmethod
    def _payload(
        document: Document,
        chunk: Chunk,
        index_version: str,
        embedding_model: str,
        dimension: int,
    ) -> dict[str, object]:
        """构造向量点 payload；文档名称不写入，以 SQLite 为准。"""
        return {
            "document_id": document.id,
            "index_version": index_version,
            "chunk_index": chunk.index,
            "content": chunk.content,
            "content_hash": chunk.content_hash,
            "page_start": chunk.page_start,
            "page_end": chunk.page_end,
            "section_title": chunk.section_title,
            "section_path": chunk.section_path,
            "token_count": chunk.token_count,
            "character_count": len(chunk.content),
            "embedding_model": embedding_model,
            "embedding_dimension": dimension,
            "created_at": utcnow().isoformat(),
        }

    def _write_artifact(
        self,
        document_id: str,
        file_fingerprint: str,
        page_count: int,
        cleaned: CleanedDocument,
        chunks: list[Chunk],
        title: str | None,
        title_source: TitleSource,
        excerpt: str,
    ) -> None:
        """写入解析/清洗/分块产物，供重试复用。"""
        payload = ExtractedArtifact(
            parser_version=PARSER_VERSION,
            chunker_version=CHUNKER_VERSION,
            file_fingerprint=file_fingerprint,
            page_count=page_count,
            character_count=cleaned.character_count,
            cleaned_text=cleaned.plain_text,
            title=title,
            title_source=title_source,
            pages=cleaned.pages,
            chunks=chunks,
            summary_excerpt=excerpt,
            outline=list(cleaned.outline),
        )
        try:
            self._file_storage.write_extracted(document_id, payload)
        except FileWriteFailedError as exc:
            raise _storage_failure(exc) from exc

    async def _handle_failure(self, document_id: str, failure: ImportFailure) -> None:
        """持久化失败状态并清理本次部分向量。"""
        page_count = failure.details.get("page_count")
        if isinstance(page_count, int):
            await self._repository.update_metadata(document_id, page_count=page_count)
        await self._repository.mark_failed(document_id, failure)
        document = await self._repository.get(document_id)
        if document and document.collection_name and document.index_version:
            try:
                await asyncio.to_thread(
                    self._vector_store.delete_document,
                    document.collection_name,
                    document_id,
                )
            except Exception:  # noqa: BLE001 - 清理失败不影响失败状态
                logger.warning("清理部分向量失败 document_id=%s", document_id)
        logger.info(
            "导入失败 document_id=%s code=%s step=%s",
            document_id,
            failure.code,
            failure.step,
        )

    async def _step(
        self,
        document_id: str,
        step: ImportStep,
        status: StepStatus,
        done: int | None = None,
        total: int | None = None,
    ) -> None:
        """更新步骤状态与进度。"""
        await self._repository.update_progress(
            document_id, step=step, step_status=status, done=done, total=total
        )

    async def _mark_steps_completed(
        self, document_id: str, steps: Sequence[ImportStep]
    ) -> None:
        """把复用产物覆盖的步骤直接标记为已完成。"""
        for step in steps:
            await self._step(document_id, step, StepStatus.COMPLETED)

    def _is_reusable(
        self, artifact: ExtractedArtifact | None, document: Document
    ) -> bool:
        """判断产物指纹与版本是否仍可复用。"""
        return bool(
            artifact
            and artifact.file_fingerprint == document.file_fingerprint
            and artifact.parser_version == PARSER_VERSION
            and artifact.chunker_version == CHUNKER_VERSION
        )

    def _cleanup_document_files(self, document_id: str) -> None:
        """删除正文重复命中的本次临时文件。"""
        try:
            self._file_storage.delete_document_files(document_id)
        except OSError:
            logger.warning("清理重复文档文件失败 document_id=%s", document_id)


def _batches[T](items: Sequence[T], size: int) -> list[Sequence[T]]:
    """按固定大小切批；空列表返回空批次列表。"""
    return [items[index : index + size] for index in range(0, len(items), size)]


def _storage_failure(exc: FileWriteFailedError) -> ImportFailure:
    """把文件写入失败映射为空间不足或未知错误。"""
    cause = exc.__cause__
    if isinstance(cause, OSError) and cause.errno == errno.ENOSPC:
        return import_failure("STORAGE_FULL")
    return import_failure("UNKNOWN")
