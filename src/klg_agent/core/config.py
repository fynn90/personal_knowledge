"""配置模型、完整性校验与本地 YAML 持久化。"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from klg_agent.core.errors import ConfigError
from klg_agent.core.paths import AppPaths
from klg_agent.core.security import is_secret_configured
from klg_agent.domain.model_protocols import (
    ModelProtocol,
    extract_api_version,
    infer_protocol,
)

_PROVIDER_PATTERN = re.compile(r"^[a-zA-Z0-9_-]+$")
_URL_PREFIXES = ("http://", "https://")


def _format_validation_error(exc: ValidationError) -> str:
    """只输出字段位置与错误描述，避免把密钥输入值带进日志。"""
    return "；".join(
        f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}"
        for item in exc.errors()
    )


class AppSettings(BaseModel):
    """应用监听参数。"""

    model_config = ConfigDict(extra="forbid")

    host: str = "127.0.0.1"
    port: int = Field(default=8765, ge=1, le=65535)


class ModelServiceSettings(BaseModel):
    """Embedding / LLM 服务共用的连接配置。"""

    model_config = ConfigDict(extra="forbid")

    # 协议决定调用方式；旧配置缺失时按 provider/base_url 推断。
    protocol: ModelProtocol | None = None
    # 供应商仅作展示标签，可为空；空值在迁移时写入协议值。
    provider: str = ""
    base_url: str = "https://api.openai.com/v1"
    model: str = ""
    # 密钥不参与 repr，避免被日志或错误信息意外打印。
    api_key: str = Field(default="", repr=False)
    # 仅 Azure OpenAI 使用。
    api_version: str = ""

    @model_validator(mode="after")
    def _migrate_legacy(self) -> ModelServiceSettings:
        """补全旧配置的协议、API 版本与供应商标识。"""
        if self.protocol is None:
            self.protocol = infer_protocol(self.provider, self.base_url)
        if self.protocol is ModelProtocol.AZURE_OPENAI and not self.api_version:
            self.api_version = extract_api_version(self.base_url)
        if not self.provider.strip():
            self.provider = self.protocol.value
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
        """校验 Base URL 为空或使用 http(s) 协议。"""
        normalized = value.strip()
        if normalized and not normalized.startswith(_URL_PREFIXES):
            raise ValueError("Base URL 必须以 http:// 或 https:// 开头")
        return normalized

    @field_validator("model", "api_key", "api_version")
    @classmethod
    def _strip_text(cls, value: str) -> str:
        """去除模型名、密钥与 API 版本首尾空白。"""
        return value.strip()


class EmbeddingSettings(ModelServiceSettings):
    """Embedding 服务配置；dimension 必须与模型输出维度一致。"""

    dimension: int = Field(default=1536, ge=1, le=65536)

    @model_validator(mode="after")
    def _reject_chat_only_protocol(self) -> EmbeddingSettings:
        """Anthropic 没有向量接口，不允许用于 Embedding。"""
        if self.protocol is ModelProtocol.ANTHROPIC:
            raise ValueError("Anthropic 不支持 Embedding，请选择其他协议")
        return self


class LLMSettings(ModelServiceSettings):
    """LLM 服务配置。"""


class Settings(BaseModel):
    """config.yaml 的根配置。"""

    model_config = ConfigDict(extra="forbid")

    app: AppSettings = Field(default_factory=AppSettings)
    embedding: EmbeddingSettings = Field(default_factory=EmbeddingSettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)

    def missing_service_fields(self) -> dict[str, list[str]]:
        """返回未满足基础配置口径的模型服务与缺失字段。

        Returns:
            dict[str, list[str]]: 服务名到缺失字段列表的映射；全部完整时为空字典。
                字段顺序固定为 base_url、model、api_key，Azure 额外追加
                api_version，且不包含任何密钥值。
        """
        missing: dict[str, list[str]] = {}
        services: tuple[tuple[str, ModelServiceSettings], ...] = (
            ("embedding", self.embedding),
            ("llm", self.llm),
        )
        for name, service in services:
            fields: list[str] = []
            if not service.base_url.strip():
                fields.append("base_url")
            if not service.model.strip():
                fields.append("model")
            if not is_secret_configured(service.api_key):
                fields.append("api_key")
            if (
                service.protocol is ModelProtocol.AZURE_OPENAI
                and not service.api_version.strip()
            ):
                fields.append("api_version")
            if fields:
                missing[name] = fields
        return missing


class SettingsStore:
    """负责读取、校验并以原子方式保存 config.yaml。"""

    def __init__(self, paths: AppPaths) -> None:
        """绑定本地路径。

        Args:
            paths: 应用数据目录集合。
        """
        self._paths = paths
        self._settings: Settings | None = None

    def load(self) -> Settings:
        """读取配置；文件不存在时写入默认配置。

        Returns:
            Settings: 校验后的配置对象。

        Raises:
            ConfigError: YAML 语法错误或字段校验失败。
        """
        self._paths.ensure()
        if not self._paths.config_file.exists():
            settings = Settings()
            self.save(settings)
            return settings
        try:
            raw = yaml.safe_load(self._paths.config_file.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError) as exc:
            raise ConfigError(f"配置文件读取失败：{self._paths.config_file}") from exc
        try:
            self._settings = Settings.model_validate(raw)
        except ValidationError as exc:
            raise ConfigError(
                f"配置文件字段校验失败：{_format_validation_error(exc)}"
            ) from exc
        return self._settings

    def get(self) -> Settings:
        """返回当前内存中的配置；尚未加载时自动加载。"""
        if self._settings is None:
            return self.load()
        return self._settings

    def save(self, settings: Settings) -> None:
        """原子写入配置并设置 0600 权限。

        Args:
            settings: 待保存的配置对象。

        Raises:
            ConfigError: 配置校验失败或文件写入失败。
        """
        self._paths.ensure()
        try:
            validated = Settings.model_validate(settings.model_dump(mode="json"))
        except ValidationError as exc:
            raise ConfigError(f"配置校验失败：{_format_validation_error(exc)}") from exc
        content = yaml.safe_dump(
            validated.model_dump(mode="json"),
            allow_unicode=True,
            sort_keys=False,
        )
        try:
            self._write_atomic(content)
        except OSError as exc:
            raise ConfigError(f"无法写入配置文件：{self._paths.config_file}") from exc
        self._settings = validated

    def _write_atomic(self, content: str) -> None:
        """在配置目录内写临时文件后替换目标文件，避免半写入。"""
        tmp_fd, tmp_name = tempfile.mkstemp(
            prefix=".config-",
            suffix=".yaml",
            dir=self._paths.config_dir,
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(tmp_fd, "w", encoding="utf-8") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(tmp_path, 0o600)
            os.replace(tmp_path, self._paths.config_file)
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
