"""模型调用失败的统一分类。

适配器只抛这一种可预期异常；导入链路负责映射为 ImportFailure，
连通测试负责映射为 ConnectivityOutcome。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ModelFailureCategory(StrEnum):
    """跨协议统一的失败分类。"""

    AUTH = "auth"
    MODEL_NOT_FOUND = "model_not_found"
    DIMENSION_MISMATCH = "dimension_mismatch"
    RATE_LIMITED = "rate_limited"
    SERVER_ERROR = "server_error"
    PATH_OR_ROUTE = "path_or_route"
    TIMEOUT = "timeout"
    INVALID_RESPONSE = "invalid_response"
    UNREACHABLE = "unreachable"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ModelCallError(Exception):
    """一次模型调用失败；detail 已脱敏。

    Attributes:
        category: 统一的失败分类。
        detail: 脱敏后的服务商原始错误描述；无法安全提取时为 None。
        actual_dimension: 服务实际返回的向量维度（仅维度不一致时）。
        configured_dimension: 配置声明的向量维度（仅维度不一致时）。
    """

    category: ModelFailureCategory
    detail: str | None = None
    actual_dimension: int | None = None
    configured_dimension: int | None = None

    def __post_init__(self) -> None:
        """让 ``str(exception)`` 返回分类名，便于日志。"""
        object.__setattr__(self, "args", (self.category.value,))
