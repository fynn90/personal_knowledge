"""Token 计数：优先 tiktoken，加载失败时使用启发式估算。"""

from __future__ import annotations

import logging
import math

logger = logging.getLogger(__name__)


def _is_wide_char(code_point: int) -> bool:
    """判断字符是否属于 CJK/日文/韩文等近似一字一 token 的区间。"""
    return (
        0x3400 <= code_point <= 0x4DBF
        or 0x4E00 <= code_point <= 0x9FFF
        or 0xF900 <= code_point <= 0xFAFF
        or 0x3040 <= code_point <= 0x30FF
        or 0xAC00 <= code_point <= 0xD7AF
    )


def heuristic_token_count(text: str) -> int:
    """按字符类型估算 token 数。

    CJK 字符按 1 token，拉丁字母/数字按 1/4 token，标点按 1/2 token。
    该口径只用于分块预算，不承诺与具体模型 tokenizer 完全一致。
    """
    total = 0.0
    for char in text:
        if char.isspace():
            continue
        code_point = ord(char)
        if _is_wide_char(code_point):
            total += 1.0
        elif char.isascii() and char.isalnum():
            total += 0.25
        else:
            total += 0.5
    return max(1, math.ceil(total)) if text else 0


class TokenCounter:
    """带缓存的 token 计数器；tiktoken 不可用时自动降级。"""

    def __init__(self) -> None:
        """初始化计数器；编码器在首次使用时懒加载。"""
        self._encoder: object | None = None
        self._initialized = False

    def _get_encoder(self) -> object | None:
        """加载并缓存 cl100k_base 编码器。

        Returns:
            编码器对象；加载失败时返回 None，后续直接使用启发式。
        """
        if self._initialized:
            return self._encoder
        self._initialized = True
        try:
            import tiktoken

            self._encoder = tiktoken.get_encoding("cl100k_base")
        except Exception:  # noqa: BLE001 - 任何加载失败都允许降级
            logger.warning("tiktoken 不可用，分块使用启发式 token 计数")
            self._encoder = None
        return self._encoder

    def count(self, text: str) -> int:
        """统计文本的 token 数。"""
        if not text:
            return 0
        encoder = self._get_encoder()
        if encoder is not None:
            try:
                return len(encoder.encode(text, disallowed_special=()))  # type: ignore[attr-defined]
            except Exception:  # noqa: BLE001 - 编码失败时退回启发式
                pass
        return heuristic_token_count(text)
