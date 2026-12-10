"""内容指纹与名称回退规则测试。"""

from __future__ import annotations

from klg_agent.domain.document import (
    TitleSource,
    fallback_document_name,
    fingerprint_text,
)


def test_fingerprint_ignores_whitespace_and_control_chars() -> None:
    """空白、零宽字符与全半角差异不影响正文指纹。"""
    first = fingerprint_text("第一章　概述\n\n正文内容。")
    second = fingerprint_text("第一章 概述 正文内容。​")

    assert first == second


def test_fingerprint_keeps_case_and_content_differences() -> None:
    """大小写与正文改动会产生不同指纹。"""
    assert fingerprint_text("Context Management") != fingerprint_text(
        "context management"
    )
    assert fingerprint_text("正文甲") != fingerprint_text("正文乙")


def test_fallback_document_name_strips_extension() -> None:
    """文件名回退去除扩展名并保留可读名称。"""
    name, source = fallback_document_name("Claude Code 源码解析.PDF")

    assert name == "Claude Code 源码解析"
    assert source == TitleSource.FILENAME


def test_fallback_document_name_handles_empty_stem() -> None:
    """文件名没有有效字符时使用“未命名文档”。"""
    name, source = fallback_document_name(" .pdf")

    assert name == "未命名文档"
    assert source == TitleSource.UNNAMED
