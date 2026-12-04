"""模型配置 API 的请求/响应 Schema。"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from klg_agent.core.config import Settings
from klg_agent.core.security import is_secret_configured
from klg_agent.services.settings_service import (
    EmbeddingConfigInput,
    LLMConfigInput,
    SettingsInput,
)

_PROVIDER_PATTERN = re.compile(r"^[a-zA-Z0-9_-]+$")


class ModelServiceUpdateRequest(BaseModel):
    """Embedding / LLM 更新请求的公共字段。"""

    model_config = ConfigDict(extra="forbid")

    provider: str = Field(min_length=1, max_length=64)
    base_url: str = Field(min_length=1, max_length=500)
    model: str = Field(default="", max_length=200)
    api_key: SecretStr | None = Field(
        default=None,
        json_schema_extra={"writeOnly": True},
    )

    @field_validator("provider")
    @classmethod
    def _validate_provider(cls, value: str) -> str:
        """校验供应商只包含安全字符。"""
        normalized = value.strip()
        if not _PROVIDER_PATTERN.fullmatch(normalized):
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

    @field_validator("model")
    @classmethod
    def _strip_model(cls, value: str) -> str:
        """去除模型名首尾空白。"""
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

    def to_input(self) -> EmbeddingConfigInput:
        """转换为应用服务输入。"""
        return EmbeddingConfigInput(
            provider=self.provider,
            base_url=self.base_url,
            model=self.model,
            dimension=self.dimension,
            api_key=self.api_key_value(),
        )


class LLMUpdateRequest(ModelServiceUpdateRequest):
    """LLM 配置更新请求。"""

    def to_input(self) -> LLMConfigInput:
        """转换为应用服务输入。"""
        return LLMConfigInput(
            provider=self.provider,
            base_url=self.base_url,
            model=self.model,
            api_key=self.api_key_value(),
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

    provider: str
    base_url: str
    model: str
    dimension: int
    api_key_configured: bool


class LLMView(BaseModel):
    """脱敏后的 LLM 配置。"""

    provider: str
    base_url: str
    model: str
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
    return SettingsView(
        embedding=EmbeddingView(
            provider=settings.embedding.provider,
            base_url=settings.embedding.base_url,
            model=settings.embedding.model,
            dimension=settings.embedding.dimension,
            api_key_configured=is_secret_configured(settings.embedding.api_key),
        ),
        llm=LLMView(
            provider=settings.llm.provider,
            base_url=settings.llm.base_url,
            model=settings.llm.model,
            api_key_configured=is_secret_configured(settings.llm.api_key),
        ),
    )
