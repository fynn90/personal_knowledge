"""文本清洗：页眉页脚、页码、控制字符与字数统计测试。"""

from __future__ import annotations

import pytest

from klg_agent.document.cleaner import DocumentCleaner
from klg_agent.domain.document import (
    ParsedBlock,
    ParsedDocument,
    ParsedPage,
    TitleSource,
)
from klg_agent.domain.importing import ImportFailure


def _block(
    content: str,
    page: int,
    *,
    y: float = 100.0,
    order: int = 0,
    block_type: str = "paragraph",
) -> ParsedBlock:
    """构造带坐标的文本块。"""
    return ParsedBlock(
        content=content,
        page_number=page,
        section_title=None,
        section_level=None,
        block_type=block_type,  # type: ignore[arg-type]
        order=order,
        bbox=(72.0, y, 500.0, y + 20.0),
    )


def _document(pages: list[list[ParsedBlock]]) -> ParsedDocument:
    """构造解析结果。"""
    parsed_pages = [
        ParsedPage(page_number=index + 1, width=595, height=842, blocks=blocks)
        for index, blocks in enumerate(pages)
    ]
    return ParsedDocument(
        page_count=len(parsed_pages),
        pages=parsed_pages,
        plain_text="",
        outline=[],
        title=None,
        title_source=TitleSource.UNNAMED,
    )


def test_repeated_header_footer_and_page_numbers_are_removed() -> None:
    """多页重复页眉与页码被移除，正文保留。"""
    pages = [
        [
            _block("内部资料", page, y=10),
            _block(f"第 {page} 页", page, y=800),
            _block(f"第{page}页的正文内容。", page, y=200),
        ]
        for page in range(1, 5)
    ]

    cleaned = DocumentCleaner().clean(_document(pages))

    text = cleaned.plain_text
    assert "内部资料" not in text
    assert "第1页的正文内容" in text
    assert text.count("正文内容") == 4
    assert cleaned.character_count == len(text.replace(" ", "").replace("\n", ""))


def test_short_document_keeps_margin_text_but_drops_page_number() -> None:
    """两页以内只移除明显页码，不误删普通页眉。"""
    pages = [
        [_block("公司名称", 1, y=10), _block("1", 1, y=800), _block("正文一", 1)],
        [_block("公司名称", 2, y=10), _block("2", 2, y=800), _block("正文二", 2)],
    ]

    cleaned = DocumentCleaner().clean(_document(pages))

    assert cleaned.plain_text.count("公司名称") == 2
    assert "正文一" in cleaned.plain_text


def test_control_chars_and_hyphen_breaks_are_normalized() -> None:
    """零宽字符、控制字符与英文连字符换行被修复。"""
    pages = [
        [
            _block("context-\nmanagement​ 机制\x07 说明。", 1),
            _block("第二段   内容。", 1, order=1),
        ]
    ]

    cleaned = DocumentCleaner().clean(_document(pages))

    assert "contextmanagement" in cleaned.plain_text
    assert "​" not in cleaned.plain_text
    assert "\x07" not in cleaned.plain_text
    assert "第二段 内容。" in cleaned.plain_text


def test_empty_document_raises_no_text() -> None:
    """清洗后没有有效文本时按无文本失败处理。"""
    parsed = _document([[_block("   ", 1)]])

    with pytest.raises(ImportFailure) as info:
        DocumentCleaner().clean(parsed)

    assert info.value.code == "PDF_NO_TEXT"
