"""重复检测编排：文件指纹、正文指纹与 Agent 相似检测。"""

from __future__ import annotations

import logging
from collections.abc import Sequence

from klg_agent.core.limits import SIMILARITY_CANDIDATE_LIMIT
from klg_agent.domain.document import (
    Document,
    DocumentStatus,
    ModelConfigSnapshot,
    SimilarityCheckStatus,
)
from klg_agent.domain.importing import SimilarityDocument, SimilarityResult
from klg_agent.ports.document import DocumentRepository, SimilarityCheckerFactory

logger = logging.getLogger(__name__)

_SKIPPED_NOTE = "未配置 LLM，本次仅按内容指纹查重。"


class DuplicateService:
    """聚合仓储查询与相似检测，向服务层提供统一判断入口。"""

    def __init__(
        self,
        repository: DocumentRepository,
        similarity_factory: SimilarityCheckerFactory,
    ) -> None:
        """绑定仓储与相似检测工厂。

        Args:
            repository: 文档仓储。
            similarity_factory: 按 LLM 配置创建检测器。
        """
        self._repository = repository
        self._similarity_factory = similarity_factory

    async def find_file_record(self, fingerprint: str) -> Document | None:
        """按文件指纹查找可复用/需拦截的记录。

        优先级：已完成（拦截）→ 删除中（提示稍后）→ 失败（复用重试）。

        Args:
            fingerprint: 上传文件的 SHA-256。

        Returns:
            命中的文档记录；没有命中时返回 None。
        """
        records = await self._repository.find_by_file_fingerprint(fingerprint)
        priorities = (
            DocumentStatus.COMPLETED,
            DocumentStatus.DELETING,
            DocumentStatus.FAILED,
        )
        for status in priorities:
            for record in records:
                if record.status == status:
                    return record
        return None

    async def find_text_duplicate(self, fingerprint: str) -> Document | None:
        """按清洗后正文指纹查找已完成文档。"""
        return await self._repository.find_by_text_fingerprint(fingerprint)

    async def check_similarity(
        self,
        document: Document,
        outline: Sequence[str],
        excerpt: str,
        snapshot: ModelConfigSnapshot,
    ) -> SimilarityResult:
        """比较本次文档与已完成文档的标题、目录和摘要。

        Args:
            document: 本次文档实体。
            outline: 解析得到的目录标题。
            excerpt: 清洗后正文摘要片段。
            snapshot: 任务配置快照；LLM 为空时跳过检测。

        Returns:
            SimilarityResult: completed / failed / skipped 三种结果。
        """
        if snapshot.llm is None:
            return SimilarityResult(
                matches=[],
                status=SimilarityCheckStatus.SKIPPED.value,
                note=_SKIPPED_NOTE,
            )

        candidates = await self._repository.list_similarity_candidates(
            document.id, SIMILARITY_CANDIDATE_LIMIT
        )
        if not candidates:
            return SimilarityResult(
                matches=[], status=SimilarityCheckStatus.COMPLETED.value
            )

        new_document = SimilarityDocument(
            id=document.id,
            name=document.name,
            page_count=document.page_count,
            outline=list(outline)[:20],
            excerpt=excerpt[:1500],
        )
        candidate_documents = [
            SimilarityDocument(
                id=item.id,
                name=item.name,
                page_count=item.page_count,
                outline=[],
                excerpt=(item.summary_excerpt or "")[:300],
            )
            for item in candidates
        ]
        checker = self._similarity_factory.create(snapshot.llm)
        result = await checker.check(new_document, candidate_documents)
        logger.info(
            "相似检测完成 document_id=%s status=%s matches=%s",
            document.id,
            result.status,
            len(result.matches),
        )
        return result
