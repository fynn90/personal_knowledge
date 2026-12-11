"""本地密钥、路径安全与错误详情脱敏辅助函数。"""

from __future__ import annotations

import re
from pathlib import Path

from klg_agent.core.limits import CONNECTIVITY_DETAIL_MAX_CHARS

# 命中任一模式即视为不可安全展示，整段详情放弃返回。
_SENSITIVE_PATTERNS = (
    re.compile(r"bearer\s+\S+", re.IGNORECASE),
    re.compile(r"\bsk-[A-Za-z0-9_-]{4,}\b"),
    re.compile(r"authorization\s*[:=]", re.IGNORECASE),
    re.compile(r"\bx-api-key\b", re.IGNORECASE),
    re.compile(r"\bapi[_-]?key\b\s*[:=]", re.IGNORECASE),
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    re.compile(r"[A-Za-z0-9_\-]{32,}"),
    re.compile(r"traceback \(most recent call last\)", re.IGNORECASE),
    re.compile(r'file "[^"]+", line \d+', re.IGNORECASE),
    re.compile(r"(?:/Users/|/home/|[A-Za-z]:\\)[^\s\"']+"),
)
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WHITESPACE = re.compile(r"\s+")


def is_secret_configured(value: str | None) -> bool:
    """判断密钥是否已配置。

    Args:
        value: 配置中的密钥原文；允许为空。

    Returns:
        bool: 密钥存在且去除空白后非空时返回 True。
    """
    return bool(value and value.strip())


def ensure_within(base: Path, candidate: Path) -> Path:
    """确保目标路径位于允许的根目录内，防止路径穿越。

    Args:
        base: 允许访问的根目录。
        candidate: 待校验的路径。

    Returns:
        Path: 解析后的绝对路径。

    Raises:
        ValueError: 目标路径不在根目录内。
    """
    resolved_base = base.resolve()
    resolved_candidate = candidate.resolve()
    if resolved_candidate != resolved_base and resolved_base not in resolved_candidate.parents:
        raise ValueError(f"路径越界：{candidate}")
    return resolved_candidate


def sanitize_error_detail(value: str | None) -> str | None:
    """把服务商错误描述清洗为可安全展示的详情。

    规则：去除控制字符并折叠空白；命中密钥、请求头、邮箱、堆栈或本地
    路径等敏感模式时整段放弃；否则截断到固定长度。

    Args:
        value: 服务商返回的原始错误描述，可能包含敏感信息。

    Returns:
        str | None: 可展示的详情；为空或不可安全展示时返回 None。
    """
    if not value:
        return None
    normalized = _WHITESPACE.sub(" ", _CONTROL_CHARS.sub("", value)).strip()
    if not normalized:
        return None
    if any(pattern.search(normalized) for pattern in _SENSITIVE_PATTERNS):
        return None
    if len(normalized) > CONNECTIVITY_DETAIL_MAX_CHARS:
        return normalized[:CONNECTIVITY_DETAIL_MAX_CHARS] + "…"
    return normalized
