"""PDF 解析器：基于 PyMuPDF 提取文本块结构并识别正文主标题。

解析保留页码、字号、字体与坐标信息，供清洗、主标题识别和结构感知分块
使用。扫描件、加密文件、损坏文件统一映射为可读的导入失败错误。
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from klg_agent.core.limits import MAX_PAGES, MAX_TITLE_LENGTH
from klg_agent.domain.document import (
    ParsedBlock,
    ParsedDocument,
    ParsedPage,
    TitleSource,
    normalize_text,
)
from klg_agent.domain.importing import ImportFailure, import_failure

logger = logging.getLogger(__name__)

_PAGE_NUMBER_PATTERN = re.compile(
    r"^(第\s*\d+\s*页(?:\s*[/／]?\s*共\s*\d+\s*页)?|\d{1,4}|[-—–]\s*\d{1,4}\s*[-—–])$"
)
_DATE_PATTERN = re.compile(r"^\d{4}[-/.年]\d{1,2}([-/.月]\d{1,2})?日?$")
_URL_PATTERN = re.compile(r"^(https?://|www\.)\S+$", re.IGNORECASE)
_CONTENT_PATTERN = re.compile(r"[\w㐀-鿿]")
_MONO_FONT_HINTS = ("mono", "courier", "consolas", "menlo", "code", "typewriter")


@dataclass(frozen=True)
class _SpanStats:
    """一个文本块中用于版式判断的聚合信息。"""

    content: str
    font_size: float
    font_name: str
    bbox: tuple[float, float, float, float]


class PdfParser:
    """PyMuPDF 文档解析器。"""

    def __init__(self, max_pages: int = MAX_PAGES) -> None:
        """设置页数上限。

        Args:
            max_pages: 允许解析的最大页数。
        """
        self._max_pages = max_pages

    def parse(self, file_path: Path) -> ParsedDocument:
        """解析 PDF 文件。

        Args:
            file_path: 服务端保存的 PDF 绝对路径。

        Returns:
            ParsedDocument: 页、块、正文、目录与主标题。

        Raises:
            ImportFailure: 加密、无页面、超页数、无文本或损坏。
        """
        import pymupdf

        try:
            document = pymupdf.open(file_path)
        except Exception as exc:  # noqa: BLE001 - PyMuPDF 异常类型较多
            logger.warning("PDF 打开失败：%s", exc.__class__.__name__)
            raise import_failure("PDF_CORRUPT") from exc

        try:
            if document.needs_pass:
                raise import_failure("PDF_ENCRYPTED")
            page_count = document.page_count
            if page_count <= 0:
                raise import_failure("PDF_EMPTY")
            if page_count > self._max_pages:
                raise import_failure(
                    "PDF_TOO_MANY_PAGES",
                    message=(
                        f"文档共 {page_count} 页，超过 {self._max_pages} 页上限，"
                        "请拆分后重新导入。"
                    ),
                    details={"page_count": page_count},
                )

            raw_pages = [
                document.load_page(index).get_text("dict")
                for index in range(page_count)
            ]
            body_size = _body_font_size(raw_pages)
            pages = _build_pages(raw_pages, body_size)
            outline = _extract_outline(document)
        except ImportFailure:
            raise
        except Exception as exc:
            logger.warning("PDF 解析失败：%s", exc.__class__.__name__)
            raise import_failure("PDF_CORRUPT") from exc
        finally:
            document.close()

        plain_text = "\n".join(
            block.content for page in pages for block in page.blocks if block.content
        )
        character_total = len(re.sub(r"\s", "", plain_text))
        if character_total < 20 or (page_count > 1 and character_total / page_count < 5):
            raise import_failure("PDF_NO_TEXT")

        title = _extract_main_title(raw_pages, body_size)
        return ParsedDocument(
            page_count=page_count,
            pages=pages,
            plain_text=plain_text,
            outline=outline,
            title=title,
            title_source=TitleSource.MAIN_TITLE if title else TitleSource.UNNAMED,
        )


def _build_pages(
    raw_pages: list[dict[str, Any]], body_size: float
) -> list[ParsedPage]:
    """把 PyMuPDF 的 dict 输出转换为带标题层级的领域结构。"""
    pages: list[ParsedPage] = []
    section_title: str | None = None
    order = 0
    for index, raw in enumerate(raw_pages):
        page_number = index + 1
        blocks: list[ParsedBlock] = []
        for raw_block in raw.get("blocks", []):
            if raw_block.get("type") != 0:
                continue
            stats = _block_stats(raw_block)
            if stats is None:
                continue
            is_heading = stats.font_size >= body_size * 1.15 and len(stats.content) <= 200
            block_type: Literal["paragraph", "heading", "code", "table"]
            if is_heading:
                block_type = "heading"
                section_level = _heading_level(stats.font_size, body_size)
                current_section = None
                section_title = stats.content
            else:
                is_code = _is_monospace(stats.font_name)
                block_type = "code" if is_code else "paragraph"
                section_level = None
                current_section = section_title
            blocks.append(
                ParsedBlock(
                    content=stats.content,
                    page_number=page_number,
                    section_title=current_section,
                    section_level=section_level,
                    block_type=block_type,
                    order=order,
                    bbox=stats.bbox,
                    font_size=round(stats.font_size, 2),
                    font_name=stats.font_name,
                )
            )
            order += 1
        pages.append(
            ParsedPage(
                page_number=page_number,
                width=float(raw.get("width") or 0.0),
                height=float(raw.get("height") or 0.0),
                blocks=blocks,
            )
        )
    return pages


def _block_stats(raw_block: dict[str, Any]) -> _SpanStats | None:
    """汇总一个文本块的内容、最大字号、代表性字体与坐标。"""
    lines = raw_block.get("lines") or []
    content_lines: list[str] = []
    best_size = 0.0
    best_font = ""
    char_weight = 0
    for line in lines:
        spans = line.get("spans") or []
        line_text = "".join(span.get("text", "") for span in spans)
        if line_text.strip():
            content_lines.append(line_text)
        for span in spans:
            text = span.get("text", "")
            weight = len(text.strip())
            size = float(span.get("size") or 0.0)
            if weight and (size > best_size or (size == best_size and weight > char_weight)):
                best_size = size
                best_font = str(span.get("font") or "")
                char_weight = weight
    if not content_lines:
        return None
    content = normalize_text("\n".join(content_lines))
    if not content:
        return None
    bbox_raw = raw_block.get("bbox") or (0.0, 0.0, 0.0, 0.0)
    bbox = tuple(float(value) for value in bbox_raw)
    return _SpanStats(
        content=content,
        font_size=best_size or 0.0,
        font_name=best_font,
        bbox=(bbox[0], bbox[1], bbox[2], bbox[3]),
    )


def _body_font_size(raw_pages: list[dict[str, Any]], sample_pages: int = 3) -> float:
    """按字符数加权计算正文基准字号（前几页的中位数）。"""
    samples: list[tuple[float, int]] = []
    for raw in raw_pages[:sample_pages]:
        for raw_block in raw.get("blocks", []):
            if raw_block.get("type") != 0:
                continue
            for line in raw_block.get("lines") or []:
                for span in line.get("spans") or []:
                    text = span.get("text", "").strip()
                    if text:
                        samples.append((float(span.get("size") or 0.0), len(text)))
    if not samples:
        return 12.0
    samples.sort(key=lambda item: item[0])
    total = sum(weight for _, weight in samples)
    cumulative = 0
    for size, weight in samples:
        cumulative += weight
        if cumulative >= total / 2:
            return size or 12.0
    return samples[-1][0] or 12.0


def _heading_level(font_size: float, body_size: float) -> int:
    """根据字号相对正文的倍率估算标题层级。"""
    if body_size <= 0:
        return 2
    ratio = font_size / body_size
    if ratio >= 2.0:
        return 1
    if ratio >= 1.6:
        return 2
    if ratio >= 1.3:
        return 3
    return 4


def _is_monospace(font_name: str) -> bool:
    """判断字体是否近似等宽/代码字体。"""
    lowered = font_name.lower()
    return any(hint in lowered for hint in _MONO_FONT_HINTS)


def _extract_outline(document: Any) -> list[str]:
    """读取 PDF 书签目录的前 20 条标题。"""
    try:
        toc = document.get_toc() or []
    except Exception:  # noqa: BLE001 - 目录损坏不影响正文解析
        return []
    titles = [str(entry[1]).strip() for entry in toc if len(entry) >= 2]
    return [title for title in titles if title][:20]


def _extract_main_title(
    raw_pages: list[dict[str, Any]], body_size: float
) -> str | None:
    """在首页上按版式启发式识别主标题。"""
    if not raw_pages:
        return None
    first_page = raw_pages[0]
    height = float(first_page.get("height") or 0.0)
    repeated_keys = _margin_keys(raw_pages[1:3])
    candidates = _title_candidates(first_page, body_size, height, repeated_keys)
    if not candidates:
        return None
    # 最大字号优先；同字号按更靠上、更靠左排序。
    candidates.sort(key=lambda item: (-item.font_size, item.bbox[1], item.bbox[0]))
    primary = candidates[0]
    merged = _merge_title_lines(primary, candidates[1:])
    normalized = normalize_text(merged)
    if not (2 <= len(normalized) <= MAX_TITLE_LENGTH):
        return None
    if not _CONTENT_PATTERN.search(normalized):
        return None
    return normalized


def _title_candidates(
    page: dict[str, Any],
    body_size: float,
    height: float,
    repeated_keys: set[str],
) -> list[_SpanStats]:
    """筛选首页中可能属于主标题的文本块。"""
    candidates: list[_SpanStats] = []
    threshold = body_size * 1.35
    for raw_block in page.get("blocks", []):
        if raw_block.get("type") != 0:
            continue
        stats = _block_stats(raw_block)
        if stats is None or stats.font_size < threshold:
            continue
        if len(stats.content) > MAX_TITLE_LENGTH:
            continue
        if not _CONTENT_PATTERN.search(stats.content):
            continue
        if height and (stats.bbox[1] < height * 0.06 or stats.bbox[3] > height * 0.94):
            continue
        if _PAGE_NUMBER_PATTERN.match(stats.content):
            continue
        if _DATE_PATTERN.match(stats.content) or _URL_PATTERN.match(stats.content):
            continue
        if _margin_key(stats.content) in repeated_keys:
            continue
        candidates.append(stats)
    return candidates


def _merge_title_lines(primary: _SpanStats, others: list[_SpanStats]) -> str:
    """合并相邻、同字号、同列的折行标题。"""
    parts = [primary.content]
    anchor = primary
    for candidate in others:
        if abs(candidate.font_size - primary.font_size) > 0.6:
            continue
        same_column = _horizontal_overlap(anchor.bbox, candidate.bbox)
        gap = candidate.bbox[1] - anchor.bbox[3]
        max_gap = max(primary.font_size * 1.8, 8.0)
        if same_column and 0 <= gap <= max_gap:
            parts.append(candidate.content)
            anchor = candidate
    return "".join(parts) if _contains_cjk(parts[0]) else " ".join(parts)


def _horizontal_overlap(
    first: tuple[float, float, float, float],
    second: tuple[float, float, float, float],
) -> bool:
    """判断两个文本块在水平方向是否有明显重叠。"""
    left = max(first[0], second[0])
    right = min(first[2], second[2])
    min_width = min(first[2] - first[0], second[2] - second[0]) or 1.0
    return (right - left) > min_width * 0.3


def _contains_cjk(text: str) -> bool:
    """判断文本是否以中日韩文字为主。"""
    return any(0x3400 <= ord(char) <= 0x9FFF for char in text)


def _margin_keys(pages: list[dict[str, Any]]) -> set[str]:
    """收集后续页面顶部/底部区域的重复页眉页脚归一化键。"""
    keys: set[str] = set()
    for page in pages:
        height = float(page.get("height") or 0.0)
        for raw_block in page.get("blocks", []):
            if raw_block.get("type") != 0:
                continue
            stats = _block_stats(raw_block)
            if stats is None or not height:
                continue
            in_margin = stats.bbox[1] < height * 0.06 or stats.bbox[3] > height * 0.94
            if in_margin:
                keys.add(_margin_key(stats.content))
    keys.discard("")
    return keys


def _margin_key(text: str) -> str:
    """去掉数字、空白与标点，用于页眉页脚重复判断。"""
    normalized = normalize_text(text).lower()
    return re.sub(r"[\W_]+", "", normalized, flags=re.UNICODE)
