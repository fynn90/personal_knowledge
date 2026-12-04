"""测试夹具：临时数据目录与 FastAPI 测试客户端。"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from klg_agent.api.app import create_app
from klg_agent.container import build_container
from klg_agent.core.paths import AppPaths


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
