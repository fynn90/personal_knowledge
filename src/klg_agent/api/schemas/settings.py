"""模型配置 API 的请求/响应 Schema。"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)

from klg_agent.core.config import Settings
from klg_agent.core.security import is_secret_configured
from klg_agent.domain.connectivity import (
    ConnectivityOutcome,
    ConnectivityServiceKind,
)
from klg_agent.domain.model_failures import ModelFailureCategory
from klg_agent.domain.model_protocols import (
    PROTOCOL_CAPABILITIES,
    ModelProtocol,
    infer_protocol,
)
from klg_agent.services.connectivity_service import ConnectivityTestInput
from klg_agent.services.settings_service import (
    EmbeddingConfigInput,
    LLMConfigInput,
    SettingsInput,
)

_PROVIDER_PATTERN = re.compile(r"^[a-zA-Z0-9_-]+$")


class ModelServiceUpdateRequest(BaseModel):
    """Embedding / LLM 更新请求的公共字段。"""

    model_config = ConfigDict(extra="forbid")

    protocol: ModelProtocol | None = None
    provider: str = Field(default="", max_length=64)
    base_url: str = Field(min_length=1, max_length=500)
    model: str = Field(default="", max_length=200)
    api_key: SecretStr | None = Field(
        default=None,
        json_schema_extra={"writeOnly": True},
    )
    api_version: str = Field(default="", max_length=64)

    @model_validator(mode="after")
    def _validate_protocol_fields(self) -> ModelServiceUpdateRequest:
        """补全旧配置协议，并校验协议必需字段。"""
        if self.protocol is None:
            self.protocol = infer_protocol(self.provider, self.base_url)
        capabilities = PROTOCOL_CAPABILITIES[self.protocol]
        if capabilities.requires_api_version and not self.api_version.strip():
            raise ValueError("Azure OpenAI 必须提供 API 版本")
        return self

    @field_validator("provider")
    @classmethod
    def _validate_provider(cls, value: str) -> str:
        """校验供应商标识：允许为空，非空时只包含安全字符。"""
        normalized = value.strip()
        if normalized and not _PROVIDER_PATTERN.fullmatch(normalized):
            raise ValueError("供应商只能包含字母、数字、下划线或中划线")
        return normalized

    @field_validator("base_url")
    @classmethod
    def _validate_base_url(cls, value: str) -> str:
        """校验 Base URL 使用 http(s) 协议。"""
        normalized = value.strip()
        if not normalized.startswith(("http://", "https://")):
            raise ValueError("Base URL 必须以 http:// 或 https:// 开头")
        return normalized

    @field_validator("model", "api_version")
    @classmethod
    def _strip_text(cls, value: str) -> str:
        """去除模型名与 API 版本首尾空白。"""
        return value.strip()

    @field_validator("api_key")
    @classmethod
    def _validate_api_key(cls, value: SecretStr | None) -> SecretStr | None:
        """限制密钥长度，避免异常大请求。"""
        if value is not None and len(value.get_secret_value().strip()) > 4096:
            raise ValueError("API Key 不能超过 4096 个字符")
        return value

    def api_key_value(self) -> str | None:
        """返回去除空白后的密钥；未提供时返回 None 表示保持原值。"""
        if self.api_key is None:
            return None
        return self.api_key.get_secret_value().strip()


class EmbeddingUpdateRequest(ModelServiceUpdateRequest):
    """Embedding 配置更新请求。"""

    dimension: int = Field(ge=1, le=65536)

    @model_validator(mode="after")
    def _reject_chat_only_protocol(self) -> EmbeddingUpdateRequest:
        """Anthropic 没有向量接口，不允许用于 Embedding。"""
        if self.protocol is ModelProtocol.ANTHROPIC:
            raise ValueError("Anthropic 不支持 Embedding，请选择其他协议")
        return self

    def to_input(self) -> EmbeddingConfigInput:
        """转换为应用服务输入。"""
        assert self.protocol is not None
        return EmbeddingConfigInput(
            provider=self.provider,
            base_url=self.base_url,
            model=self.model,
            dimension=self.dimension,
            api_key=self.api_key_value(),
            protocol=self.protocol,
            api_version=self.api_version,
        )


class LLMUpdateRequest(ModelServiceUpdateRequest):
    """LLM 配置更新请求。"""

    def to_input(self) -> LLMConfigInput:
        """转换为应用服务输入。"""
        assert self.protocol is not None
        return LLMConfigInput(
            provider=self.provider,
            base_url=self.base_url,
            model=self.model,
            api_key=self.api_key_value(),
            protocol=self.protocol,
            api_version=self.api_version,
        )


class SettingsUpdateRequest(BaseModel):
    """一次保存 Embedding 与 LLM 配置。"""

    model_config = ConfigDict(extra="forbid")

    embedding: EmbeddingUpdateRequest
    llm: LLMUpdateRequest

    def to_input(self) -> SettingsInput:
        """转换为应用服务输入。"""
        return SettingsInput(
            embedding=self.embedding.to_input(),
            llm=self.llm.to_input(),
        )


class EmbeddingView(BaseModel):
    """脱敏后的 Embedding 配置。"""

    protocol: ModelProtocol
    provider: str
    base_url: str
    model: str
    dimension: int
    api_version: str = ""
    api_key_configured: bool


class LLMView(BaseModel):
    """脱敏后的 LLM 配置。"""

    protocol: ModelProtocol
    provider: str
    base_url: str
    model: str
    api_version: str = ""
    api_key_configured: bool


class SettingsView(BaseModel):
    """模型配置响应。"""

    embedding: EmbeddingView
    llm: LLMView


def to_settings_view(settings: Settings) -> SettingsView:
    """把内部配置转换为不回显密钥的响应模型。

    Args:
        settings: 包含明文密钥的内部配置对象。

    Returns:
        SettingsView: 只包含 ``api_key_configured`` 的脱敏配置。
    """

    def protocol_of(value: ModelProtocol | None) -> ModelProtocol:
        """读取迁移后的协议值。"""
        return value or ModelProtocol.OPENAI_COMPATIBLE

    return SettingsView(
        embedding=EmbeddingView(
            protocol=protocol_of(settings.embedding.protocol),
            provider=settings.embedding.provider,
            base_url=settings.embedding.base_url,
            model=settings.embedding.model,
            dimension=settings.embedding.dimension,
            api_version=settings.embedding.api_version,
            api_key_configured=is_secret_configured(settings.embedding.api_key),
        ),
        llm=LLMView(
            protocol=protocol_of(settings.llm.protocol),
            provider=settings.llm.provider,
            base_url=settings.llm.base_url,
            model=settings.llm.model,
            api_version=settings.llm.api_version,
            api_key_configured=is_secret_configured(settings.llm.api_key),
        ),
    )


class ConnectivityTestRequest(BaseModel):
    """连通测试请求：只接受当前步骤的字段，不保存配置。"""

    model_config = ConfigDict(extra="forbid")

    service: Literal["embedding", "llm"]
    protocol: ModelProtocol = ModelProtocol.OPENAI_COMPATIBLE
    provider: str = Field(default="", max_length=64)
    base_url: str = Field(min_length=1, max_length=500)
    model: str = Field(min_length=1, max_length=200)
    api_key: SecretStr | None = Field(
        default=None,
        json_schema_extra={"writeOnly": True},
    )
    api_version: str = Field(default="", max_length=64)
    dimension: int | None = Field(default=None, ge=1, le=65536)

    @model_validator(mode="after")
    def _validate_protocol_fields(self) -> ConnectivityTestRequest:
        """按协议校验维度、API 版本与 Embedding 能力。"""
        capabilities = PROTOCOL_CAPABILITIES[self.protocol]
        if self.service == "embedding" and not capabilities.supports_embedding:
            raise ValueError("该协议不支持 Embedding")
        if self.service == "embedding" and self.dimension is None:
            raise ValueError("Embedding 测试必须提供向量维度")
        if self.service == "llm" and self.dimension is not None:
            raise ValueError("LLM 测试不接受向量维度")
        if capabilities.requires_api_version and not self.api_version.strip():
            raise ValueError("该协议必须提供 API 版本")
        return self

    @field_validator("base_url")
    @classmethod
    def _validate_base_url(cls, value: str) -> str:
        """校验 Base URL 使用 http(s) 协议。"""
        normalized = value.strip()
        if not normalized.startswith(("http://", "https://")):
            raise ValueError("Base URL 必须以 http:// 或 https:// 开头")
        return normalized

    @field_validator("provider")
    @classmethod
    def _validate_provider(cls, value: str) -> str:
        """校验供应商标识：允许为空，非空时只包含安全字符。"""
        normalized = value.strip()
        if normalized and not _PROVIDER_PATTERN.fullmatch(normalized):
            raise ValueError("供应商只能包含字母、数字、下划线或中划线")
        return normalized

    @field_validator("model", "api_version")
    @classmethod
    def _strip_text(cls, value: str) -> str:
        """去除模型名与 API 版本首尾空白。"""
        return value.strip()

    def to_input(self) -> ConnectivityTestInput:
        """把请求字段转换为应用服务输入。"""
        raw_key = self.api_key.get_secret_value().strip() if self.api_key else ""
        return ConnectivityTestInput(
            service=ConnectivityServiceKind(self.service),
            protocol=self.protocol,
            provider=self.provider,
            base_url=self.base_url,
            model=self.model,
            api_key=raw_key or None,
            api_version=self.api_version,
            dimension=self.dimension,
        )


class ConnectivityTestView(BaseModel):
    """连通测试结论；失败时仍返回 200。"""

    status: Literal["success", "failure"]
    failure: ModelFailureCategory | None
    configured_dimension: int | None
    actual_dimension: int | None
    empty_content: bool
    error_detail: str | None


def to_connectivity_view(outcome: ConnectivityOutcome) -> ConnectivityTestView:
    """把领域结论转换为响应模型。

    Args:
        outcome: 服务层返回的结论。

    Returns:
        ConnectivityTestView: 可直接序列化的响应。
    """
    return ConnectivityTestView(
        status=outcome.status,
        failure=outcome.failure,
        configured_dimension=outcome.configured_dimension,
        actual_dimension=outcome.actual_dimension,
        empty_content=outcome.empty_content,
        error_detail=outcome.error_detail,
    )
