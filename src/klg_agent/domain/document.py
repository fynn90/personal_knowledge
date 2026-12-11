"""文档领域模型：状态枚举、解析/清洗/分块结构与文档实体。

本模块保持纯 Python，不依赖数据库、解析器或任何 I/O 实现，供服务层与
适配器共同引用。
"""

from __future__ import annotations

import hashlib
import os
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

# 控制字符与零宽字符；清洗与指纹归一化共用。
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f​-‏‪-‮﻿]")
_WHITESPACE = re.compile(r"\s+")
_ILLEGAL_FILENAME_CHARS = re.compile(r"[\x00-\x1f\x7f/\\]")


class DocumentStatus(StrEnum):
    """文档记录（同时代表导入任务）状态。"""

    PROCESSING = "processing"
    PENDING_CONFIRMATION = "pending_confirmation"
    FAILED = "failed"
    COMPLETED = "completed"
    DELETING = "deleting"
    DELETE_FAILED = "delete_failed"
    # 内部瞬态状态：正文指纹命中的短期墓碑，不进入列表。
    DUPLICATE = "duplicate"


class ImportStep(StrEnum):
    """导入流程步骤，顺序与前端步骤列表一致。"""

    PARSING = "parsing"
    CLEANING = "cleaning"
    DUPLICATE_CHECK = "duplicate_check"
    CHUNKING = "chunking"
    EMBEDDING = "embedding"
    STORING = "storing"


class StepStatus(StrEnum):
    """单个导入步骤的状态。"""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class TitleSource(StrEnum):
    """文档名称来源。"""

    MAIN_TITLE = "main_title"
    FILENAME = "filename"
    UNNAMED = "unnamed"
    USER = "user"


class SimilarityCheckStatus(StrEnum):
    """Agent 相似检测结果状态；失败不阻塞导入。"""

    NOT_CHECKED = "not_checked"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


def utcnow() -> datetime:
    """返回带 UTC 时区的当前时间。"""
    return datetime.now(UTC)


def normalize_text(value: str) -> str:
    """清洗文本中的控制字符、零宽字符并折叠空白。"""
    normalized = unicodedata.normalize("NFKC", value)
    normalized = _CONTROL_CHARS.sub("", normalized)
    return _WHITESPACE.sub(" ", normalized).strip()


def fingerprint_text(value: str) -> str:
    """计算清洗后正文的 SHA-256 指纹（保留大小写与中英文差异）。"""
    normalized = normalize_text(value)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def fallback_document_name(original_filename: str) -> tuple[str, TitleSource]:
    """按原始文件名生成回退名称。

    Args:
        original_filename: 客户端上传的原始文件名。

    Returns:
        tuple[str, TitleSource]: 去除扩展名并截断后的名称及名称来源；
            文件名不可用时返回“未命名文档”。
    """
    stem = os.path.splitext(original_filename)[0]
    cleaned = normalize_text(_ILLEGAL_FILENAME_CHARS.sub("", stem))
    if not cleaned:
        return "未命名文档", TitleSource.UNNAMED
    return cleaned[:120], TitleSource.FILENAME


def build_collection_name(config: ServiceConfig) -> str:
    """根据 Embedding 服务配置生成隔离的向量集合名称。

    同一 Base URL、模型和维度共用一个集合，不同向量空间互不混用。
    """
    seed = f"{config.base_url}|{config.model}|{config.dimension}"
    digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:10]
    dimension = config.dimension or 0
    return f"klg_chunks_{digest}_{dimension}"


@dataclass(frozen=True)
class ParsedBlock:
    """PDF 解析后的文本块，保留页码、版式与章节信息。"""

    content: str
    page_number: int
    section_title: str | None
    section_level: int | None
    block_type: Literal["paragraph", "heading", "code", "table"]
    order: int
    bbox: tuple[float, float, float, float] | None = None
    font_size: float | None = None
    font_name: str | None = None


@dataclass(frozen=True)
class ParsedPage:
    """单页解析结果。"""

    page_number: int
    width: float
    height: float
    blocks: list[ParsedBlock]


@dataclass(frozen=True)
class ParsedDocument:
    """解析器输出的完整文档结构。"""

    page_count: int
    pages: list[ParsedPage]
    plain_text: str
    outline: list[str]
    title: str | None
    title_source: TitleSource


@dataclass(frozen=True)
class CleanedDocument:
    """清洗后的文档结构。"""

    pages: list[ParsedPage]
    plain_text: str
    character_count: int
    outline: list[str]


@dataclass(frozen=True)
class Chunk:
    """用于 Embedding 与后续检索的分块。

    ``content`` 保留原文用于展示/引用；``embedding_text`` 仅用于
    Embedding 请求，包含文档名、章节路径与页码上下文前缀。
    """

    id: str
    index: int
    content: str
    embedding_text: str
    embedding_text_hash: str
    page_start: int
    page_end: int
    section_title: str | None
    section_path: list[str]
    token_count: int
    content_hash: str


@dataclass
class Document:
    """文档记录实体；同时承载导入任务的持久化状态。"""

    id: str
    name: str
    original_filename: str
    file_path: str
    file_size: int
    file_fingerprint: str
    status: DocumentStatus
    title_source: TitleSource = TitleSource.FILENAME
    text_fingerprint: str | None = None
    page_count: int | None = None
    character_count: int | None = None
    chunk_count: int | None = None
    current_step: ImportStep | None = None
    step_status: StepStatus | None = None
    progress_done: int | None = None
    progress_total: int | None = None
    error_code: str | None = None
    error_message: str | None = None
    failed_step: ImportStep | None = None
    retryable: bool | None = None
    duplicate_of_id: str | None = None
    similar_document_ids: list[str] = field(default_factory=list)
    similarity_reason: str | None = None
    similarity_check_status: str | None = None
    similarity_check_note: str | None = None
    embedding_model: str | None = None
    embedding_dimension: int | None = None
    collection_name: str | None = None
    index_version: str | None = None
    chunk_size: int | None = None
    chunk_overlap: int | None = None
    summary_excerpt: str | None = None
    name_confirmed_at: datetime | None = None
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
    completed_at: datetime | None = None


@dataclass(frozen=True)
class ServiceConfig:
    """Embedding / LLM 服务连接参数的内存快照。"""

    provider: str
    base_url: str
    model: str
    api_key: str
    dimension: int | None = None
    protocol: str = "openai_compatible"
    api_version: str = ""


@dataclass(frozen=True)
class ModelConfigSnapshot:
    """一次导入任务使用的模型配置；LLM 缺失时相似检测跳过。"""

    embedding: ServiceConfig
    llm: ServiceConfig | None


@dataclass(frozen=True)
class SavedFile:
    """上传文件落盘结果。"""

    path: str
    size: int
    sha256: str
    original_filename: str


@dataclass(frozen=True)
class ExtractedArtifact:
    """解析/清洗/分块产物的持久化结构，用于重试复用。"""

    parser_version: str
    chunker_version: str
    file_fingerprint: str
    page_count: int
    character_count: int
    cleaned_text: str
    title: str | None
    title_source: TitleSource
    pages: list[ParsedPage]
    chunks: list[Chunk]
    summary_excerpt: str
    outline: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class EmbeddingCacheEntry:
    """单条 Embedding 缓存记录。"""

    chunk_id: str
    embedding_text_hash: str
    vector: list[float]


@dataclass(frozen=True)
class VectorPoint:
    """写入向量库的单条数据。"""

    id: str
    vector: list[float]
    payload: dict[str, Any]
