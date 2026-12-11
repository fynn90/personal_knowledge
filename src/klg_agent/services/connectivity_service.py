"""模型服务连通测试用例：解析有效密钥并按协议执行一次测试。

测试不读写配置文件、不写数据库；结果只描述本次请求的结论。
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from klg_agent.core.errors import ConnectivityConfigIncompleteError
from klg_agent.core.limits import (
    CONNECTIVITY_EMBEDDING_PROBE,
    CONNECTIVITY_LLM_MAX_TOKENS,
    CONNECTIVITY_LLM_MESSAGE,
    CONNECTIVITY_TIMEOUT_SECONDS,
)
from klg_agent.domain.connectivity import (
    ConnectivityOutcome,
    ConnectivityServiceKind,
    ConnectivityTarget,
)
from klg_agent.domain.document import ServiceConfig
from klg_agent.domain.model_failures import ModelCallError, ModelFailureCategory
from klg_agent.domain.model_protocols import PROTOCOL_CAPABILITIES, ModelProtocol
from klg_agent.ports.model_clients import ChatClient, EmbeddingClient, ModelClientFactory
from klg_agent.services.settings_service import SettingsService


@dataclass(frozen=True)
class ConnectivityTestInput:
    """前端提交的测试参数；密钥为 None 表示使用已保存密钥。"""

    service: ConnectivityServiceKind
    protocol: ModelProtocol
    provider: str
    base_url: str
    model: str
    api_key: str | None = None
    api_version: str = ""
    dimension: int | None = None


class ConnectivityService:
    """把测试参数与已保存密钥合并为不可变目标，再按协议执行。"""

    def __init__(
        self,
        settings_service: SettingsService,
        factory: ModelClientFactory,
    ) -> None:
        """绑定配置读取与协议客户端工厂。"""
        self._settings_service = settings_service
        self._factory = factory

    async def test(self, payload: ConnectivityTestInput) -> ConnectivityOutcome:
        """执行一次连通测试。

        Args:
            payload: 当前表单值；``api_key`` 为空时使用已保存密钥。

        Returns:
            ConnectivityOutcome: 结构化测试结论。

        Raises:
            ConnectivityConfigIncompleteError: 没有可用密钥，或协议缺少必需字段。
        """
        target = self._build_target(payload)
        try:
            async with asyncio.timeout(CONNECTIVITY_TIMEOUT_SECONDS):
                if target.service is ConnectivityServiceKind.EMBEDDING:
                    return await self._probe_embedding(target)
                return await self._probe_chat(target)
        except TimeoutError:
            return ConnectivityOutcome.failed(ModelFailureCategory.TIMEOUT)

    def _build_target(self, payload: ConnectivityTestInput) -> ConnectivityTarget:
        """合并有效密钥，并校验协议必需字段。

        Raises:
            ConnectivityConfigIncompleteError: 缺少密钥、API 版本或协议能力不足。
        """
        capabilities = PROTOCOL_CAPABILITIES[payload.protocol]
        if (
            payload.service is ConnectivityServiceKind.EMBEDDING
            and not capabilities.supports_embedding
        ):
            raise ConnectivityConfigIncompleteError(payload.service.value, ["protocol"])
        if capabilities.requires_api_version and not payload.api_version.strip():
            raise ConnectivityConfigIncompleteError(
                payload.service.value, ["api_version"]
            )

        saved = self._settings_service.get()
        saved_service = (
            saved.embedding
            if payload.service is ConnectivityServiceKind.EMBEDDING
            else saved.llm
        )
        api_key = (payload.api_key or "").strip() or saved_service.api_key.strip()
        if not api_key:
            raise ConnectivityConfigIncompleteError(payload.service.value, ["api_key"])

        return ConnectivityTarget(
            service=payload.service,
            protocol=payload.protocol,
            provider=payload.provider,
            base_url=payload.base_url,
            model=payload.model,
            api_key=api_key,
            api_version=payload.api_version.strip(),
            dimension=payload.dimension,
        )

    def _service_config(self, target: ConnectivityTarget) -> ServiceConfig:
        """把测试目标转换为协议客户端需要的配置快照。"""
        return ServiceConfig(
            protocol=target.protocol.value,
            provider=target.provider,
            base_url=target.base_url,
            model=target.model,
            api_key=target.api_key,
            api_version=target.api_version,
            dimension=target.dimension,
        )

    async def _probe_embedding(self, target: ConnectivityTarget) -> ConnectivityOutcome:
        """按协议请求一次向量，并校验数量、非空与维度。"""
        client: EmbeddingClient | None = None
        try:
            client = self._factory.embedding(self._service_config(target))
            vectors = await client.embed([CONNECTIVITY_EMBEDDING_PROBE])
            if len(vectors) != 1 or not vectors[0]:
                raise ModelCallError(ModelFailureCategory.INVALID_RESPONSE)
            actual = len(vectors[0])
            if target.dimension is not None and actual != target.dimension:
                return ConnectivityOutcome.failed(
                    ModelFailureCategory.DIMENSION_MISMATCH,
                    actual_dimension=actual,
                    configured_dimension=target.dimension,
                )
            return ConnectivityOutcome.ok()
        except ModelCallError as exc:
            return ConnectivityOutcome.failed(
                exc.category,
                error_detail=exc.detail,
                actual_dimension=exc.actual_dimension,
                configured_dimension=exc.configured_dimension,
            )
        finally:
            if client is not None:
                await client.close()

    async def _probe_chat(self, target: ConnectivityTarget) -> ConnectivityOutcome:
        """按协议请求一次极短对话，校验响应结构。"""
        client: ChatClient | None = None
        try:
            client = self._factory.chat(self._service_config(target))
            result = await client.complete(
                [{"role": "user", "content": CONNECTIVITY_LLM_MESSAGE}],
                max_tokens=CONNECTIVITY_LLM_MAX_TOKENS,
            )
            return ConnectivityOutcome.ok(empty_content=result.empty)
        except ModelCallError as exc:
            return ConnectivityOutcome.failed(
                exc.category,
                error_detail=exc.detail,
            )
        finally:
            if client is not None:
                await client.close()
