"""相似检测：JSON 解析、ID 过滤、置信度排序与失败降级测试。"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from klg_agent.agent.similarity_checker import ProtocolSimilarityChecker
from klg_agent.domain.document import ServiceConfig
from klg_agent.domain.importing import SimilarityDocument
from klg_agent.domain.model_failures import ModelCallError, ModelFailureCategory
from klg_agent.ports.model_clients import ChatResult


class _FakeChatClient:
    """返回预置文本或异常的对话客户端替身。"""

    def __init__(self, text: str = "", error: Exception | None = None) -> None:
        self.text = text
        self.error = error
        self.calls = 0
        self.closed = 0
        self.messages: list[dict[str, str]] = []
        self.max_tokens = 0

    async def complete(
        self,
        messages: Sequence[dict[str, str]],
        *,
        max_tokens: int = 256,
    ) -> ChatResult:
        """记录请求并返回预设结果。"""
        self.calls += 1
        self.messages = list(messages)
        self.max_tokens = max_tokens
        if self.error is not None:
            raise self.error
        return ChatResult(text=self.text, empty=not self.text.strip())

    async def close(self) -> None:
        """记录关闭次数。"""
        self.closed += 1


class _FakeFactory:
    """返回固定对话客户端的工厂替身。"""

    def __init__(self, client: _FakeChatClient) -> None:
        self._client = client
        self.configs: list[ServiceConfig] = []

    def chat(self, config: ServiceConfig) -> _FakeChatClient:
        """记录配置并返回客户端。"""
        self.configs.append(config)
        return self._client

    def embedding(self, config: ServiceConfig) -> Any:  # pragma: no cover - 不使用
        """本测试不创建 Embedding 客户端。"""
        raise AssertionError("不应创建 Embedding 客户端")


def _config() -> ServiceConfig:
    """构造 LLM 配置。"""
    return ServiceConfig(
        provider="openai_compatible",
        base_url="https://api.example.com/v1",
        model="llm",
        api_key="sk-test",
    )


def _candidate(document_id: str) -> SimilarityDocument:
    """构造候选文档。"""
    return SimilarityDocument(
        id=document_id,
        name=f"文档-{document_id}",
        page_count=1,
        outline=[],
        excerpt="摘要",
    )


async def test_matches_are_filtered_and_limited() -> None:
    """无效 ID 被过滤，high 优先，最多返回 3 条。"""
    content = """```json
{"matches": [
  {"document_id": "a", "reason": "相似", "confidence": "medium"},
  {"document_id": "invalid", "reason": "不存在", "confidence": "high"},
  {"document_id": "b", "reason": "更相似", "confidence": "high"},
  {"document_id": "c", "reason": "相似", "confidence": "medium"},
  {"document_id": "d", "reason": "相似", "confidence": "low"}
]}
```"""
    client = _FakeChatClient(text=content)
    checker = ProtocolSimilarityChecker(_config(), _FakeFactory(client))

    result = await checker.check(
        SimilarityDocument("new", "新文档", 1, [], "摘要"),
        [_candidate(item) for item in ("a", "b", "c", "d")],
    )

    assert result.status == "completed"
    assert [match.document_id for match in result.matches] == ["b", "a", "c"]
    assert client.calls == 1
    assert client.closed == 1
    assert client.messages[0]["role"] == "system"
    assert client.max_tokens > 0


async def test_invalid_json_degrades_to_failed() -> None:
    """不可解析响应返回 failed 与降级说明，不抛异常。"""
    client = _FakeChatClient(text="不是 JSON")
    checker = ProtocolSimilarityChecker(_config(), _FakeFactory(client))

    result = await checker.check(
        SimilarityDocument("new", "新文档", 1, [], "摘要"),
        [_candidate("a")],
    )

    assert result.status == "failed"
    assert result.matches == []
    assert result.note and "相似文档检查未完成" in result.note
    assert client.closed == 1


async def test_model_failure_degrades_to_failed() -> None:
    """协议客户端失败时降级放行，状态为 failed。"""
    client = _FakeChatClient(
        error=ModelCallError(ModelFailureCategory.UNREACHABLE)
    )
    checker = ProtocolSimilarityChecker(_config(), _FakeFactory(client))

    result = await checker.check(
        SimilarityDocument("new", "新文档", 1, [], "摘要"),
        [_candidate("a")],
    )

    assert result.status == "failed"
    assert client.closed == 1


async def test_empty_content_degrades_to_failed() -> None:
    """空文本视为解析失败并降级。"""
    client = _FakeChatClient(text="")
    checker = ProtocolSimilarityChecker(_config(), _FakeFactory(client))

    result = await checker.check(
        SimilarityDocument("new", "新文档", 1, [], "摘要"),
        [_candidate("a")],
    )

    assert result.status == "failed"


async def test_no_candidates_skips_model_call() -> None:
    """没有候选文档时不调用模型。"""
    client = _FakeChatClient(text='{"matches": []}')
    checker = ProtocolSimilarityChecker(_config(), _FakeFactory(client))

    result = await checker.check(
        SimilarityDocument("new", "新文档", 1, [], "摘要"),
        [],
    )

    assert result.status == "completed"
    assert result.matches == []
    assert client.calls == 0
