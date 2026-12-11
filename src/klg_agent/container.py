"""应用组合根：装配数据库、文档处理流水线、任务管理器与业务服务。"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from klg_agent.agent.similarity_checker import ProtocolSimilarityCheckerFactory
from klg_agent.core.config import SettingsStore
from klg_agent.core.limits import CHUNK_OVERLAP_TOKENS, CHUNK_SIZE_TOKENS
from klg_agent.core.logging import configure_logging
from klg_agent.core.paths import AppPaths
from klg_agent.document.chunker import StructureChunker
from klg_agent.document.cleaner import DocumentCleaner
from klg_agent.document.parsers.pdf import PdfParser
from klg_agent.document.token_counter import TokenCounter
from klg_agent.ports.document import (
    Chunker,
    DocumentParser,
    DocumentRepository,
    EmbeddingProviderFactory,
    FileStorage,
    SimilarityCheckerFactory,
    TextCleaner,
    VectorStore,
)
from klg_agent.ports.model_clients import ModelClientFactory
from klg_agent.rag.embedding.provider import ProtocolEmbeddingProviderFactory
from klg_agent.rag.model_protocols.factory import ProtocolModelClientFactory
from klg_agent.services.connectivity_service import ConnectivityService
from klg_agent.services.document_service import DocumentService
from klg_agent.services.duplicate_service import DuplicateService
from klg_agent.services.import_task_manager import ImportTaskManager
from klg_agent.services.indexing_service import IndexingService
from klg_agent.services.model_config_provider import SettingsModelConfigProvider
from klg_agent.services.settings_service import SettingsService
from klg_agent.storage.files.file_storage import LocalFileStorage
from klg_agent.storage.qdrant.vector_store import QdrantVectorStore
from klg_agent.storage.sqlite.document_repository import SqliteDocumentRepository
from klg_agent.storage.sqlite.engine import Database

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ContainerOverrides:
    """测试用依赖覆盖；为空时使用真实适配器。"""

    repository: DocumentRepository | None = None
    file_storage: FileStorage | None = None
    vector_store: VectorStore | None = None
    parser: DocumentParser | None = None
    cleaner: TextCleaner | None = None
    chunker: Chunker | None = None
    embedding_provider_factory: EmbeddingProviderFactory | None = None
    similarity_checker_factory: SimilarityCheckerFactory | None = None
    model_client_factory: ModelClientFactory | None = None


@dataclass
class AppContainer:
    """持有应用生命周期内共享的依赖。"""

    paths: AppPaths
    settings_store: SettingsStore
    settings_service: SettingsService
    database: Database
    document_repository: DocumentRepository
    file_storage: FileStorage
    vector_store: VectorStore
    model_config_provider: SettingsModelConfigProvider
    duplicate_service: DuplicateService
    indexing_service: IndexingService
    task_manager: ImportTaskManager
    document_service: DocumentService
    connectivity_service: ConnectivityService

    async def startup(self) -> None:
        """初始化配置、数据库表与启动恢复。"""
        configure_logging(self.paths)
        self.paths.ensure()
        self.settings_store.load()
        await self.database.configure()
        interrupted = await self.document_repository.mark_unfinished_as_failed(
            "服务中断导致导入失败，请重试。"
        )
        interrupted_deletes = (
            await self.document_repository.mark_interrupted_deletions_as_failed(
                "删除过程被中断，请重试删除。"
            )
        )
        cleaned = await self._cleanup_duplicates()
        settings = self.settings_store.get()
        logger.info(
            "klgAgent 启动：data_dir=%s embedding_model=%s llm_model=%s "
            "interrupted_docs=%s interrupted_deletes=%s cleaned_duplicates=%s",
            self.paths.home,
            settings.embedding.model or "<未配置>",
            settings.llm.model or "<未配置>",
            interrupted,
            interrupted_deletes,
            cleaned,
        )

    async def _cleanup_duplicates(self) -> int:
        """启动时清理内部 duplicate 瞬态记录及其文件。"""
        count = 0
        for document in await self.document_repository.list_duplicates():
            try:
                await asyncio.to_thread(
                    self.file_storage.delete_document_files, document.id
                )
            except Exception:  # noqa: BLE001 - 清理失败不阻塞启动
                logger.warning("启动清理重复记录文件失败 document_id=%s", document.id)
            await self.document_repository.delete(document.id)
            count += 1
        return count

    async def shutdown(self) -> None:
        """取消后台任务并释放数据库、向量库资源。"""
        await self.task_manager.shutdown()
        await asyncio.to_thread(self.vector_store.close)
        await self.database.dispose()


def build_container(
    paths: AppPaths | None = None,
    overrides: ContainerOverrides | None = None,
) -> AppContainer:
    """按本地目录组装应用依赖。

    Args:
        paths: 可注入的目录集合；为空时按 ``KLG_AGENT_HOME`` 解析。
        overrides: 测试可替换的适配器；生产为空。

    Returns:
        AppContainer: 可直接交给 FastAPI 或 CLI 使用的容器。

    Raises:
        ConfigError: 配置文件无法读取或字段校验失败。
    """
    resolved = paths or AppPaths.resolve()
    resolved.ensure()
    overrides = overrides or ContainerOverrides()

    store = SettingsStore(resolved)
    store.load()
    settings_service = SettingsService(store)
    database = Database(f"sqlite+aiosqlite:///{resolved.database_file}")

    repository = overrides.repository or SqliteDocumentRepository(database)
    file_storage = overrides.file_storage or LocalFileStorage(resolved)
    vector_store = overrides.vector_store or QdrantVectorStore(resolved.qdrant_dir)
    parser = overrides.parser or PdfParser()
    cleaner = overrides.cleaner or DocumentCleaner()
    chunker = overrides.chunker or StructureChunker(
        TokenCounter(), CHUNK_SIZE_TOKENS, CHUNK_OVERLAP_TOKENS
    )
    # 协议客户端工厂是唯一实现来源：导入、相似检测与连通测试共用。
    model_client_factory = (
        overrides.model_client_factory or ProtocolModelClientFactory()
    )
    embedding_factory = (
        overrides.embedding_provider_factory
        or ProtocolEmbeddingProviderFactory(model_client_factory)
    )
    similarity_factory = (
        overrides.similarity_checker_factory
        or ProtocolSimilarityCheckerFactory(model_client_factory)
    )

    config_provider = SettingsModelConfigProvider(settings_service)
    connectivity_service = ConnectivityService(settings_service, model_client_factory)
    duplicate_service = DuplicateService(repository, similarity_factory)
    indexing_service = IndexingService(
        repository=repository,
        parser=parser,
        cleaner=cleaner,
        chunker=chunker,
        embedding_factory=embedding_factory,
        vector_store=vector_store,
        duplicate_service=duplicate_service,
        file_storage=file_storage,
    )
    task_manager = ImportTaskManager(indexing_service)
    document_service = DocumentService(
        repository=repository,
        file_storage=file_storage,
        task_manager=task_manager,
        config_provider=config_provider,
        duplicate_service=duplicate_service,
        vector_store=vector_store,
    )

    return AppContainer(
        paths=resolved,
        settings_store=store,
        settings_service=settings_service,
        database=database,
        document_repository=repository,
        file_storage=file_storage,
        vector_store=vector_store,
        model_config_provider=config_provider,
        duplicate_service=duplicate_service,
        indexing_service=indexing_service,
        task_manager=task_manager,
        document_service=document_service,
        connectivity_service=connectivity_service,
    )
