"""模型配置用例：读取、合并更新与持久化。"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from klg_agent.core.config import EmbeddingSettings, LLMSettings, Settings, SettingsStore


@dataclass(frozen=True)
class EmbeddingConfigInput:
    """Embedding 配置更新参数。"""

    provider: str
    base_url: str
    model: str
    dimension: int
    api_key: str | None = None


@dataclass(frozen=True)
class LLMConfigInput:
    """LLM 配置更新参数。"""

    provider: str
    base_url: str
    model: str
    api_key: str | None = None


@dataclass(frozen=True)
class SettingsInput:
    """一次完整的模型配置更新。"""

    embedding: EmbeddingConfigInput
    llm: LLMConfigInput


class SettingsService:
    """协调配置读写，并保证并发保存不互相覆盖。"""

    def __init__(self, store: SettingsStore) -> None:
        """绑定底层配置存储。

        Args:
            store: 负责 YAML 读写的配置存储。
        """
        self._store = store
        self._lock = asyncio.Lock()

    def get(self) -> Settings:
        """返回当前配置快照。"""
        return self._store.get()

    async def update(self, payload: SettingsInput) -> Settings:
        """合并并保存配置。

        Args:
            payload: 各模型服务的更新字段；``api_key`` 为 None 时保留原密钥，
                传入空字符串则清空密钥。

        Returns:
            Settings: 保存后的最新配置。

        Raises:
            ConfigError: 配置校验失败或文件写入失败。
        """
        async with self._lock:
            current = self._store.get()

            embedding_values = current.embedding.model_dump()
            embedding_values.update(
                provider=payload.embedding.provider,
                base_url=payload.embedding.base_url,
                model=payload.embedding.model,
                dimension=payload.embedding.dimension,
            )
            if payload.embedding.api_key is not None:
                embedding_values["api_key"] = payload.embedding.api_key

            llm_values = current.llm.model_dump()
            llm_values.update(
                provider=payload.llm.provider,
                base_url=payload.llm.base_url,
                model=payload.llm.model,
            )
            if payload.llm.api_key is not None:
                llm_values["api_key"] = payload.llm.api_key

            updated = Settings(
                app=current.app,
                embedding=EmbeddingSettings.model_validate(embedding_values),
                llm=LLMSettings.model_validate(llm_values),
            )
            await asyncio.to_thread(self._store.save, updated)
            return self._store.get()
