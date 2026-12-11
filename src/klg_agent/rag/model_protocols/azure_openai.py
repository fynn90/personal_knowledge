"""Azure OpenAI 协议实现。

与 OpenAI 兼容协议的差异：使用 ``azure_endpoint``、``api-version`` 与部署名，
模型配置中的 ``model`` 表示部署名而不是模型名。
"""

from __future__ import annotations

from typing import Any

from openai import AsyncAzureOpenAI

from klg_agent.core.limits import CONNECTIVITY_SDK_TIMEOUT_SECONDS
from klg_agent.rag.model_protocols.openai_compatible import OpenAICompatibleClient


class AzureOpenAIClient(OpenAICompatibleClient):
    """Azure OpenAI：Embedding 与对话都走 Azure 部署路径。"""

    # 部署是否支持 dimensions 取决于模型，统一发送并依赖 400 降级兜底。
    _send_dimensions_for_all_models = True

    def _create_client(self) -> Any:
        """创建 Azure SDK 客户端。"""
        return AsyncAzureOpenAI(
            azure_endpoint=self._config.base_url,
            api_key=self._config.api_key,
            api_version=self._config.api_version,
            azure_deployment=self._config.model,
            timeout=CONNECTIVITY_SDK_TIMEOUT_SECONDS,
            max_retries=0,
        )
