"""模型协议客户端端口：服务层只依赖这些接口。

具体协议实现位于 ``rag/model_protocols``，通过工厂注入，避免服务层依赖
实现模块。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from klg_agent.domain.document import ServiceConfig


@dataclass(frozen=True)
class ChatResult:
    """一次对话调用的结果；空文本仍算调用成功。"""

    text: str
    empty: bool


class EmbeddingClient(Protocol):
    """按协议执行批量向量化。"""

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """返回与输入顺序一致的向量；失败抛 ModelCallError。"""
        ...

    async def close(self) -> None:
        """释放网络资源。"""
        ...


class ChatClient(Protocol):
    """按协议执行一次对话补全。"""

    async def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        max_tokens: int = 256,
    ) -> ChatResult:
        """返回文本结果；结构异常抛 ModelCallError。"""
        ...

    async def close(self) -> None:
        """释放网络资源。"""
        ...


class ModelClientFactory(Protocol):
    """按服务配置创建协议客户端。"""

    def embedding(self, config: ServiceConfig) -> EmbeddingClient:
        """创建 Embedding 客户端；协议不支持时抛 ModelCallError。"""
        ...

    def chat(self, config: ServiceConfig) -> ChatClient:
        """创建 Chat 客户端；协议不支持时抛 ModelCallError。"""
        ...
