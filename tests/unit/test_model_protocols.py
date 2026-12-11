"""协议定义、能力表、旧配置推断与迁移测试。"""

from __future__ import annotations

import pytest
import yaml

from klg_agent.core.config import SettingsStore
from klg_agent.core.errors import ConfigError
from klg_agent.core.paths import AppPaths
from klg_agent.domain.document import ServiceConfig
from klg_agent.domain.model_protocols import (
    PROTOCOL_CAPABILITIES,
    ModelProtocol,
    extract_api_version,
    infer_protocol,
)


def test_capabilities_match_expected_matrix() -> None:
    """每个协议的 Embedding / Chat / API 版本 / 维度参数与预期一致。"""
    assert PROTOCOL_CAPABILITIES[ModelProtocol.OPENAI_COMPATIBLE].supports_embedding
    assert PROTOCOL_CAPABILITIES[ModelProtocol.OPENAI_COMPATIBLE].dimension_parameter == (
        "dimensions"
    )
    assert PROTOCOL_CAPABILITIES[ModelProtocol.AZURE_OPENAI].requires_api_version
    assert PROTOCOL_CAPABILITIES[ModelProtocol.DASHSCOPE_NATIVE].dimension_parameter == (
        "parameters.dimension"
    )
    assert PROTOCOL_CAPABILITIES[ModelProtocol.COHERE_NATIVE].dimension_parameter == (
        "output_dimension"
    )
    assert PROTOCOL_CAPABILITIES[ModelProtocol.GEMINI_NATIVE].dimension_parameter == (
        "outputDimensionality"
    )
    anthropic = PROTOCOL_CAPABILITIES[ModelProtocol.ANTHROPIC]
    assert anthropic.supports_chat and not anthropic.supports_embedding
    assert anthropic.dimension_parameter is None


@pytest.mark.parametrize(
    ("provider", "base_url", "expected"),
    [
        ("aliyun", "", ModelProtocol.DASHSCOPE_NATIVE),
        ("dashscope", "", ModelProtocol.DASHSCOPE_NATIVE),
        ("", "https://x.cn-beijing.aliyuncs.com/api/v1", ModelProtocol.DASHSCOPE_NATIVE),
        ("azure", "", ModelProtocol.AZURE_OPENAI),
        ("", "https://res.openai.azure.com", ModelProtocol.AZURE_OPENAI),
        ("cohere", "", ModelProtocol.COHERE_NATIVE),
        ("", "https://api.cohere.com", ModelProtocol.COHERE_NATIVE),
        ("gemini", "", ModelProtocol.GEMINI_NATIVE),
        ("google", "", ModelProtocol.GEMINI_NATIVE),
        ("", "https://generativelanguage.googleapis.com", ModelProtocol.GEMINI_NATIVE),
        ("anthropic", "", ModelProtocol.ANTHROPIC),
        ("claude", "", ModelProtocol.ANTHROPIC),
        ("", "https://api.anthropic.com", ModelProtocol.ANTHROPIC),
        ("", "", ModelProtocol.OPENAI_COMPATIBLE),
        ("selfhosted", "https://gateway.example.com/v1", ModelProtocol.OPENAI_COMPATIBLE),
    ],
)
def test_infer_protocol(provider: str, base_url: str, expected: ModelProtocol) -> None:
    """供应商名优先，其次域名，无法识别时回退 OpenAI 兼容。"""
    assert infer_protocol(provider, base_url) is expected


def test_extract_api_version_from_query() -> None:
    """从 Base URL 查询参数中提取 Azure api-version。"""
    assert (
        extract_api_version("https://res.openai.azure.com?api-version=2024-10-21")
        == "2024-10-21"
    )
    assert extract_api_version("https://res.openai.azure.com") == ""


def test_legacy_config_is_migrated_on_load(paths: AppPaths) -> None:
    """旧配置缺少 protocol 时按 provider/base_url 推断，读取不失败。"""
    paths.ensure()
    paths.config_file.write_text(
        yaml.safe_dump(
            {
                "embedding": {
                    "provider": "aliyun",
                    "base_url": "https://dashscope.aliyuncs.com/api/v1",
                    "model": "qwen3.7-text-embedding",
                    "api_key": "sk-embedding",
                    "dimension": 1536,
                },
                "llm": {
                    "provider": "",
                    "base_url": "https://api.example.com/v1",
                    "model": "gpt-4.1-mini",
                    "api_key": "sk-llm",
                },
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )

    settings = SettingsStore(paths).load()

    assert settings.embedding.protocol is ModelProtocol.DASHSCOPE_NATIVE
    assert settings.embedding.provider == "aliyun"
    assert settings.embedding.api_version == ""
    assert settings.llm.protocol is ModelProtocol.OPENAI_COMPATIBLE
    # 供应商为空时由协议值补全。
    assert settings.llm.provider == "openai_compatible"


def test_legacy_azure_api_version_is_extracted(paths: AppPaths) -> None:
    """Azure 旧配置的 api-version 可从 Base URL 查询参数补全。"""
    paths.ensure()
    paths.config_file.write_text(
        yaml.safe_dump(
            {
                "embedding": {
                    "provider": "azure",
                    "base_url": "https://res.openai.azure.com?api-version=2024-10-21",
                    "model": "deployment",
                    "api_key": "sk",
                    "dimension": 1536,
                },
                "llm": {
                    "provider": "openai_compatible",
                    "base_url": "https://api.example.com/v1",
                    "model": "gpt",
                    "api_key": "sk",
                },
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )

    settings = SettingsStore(paths).load()

    assert settings.embedding.protocol is ModelProtocol.AZURE_OPENAI
    assert settings.embedding.api_version == "2024-10-21"


def test_anthropic_embedding_config_is_rejected(paths: AppPaths) -> None:
    """旧 Embedding 配置被推断为 Anthropic 时读取失败，要求用户改协议。"""
    paths.ensure()
    paths.config_file.write_text(
        yaml.safe_dump(
            {
                "embedding": {
                    "provider": "anthropic",
                    "base_url": "https://api.anthropic.com",
                    "model": "claude",
                    "api_key": "sk",
                    "dimension": 1536,
                },
                "llm": {
                    "provider": "openai_compatible",
                    "base_url": "https://api.example.com/v1",
                    "model": "gpt",
                    "api_key": "sk",
                },
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ConfigError):
        SettingsStore(paths).load()


def test_service_config_defaults() -> None:
    """ServiceConfig 默认协议为 OpenAI 兼容，API 版本为空。"""
    config = ServiceConfig(
        provider="x", base_url="https://api.example.com", model="m", api_key="k"
    )
    assert config.protocol == "openai_compatible"
    assert config.api_version == ""
