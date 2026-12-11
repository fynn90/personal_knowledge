"""测试共享工具：确定性 PDF 生成、假模型服务与轮询辅助。"""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pymupdf
from fastapi.testclient import TestClient

from klg_agent.core.config import (
    EmbeddingSettings,
    LLMSettings,
    Settings,
    SettingsStore,
)
from klg_agent.core.paths import AppPaths
from klg_agent.domain.document import ServiceConfig
from klg_agent.domain.importing import (
    SimilarityMatch,
    SimilarityResult,
    import_failure,
)
from klg_agent.domain.model_failures import ModelCallError
from klg_agent.ports.model_clients import ChatResult


def seed_settings(
    paths: AppPaths,
    *,
    embedding_configured: bool = True,
    llm_configured: bool = True,
) -> None:
    """写入测试用模型配置；可单独关闭 Embedding 或 LLM 完整性。"""
    store = SettingsStore(paths)
    store.save(
        Settings(
            embedding=EmbeddingSettings(
                base_url="https://api.example.com/v1",
                model="test-embedding",
                api_key="sk-embedding" if embedding_configured else "",
                dimension=8,
            ),
            llm=LLMSettings(
                base_url="https://api.example.com/v1",
                model="test-llm",
                api_key="sk-llm" if llm_configured else "",
            ),
        )
    )


def make_pdf(
    path: Path,
    *,
    title: str = "测试文档",
    body: str = "这是一段用于测试的正文内容，包含足够多的字符以通过文本校验。",
    font_title: int = 24,
    metadata_title: str | None = None,
    second_page_body: str | None = None,
) -> bytes:
    """生成一份带中文主标题与正文的小型 PDF，返回文件字节。"""
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 80), title, fontsize=font_title, fontname="china-s")
    page.insert_text((72, 120), "第一章 概述", fontsize=16, fontname="china-s")
    page.insert_text((72, 150), body, fontsize=11, fontname="china-s")
    if second_page_body is not None:
        second = document.new_page()
        second.insert_text(
            (72, 80), second_page_body, fontsize=11, fontname="china-s"
        )
    document.set_metadata({"title": metadata_title or title})
    document.save(path)
    document.close()
    return path.read_bytes()


def make_plain_pdf(path: Path, *, body: str) -> bytes:
    """生成没有主标题（只有正文）的 PDF。"""
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 80), body, fontsize=11, fontname="china-s")
    document.save(path)
    document.close()
    return path.read_bytes()


class FakeEmbeddingProviderFactory:
    """确定性向量化替身；可配置前 N 次失败。"""

    def __init__(self, dimension: int = 8, fail_times: int = 0) -> None:
        self.dimension = dimension
        self.fail_times = fail_times
        self.calls: list[list[str]] = []
        # 设置后 Embedding 会阻塞，用于测试活动任务/取消场景。
        self.hold_event: threading.Event | None = None

    def create(self, config: ServiceConfig) -> FakeEmbeddingProviderFactory:
        """返回自身作为 Provider。"""
        self.dimension = config.dimension or self.dimension
        return self

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """生成长度固定且可复现的向量。"""
        self.calls.append(list(texts))
        if self.hold_event is not None:
            await asyncio.to_thread(self.hold_event.wait)
        if self.fail_times > 0:
            self.fail_times -= 1
            raise import_failure("EMBEDDING_UNAVAILABLE")
        return [
            [
                float(((batch_index * 31 + position * 7) % 97) / 97.0)
                for position in range(self.dimension)
            ]
            for batch_index in range(len(texts))
        ]


class FakeSimilarityCheckerFactory:
    """可控的相似检测替身。"""

    def __init__(self) -> None:
        self.matches: list[SimilarityMatch] = []
        self.status = "completed"
        self.note: str | None = None
        self.calls: list[tuple[str, list[str]]] = []
        self.handler: Callable[[Any, Sequence[Any]], SimilarityResult] | None = None

    def create(self, config: ServiceConfig) -> FakeSimilarityCheckerFactory:
        """返回自身作为检测器。"""
        return self

    async def check(self, new_document: Any, candidates: Sequence[Any]) -> SimilarityResult:
        """记录调用并返回预设结果。"""
        self.calls.append(
            (new_document.id, [candidate.id for candidate in candidates])
        )
        if self.handler is not None:
            return await self.handler(new_document, candidates)
        return SimilarityResult(
            matches=list(self.matches), status=self.status, note=self.note
        )


class FakeModelClientFactory:
    """协议客户端工厂替身：记录配置，返回确定性向量或对话结果。

    同时实现 ``EmbeddingClient`` 与 ``ChatClient``，降低测试装配复杂度。
    """

    def __init__(self) -> None:
        self.embedding_configs: list[ServiceConfig] = []
        self.chat_configs: list[ServiceConfig] = []
        self.embedding_error: ModelCallError | None = None
        # 设置后返回固定维度，用于构造维度不一致场景。
        self.embedding_dimension: int | None = None
        self.chat_result = ChatResult(text="你好", empty=False)
        self.chat_error: ModelCallError | None = None
        self.closed = 0

    def embedding(self, config: ServiceConfig) -> FakeModelClientFactory:
        """记录 Embedding 配置并返回自身。"""
        self.embedding_configs.append(config)
        return self

    def chat(self, config: ServiceConfig) -> FakeModelClientFactory:
        """记录 Chat 配置并返回自身。"""
        self.chat_configs.append(config)
        return self

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """按配置维度生成确定性向量，或抛出预设异常。"""
        if self.embedding_error is not None:
            raise self.embedding_error
        dimension = (
            self.embedding_dimension
            or self.embedding_configs[-1].dimension
            or 8
        )
        return [[0.5] * dimension for _ in texts]

    async def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        max_tokens: int = 256,
    ) -> ChatResult:
        """返回预设对话结果，或抛出预设异常。"""
        if self.chat_error is not None:
            raise self.chat_error
        return self.chat_result

    async def close(self) -> None:
        """记录关闭次数。"""
        self.closed += 1


def run_async(client: TestClient, func: Callable[..., Any], *args: Any) -> Any:
    """在测试客户端所在事件循环中执行异步函数。

    Raises:
        RuntimeError: 测试客户端未进入上下文，缺少 portal。
    """
    portal = getattr(client, "portal", None)
    if portal is None:
        raise RuntimeError("TestClient 未启动，无法执行异步调用")
    return portal.call(func, *args)


def upload_pdf(
    client: TestClient,
    data: bytes,
    filename: str = "文档.pdf",
) -> Any:
    """通过 multipart 接口上传 PDF。"""
    return client.post(
        "/api/v1/documents",
        files={"file": (filename, data, "application/pdf")},
    )


def wait_for_status(
    client: TestClient,
    document_id: str,
    statuses: set[str],
    *,
    timeout: float = 15.0,
) -> dict[str, Any]:
    """轮询文档详情直到进入目标状态。

    Raises:
        AssertionError: 超时仍未进入目标状态。
    """
    deadline = time.monotonic() + timeout
    last: dict[str, Any] | None = None
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/documents/{document_id}")
        if response.status_code == 404:
            raise AssertionError("文档在等待期间被删除")
        if response.status_code == 200:
            last = response.json()
            if last["status"] in statuses:
                return last
        time.sleep(0.05)
    raise AssertionError(f"等待状态 {statuses} 超时，最后状态：{last}")
