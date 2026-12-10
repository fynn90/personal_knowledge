"""相似检测：JSON 解析、ID 过滤、置信度排序与失败降级测试。"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from klg_agent.agent.similarity_checker import OpenAISimilarityChecker
from klg_agent.domain.document import ServiceConfig
from klg_agent.domain.importing import SimilarityDocument


class _FakeCompletions:
    """返回预置内容的 Chat Completions 替身。"""

    def __init__(self, content: str) -> None:
        self.content = content
        self.calls = 0

    async def create(self, **kwargs: Any) -> Any:
        """模拟 SDK 响应。"""
        self.calls += 1
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))]
        )


class _FakeClient:
    """带 chat.completions 的客户端替身。"""

    def __init__(self, completions: _FakeCompletions) -> None:
        self.chat = SimpleNamespace(completions=completions)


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
    fake = _FakeCompletions(content)
    checker = OpenAISimilarityChecker(_config(), client=_FakeClient(fake))

    result = await checker.check(
        SimilarityDocument("new", "新文档", 1, [], "摘要"),
        [_candidate(item) for item in ("a", "b", "c", "d")],
    )

    assert result.status == "completed"
    assert [match.document_id for match in result.matches] == ["b", "a", "c"]
    assert fake.calls == 1


async def test_invalid_json_degrades_to_failed() -> None:
    """不可解析响应返回 failed 与降级说明，不抛异常。"""
    checker = OpenAISimilarityChecker(
        _config(), client=_FakeClient(_FakeCompletions("不是 JSON"))
    )

    result = await checker.check(
        SimilarityDocument("new", "新文档", 1, [], "摘要"),
        [_candidate("a")],
    )

    assert result.status == "failed"
    assert result.matches == []
    assert result.note and "相似文档检查未完成" in result.note


async def test_no_candidates_skips_model_call() -> None:
    """没有候选文档时不调用模型。"""
    fake = _FakeCompletions('{"matches": []}')
    checker = OpenAISimilarityChecker(_config(), client=_FakeClient(fake))

    result = await checker.check(
        SimilarityDocument("new", "新文档", 1, [], "摘要"),
        [],
    )

    assert result.status == "completed"
    assert result.matches == []
    assert fake.calls == 0
