"""本地文件存储：原始 PDF、解析产物与 Embedding 缓存。

文件路径全部由服务端生成的 ``document_id`` 决定，不接受客户端文件名拼路径；
写入后统一收紧为仅当前用户可读写。
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from klg_agent.core.errors import (
    EmptyFileError,
    FileTooLargeError,
    FileWriteFailedError,
    UnsupportedFileTypeError,
)
from klg_agent.core.paths import AppPaths
from klg_agent.core.security import ensure_within
from klg_agent.domain.document import (
    Chunk,
    EmbeddingCacheEntry,
    ExtractedArtifact,
    ParsedBlock,
    ParsedPage,
    SavedFile,
    TitleSource,
)
from klg_agent.ports.document import UploadSource

_READ_CHUNK_SIZE = 1024 * 1024
_PDF_MAGIC = b"%PDF-"


class LocalFileStorage:
    """基于本地数据目录的文件存储适配器。"""

    def __init__(self, paths: AppPaths) -> None:
        """绑定数据目录。

        Args:
            paths: 应用路径集合。
        """
        self._paths = paths

    def original_path(self, document_id: str) -> Path:
        """返回原始文件的绝对路径。"""
        candidate = self._paths.documents_dir / document_id / "original.pdf"
        return ensure_within(self._paths.data_dir, candidate)

    def relative_original_path(self, document_id: str) -> str:
        """返回原始文件相对 ``data_dir`` 的路径，用于持久化。"""
        return str(self.original_path(document_id).relative_to(self._paths.data_dir))

    async def save_upload(
        self, source: UploadSource, document_id: str, max_bytes: int
    ) -> SavedFile:
        """流式保存上传文件并计算 SHA-256。

        Args:
            source: 上传数据源，结构上兼容 FastAPI ``UploadFile``。
            document_id: 服务端生成的文档 ID。
            max_bytes: 允许的最大字节数。

        Returns:
            SavedFile: 保存结果，含大小与文件指纹。

        Raises:
            UnsupportedFileTypeError: 扩展名或文件头不是 PDF。
            EmptyFileError: 文件为 0 字节。
            FileTooLargeError: 文件超过大小上限。
            FileWriteFailedError: 本地写入失败。
        """
        filename = source.filename or ""
        if not filename.lower().endswith(".pdf"):
            raise UnsupportedFileTypeError(filename)

        destination = self.original_path(document_id)
        try:
            fd, tmp_name = tempfile.mkstemp(
                prefix="upload-", suffix=".pdf", dir=self._paths.tmp_dir
            )
        except OSError as exc:
            raise FileWriteFailedError() from exc
        tmp_path = Path(tmp_name)
        hasher = hashlib.sha256()
        size = 0
        magic_checked = False
        try:
            with os.fdopen(fd, "wb") as handle:
                while True:
                    chunk = await source.read(_READ_CHUNK_SIZE)
                    if not chunk:
                        break
                    if not magic_checked:
                        if not chunk.startswith(_PDF_MAGIC):
                            raise UnsupportedFileTypeError(filename)
                        magic_checked = True
                    size += len(chunk)
                    if size > max_bytes:
                        raise FileTooLargeError(max_bytes)
                    hasher.update(chunk)
                    handle.write(chunk)
                handle.flush()
                os.fsync(handle.fileno())
            if size == 0:
                raise EmptyFileError()
            # 校验通过后才创建目标目录，避免非法上传留下空文档目录。
            destination.parent.mkdir(parents=True, exist_ok=True)
            with contextlib.suppress(OSError):
                destination.parent.chmod(0o700)
            os.chmod(tmp_path, 0o600)
            os.replace(tmp_path, destination)
        except (UnsupportedFileTypeError, EmptyFileError, FileTooLargeError):
            tmp_path.unlink(missing_ok=True)
            raise
        except OSError as exc:
            tmp_path.unlink(missing_ok=True)
            raise FileWriteFailedError() from exc

        return SavedFile(
            path=self.relative_original_path(document_id),
            size=size,
            sha256=hasher.hexdigest(),
            original_filename=filename,
        )

    def reassign_original(self, source_id: str, target_id: str) -> str:
        """把新上传的文件移动到复用记录的目录，返回相对路径。

        Args:
            source_id: 本次上传创建的临时文档 ID。
            target_id: 被复用失败记录的文档 ID。

        Returns:
            str: 复用记录新的相对原始文件路径。
        """
        source = self.original_path(source_id)
        target = self.original_path(target_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.replace(source, target)
            os.chmod(target, 0o600)
            source.parent.rmdir()
        except OSError as exc:
            raise FileWriteFailedError() from exc
        return self.relative_original_path(target_id)

    def delete_document_files(self, document_id: str) -> None:
        """删除原始文件目录与解析/缓存产物。

        Raises:
            OSError: 文件被占用或权限不足时向上抛出，由服务层转为删除失败。
        """
        document_dir = ensure_within(
            self._paths.data_dir, self._paths.documents_dir / document_id
        )
        if document_dir.exists():
            shutil.rmtree(document_dir)
        self.delete_extracted(document_id)
        self.delete_embedding_cache(document_id)

    def write_extracted(self, document_id: str, payload: ExtractedArtifact) -> None:
        """原子写入解析/清洗/分块产物。"""
        target = self._extracted_path(document_id)
        self._paths.extracted_dir.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{document_id}-", suffix=".json", dir=self._paths.extracted_dir
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(_artifact_to_dict(payload), handle, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(tmp_path, 0o600)
            os.replace(tmp_path, target)
        except OSError as exc:
            tmp_path.unlink(missing_ok=True)
            raise FileWriteFailedError() from exc

    def read_extracted(self, document_id: str) -> ExtractedArtifact | None:
        """读取解析产物；文件不存在或损坏时返回 None。"""
        target = self._extracted_path(document_id)
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
            return _artifact_from_dict(raw)
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def delete_extracted(self, document_id: str) -> None:
        """删除解析产物文件。"""
        self._extracted_path(document_id).unlink(missing_ok=True)

    def append_embedding_cache(
        self,
        document_id: str,
        entries: Sequence[EmbeddingCacheEntry],
        *,
        model: str,
        dimension: int,
    ) -> None:
        """追加写入 Embedding 缓存；新文件先写模型与维度头。"""
        target = self._embedding_cache_path(document_id)
        self._paths.extracted_dir.mkdir(parents=True, exist_ok=True)
        is_new = not target.exists()
        try:
            with target.open("a", encoding="utf-8") as handle:
                if is_new:
                    header = {"model": model, "dimension": dimension}
                    handle.write(json.dumps(header, ensure_ascii=False) + "\n")
                    with contextlib.suppress(OSError):
                        target.chmod(0o600)
                for entry in entries:
                    line = {
                        "chunk_id": entry.chunk_id,
                        "embedding_text_hash": entry.embedding_text_hash,
                        "vector": entry.vector,
                    }
                    handle.write(json.dumps(line, ensure_ascii=False) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as exc:
            raise FileWriteFailedError() from exc

    def read_embedding_cache(
        self, document_id: str, model: str, dimension: int
    ) -> dict[str, tuple[str, list[float]]]:
        """读取匹配模型/维度的 Embedding 缓存，忽略损坏行。

        Returns:
            dict[str, tuple[str, list[float]]]: chunk_id 到
                (embedding_text_hash, vector) 的映射，调用方还需校验哈希。
        """
        target = self._embedding_cache_path(document_id)
        if not target.exists():
            return {}
        try:
            lines = target.read_text(encoding="utf-8").splitlines()
        except OSError:
            return {}
        if not lines:
            return {}
        try:
            header = json.loads(lines[0])
        except ValueError:
            return {}
        if header.get("model") != model or header.get("dimension") != dimension:
            return {}

        cache: dict[str, tuple[str, list[float]]] = {}
        for line in lines[1:]:
            try:
                item = json.loads(line)
                chunk_id = item["chunk_id"]
                text_hash = item["embedding_text_hash"]
                vector = item["vector"]
                if (
                    not isinstance(chunk_id, str)
                    or not isinstance(text_hash, str)
                    or len(vector) != dimension
                ):
                    continue
                cache[chunk_id] = (text_hash, [float(value) for value in vector])
            except (ValueError, KeyError, TypeError):
                continue
        return cache

    def delete_embedding_cache(self, document_id: str) -> None:
        """删除 Embedding 缓存文件。"""
        self._embedding_cache_path(document_id).unlink(missing_ok=True)

    def _extracted_path(self, document_id: str) -> Path:
        """解析产物路径。"""
        candidate = self._paths.extracted_dir / f"{document_id}.json"
        return ensure_within(self._paths.data_dir, candidate)

    def _embedding_cache_path(self, document_id: str) -> Path:
        """Embedding 缓存路径。"""
        candidate = self._paths.extracted_dir / f"{document_id}.embeddings.jsonl"
        return ensure_within(self._paths.data_dir, candidate)


def _block_to_dict(block: ParsedBlock) -> dict[str, Any]:
    """序列化单个文本块。"""
    return {
        "content": block.content,
        "page_number": block.page_number,
        "section_title": block.section_title,
        "section_level": block.section_level,
        "block_type": block.block_type,
        "order": block.order,
        "bbox": list(block.bbox) if block.bbox else None,
        "font_size": block.font_size,
        "font_name": block.font_name,
    }


def _block_from_dict(raw: dict[str, Any]) -> ParsedBlock:
    """反序列化单个文本块。"""
    bbox = raw.get("bbox")
    return ParsedBlock(
        content=raw["content"],
        page_number=raw["page_number"],
        section_title=raw.get("section_title"),
        section_level=raw.get("section_level"),
        block_type=raw.get("block_type", "paragraph"),
        order=raw.get("order", 0),
        bbox=tuple(bbox) if bbox else None,
        font_size=raw.get("font_size"),
        font_name=raw.get("font_name"),
    )


def _page_to_dict(page: ParsedPage) -> dict[str, Any]:
    """序列化单页。"""
    return {
        "page_number": page.page_number,
        "width": page.width,
        "height": page.height,
        "blocks": [_block_to_dict(block) for block in page.blocks],
    }


def _page_from_dict(raw: dict[str, Any]) -> ParsedPage:
    """反序列化单页。"""
    return ParsedPage(
        page_number=raw["page_number"],
        width=raw["width"],
        height=raw["height"],
        blocks=[_block_from_dict(block) for block in raw.get("blocks", [])],
    )


def _chunk_to_dict(chunk: Chunk) -> dict[str, Any]:
    """序列化分块。"""
    return {
        "id": chunk.id,
        "index": chunk.index,
        "content": chunk.content,
        "embedding_text": chunk.embedding_text,
        "embedding_text_hash": chunk.embedding_text_hash,
        "page_start": chunk.page_start,
        "page_end": chunk.page_end,
        "section_title": chunk.section_title,
        "section_path": chunk.section_path,
        "token_count": chunk.token_count,
        "content_hash": chunk.content_hash,
    }


def _chunk_from_dict(raw: dict[str, Any]) -> Chunk:
    """反序列化分块。"""
    return Chunk(
        id=raw["id"],
        index=raw["index"],
        content=raw["content"],
        embedding_text=raw["embedding_text"],
        embedding_text_hash=raw["embedding_text_hash"],
        page_start=raw["page_start"],
        page_end=raw["page_end"],
        section_title=raw.get("section_title"),
        section_path=list(raw.get("section_path", [])),
        token_count=raw["token_count"],
        content_hash=raw["content_hash"],
    )


def _artifact_to_dict(artifact: ExtractedArtifact) -> dict[str, Any]:
    """序列化完整解析产物。"""
    return {
        "parser_version": artifact.parser_version,
        "chunker_version": artifact.chunker_version,
        "file_fingerprint": artifact.file_fingerprint,
        "page_count": artifact.page_count,
        "character_count": artifact.character_count,
        "cleaned_text": artifact.cleaned_text,
        "title": artifact.title,
        "title_source": artifact.title_source.value,
        "pages": [_page_to_dict(page) for page in artifact.pages],
        "chunks": [_chunk_to_dict(chunk) for chunk in artifact.chunks],
        "summary_excerpt": artifact.summary_excerpt,
        "outline": list(artifact.outline),
    }


def _artifact_from_dict(raw: dict[str, Any]) -> ExtractedArtifact:
    """反序列化完整解析产物。"""
    return ExtractedArtifact(
        parser_version=raw["parser_version"],
        chunker_version=raw["chunker_version"],
        file_fingerprint=raw["file_fingerprint"],
        page_count=raw["page_count"],
        character_count=raw["character_count"],
        cleaned_text=raw["cleaned_text"],
        title=raw.get("title"),
        title_source=TitleSource(raw.get("title_source", "unnamed")),
        pages=[_page_from_dict(page) for page in raw.get("pages", [])],
        chunks=[_chunk_from_dict(chunk) for chunk in raw.get("chunks", [])],
        summary_excerpt=raw.get("summary_excerpt", ""),
        outline=list(raw.get("outline", [])),
    )
