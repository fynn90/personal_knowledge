"""测试夹具：临时数据目录与 FastAPI 测试客户端。"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from klg_agent.api.app import create_app
from klg_agent.container import AppContainer, ContainerOverrides, build_container
from klg_agent.core.paths import AppPaths
from tests.support import (
    FakeEmbeddingProviderFactory,
    FakeSimilarityCheckerFactory,
    seed_settings,
)


@pytest.fixture()
def paths(tmp_path: Path) -> AppPaths:
    """创建隔离的临时数据目录。"""
    return AppPaths.resolve(tmp_path / "home")


@pytest.fixture()
def client(paths: AppPaths) -> Iterator[TestClient]:
    """带生命周期启动的 API 测试客户端。"""
    container = build_container(paths)
    app = create_app(container)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def document_client(
    paths: AppPaths,
) -> Iterator[
    tuple[
        TestClient,
        AppContainer,
        FakeEmbeddingProviderFactory,
        FakeSimilarityCheckerFactory,
    ]
]:
    """配置完整、使用确定性模型替身的文档 API 客户端。"""
    seed_settings(paths)
    embedding = FakeEmbeddingProviderFactory()
    similarity = FakeSimilarityCheckerFactory()
    container = build_container(
        paths,
        ContainerOverrides(
            embedding_provider_factory=embedding,
            similarity_checker_factory=similarity,
        ),
    )
    app = create_app(container)
    with TestClient(app) as test_client:
        yield test_client, container, embedding, similarity
