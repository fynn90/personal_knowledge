"""PDF 解析器：结构、主标题与错误映射测试。"""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest

from klg_agent.core.limits import MAX_PAGES
from klg_agent.document.parsers.pdf import PdfParser
from klg_agent.domain.document import TitleSource
from klg_agent.domain.importing import ImportFailure
from tests.support import make_pdf, make_plain_pdf


def _assert_failure(code: str, path: Path) -> ImportFailure:
    """断言解析抛出指定错误码并返回异常对象。"""
    with pytest.raises(ImportFailure) as info:
        PdfParser().parse(path)
    assert info.value.code == code
    return info.value


def test_parse_extracts_title_and_block_structure(tmp_path: Path) -> None:
    """首页大字号标题被识别，正文块带页码与类型。"""
    path = tmp_path / "doc.pdf"
    make_pdf(path, title="架构笔记", body="这是一段足够长的正文内容。" * 3)

    parsed = PdfParser().parse(path)

    assert parsed.title == "架构笔记"
    assert parsed.title_source == TitleSource.MAIN_TITLE
    assert parsed.page_count == 1
    assert parsed.pages[0].blocks
    types = {block.block_type for block in parsed.pages[0].blocks}
    assert "heading" in types
    assert "paragraph" in types
    assert all(block.page_number == 1 for block in parsed.pages[0].blocks)


def test_parse_without_title_returns_none(tmp_path: Path) -> None:
    """没有明显大字号标题时返回 None，由服务层回退文件名。"""
    path = tmp_path / "plain.pdf"
    make_plain_pdf(path, body="只有正文，没有标题，但字符数量足够通过校验。" * 3)

    parsed = PdfParser().parse(path)

    assert parsed.title is None
    assert parsed.title_source == TitleSource.UNNAMED


def test_encrypted_pdf_is_rejected(tmp_path: Path) -> None:
    """需要密码的 PDF 返回 PDF_ENCRYPTED。"""
    path = tmp_path / "locked.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "正文" * 40, fontsize=11, fontname="china-s")
    document.save(
        path,
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        owner_pw="owner",
        user_pw="user",
    )
    document.close()

    _assert_failure("PDF_ENCRYPTED", path)


def test_corrupt_file_is_rejected(tmp_path: Path) -> None:
    """非 PDF 内容返回 PDF_CORRUPT。"""
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"this is not a pdf file")

    _assert_failure("PDF_CORRUPT", path)


def test_blank_pdf_has_no_text(tmp_path: Path) -> None:
    """空白页没有可提取文本，返回 PDF_NO_TEXT。"""
    path = tmp_path / "blank.pdf"
    document = pymupdf.open()
    document.new_page()
    document.save(path)
    document.close()

    _assert_failure("PDF_NO_TEXT", path)


def test_too_many_pages_reports_page_count(tmp_path: Path) -> None:
    """超过页数上限时先带出页数，便于失败卡片展示。"""
    path = tmp_path / "huge.pdf"
    document = pymupdf.open()
    for _ in range(MAX_PAGES + 1):
        document.new_page()
    document.save(path)
    document.close()

    failure = _assert_failure("PDF_TOO_MANY_PAGES", path)

    assert failure.details["page_count"] == MAX_PAGES + 1
    assert str(MAX_PAGES) in failure.message
    assert str(MAX_PAGES + 1) in failure.message
