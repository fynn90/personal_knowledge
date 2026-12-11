"""统一业务异常与错误码。"""

from __future__ import annotations

from typing import Any


class KlgAgentError(Exception):
    """所有可预期业务异常的基类。"""

    code = "INTERNAL_ERROR"
    status_code = 500

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        """初始化业务异常。

        Args:
            message: 面向用户与日志的错误描述。
            details: 可选的结构化上下文，不得包含密钥等敏感信息。
        """
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ConfigError(KlgAgentError):
    """配置文件读取、校验或写入失败。"""

    code = "CONFIG_ERROR"
    status_code = 500


class ConfigIncompleteError(KlgAgentError):
    """模型配置不完整，拒绝保存。"""

    code = "CONFIG_INCOMPLETE"
    status_code = 422

    def __init__(self, missing: dict[str, list[str]]) -> None:
        """初始化配置不完整错误。

        Args:
            missing: 各模型服务缺失的字段，例如
                ``{"embedding": ["model", "api_key"]}``；不得包含密钥值。
        """
        super().__init__(
            "模型配置不完整，无法保存。",
            details={"missing": missing},
        )


class ConnectivityConfigIncompleteError(KlgAgentError):
    """连通测试缺少可用密钥或协议必需字段。

    Attributes:
        service: 缺失配置的服务标识，例如 ``embedding`` 或 ``llm``。
    """

    code = "CONFIG_INCOMPLETE"
    status_code = 422

    def __init__(self, service: str, missing: list[str]) -> None:
        """初始化连通测试配置不完整错误。

        Args:
            service: 服务标识，例如 ``embedding``。
            missing: 缺失字段列表，例如 ``["api_key"]``；不得包含密钥值。
        """
        super().__init__(
            "连通测试缺少必要配置，无法发起测试。",
            details={"missing": {service: missing}},
        )


class FeatureNotAvailableError(KlgAgentError):
    """骨架版本中占位功能抛出的错误。"""

    code = "NOT_IMPLEMENTED"
    status_code = 501

    def __init__(self, feature: str) -> None:
        """记录尚未开放的功能名称。

        Args:
            feature: 功能名称，例如“文档管理”。
        """
        super().__init__(f"{feature}将在后续版本提供。", details={"feature": feature})


class ImportConfigIncompleteError(KlgAgentError):
    """导入所需 Embedding 配置不完整。"""

    code = "CONFIG_INCOMPLETE"
    status_code = 422

    def __init__(self, missing: dict[str, list[str]]) -> None:
        """初始化导入配置不完整错误。

        Args:
            missing: 缺失字段映射；不得包含密钥值。
        """
        super().__init__(
            "导入文档需要先完成 Embedding 模型配置。",
            details={"missing": missing},
        )


class DocumentNotFoundError(KlgAgentError):
    """文档记录不存在。"""

    code = "DOCUMENT_NOT_FOUND"
    status_code = 404

    def __init__(self, document_id: str) -> None:
        """记录不存在的文档 ID。"""
        super().__init__("文档不存在，请刷新后重试。", details={"id": document_id})


class UnsupportedFileTypeError(KlgAgentError):
    """扩展名或文件内容不是 PDF。"""

    code = "UNSUPPORTED_FILE_TYPE"
    status_code = 400

    def __init__(self, filename: str) -> None:
        """记录被拒绝的文件名。

        Args:
            filename: 原始文件名；只用于错误详情，不参与路径拼接。
        """
        super().__init__(
            "文件格式不受支持，请选择有效的 PDF 文件。",
            details={"filename": filename},
        )


class EmptyFileError(KlgAgentError):
    """上传文件为 0 字节。"""

    code = "EMPTY_FILE"
    status_code = 400

    def __init__(self) -> None:
        """初始化空文件错误。"""
        super().__init__("文件内容为空，请选择其他文件。")


class FileTooLargeError(KlgAgentError):
    """上传文件超过大小上限。"""

    code = "FILE_TOO_LARGE"
    status_code = 413

    def __init__(self, max_bytes: int) -> None:
        """记录大小上限。

        Args:
            max_bytes: 服务端允许的最大字节数。
        """
        super().__init__(
            "文件超过 50MB，暂不支持导入。",
            details={"max_bytes": max_bytes},
        )


class DuplicateDocumentError(KlgAgentError):
    """文件指纹命中已完成文档。"""

    code = "DUPLICATE_DOCUMENT"
    status_code = 409

    def __init__(self, document: Any) -> None:
        """记录命中的已有文档；详情由 API 层序列化。

        Args:
            document: 命中的 ``Document`` 实体。
        """
        super().__init__(
            "该文档已导入过，无需重复导入。",
            details={"document_id": getattr(document, "id", None)},
        )
        self.document = document


class ActiveImportExistsError(KlgAgentError):
    """已有处理中或待确认的导入任务。"""

    code = "ACTIVE_IMPORT_EXISTS"
    status_code = 409

    def __init__(self, document: Any) -> None:
        """记录当前活动任务对应的文档。

        Args:
            document: 处理中或待确认的 ``Document`` 实体。
        """
        super().__init__(
            "已有导入任务正在进行，请先打开或取消该任务。",
            details={"document_id": getattr(document, "id", None)},
        )
        self.document = document


class DocumentStateInvalidError(KlgAgentError):
    """当前状态不允许执行该操作。"""

    code = "DOCUMENT_STATE_INVALID"
    status_code = 409

    def __init__(
        self,
        status: str,
        allowed: list[str],
        message: str = "任务状态已变化，请刷新后重试。",
    ) -> None:
        """记录当前状态与允许的状态。

        Args:
            status: 文档当前状态。
            allowed: 允许执行该操作的状态列表。
            message: 面向用户的说明。
        """
        super().__init__(
            message,
            details={"status": status, "allowed": allowed},
        )


class RetryNotAllowedError(KlgAgentError):
    """失败记录不可重试或原始文件缺失。"""

    code = "RETRY_NOT_ALLOWED"
    status_code = 409

    def __init__(self, error_code: str | None, retryable: bool | None) -> None:
        """记录原失败原因与可重试标记。

        Args:
            error_code: 原失败错误码。
            retryable: 原失败是否被标记为可重试。
        """
        message = (
            "原始文件已丢失，请重新选择文件导入。"
            if error_code == "FILE_MISSING"
            else "该失败记录不支持重试，请重新选择文件。"
        )
        super().__init__(
            message,
            details={"error_code": error_code, "retryable": retryable},
        )


class NameAlreadyConfirmedError(KlgAgentError):
    """文档名称已确认过，本期不允许再次修改。"""

    code = "NAME_ALREADY_CONFIRMED"
    status_code = 409

    def __init__(self, document_id: str) -> None:
        """记录已确认名称的文档 ID。"""
        super().__init__(
            "文档名称已确认，本期不支持再次修改。",
            details={"id": document_id},
        )


class DeleteFailedError(KlgAgentError):
    """删除清理失败，记录保留以便重试。"""

    code = "DELETE_FAILED"
    status_code = 500

    def __init__(self, document_id: str, message: str) -> None:
        """记录删除失败的文档与脱敏原因。

        Args:
            document_id: 删除失败的文档 ID。
            message: 面向用户的原因说明，不包含内部路径。
        """
        super().__init__(
            "删除失败，请重试。",
            details={"id": document_id, "message": message},
        )


class FileWriteFailedError(KlgAgentError):
    """上传文件写入本地失败。"""

    code = "FILE_WRITE_FAILED"
    status_code = 500

    def __init__(self) -> None:
        """初始化文件写入失败错误。"""
        super().__init__("文件保存失败，请检查本地存储空间后重试。")
