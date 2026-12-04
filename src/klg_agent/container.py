"""应用组合根：装配 v1 可用的基础设施与应用服务。"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from klg_agent.core.config import SettingsStore
from klg_agent.core.logging import configure_logging
from klg_agent.core.paths import AppPaths
from klg_agent.services.settings_service import SettingsService
from klg_agent.storage.sqlite.engine import Database

logger = logging.getLogger(__name__)


@dataclass
class AppContainer:
    """持有应用生命周期内共享的依赖。

    v1 只装配配置、数据库连接与设置服务；后续阶段在此加入
    VectorStore、Retriever、KnowledgeAgent、JobQueue 与各业务服务。
    """

    paths: AppPaths
    settings_store: SettingsStore
    settings_service: SettingsService
    database: Database

    async def startup(self) -> None:
        """校验配置与数据库连接，并记录启动信息（不包含密钥）。"""
        configure_logging(self.paths)
        self.paths.ensure()
        self.settings_store.load()
        await self.database.ping()
        settings = self.settings_store.get()
        logger.info(
            "klgAgent 启动：data_dir=%s embedding_model=%s llm_model=%s",
            self.paths.home,
            settings.embedding.model or "<未配置>",
            settings.llm.model or "<未配置>",
        )

    async def shutdown(self) -> None:
        """释放数据库连接。"""
        await self.database.dispose()


def build_container(paths: AppPaths | None = None) -> AppContainer:
    """按本地目录组装 v1 依赖。

    Args:
        paths: 可注入的目录集合；为空时按 ``KLG_AGENT_HOME`` 解析。

    Returns:
        AppContainer: 可直接交给 FastAPI 或 CLI 使用的容器。

    Raises:
        ConfigError: 配置文件无法读取或字段校验失败。
    """
    resolved = paths or AppPaths.resolve()
    resolved.ensure()
    store = SettingsStore(resolved)
    store.load()
    database = Database(f"sqlite+aiosqlite:///{resolved.database_file}")
    return AppContainer(
        paths=resolved,
        settings_store=store,
        settings_service=SettingsService(store),
        database=database,
    )
