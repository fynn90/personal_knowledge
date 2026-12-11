"""按协议创建模型客户端；导入、相似检测与连通测试共用。

新增协议只需在 :func:`_create_client` 中注册一个实现，三处调用自动生效，
避免测试通过而导入失败的协议漂移。
"""

from __future__ import annotations

from klg_agent.domain.document import ServiceConfig
from klg_agent.domain.model_protocols import ModelProtocol
from klg_agent.ports.model_clients import ChatClient, EmbeddingClient
from klg_agent.rag.model_protocols.anthropic import AnthropicClient
from klg_agent.rag.model_protocols.azure_openai import AzureOpenAIClient
from klg_agent.rag.model_protocols.base import BaseProtocolClient
from klg_agent.rag.model_protocols.cohere import CohereClient
from klg_agent.rag.model_protocols.dashscope import DashScopeNativeClient
from klg_agent.rag.model_protocols.gemini import GeminiClient
from klg_agent.rag.model_protocols.openai_compatible import OpenAICompatibleClient


class ProtocolModelClientFactory:
    """协议注册表；每个协议一个实现，新增协议只改这里。"""

    def embedding(self, config: ServiceConfig) -> EmbeddingClient:
        """创建 Embedding 客户端。"""
        return _create_client(config)

    def chat(self, config: ServiceConfig) -> ChatClient:
        """创建 Chat 客户端。"""
        return _create_client(config)


def _create_client(config: ServiceConfig) -> BaseProtocolClient:
    """按 protocol 选择实现；未知协议按 OpenAI 兼容处理。"""
    try:
        protocol = ModelProtocol(config.protocol)
    except ValueError:
        protocol = ModelProtocol.OPENAI_COMPATIBLE
    if protocol is ModelProtocol.AZURE_OPENAI:
        return AzureOpenAIClient(config)
    if protocol is ModelProtocol.DASHSCOPE_NATIVE:
        return DashScopeNativeClient(config)
    if protocol is ModelProtocol.COHERE_NATIVE:
        return CohereClient(config)
    if protocol is ModelProtocol.GEMINI_NATIVE:
        return GeminiClient(config)
    if protocol is ModelProtocol.ANTHROPIC:
        return AnthropicClient(config)
    return OpenAICompatibleClient(config)
