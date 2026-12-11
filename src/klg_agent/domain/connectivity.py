"""连通测试领域模型：服务类型、不可变测试目标与结构化结论。

本模块保持纯 Python，不依赖网络或配置存储。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal

from klg_agent.domain.model_failures import ModelFailureCategory
from klg_agent.domain.model_protocols import ModelProtocol

# 连通测试与导入共用同一套失败分类，避免两处口径漂移。
ConnectivityFailure = ModelFailureCategory


class ConnectivityServiceKind(StrEnum):
    """可测试的模型服务类型。"""

    EMBEDDING = "embedding"
    LLM = "llm"


@dataclass(frozen=True)
class ConnectivityTarget:
    """一次测试的不可变配置快照。"""

    service: ConnectivityServiceKind
    protocol: ModelProtocol
    provider: str
    base_url: str
    model: str
    # 密钥不参与 repr，避免被日志或错误信息意外打印。
    api_key: str = field(repr=False)
    api_version: str = ""
    dimension: int | None = None


@dataclass(frozen=True)
class ConnectivityOutcome:
    """一次连通测试的结论；失败时携带分类、维度与脱敏详情。"""

    status: Literal["success", "failure"]
    failure: ModelFailureCategory | None = None
    actual_dimension: int | None = None
    configured_dimension: int | None = None
    empty_content: bool = False
    error_detail: str | None = None

    @classmethod
    def ok(cls, *, empty_content: bool = False) -> ConnectivityOutcome:
        """构造成功结论。

        Args:
            empty_content: LLM 调用成功但未返回文本时置为 True。

        Returns:
            ConnectivityOutcome: 成功结论。
        """
        return cls(status="success", empty_content=empty_content)

    @classmethod
    def failed(
        cls,
        failure: ModelFailureCategory,
        *,
        error_detail: str | None = None,
        actual_dimension: int | None = None,
        configured_dimension: int | None = None,
    ) -> ConnectivityOutcome:
        """构造失败结论。

        Args:
            failure: 失败分类。
            error_detail: 已脱敏的服务商错误描述。
            actual_dimension: 服务实际返回维度。
            configured_dimension: 配置声明的维度。

        Returns:
            ConnectivityOutcome: 失败结论。
        """
        return cls(
            status="failure",
            failure=failure,
            actual_dimension=actual_dimension,
            configured_dimension=configured_dimension,
            error_detail=error_detail,
        )
