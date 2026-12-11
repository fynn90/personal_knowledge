"""模型配置读写路由。"""

from __future__ import annotations

from fastapi import APIRouter

from klg_agent.api.dependencies import ContainerDep
from klg_agent.api.schemas.settings import (
    ConnectivityTestRequest,
    ConnectivityTestView,
    SettingsUpdateRequest,
    SettingsView,
    to_connectivity_view,
    to_settings_view,
)

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=SettingsView)
async def read_settings(container: ContainerDep) -> SettingsView:
    """读取脱敏后的模型配置。

    Args:
        container: 应用组合根。

    Returns:
        SettingsView: 不包含 API Key 的配置视图。
    """
    return to_settings_view(container.settings_service.get())


@router.put("", response_model=SettingsView)
async def update_settings(
    payload: SettingsUpdateRequest,
    container: ContainerDep,
) -> SettingsView:
    """保存 Embedding 与 LLM 配置。

    Args:
        payload: 两个模型服务的配置；API Key 省略表示保持原值。
        container: 应用组合根。

    Returns:
        SettingsView: 保存后的脱敏配置。

    Raises:
        ConfigIncompleteError: 合并后的配置缺少必需字段，拒绝保存。
        ConfigError: 配置校验或写入失败。
    """
    settings = await container.settings_service.update(payload.to_input())
    return to_settings_view(settings)


@router.post("/connectivity-test", response_model=ConnectivityTestView)
async def test_connectivity(
    payload: ConnectivityTestRequest,
    container: ContainerDep,
) -> ConnectivityTestView:
    """按当前表单值测试一次模型服务连通性，不保存配置。

    Args:
        payload: 当前步骤的表单值；API Key 省略时使用已保存密钥。
        container: 应用组合根。

    Returns:
        ConnectivityTestView: 结构化测试结论；失败结论同样返回 200。

    Raises:
        ConnectivityConfigIncompleteError: 缺少可用密钥或协议必需字段。
    """
    outcome = await container.connectivity_service.test(payload.to_input())
    return to_connectivity_view(outcome)
