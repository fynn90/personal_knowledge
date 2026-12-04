"""SSE 事件编码辅助。"""

from __future__ import annotations

import json
from typing import Any


def encode_sse(event: str, data: dict[str, Any]) -> str:
    """把事件编码为 ``text/event-stream`` 帧。

    Args:
        event: 事件名称，例如 ``status``、``token``、``done``。
        data: 可 JSON 序列化的事件负载。

    Returns:
        str: 可直接写入 StreamingResponse 的 SSE 文本。
    """
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"
