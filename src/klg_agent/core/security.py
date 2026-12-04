"""本地密钥与路径安全辅助函数。"""

from __future__ import annotations

from pathlib import Path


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
