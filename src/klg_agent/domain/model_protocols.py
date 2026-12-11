"""模型服务协议定义、能力声明与旧配置推断。

协议决定请求地址、鉴权、请求体和响应结构；供应商只是展示标签。
本模块保持纯 Python，不依赖任何 I/O 实现。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import parse_qs, urlsplit


class ModelProtocol(StrEnum):
    """本期支持的接口协议。"""

    OPENAI_COMPATIBLE = "openai_compatible"
    AZURE_OPENAI = "azure_openai"
    DASHSCOPE_NATIVE = "dashscope_native"
    COHERE_NATIVE = "cohere_native"
    GEMINI_NATIVE = "gemini_native"
    ANTHROPIC = "anthropic"


@dataclass(frozen=True)
class ProtocolCapabilities:
    """协议能力声明，供校验、UI 选项和测试分支使用。"""

    supports_embedding: bool
    supports_chat: bool
    requires_api_key: bool
    requires_api_version: bool
    # 维度参数名；None 表示不发送维度参数
    dimension_parameter: str | None


PROTOCOL_CAPABILITIES: dict[ModelProtocol, ProtocolCapabilities] = {
    ModelProtocol.OPENAI_COMPATIBLE: ProtocolCapabilities(
        True, True, True, False, "dimensions"
    ),
    ModelProtocol.AZURE_OPENAI: ProtocolCapabilities(
        True, True, True, True, "dimensions"
    ),
    ModelProtocol.DASHSCOPE_NATIVE: ProtocolCapabilities(
        True, True, True, False, "parameters.dimension"
    ),
    ModelProtocol.COHERE_NATIVE: ProtocolCapabilities(
        True, True, True, False, "output_dimension"
    ),
    ModelProtocol.GEMINI_NATIVE: ProtocolCapabilities(
        True, True, True, False, "outputDimensionality"
    ),
    ModelProtocol.ANTHROPIC: ProtocolCapabilities(False, True, True, False, None),
}

# 单次 Embedding 请求允许的最大文本条数。
# 百炼原生接口实测超过 20 条会返回 400「batch size should not be larger than 20」；
# 其他协议当前与导入流水线的批大小保持一致，不额外拆分。
EMBEDDING_BATCH_LIMITS: dict[ModelProtocol, int] = {
    ModelProtocol.OPENAI_COMPATIBLE: 64,
    ModelProtocol.AZURE_OPENAI: 64,
    ModelProtocol.DASHSCOPE_NATIVE: 20,
    ModelProtocol.COHERE_NATIVE: 64,
    ModelProtocol.GEMINI_NATIVE: 64,
    ModelProtocol.ANTHROPIC: 0,
}


def embedding_batch_limit(protocol: str) -> int:
    """返回协议单次 Embedding 请求允许的最大文本条数。

    Args:
        protocol: 协议值；未知协议按 OpenAI 兼容处理。

    Returns:
        int: 最大条数；协议不支持 Embedding 时返回 0。
    """
    try:
        resolved = ModelProtocol(protocol)
    except ValueError:
        resolved = ModelProtocol.OPENAI_COMPATIBLE
    return EMBEDDING_BATCH_LIMITS.get(resolved, 64)


def infer_protocol(provider: str, base_url: str) -> ModelProtocol:
    """按旧配置的供应商与域名推断协议。

    Args:
        provider: 旧配置中的供应商标识，可为空。
        base_url: 旧配置中的服务地址。

    Returns:
        ModelProtocol: 推断结果；无法识别时返回 OpenAI 兼容。
    """
    normalized = provider.strip().lower()
    if normalized in {"aliyun", "dashscope"}:
        return ModelProtocol.DASHSCOPE_NATIVE
    if normalized in {"azure", "azure_openai", "azure-openai"}:
        return ModelProtocol.AZURE_OPENAI
    if normalized == "cohere":
        return ModelProtocol.COHERE_NATIVE
    if normalized in {"gemini", "google", "google_gemini"}:
        return ModelProtocol.GEMINI_NATIVE
    if normalized in {"anthropic", "claude"}:
        return ModelProtocol.ANTHROPIC

    host = (urlsplit(base_url.strip()).hostname or "").lower()
    if host.endswith(".aliyuncs.com"):
        return ModelProtocol.DASHSCOPE_NATIVE
    if host.endswith(".openai.azure.com"):
        return ModelProtocol.AZURE_OPENAI
    if host == "api.cohere.com":
        return ModelProtocol.COHERE_NATIVE
    if host == "generativelanguage.googleapis.com":
        return ModelProtocol.GEMINI_NATIVE
    if host == "api.anthropic.com":
        return ModelProtocol.ANTHROPIC
    return ModelProtocol.OPENAI_COMPATIBLE


def extract_api_version(base_url: str) -> str:
    """从 Base URL 的查询参数中提取 Azure api-version。

    Args:
        base_url: 旧配置中的服务地址，可能包含 ``?api-version=...``。

    Returns:
        str: 提取到的版本号；不存在时返回空字符串。
    """
    query = parse_qs(urlsplit(base_url.strip()).query)
    for key in ("api-version", "api_version"):
        values = query.get(key)
        if values:
            return values[0].strip()
    return ""
