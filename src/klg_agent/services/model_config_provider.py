"""把当前模型配置转换为不可变的导入任务快照。"""

from __future__ import annotations

from klg_agent.core.errors import ImportConfigIncompleteError
from klg_agent.domain.document import ModelConfigSnapshot, ServiceConfig
from klg_agent.domain.model_protocols import ModelProtocol
from klg_agent.services.settings_service import SettingsService


class SettingsModelConfigProvider:
    """基于 SettingsService 的配置快照提供者。

    密钥只进入内存快照，不写入数据库、日志或 API 响应。
    """

    def __init__(self, settings_service: SettingsService) -> None:
        """绑定配置服务。

        Args:
            settings_service: 读取当前配置的应用服务。
        """
        self._settings_service = settings_service

    def snapshot(self) -> ModelConfigSnapshot:
        """读取当前配置并生成任务快照。

        Returns:
            ModelConfigSnapshot: Embedding 必填；LLM 缺失时为空，表示跳过相似检测。

        Raises:
            ImportConfigIncompleteError: Embedding 配置不完整，拒绝导入。
        """
        settings = self._settings_service.get()
        missing = settings.missing_service_fields()
        embedding_missing = missing.get("embedding")
        if embedding_missing:
            raise ImportConfigIncompleteError({"embedding": embedding_missing})

        embedding = ServiceConfig(
            provider=settings.embedding.provider,
            base_url=settings.embedding.base_url,
            model=settings.embedding.model,
            api_key=settings.embedding.api_key,
            dimension=settings.embedding.dimension,
            protocol=_protocol_value(settings.embedding.protocol),
            api_version=settings.embedding.api_version,
        )
        llm = None
        if "llm" not in missing:
            llm = ServiceConfig(
                provider=settings.llm.provider,
                base_url=settings.llm.base_url,
                model=settings.llm.model,
                api_key=settings.llm.api_key,
                protocol=_protocol_value(settings.llm.protocol),
                api_version=settings.llm.api_version,
            )
        return ModelConfigSnapshot(embedding=embedding, llm=llm)


def _protocol_value(protocol: ModelProtocol | str | None) -> str:
    """把配置中的协议转换为客户端需要的字符串值。"""
    if protocol is None:
        return ModelProtocol.OPENAI_COMPATIBLE.value
    return ModelProtocol(protocol).value
