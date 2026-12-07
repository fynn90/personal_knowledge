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
