"""结构感知分块：边界、章节路径、重叠、上下文前缀与确定性 ID 测试。"""

from __future__ import annotations

import hashlib

from klg_agent.document.chunker import StructureChunker
from klg_agent.domain.document import (
    CleanedDocument,
    ParsedBlock,
    ParsedPage,
    normalize_text,
)


class LengthCounter:
    """以字符数作为 token 的确定性计数器，方便验证预算逻辑。"""

    def count(self, text: str) -> int:
        """返回字符数。"""
        return len(text)


def _block(
    content: str,
    page: int = 1,
    *,
    order: int = 0,
    block_type: str = "paragraph",
    level: int | None = None,
) -> ParsedBlock:
    """构造文本块。"""
    return ParsedBlock(
        content=content,
        page_number=page,
        section_title=None,
        section_level=level,
        block_type=block_type,  # type: ignore[arg-type]
        order=order,
    )


def _cleaned(blocks: list[ParsedBlock], pages: int = 1) -> CleanedDocument:
    """按页组装清洗结果。"""
    parsed_pages = []
    for page_number in range(1, pages + 1):
        page_blocks = [block for block in blocks if block.page_number == page_number]
        parsed_pages.append(
            ParsedPage(page_number=page_number, width=595, height=842, blocks=page_blocks)
        )
    return CleanedDocument(
        pages=parsed_pages,
        plain_text="\n\n".join(block.content for block in blocks),
        character_count=sum(len(block.content) for block in blocks),
        outline=[],
    )


def _chunks(blocks: list[ParsedBlock], *, size: int = 800, overlap: int = 100) -> list:
    """使用字符计数器分块。"""
    return StructureChunker(LengthCounter(), size, overlap).chunk(
        _cleaned(blocks), "测试文档", "doc-1"
    )


def test_heading_and_first_paragraph_stay_together() -> None:
    """标题与首段在同一分块，章节路径与页码正确。"""
    blocks = [
        _block("第一章 概述", order=0, block_type="heading", level=1),
        _block("这是第一章的正文内容。", order=1),
    ]

    chunks = _chunks(blocks)

    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk.content.startswith("第一章 概述")
    assert "这是第一章的正文内容。" in chunk.content
    assert chunk.section_path == ["第一章 概述"]
    assert chunk.section_title == "第一章 概述"
    assert chunk.page_start == 1
    assert chunk.page_end == 1
    assert chunk.token_count == len(chunk.content)
    assert chunk.embedding_text.startswith("文档：测试文档\n章节：第一章 概述\n页码：1-1\n\n")
    assert chunk.embedding_text_hash == hashlib.sha256(
        chunk.embedding_text.encode("utf-8")
    ).hexdigest()
    assert chunk.content_hash == hashlib.sha256(
        normalize_text(chunk.content).encode("utf-8")
    ).hexdigest()


def test_sections_are_not_mixed_and_paths_update() -> None:
    """章节标题是强边界，不同章节不混在同一分块。"""
    blocks = [
        _block("第一章 概述", order=0, block_type="heading", level=1),
        _block("第一段正文。" * 4, order=1),
        _block("第二章 设计", order=2, block_type="heading", level=1),
        _block("第二段正文。" * 4, order=3),
    ]

    chunks = _chunks(blocks, size=30, overlap=0)

    first_section = [chunk for chunk in chunks if chunk.section_path == ["第一章 概述"]]
    second_section = [chunk for chunk in chunks if chunk.section_path == ["第二章 设计"]]
    assert first_section and second_section
    assert all("第二章 设计" not in chunk.content for chunk in first_section)
    assert all("第一章 概述" not in chunk.content for chunk in second_section)


def test_overlap_repeats_tail_within_same_section() -> None:
    """同一章节内相邻分块保留上一块末尾的完整段落。"""
    paragraph_one = "第一段内容甲乙丙丁。"
    paragraph_two = "第二段内容戊己庚辛。"
    paragraph_three = "第三段内容壬癸子丑。"
    blocks = [
        _block("第一章", order=0, block_type="heading", level=1),
        _block(paragraph_one, order=1),
        _block(paragraph_two, order=2),
        _block(paragraph_three, order=3),
    ]

    chunks = _chunks(blocks, size=30, overlap=20)

    assert len(chunks) == 2
    assert paragraph_two in chunks[0].content
    assert chunks[1].content.startswith(paragraph_two)


def test_no_overlap_across_sections() -> None:
    """跨章节不重叠，避免把上一章内容带入下一章。"""
    blocks = [
        _block("第一章", order=0, block_type="heading", level=1),
        _block("甲" * 20, order=1),
        _block("乙" * 20, order=2),
        _block("第二章", order=3, block_type="heading", level=1),
        _block("丙" * 20, order=4),
    ]

    chunks = _chunks(blocks, size=30, overlap=15)

    second = [chunk for chunk in chunks if chunk.section_path == ["第二章"]][0]
    assert "甲" * 20 not in second.content
    assert "乙" * 20 not in second.content


def test_consecutive_headings_merge_into_one_chunk() -> None:
    """连续标题没有正文时合并，不产生只有标题的碎片。"""
    blocks = [
        _block("第一章", order=0, block_type="heading", level=1),
        _block("1.1 小节", order=1, block_type="heading", level=2),
        _block("小节正文内容。", order=2),
    ]

    chunks = _chunks(blocks)

    assert len(chunks) == 1
    assert chunks[0].content.startswith("第一章")
    assert "1.1 小节" in chunks[0].content
    assert chunks[0].section_path == ["第一章", "1.1 小节"]


def test_chunk_ids_are_deterministic_per_document() -> None:
    """相同文档与内容生成相同的分块 ID。"""
    blocks = [_block("第一章", order=0, block_type="heading", level=1), _block("正文。", order=1)]

    first = _chunks(blocks)
    second = _chunks(blocks)

    assert [chunk.id for chunk in first] == [chunk.id for chunk in second]
    assert len({chunk.id for chunk in first}) == len(first)
    other_document = StructureChunker(LengthCounter()).chunk(
        _cleaned(blocks), "测试文档", "doc-2"
    )
    assert other_document[0].id != first[0].id


def test_long_paragraph_is_split_by_budget() -> None:
    """超长无标点段落按 Token 预算硬切，不产生空分块。"""
    blocks = [
        _block("第一章", order=0, block_type="heading", level=1),
        _block("甲" * 100, order=1),
    ]

    chunks = _chunks(blocks, size=25, overlap=5)

    assert len(chunks) > 1
    assert all(chunk.content.strip() for chunk in chunks)
    assert chunks[0].content.startswith("第一章")
    # 除首块的标题原子单元外，后续分块内容不应远超预算。
    assert all(chunk.token_count <= 30 for chunk in chunks[1:])


def test_code_lines_are_kept_as_units() -> None:
    """代码行按行拆分并保留为分块原文。"""
    code = "def run():\n    return 42"
    chunks = _chunks([_block(code, order=0, block_type="code")], size=800)

    assert len(chunks) == 1
    assert "def run():" in chunks[0].content
    assert "return 42" in chunks[0].content
