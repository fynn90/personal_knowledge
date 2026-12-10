"""文档用例服务：上传、列表、详情、取消、重试、相似决策、确认与删除。

服务层只依赖端口，负责把状态机规则、重复检测优先级与清理顺序串起来；
具体解析/向量化由索引流水线在后台执行。
"""

from __future__ import annotations

import asyncio
import logging
import uuid

from klg_agent.core.errors import (
    ActiveImportExistsError,
    DeleteFailedError,
    DocumentNotFoundError,
    DocumentStateInvalidError,
    DuplicateDocumentError,
    NameAlreadyConfirmedError,
    RetryNotAllowedError,
)
from klg_agent.core.limits import MAX_FILE_SIZE_BYTES, MAX_TITLE_LENGTH
from klg_agent.domain.document import (
    Document,
    DocumentStatus,
    ImportStep,
    ModelConfigSnapshot,
    SavedFile,
    StepStatus,
    fallback_document_name,
    utcnow,
)
from klg_agent.domain.importing import import_failure
from klg_agent.ports.document import (
    DocumentRepository,
    FileStorage,
    ModelConfigProvider,
    UploadSource,
    VectorStore,
)
from klg_agent.services.duplicate_service import DuplicateService
from klg_agent.services.import_task_manager import ImportTaskManager

logger = logging.getLogger(__name__)

_STALE_DUPLICATE_SECONDS = 3600


class DocumentService:
    """文档与导入任务的业务编排。"""

    def __init__(
        self,
        repository: DocumentRepository,
        file_storage: FileStorage,
        task_manager: ImportTaskManager,
        config_provider: ModelConfigProvider,
        duplicate_service: DuplicateService,
        vector_store: VectorStore,
    ) -> None:
        """绑定服务依赖。

        Args:
            repository: 文档仓储。
            file_storage: 原始文件与产物存储。
            task_manager: 后台导入任务管理。
            config_provider: 模型配置快照提供者。
            duplicate_service: 重复检测编排。
            vector_store: 本地向量库。
        """
        self._repository = repository
        self._file_storage = file_storage
        self._tasks = task_manager
        self._config_provider = config_provider
        self._duplicate_service = duplicate_service
        self._vector_store = vector_store
        self._start_lock = asyncio.Lock()

    async def upload(self, source: UploadSource) -> Document:
        """校验并保存上传文件，创建导入任务。

        Args:
            source: 上传数据源。

        Returns:
            Document: 新建或复用的文档记录。

        Raises:
            ActiveImportExistsError: 已有处理中/待确认任务。
            ImportConfigIncompleteError: Embedding 配置不完整。
            UnsupportedFileTypeError: 文件不是 PDF。
            EmptyFileError: 文件为空。
            FileTooLargeError: 文件超过 50MB。
            DuplicateDocumentError: 文件指纹命中已完成文档。
            DocumentStateInvalidError: 同文件正在删除。
        """
        active = await self._repository.find_active()
        if active is not None:
            raise ActiveImportExistsError(active)
        snapshot = self._config_provider.snapshot()

        new_id = uuid.uuid4().hex
        saved = await self._file_storage.save_upload(
            source, new_id, MAX_FILE_SIZE_BYTES
        )
        try:
            async with self._start_lock:
                active = await self._repository.find_active()
                if active is not None:
                    raise ActiveImportExistsError(active)
                return await self._register_document(new_id, saved, snapshot)
        except Exception:
            await self._delete_files_quiet(new_id)
            raise

    async def _register_document(
        self,
        new_id: str,
        saved: SavedFile,
        snapshot: ModelConfigSnapshot,
    ) -> Document:
        """在持有启动锁时处理指纹命中与记录创建。"""
        hit = await self._duplicate_service.find_file_record(saved.sha256)
        if hit is not None:
            return await self._handle_file_hit(hit, new_id, saved, snapshot)

        name, title_source = fallback_document_name(saved.original_filename)
        document = Document(
            id=new_id,
            name=name,
            title_source=title_source,
            original_filename=saved.original_filename,
            file_path=saved.path,
            file_size=saved.size,
            file_fingerprint=saved.sha256,
            status=DocumentStatus.PROCESSING,
            current_step=ImportStep.PARSING,
            step_status=StepStatus.RUNNING,
        )
        await self._repository.create(document)
        started = await self._tasks.start(new_id, snapshot)
        if not started:
            await self._repository.delete(new_id)
            active = await self._repository.find_active()
            raise ActiveImportExistsError(active or document)
        return document

    async def _handle_file_hit(
        self,
        hit: Document,
        new_id: str,
        saved: SavedFile,
        snapshot: ModelConfigSnapshot,
    ) -> Document:
        """按命中记录状态决定拦截、提示或复用重试。"""
        if hit.status == DocumentStatus.COMPLETED:
            raise DuplicateDocumentError(hit)
        if hit.status in (DocumentStatus.DELETING, DocumentStatus.DELETE_FAILED):
            raise DocumentStateInvalidError(
                status=hit.status.value,
                allowed=[],
                message="文档正在删除，请稍后重试。",
            )
        if hit.status == DocumentStatus.FAILED:
            return await self._reuse_failed(hit, new_id, saved, snapshot)
        raise ActiveImportExistsError(hit)

    async def _reuse_failed(
        self,
        hit: Document,
        new_id: str,
        saved: SavedFile,
        snapshot: ModelConfigSnapshot,
    ) -> Document:
        """复用失败记录：覆盖原始文件、清理旧产物并重新启动任务。"""
        await self._delete_vectors_quiet(hit)
        await asyncio.to_thread(self._file_storage.delete_extracted, hit.id)
        await asyncio.to_thread(self._file_storage.delete_embedding_cache, hit.id)
        relative = await asyncio.to_thread(
            self._file_storage.reassign_original, new_id, hit.id
        )
        name, title_source = fallback_document_name(saved.original_filename)
        await self._repository.update_metadata(
            hit.id,
            name=name,
            title_source=title_source,
            original_filename=saved.original_filename,
            file_path=relative,
            file_size=saved.size,
            file_fingerprint=saved.sha256,
            status=DocumentStatus.PROCESSING,
            current_step=ImportStep.PARSING,
            step_status=StepStatus.RUNNING,
            text_fingerprint=None,
            page_count=None,
            character_count=None,
            chunk_count=None,
            progress_done=None,
            progress_total=None,
            error_code=None,
            error_message=None,
            failed_step=None,
            retryable=None,
            duplicate_of_id=None,
            similar_document_ids=[],
            similarity_reason=None,
            similarity_check_status=None,
            similarity_check_note=None,
            embedding_model=None,
            embedding_dimension=None,
            collection_name=None,
            index_version=None,
            chunk_size=None,
            chunk_overlap=None,
            summary_excerpt=None,
            name_confirmed_at=None,
            completed_at=None,
            created_at=utcnow(),
        )
        started = await self._tasks.start(hit.id, snapshot)
        if not started:
            await self._repository.mark_failed(hit.id, import_failure("UNKNOWN"))
            active = await self._repository.find_active()
            raise ActiveImportExistsError(active or hit)
        refreshed = await self._repository.get(hit.id)
        return refreshed or hit

    async def list_documents(self) -> tuple[list[Document], str | None]:
        """列出文档并返回当前活动任务 ID。"""
        await self._cleanup_stale_duplicates()
        items = await self._repository.list_documents()
        active = await self._repository.find_active()
        return items, active.id if active else None

    async def get_document(self, document_id: str) -> Document:
        """按 ID 读取文档。"""
        document = await self._repository.get(document_id)
        if document is None:
            raise DocumentNotFoundError(document_id)
        return document

    async def retry(self, document_id: str) -> Document:
        """重试可恢复的失败记录。"""
        document = await self.get_document(document_id)
        if document.status != DocumentStatus.FAILED:
            raise DocumentStateInvalidError(
                status=document.status.value, allowed=[DocumentStatus.FAILED.value]
            )
        if not document.retryable:
            raise RetryNotAllowedError(document.error_code, document.retryable)
        if not self._file_storage.original_path(document.id).exists():
            await self._repository.update_metadata(
                document.id,
                error_code="FILE_MISSING",
                error_message="原始文件已丢失，请重新选择文件导入。",
                retryable=False,
                failed_step=ImportStep.PARSING,
            )
            raise RetryNotAllowedError("FILE_MISSING", False)

        active = await self._repository.find_active()
        if active is not None:
            raise ActiveImportExistsError(active)
        snapshot = self._config_provider.snapshot()
        await self._delete_vectors_quiet(document)
        await self._repository.update_metadata(
            document.id,
            status=DocumentStatus.PROCESSING,
            current_step=ImportStep.PARSING,
            step_status=StepStatus.RUNNING,
            progress_done=None,
            progress_total=None,
            error_code=None,
            error_message=None,
            failed_step=None,
            retryable=None,
            duplicate_of_id=None,
            similar_document_ids=[],
            similarity_reason=None,
            similarity_check_status=None,
            similarity_check_note=None,
            embedding_model=None,
            embedding_dimension=None,
            collection_name=None,
            index_version=None,
            completed_at=None,
        )
        async with self._start_lock:
            started = await self._tasks.start(document.id, snapshot)
            if not started:
                active = await self._repository.find_active()
                raise ActiveImportExistsError(active or document)
        refreshed = await self._repository.get(document.id)
        return refreshed or document

    async def cancel_import(self, document_id: str) -> None:
        """取消处理中/待确认/重复瞬态记录并清理数据。"""
        document = await self.get_document(document_id)
        allowed = (
            DocumentStatus.PROCESSING,
            DocumentStatus.PENDING_CONFIRMATION,
            DocumentStatus.DUPLICATE,
        )
        if document.status not in allowed:
            raise DocumentStateInvalidError(
                status=document.status.value,
                allowed=[status.value for status in allowed],
            )
        if document.status in (
            DocumentStatus.PROCESSING,
            DocumentStatus.PENDING_CONFIRMATION,
        ):
            await self._tasks.cancel(document_id)
        refreshed = await self._repository.get(document_id)
        if refreshed is not None and refreshed.status in (
            DocumentStatus.COMPLETED,
            DocumentStatus.DELETING,
        ):
            # 任务在取消前已完成或另一操作正在删除，不执行本次清理。
            raise DocumentStateInvalidError(
                status=refreshed.status.value,
                allowed=[],
                message="任务状态已变化，请刷新后重试。",
            )
        await self._cleanup_and_delete(refreshed or document)

    async def decide_similar(self, document_id: str, action: str) -> Document | None:
        """处理待确认任务的继续或取消。

        Args:
            document_id: 文档 ID。
            action: ``continue`` 或 ``cancel``。

        Returns:
            继续导入时返回更新后的文档；取消时返回 None。
        """
        document = await self.get_document(document_id)
        if document.status != DocumentStatus.PENDING_CONFIRMATION:
            raise DocumentStateInvalidError(
                status=document.status.value,
                allowed=[DocumentStatus.PENDING_CONFIRMATION.value],
            )

        if action == "cancel":
            if not self._tasks.decide(document_id, False):
                raise DocumentStateInvalidError(
                    status=document.status.value,
                    allowed=[],
                    message="任务状态已变化，请刷新后重试。",
                )
            await self._tasks.wait_finished(document_id)
            refreshed = await self._repository.get(document_id)
            await self._cleanup_and_delete(refreshed or document)
            return None

        if not self._tasks.decide(document_id, True):
            raise DocumentStateInvalidError(
                status=document.status.value,
                allowed=[],
                message="任务状态已变化，请刷新后重试。",
            )
        await self._repository.update_metadata(
            document_id,
            status=DocumentStatus.PROCESSING,
            current_step=ImportStep.DUPLICATE_CHECK,
            step_status=StepStatus.RUNNING,
        )
        refreshed = await self._repository.get(document_id)
        return refreshed or document

    async def confirm_name(self, document_id: str, name: str) -> Document:
        """保存成功确认中的一次性名称修正。"""
        document = await self.get_document(document_id)
        if document.status != DocumentStatus.COMPLETED:
            raise DocumentStateInvalidError(
                status=document.status.value,
                allowed=[DocumentStatus.COMPLETED.value],
            )
        if document.name_confirmed_at is not None:
            raise NameAlreadyConfirmedError(document_id)
        cleaned = name.strip()
        if not cleaned:
            raise DocumentStateInvalidError(
                status=document.status.value,
                allowed=[DocumentStatus.COMPLETED.value],
                message="文档名称不能为空。",
            )
        await self._repository.confirm_name(document_id, cleaned[:MAX_TITLE_LENGTH])
        refreshed = await self._repository.get(document_id)
        return refreshed or document

    async def delete(self, document_id: str) -> None:
        """删除任意状态的文档；活动任务先取消。"""
        document = await self.get_document(document_id)
        if document.status in (
            DocumentStatus.PROCESSING,
            DocumentStatus.PENDING_CONFIRMATION,
        ):
            await self._tasks.cancel(document_id)
        refreshed = await self._repository.get(document_id)
        await self._cleanup_and_delete(refreshed or document)

    async def _cleanup_and_delete(self, document: Document) -> None:
        """按“标记删除 → 清向量 → 清文件 → 删记录”的顺序清理。"""
        await self._repository.mark_deleting(document.id)
        try:
            if document.collection_name:
                await asyncio.to_thread(
                    self._vector_store.delete_document,
                    document.collection_name,
                    document.id,
                )
            await asyncio.to_thread(
                self._file_storage.delete_document_files, document.id
            )
            await self._repository.delete(document.id)
        except Exception as exc:  # noqa: BLE001 - 失败需要保留记录并可重试
            logger.warning("删除文档失败 document_id=%s", document.id)
            await self._repository.mark_delete_failed(document.id, "删除失败，请重试。")
            raise DeleteFailedError(document.id, "删除失败，请重试。") from exc

    async def _delete_vectors_quiet(self, document: Document) -> None:
        """尽力删除文档旧向量，不阻塞重试或复用。"""
        if not document.collection_name:
            return
        try:
            await asyncio.to_thread(
                self._vector_store.delete_document,
                document.collection_name,
                document.id,
            )
        except Exception:  # noqa: BLE001 - 旧向量清理失败由后续流程兜底
            logger.warning("清理旧向量失败 document_id=%s", document.id)

    async def _delete_files_quiet(self, document_id: str) -> None:
        """尽力清理本次上传的临时文件。"""
        try:
            await asyncio.to_thread(
                self._file_storage.delete_document_files, document_id
            )
        except Exception:  # noqa: BLE001 - 清理失败不遮蔽原始错误
            logger.warning("清理上传文件失败 document_id=%s", document_id)

    async def _cleanup_stale_duplicates(self) -> None:
        """清理超过 1 小时的内部 duplicate 记录及其文件。"""
        for document in await self._repository.list_duplicates(
            _STALE_DUPLICATE_SECONDS
        ):
            await self._delete_files_quiet(document.id)
            await self._repository.delete(document.id)
