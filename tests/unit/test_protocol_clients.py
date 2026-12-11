"""六种协议的请求构造、响应解析、错误映射与维度降级测试。

使用 ``httpx.MockTransport`` 或假 SDK 客户端，不访问网络。
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx
import openai
import pytest

from klg_agent.domain.document import ServiceConfig
from klg_agent.domain.model_failures import ModelCallError, ModelFailureCategory
from klg_agent.rag.model_protocols.anthropic import AnthropicClient
from klg_agent.rag.model_protocols.cohere import CohereClient
from klg_agent.rag.model_protocols.dashscope import DashScopeNativeClient
from klg_agent.rag.model_protocols.gemini import GeminiClient
from klg_agent.rag.model_protocols.openai_compatible import OpenAICompatibleClient

Handler = Callable[[httpx.Request], httpx.Response]


def _body(request: httpx.Request) -> dict[str, Any]:
    """解析请求 JSON。"""
    return json.loads(request.content.decode("utf-8"))


def _config(
    protocol: str,
    *,
    base_url: str,
    model: str = "model",
    api_key: str = "sk-test",
    dimension: int | None = None,
    api_version: str = "",
) -> ServiceConfig:
    """构造协议配置。"""
    return ServiceConfig(
        protocol=protocol,
        provider=protocol,
        base_url=base_url,
        model=model,
        api_key=api_key,
        dimension=dimension,
        api_version=api_version,
    )


# ---------------------------------------------------------------- OpenAI 兼容


class _FakeEmbeddings:
    """记录请求参数的 Embeddings 资源替身。"""

    def __init__(self, dimension: int = 3, fail: Exception | None = None) -> None:
        self.dimension = dimension
        self.fail = fail
        self.calls: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self.fail is not None:
            raise self.fail
        return type(
            "Response",
            (),
            {
                "data": [
                    type("Item", (), {"index": index, "embedding": [0.0] * self.dimension})
                    for index in range(len(kwargs["input"]))
                ]
            },
        )()


class _FakeCompletions:
    """记录请求参数的 Chat Completions 替身。"""

    def __init__(self, content: Any = "你好", role: str | None = "assistant") -> None:
        self.content = content
        self.role = role
        self.calls: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        message = type("Message", (), {})()
        if self.role is not None:
            message.role = self.role  # type: ignore[attr-defined]
        message.content = self.content  # type: ignore[attr-defined]
        return type("Response", (), {"choices": [type("Choice", (), {"message": message})()]})()


class _FakeOpenAIClient:
    """聚合 embeddings 与 chat 的 SDK 替身。"""

    def __init__(
        self,
        embeddings: _FakeEmbeddings | None = None,
        completions: _FakeCompletions | None = None,
    ) -> None:
        self.embeddings = embeddings or _FakeEmbeddings()
        self.chat = type("Chat", (), {"completions": completions or _FakeCompletions()})()


async def test_openai_compatible_sends_dimensions_only_for_supported_models() -> None:
    """text-embedding-3-* 发送 dimensions，其他模型不发送。"""
    embeddings = _FakeEmbeddings()
    client = OpenAICompatibleClient(
        _config(
            "openai_compatible",
            base_url="https://api.example.com/v1",
            model="text-embedding-3-small",
            dimension=3,
        ),
        client=_FakeOpenAIClient(embeddings=embeddings),
    )

    await client.embed(["a"])
    assert embeddings.calls[0]["dimensions"] == 3

    embeddings.calls.clear()
    other = OpenAICompatibleClient(
        _config(
            "openai_compatible",
            base_url="https://api.example.com/v1",
            model="custom-embed",
            dimension=3,
        ),
        client=_FakeOpenAIClient(embeddings=embeddings),
    )
    await other.embed(["a"])
    assert "dimensions" not in embeddings.calls[0]


async def test_openai_compatible_chat_does_not_send_sampling_params() -> None:
    """对话请求不发送 temperature / max_tokens，空内容仍算成功。"""
    completions = _FakeCompletions(content="")
    client = OpenAICompatibleClient(
        _config("openai_compatible", base_url="https://api.example.com/v1"),
        client=_FakeOpenAIClient(completions=completions),
    )

    result = await client.complete([{"role": "user", "content": "你好"}], max_tokens=16)

    assert result.empty and result.text == ""
    assert "temperature" not in completions.calls[0]
    assert "max_tokens" not in completions.calls[0]


async def test_openai_compatible_invalid_message_structure() -> None:
    """缺少 role 的消息结构判为返回数据异常。"""
    completions = _FakeCompletions(role=None)
    client = OpenAICompatibleClient(
        _config("openai_compatible", base_url="https://api.example.com/v1"),
        client=_FakeOpenAIClient(completions=completions),
    )

    with pytest.raises(ModelCallError) as info:
        await client.complete([{"role": "user", "content": "你好"}])

    assert info.value.category is ModelFailureCategory.INVALID_RESPONSE


async def test_openai_sdk_error_is_mapped() -> None:
    """SDK 鉴权异常映射为 auth。"""
    request = httpx.Request("POST", "https://api.example.com/v1/embeddings")
    response = httpx.Response(
        401,
        request=request,
        json={"error": {"message": "Invalid API key", "code": "invalid_api_key"}},
    )
    error = openai.AuthenticationError(
        "Invalid API key",
        response=response,
        body={"error": {"message": "Invalid API key", "code": "invalid_api_key"}},
    )
    embeddings = _FakeEmbeddings(fail=error)
    client = OpenAICompatibleClient(
        _config(
            "openai_compatible",
            base_url="https://api.example.com/v1",
            model="text-embedding-3-small",
            dimension=3,
        ),
        client=_FakeOpenAIClient(embeddings=embeddings),
    )

    with pytest.raises(ModelCallError) as info:
        await client.embed(["a"])

    assert info.value.category is ModelFailureCategory.AUTH


# ---------------------------------------------------------------- 百炼原生


async def test_dashscope_embedding_request_and_sorting() -> None:
    """使用原生路径、parameters.dimension，并按 text_index 排序。"""
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        captured["body"] = _body(request)
        return httpx.Response(
            200,
            json={
                "output": {
                    "embeddings": [
                        {"text_index": 1, "embedding": [2.0, 2.0]},
                        {"text_index": 0, "embedding": [1.0, 1.0]},
                    ]
                }
            },
        )

    client = DashScopeNativeClient(
        _config(
            "dashscope_native",
            base_url="https://dashscope.aliyuncs.com/api/v1/",
            model="qwen3.7-text-embedding",
            dimension=1536,
        ),
        transport=httpx.MockTransport(handler),
    )

    vectors = await client.embed(["a", "b"])
    await client.close()

    assert vectors == [[1.0, 1.0], [2.0, 2.0]]
    assert captured["url"].endswith(
        "/api/v1/services/embeddings/text-embedding/text-embedding"
    )
    assert captured["auth"] == "Bearer sk-test"
    assert captured["body"]["parameters"] == {"dimension": 1536}
    assert captured["body"]["input"] == {"texts": ["a", "b"]}


async def test_dashscope_chat_request_and_parsing() -> None:
    """原生对话使用 result_format=message 并解析 message.content。"""
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = _body(request)
        return httpx.Response(
            200,
            json={"output": {"choices": [{"message": {"content": " 你好 "}}]}},
        )

    client = DashScopeNativeClient(
        _config("dashscope_native", base_url="https://dashscope.aliyuncs.com/api/v1"),
        transport=httpx.MockTransport(handler),
    )

    result = await client.complete([{"role": "user", "content": "你好"}], max_tokens=16)
    await client.close()

    assert result.text == "你好" and not result.empty
    assert captured["body"]["parameters"] == {"result_format": "message"}


async def test_dashscope_dimension_rejected_degrades_once() -> None:
    """维度参数被 400 拒绝时去掉参数重试一次；非维度 400 不降级。"""
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = _body(request)
        bodies.append(body)
        if "parameters" in body:
            return httpx.Response(
                400, json={"code": "InvalidParameter", "message": "dimension invalid"}
            )
        return httpx.Response(
            200,
            json={"output": {"embeddings": [{"text_index": 0, "embedding": [1.0]}]}},
        )

    client = DashScopeNativeClient(
        _config(
            "dashscope_native",
            base_url="https://dashscope.aliyuncs.com/api/v1",
            dimension=1536,
        ),
        transport=httpx.MockTransport(handler),
    )

    vectors = await client.embed(["a"])
    await client.close()

    assert vectors == [[1.0]]
    assert len(bodies) == 2
    assert "parameters" not in bodies[1]

    calls = []

    def non_dimension_handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(400, json={"message": "bad request"})

    client = DashScopeNativeClient(
        _config(
            "dashscope_native",
            base_url="https://dashscope.aliyuncs.com/api/v1",
            dimension=1536,
        ),
        transport=httpx.MockTransport(non_dimension_handler),
    )
    with pytest.raises(ModelCallError):
        await client.embed(["a"])
    assert len(calls) == 1


async def test_dashscope_rejects_base_url_without_api_v1() -> None:
    """Base URL 不以 /api/v1 结尾时按路径错误提示，且不发起请求。"""
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={})

    client = DashScopeNativeClient(
        _config("dashscope_native", base_url="https://dashscope.aliyuncs.com"),
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(ModelCallError) as info:
        await client.embed(["a"])
    await client.close()

    assert info.value.category is ModelFailureCategory.PATH_OR_ROUTE
    assert calls == 0


# ---------------------------------------------------------------- 错误分类矩阵


@pytest.mark.parametrize(
    ("status", "payload", "expected"),
    [
        (
            401,
            {"message": "Invalid API-key provided.", "code": "invalid_api_key"},
            ModelFailureCategory.AUTH,
        ),
        (
            404,
            {"message": "Model not exist.", "code": "model_not_found"},
            ModelFailureCategory.MODEL_NOT_FOUND,
        ),
        (
            404,
            {"message": "Api not found.", "code": "NotFound"},
            ModelFailureCategory.PATH_OR_ROUTE,
        ),
        (
            429,
            {"message": "Throttling", "code": "Throttling"},
            ModelFailureCategory.RATE_LIMITED,
        ),
        (500, {"message": "internal error"}, ModelFailureCategory.SERVER_ERROR),
        (400, {"message": "bad request"}, ModelFailureCategory.UNKNOWN),
    ],
)
async def test_dashscope_error_classification(
    status: int, payload: dict[str, Any], expected: ModelFailureCategory
) -> None:
    """百炼典型错误码与状态映射到统一分类，且不自动重试。"""
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(status, json=payload)

    client = DashScopeNativeClient(
        _config("dashscope_native", base_url="https://dashscope.aliyuncs.com/api/v1"),
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(ModelCallError) as info:
        await client.embed(["a"])
    await client.close()

    assert info.value.category is expected
    assert calls == 1


# ---------------------------------------------------------------- Cohere


async def test_cohere_embedding_request_and_parsing() -> None:
    """Cohere 使用 /v2/embed、texts 与 output_dimension。"""
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = _body(request)
        return httpx.Response(200, json={"embeddings": {"float": [[0.5, 0.5]]}})

    client = CohereClient(
        _config("cohere_native", base_url="https://api.cohere.com/", dimension=2),
        transport=httpx.MockTransport(handler),
    )

    vectors = await client.embed(["a"])
    await client.close()

    assert vectors == [[0.5, 0.5]]
    assert captured["url"].endswith("/v2/embed")
    assert captured["body"]["texts"] == ["a"]
    assert captured["body"]["output_dimension"] == 2
    assert captured["body"]["input_type"] == "search_document"


async def test_cohere_chat_parsing() -> None:
    """Cohere 拼接 message.content[].text。"""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"message": {"content": [{"type": "text", "text": "你好"}]}},
        )

    client = CohereClient(
        _config("cohere_native", base_url="https://api.cohere.com"),
        transport=httpx.MockTransport(handler),
    )

    result = await client.complete([{"role": "user", "content": "你好"}])
    await client.close()

    assert result.text == "你好"


# ---------------------------------------------------------------- Gemini


async def test_gemini_single_embedding_request() -> None:
    """单条文本使用 :embedContent、x-goog-api-key 与 outputDimensionality。"""
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["key"] = request.headers.get("x-goog-api-key")
        captured["body"] = _body(request)
        return httpx.Response(200, json={"embedding": {"values": [1.0, 2.0]}})

    client = GeminiClient(
        _config(
            "gemini_native",
            base_url="https://generativelanguage.googleapis.com",
            model="text-embedding-004",
            dimension=2,
        ),
        transport=httpx.MockTransport(handler),
    )

    vectors = await client.embed(["a"])
    await client.close()

    assert vectors == [[1.0, 2.0]]
    assert captured["url"].endswith(
        "/v1beta/models/text-embedding-004:embedContent"
    )
    assert captured["key"] == "sk-test"
    assert captured["body"]["outputDimensionality"] == 2


async def test_gemini_batch_embedding_request() -> None:
    """批量文本使用 :batchEmbedContents，逐条携带维度参数。"""
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = _body(request)
        return httpx.Response(
            200,
            json={"embeddings": [{"values": [1.0, 2.0]}, {"values": [3.0, 4.0]}]},
        )

    client = GeminiClient(
        _config(
            "gemini_native",
            base_url="https://generativelanguage.googleapis.com",
            model="text-embedding-004",
            dimension=2,
        ),
        transport=httpx.MockTransport(handler),
    )

    vectors = await client.embed(["a", "b"])
    await client.close()

    assert vectors == [[1.0, 2.0], [3.0, 4.0]]
    assert captured["url"].endswith(
        "/v1beta/models/text-embedding-004:batchEmbedContents"
    )
    assert len(captured["body"]["requests"]) == 2


async def test_gemini_chat_maps_system_and_roles() -> None:
    """系统消息转为 systemInstruction，assistant 映射为 model。"""
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = _body(request)
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": "你好"}]}}]},
        )

    client = GeminiClient(
        _config("gemini_native", base_url="https://generativelanguage.googleapis.com"),
        transport=httpx.MockTransport(handler),
    )

    result = await client.complete(
        [
            {"role": "system", "content": "系统"},
            {"role": "assistant", "content": "历史"},
            {"role": "user", "content": "你好"},
        ]
    )
    await client.close()

    assert result.text == "你好"
    assert captured["body"]["systemInstruction"]["parts"][0]["text"] == "系统"
    assert captured["body"]["contents"][0]["role"] == "model"
    assert captured["body"]["contents"][1]["role"] == "user"


# ---------------------------------------------------------------- Anthropic


async def test_anthropic_chat_request_and_parsing() -> None:
    """Anthropic 发送 x-api-key、版本头与必填 max_tokens。"""
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["key"] = request.headers.get("x-api-key")
        captured["version"] = request.headers.get("anthropic-version")
        captured["body"] = _body(request)
        return httpx.Response(
            200,
            json={"content": [{"type": "text", "text": "你好"}]},
        )

    client = AnthropicClient(
        _config("anthropic", base_url="https://api.anthropic.com"),
        transport=httpx.MockTransport(handler),
    )

    result = await client.complete(
        [
            {"role": "system", "content": "系统"},
            {"role": "user", "content": "你好"},
        ],
        max_tokens=16,
    )
    await client.close()

    assert result.text == "你好"
    assert captured["url"].endswith("/v1/messages")
    assert captured["key"] == "sk-test"
    assert captured["version"] == "2023-06-01"
    assert captured["body"]["max_tokens"] == 16
    assert captured["body"]["system"] == "系统"
    assert captured["body"]["messages"] == [{"role": "user", "content": "你好"}]


async def test_anthropic_embedding_is_unsupported() -> None:
    """Anthropic 不提供 Embedding，调用 embed 抛 INVALID_RESPONSE。"""
    client = AnthropicClient(_config("anthropic", base_url="https://api.anthropic.com"))

    with pytest.raises(ModelCallError) as info:
        await client.embed(["a"])
    await client.close()

    assert info.value.category is ModelFailureCategory.INVALID_RESPONSE
