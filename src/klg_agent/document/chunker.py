"""结构感知递归分块：标题/段落/句子决定边界，Token 只做长度预算。

每个分块同时保留 ``content``（原文）与 ``embedding_text``（文档名、章节
路径、页码上下文前缀），并生成确定性 ID 与内容哈希，供引用定位与重试复用。
"""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass

from klg_agent.core.limits import CHUNK_OVERLAP_TOKENS, CHUNK_SIZE_TOKENS
from klg_agent.document.token_counter import TokenCounter
from klg_agent.domain.document import (
    Chunk,
    CleanedDocument,
    ParsedBlock,
    normalize_text,
)

_SENTENCE_SPLIT = re.compile(r"(?<=[。！？；!?])\s*|(?<=\.)\s+(?=[A-Z0-9])")
_JOIN_WITHOUT_SPACE = set("。！？；，、：!?;,:")


@dataclass
class _Segment:
    """分块装配的最小文本单元。"""

    text: str
    page: int
    separator: str = "\n\n"
    is_heading: bool = False


@dataclass
class _ChunkState:
    """当前正在装配的分块状态。"""

    segments: list[_Segment]
    path: list[str]
    tokens: int
    has_body: bool


class StructureChunker:
    """按结构边界装配分块，并保留章节路径与页码。"""

    def __init__(
        self,
        token_counter: TokenCounter,
        chunk_size: int = CHUNK_SIZE_TOKENS,
        chunk_overlap: int = CHUNK_OVERLAP_TOKENS,
    ) -> None:
        """设置 Token 预算与重叠大小。

        Args:
            token_counter: Token 计数器。
            chunk_size: 单个分块的 Token 上限。
            chunk_overlap: 相邻分块的重叠 Token 上限。
        """
        self._counter = token_counter
        self._chunk_size = chunk_size
        self._chunk_overlap = chunk_overlap

    def chunk(
        self, cleaned: CleanedDocument, document_name: str, document_id: str
    ) -> list[Chunk]:
        """把清洗后的文档切分为分块。

        Args:
            cleaned: 清洗后的文档。
            document_name: 用于 Embedding 上下文前缀的最终文档名。
            document_id: 服务端文档 ID，用于生成确定性分块 ID。

        Returns:
            list[Chunk]: 按原文顺序排列的分块。
        """
        chunks: list[Chunk] = []
        state = _ChunkState(segments=[], path=[], tokens=0, has_body=False)
        heading_stack: list[tuple[int, str]] = []

        for block in _iter_blocks(cleaned):
            if block.block_type == "heading":
                if state.has_body and state.segments:
                    self._flush(state, chunks, document_name, document_id, overlap=False)
                    state = _ChunkState(segments=[], path=[], tokens=0, has_body=False)
                level = block.section_level or 1
                heading_stack = [item for item in heading_stack if item[0] < level]
                heading_stack.append((level, block.content))
                state.path = [title for _, title in heading_stack]
                self._append_segment(
                    state,
                    _Segment(block.content, block.page_number, "\n\n", is_heading=True),
                    force=True,
                )
                continue

            for segment in _split_block(block, self._counter, self._chunk_size):
                force = not state.has_body
                self._append_segment(state, segment, force=force, chunks=chunks,
                                     document_name=document_name, document_id=document_id)
                if state.segments:
                    state.has_body = True

        if state.segments:
            self._flush(state, chunks, document_name, document_id, overlap=False)
        return chunks

    def _append_segment(
        self,
        state: _ChunkState,
        segment: _Segment,
        *,
        force: bool = False,
        chunks: list[Chunk] | None = None,
        document_name: str = "",
        document_id: str = "",
    ) -> None:
        """把文本单元加入当前分块；超预算时先落块并带出重叠。"""
        tokens = self._counter.count(segment.text)
        can_overflow = not state.segments or (not state.has_body and force)
        if (
            state.segments
            and not can_overflow
            and state.tokens + tokens > self._chunk_size
        ):
            # 注意不能写 `chunks or []`：空列表为假会丢弃已生成的分块。
            target = chunks if chunks is not None else []
            tail = self._flush(
                state, target, document_name, document_id, overlap=True
            )
            state.segments = tail
            state.tokens = sum(self._counter.count(item.text) for item in tail)
            state.has_body = bool(tail)
        state.segments.append(segment)
        state.tokens += tokens

    def _flush(
        self,
        state: _ChunkState,
        chunks: list[Chunk],
        document_name: str,
        document_id: str,
        *,
        overlap: bool,
    ) -> list[_Segment]:
        """生成当前分块并返回给下一分块使用的重叠单元。"""
        if not state.segments:
            return []
        content = _join_segments(state.segments)
        if content.strip():
            index = len(chunks)
            chunks.append(self._build_chunk(state, content, index, document_name, document_id))
        tail = self._overlap_tail(state) if overlap else []
        state.segments = []
        state.tokens = 0
        state.has_body = False
        return tail

    def _overlap_tail(self, state: _ChunkState) -> list[_Segment]:
        """从当前分块末尾取完整句子，不超过重叠预算。"""
        if self._chunk_overlap <= 0:
            return []
        # 标题不参与重叠，避免下一分块重复章节标题。
        body = [
            item for item in state.segments if item.text and not item.is_heading
        ]
        if len(body) <= 1:
            return []
        tail: list[_Segment] = []
        total = 0
        for segment in reversed(body[1:]):
            tokens = self._counter.count(segment.text)
            if total + tokens > self._chunk_overlap:
                break
            tail.insert(0, segment)
            total += tokens
        if tail:
            tail[0].separator = "\n\n"
        return tail

    def _build_chunk(
        self,
        state: _ChunkState,
        content: str,
        index: int,
        document_name: str,
        document_id: str,
    ) -> Chunk:
        """构造带上下文前缀、确定性 ID 与哈希的分块。"""
        page_start = min(segment.page for segment in state.segments)
        page_end = max(segment.page for segment in state.segments)
        path = list(state.path)
        section = path[-1] if path else None
        embedding_text = _embedding_text(
            document_name, path, page_start, page_end, content
        )
        return Chunk(
            id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"klg:{document_id}:{index}")),
            index=index,
            content=content,
            embedding_text=embedding_text,
            embedding_text_hash=hashlib.sha256(embedding_text.encode("utf-8")).hexdigest(),
            page_start=page_start,
            page_end=page_end,
            section_title=section,
            section_path=path,
            token_count=self._counter.count(content),
            content_hash=hashlib.sha256(
                normalize_text(content).encode("utf-8")
            ).hexdigest(),
        )


def _iter_blocks(cleaned: CleanedDocument) -> list[ParsedBlock]:
    """按页码与原始顺序展平文本块。"""
    blocks = [block for page in cleaned.pages for block in page.blocks]
    return sorted(blocks, key=lambda block: (block.page_number, block.order))


def _split_block(
    block: ParsedBlock, counter: TokenCounter, budget: int
) -> list[_Segment]:
    """按块类型拆分：段落切句，代码/表格按行。"""
    text = block.content.strip()
    if not text:
        return []
    if block.block_type in {"code", "table"}:
        return _split_by_lines(text, block.page_number)
    if counter.count(text) <= budget:
        return [_Segment(text, block.page_number, "\n\n")]
    return _split_paragraph(text, block.page_number, counter, budget)


def _split_by_lines(text: str, page: int) -> list[_Segment]:
    """把代码/表格按行拆成单元，保留换行符。"""
    segments: list[_Segment] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        separator = "\n\n" if not segments else "\n"
        segments.append(_Segment(line, page, separator))
    return segments


def _split_paragraph(
    text: str, page: int, counter: TokenCounter, budget: int
) -> list[_Segment]:
    """把超长段落按句子装入预算，单句超长时硬切。"""
    sentences = [item.strip() for item in _SENTENCE_SPLIT.split(text) if item and item.strip()]
    if not sentences:
        sentences = [text]
    segments: list[_Segment] = []
    buffer = ""
    for sentence in sentences:
        candidate = _join_sentences(buffer, sentence)
        if buffer and counter.count(candidate) > budget:
            segments.append(_Segment(buffer, page, _segment_separator(segments)))
            buffer = ""
            candidate = sentence
        if counter.count(candidate) > budget:
            if buffer:
                segments.append(_Segment(buffer, page, _segment_separator(segments)))
                buffer = ""
            parts = _hard_split(sentence, counter, budget)
            for index, part in enumerate(parts):
                # 硬切是同一句的连续子串，除首段外无需额外连接符。
                separator = _segment_separator(segments) if index == 0 else ""
                segments.append(_Segment(part, page, separator))
            continue
        buffer = candidate
    if buffer:
        segments.append(_Segment(buffer, page, _segment_separator(segments)))
    return segments


def _segment_separator(segments: list[_Segment]) -> str:
    """段落内子单元连接符：中文紧接，英文保留一个空格。"""
    if not segments:
        return "\n\n"
    return _separator_between(segments[-1].text)


def _separator_between(previous: str) -> str:
    """根据前一段结尾决定连接符。"""
    if previous and (previous[-1] in _JOIN_WITHOUT_SPACE or _contains_cjk(previous[-1])):
        return ""
    return " "


def _join_sentences(first: str, second: str) -> str:
    """拼接两个句子；中文句末标点后不加空格。"""
    if not first:
        return second
    if first[-1] in _JOIN_WITHOUT_SPACE or _contains_cjk(first[-1]):
        return f"{first}{second}"
    return f"{first} {second}"


def _hard_split(text: str, counter: TokenCounter, budget: int) -> list[str]:
    """按 Token 预算对超长单句做二分硬切。"""
    parts: list[str] = []
    remaining = text
    while remaining:
        if counter.count(remaining) <= budget:
            parts.append(remaining)
            break
        low, high = 1, len(remaining)
        while low < high:
            mid = (low + high + 1) // 2
            if counter.count(remaining[:mid]) <= budget:
                low = mid
            else:
                high = mid - 1
        parts.append(remaining[:low])
        remaining = remaining[low:]
    return parts


def _contains_cjk(char: str) -> bool:
    """判断字符是否为中日韩文字。"""
    return 0x3400 <= ord(char) <= 0x9FFF


def _join_segments(segments: list[_Segment]) -> str:
    """按各单元的连接符拼回分块原文。"""
    if not segments:
        return ""
    parts = [segments[0].text]
    for segment in segments[1:]:
        parts.append(segment.separator + segment.text)
    return "".join(parts)


def _embedding_text(
    document_name: str,
    section_path: list[str],
    page_start: int,
    page_end: int,
    content: str,
) -> str:
    """生成仅用于 Embedding 的确定性上下文前缀。"""
    section = " > ".join(section_path) if section_path else "正文"
    return (
        f"文档：{document_name}\n"
        f"章节：{section}\n"
        f"页码：{page_start}-{page_end}\n\n"
        f"{content}"
    )
