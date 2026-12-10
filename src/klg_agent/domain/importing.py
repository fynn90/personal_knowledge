"""导入错误、错误码定义与相似检测数据结构。

错误码同时决定失败步骤、可重试性与面向用户的默认文案；适配器可以直接
抛出 ``ImportFailure``，服务层统一持久化为失败状态。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from klg_agent.core.limits import MAX_PAGES
from klg_agent.domain.document import ImportStep


@dataclass(frozen=True)
class ImportFailure(Exception):
    """导入流程中的可预期失败。

    Attributes:
        code: 稳定错误码，见模块级 ``IMPORT_ERRORS``。
        message: 面向用户的可读说明，不包含密钥、路径或堆栈。
        step: 失败所在步骤；为空表示与具体步骤无关。
        retryable: 是否允许使用原始文件重试。
        details: 仅用于内部处理的补充信息（例如页数），不直接返回给前端。
    """

    code: str
    message: str
    step: ImportStep | None = None
    retryable: bool = True
    details: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """让 ``str(exception)`` 返回用户可读文案。"""
        object.__setattr__(self, "args", (self.message,))


@dataclass(frozen=True)
class ImportErrorDefinition:
    """错误码的默认步骤、可重试性与文案。"""

    message: str
    step: ImportStep | None
    retryable: bool


IMPORT_ERRORS: dict[str, ImportErrorDefinition] = {
    "PDF_ENCRYPTED": ImportErrorDefinition(
        "该 PDF 已加密，暂不支持导入密码保护的文档。请先解除密码保护后重新导入。",
        ImportStep.PARSING,
        False,
    ),
    "PDF_NO_TEXT": ImportErrorDefinition(
        "该 PDF 未包含可提取的文本，可能是扫描件；当前版本暂不支持 OCR。请选择包含文本的 PDF。",
        ImportStep.PARSING,
        False,
    ),
    "PDF_CORRUPT": ImportErrorDefinition(
        "文档解析失败，文件可能已损坏或格式不受支持。请重新选择文件。",
        ImportStep.PARSING,
        False,
    ),
    "PDF_EMPTY": ImportErrorDefinition(
        "文档没有可解析的页面，请选择其他文件。",
        ImportStep.PARSING,
        False,
    ),
    "PDF_TOO_MANY_PAGES": ImportErrorDefinition(
        f"文档超过 {MAX_PAGES} 页上限，请拆分后重新导入。",
        ImportStep.PARSING,
        False,
    ),
    "FILE_MISSING": ImportErrorDefinition(
        "原始文件已丢失，请重新选择文件导入。",
        ImportStep.PARSING,
        False,
    ),
    "FINGERPRINT_FAILED": ImportErrorDefinition(
        "文档重复检测失败，请重试。",
        ImportStep.DUPLICATE_CHECK,
        True,
    ),
    "EMBEDDING_AUTH": ImportErrorDefinition(
        "Embedding 服务鉴权失败，请检查 API Key 后重试。",
        ImportStep.EMBEDDING,
        True,
    ),
    "EMBEDDING_MODEL_NOT_FOUND": ImportErrorDefinition(
        "Embedding 模型不存在或无权访问，请检查模型名称。",
        ImportStep.EMBEDDING,
        True,
    ),
    "EMBEDDING_RATE_LIMITED": ImportErrorDefinition(
        "Embedding 服务请求过于频繁，请稍后重试。",
        ImportStep.EMBEDDING,
        True,
    ),
    "EMBEDDING_UNAVAILABLE": ImportErrorDefinition(
        "无法连接 Embedding 服务，请检查 Base URL 和网络。",
        ImportStep.EMBEDDING,
        True,
    ),
    "EMBEDDING_DIMENSION_MISMATCH": ImportErrorDefinition(
        "向量维度与配置不一致，请在配置中核对 Embedding 向量维度后重试。",
        ImportStep.EMBEDDING,
        True,
    ),
    "EMBEDDING_FAILED": ImportErrorDefinition(
        "向量化失败，请检查 Embedding 配置或网络后重试。",
        ImportStep.EMBEDDING,
        True,
    ),
    "VECTOR_STORE_UNAVAILABLE": ImportErrorDefinition(
        "向量存储暂不可用，请检查本地存储后重试。",
        ImportStep.STORING,
        True,
    ),
    "VECTOR_STORE_WRITE_FAILED": ImportErrorDefinition(
        "向量入库失败，请检查本地存储空间后重试。",
        ImportStep.STORING,
        True,
    ),
    "VECTOR_STORE_COUNT_MISMATCH": ImportErrorDefinition(
        "向量入库数量校验失败，请重试。",
        ImportStep.STORING,
        True,
    ),
    "STORAGE_FULL": ImportErrorDefinition(
        "本地存储空间不足，请清理空间后重试。",
        None,
        True,
    ),
    "SERVICE_INTERRUPTED": ImportErrorDefinition(
        "服务中断导致导入失败，请重试。",
        None,
        True,
    ),
    "UNKNOWN": ImportErrorDefinition(
        "导入失败，请稍后重试。",
        None,
        True,
    ),
}


def import_failure(
    code: str,
    *,
    message: str | None = None,
    step: ImportStep | None = None,
    retryable: bool | None = None,
    details: dict[str, Any] | None = None,
) -> ImportFailure:
    """按错误码构造 ``ImportFailure``，允许覆盖部分默认字段。

    Args:
        code: 错误码；未知错误码按 ``UNKNOWN`` 处理。
        message: 覆盖默认用户文案。
        step: 覆盖默认失败步骤。
        retryable: 覆盖默认可重试性。
        details: 内部补充信息，不直接返回给前端。

    Returns:
        ImportFailure: 可直接抛出的失败对象。
    """
    definition = IMPORT_ERRORS.get(code, IMPORT_ERRORS["UNKNOWN"])
    return ImportFailure(
        code=code if code in IMPORT_ERRORS else "UNKNOWN",
        message=message or definition.message,
        step=step if step is not None else definition.step,
        retryable=definition.retryable if retryable is None else retryable,
        details=details or {},
    )


@dataclass(frozen=True)
class SimilarityDocument:
    """发送给相似检测的文档摘要，不包含正文全文。"""

    id: str
    name: str
    page_count: int | None
    outline: list[str]
    excerpt: str


@dataclass(frozen=True)
class SimilarityMatch:
    """Agent 判定的一条疑似重复结果。"""

    document_id: str
    reason: str
    confidence: str


@dataclass(frozen=True)
class SimilarityResult:
    """相似检测整体结果；失败时也正常返回，由服务层降级处理。"""

    matches: list[SimilarityMatch]
    status: str
    note: str | None = None
