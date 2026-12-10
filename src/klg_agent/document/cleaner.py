"""文本清洗：去除重复页眉页脚、独立页码与空白噪声。

清洗后的正文用于字数统计、正文指纹与分块；标题、段落和代码块的原始
顺序保持不变。
"""

from __future__ import annotations

import re
from collections import Counter

from klg_agent.domain.document import (
    CleanedDocument,
    ParsedBlock,
    ParsedDocument,
    ParsedPage,
    normalize_text,
)
from klg_agent.domain.importing import import_failure

_PAGE_NUMBER_PATTERN = re.compile(
    r"^(第\s*\d+\s*页(?:\s*[/／]?\s*共\s*\d+\s*页)?|\d{1,4}|"
    r"page\s*\d+(\s*of\s*\d+)?|[-—–]\s*\d{1,4}\s*[-—–])$",
    re.IGNORECASE,
)
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f​-‏‪-‮﻿]")
_MULTI_SPACE = re.compile(r"[ \t ]+")
_HYPHEN_BREAK = re.compile(r"(?<=[A-Za-z])-[ \t]*\n[ \t]*(?=[a-z])")
_MARGIN_RATIO = 0.07
_MIN_REPEATED_PAGES = 3
_MIN_REPEATED_SHARE = 0.3


class DocumentCleaner:
    """基于页面位置与文本重复度的清洗器。"""

    def clean(self, parsed: ParsedDocument) -> CleanedDocument:
        """清洗解析结果。

        Args:
            parsed: 解析器输出。

        Returns:
            CleanedDocument: 去除页眉页脚与页码后的文档。

        Raises:
            ImportFailure: 清洗后没有有效文本。
        """
        repeated_keys = self._repeated_margin_keys(parsed.pages)
        pages: list[ParsedPage] = []
        for page in parsed.pages:
            blocks = [
                cleaned
                for block in page.blocks
                if (cleaned := self._clean_block(block, page, repeated_keys)) is not None
            ]
            pages.append(
                ParsedPage(
                    page_number=page.page_number,
                    width=page.width,
                    height=page.height,
                    blocks=blocks,
                )
            )

        plain_text = "\n\n".join(
            block.content for page in pages for block in page.blocks if block.content
        )
        character_count = len(re.sub(r"\s", "", plain_text))
        if character_count == 0:
            raise import_failure("PDF_NO_TEXT")
        return CleanedDocument(
            pages=pages,
            plain_text=plain_text,
            character_count=character_count,
            outline=list(parsed.outline),
        )

    def _clean_block(
        self,
        block: ParsedBlock,
        page: ParsedPage,
        repeated_keys: set[str],
    ) -> ParsedBlock | None:
        """清洗单个文本块；返回 None 表示应删除。"""
        content = _clean_content(block.content, block.block_type)
        if not content:
            return None
        if _PAGE_NUMBER_PATTERN.match(content):
            return None
        if (
            page.height
            and _in_margin(block, page.height)
            and _margin_key(content) in repeated_keys
        ):
            return None
        return ParsedBlock(
            content=content,
            page_number=block.page_number,
            section_title=block.section_title,
            section_level=block.section_level,
            block_type=block.block_type,
            order=block.order,
            bbox=block.bbox,
            font_size=block.font_size,
            font_name=block.font_name,
        )

    def _repeated_margin_keys(self, pages: list[ParsedPage]) -> set[str]:
        """统计在多数页面顶部/底部重复出现的文本键。"""
        if len(pages) <= 2:
            return set()
        page_hits: Counter[str] = Counter()
        for page in pages:
            seen: set[str] = set()
            for block in page.blocks:
                if not page.height or not _in_margin(block, page.height):
                    continue
                key = _margin_key(block.content)
                if key:
                    seen.add(key)
            page_hits.update(seen)
        threshold = max(
            _MIN_REPEATED_PAGES,
            int(len(pages) * _MIN_REPEATED_SHARE + 0.999),
        )
        return {key for key, hits in page_hits.items() if hits >= threshold}


def _in_margin(block: ParsedBlock, page_height: float) -> bool:
    """判断文本块是否位于页面顶部/底部页边区域。"""
    if block.bbox is None:
        return False
    return (
        block.bbox[1] < page_height * _MARGIN_RATIO
        or block.bbox[3] > page_height * (1 - _MARGIN_RATIO)
    )


def _margin_key(text: str) -> str:
    """去掉数字与标点，用于判断页眉页脚是否重复。"""
    normalized = normalize_text(text).lower()
    return re.sub(r"[\W_]+", "", normalized, flags=re.UNICODE)


def _clean_content(content: str, block_type: str) -> str:
    """规范化空白与控制字符；代码块保留换行与缩进。"""
    value = _HYPHEN_BREAK.sub("", content)
    value = _CONTROL_CHARS.sub("", value)
    if block_type == "code":
        lines = [_MULTI_SPACE.sub(" ", line).rstrip() for line in value.splitlines()]
        return "\n".join(line for line in lines if line.strip()).strip()
    value = normalize_text(value)
    return value
