/**
 * 基础配置查询与判定。
 *
 * useSettingsQuery 统一配置查询键与刷新策略，避免首页和配置弹窗出现两套口径；
 * isBasicConfigured 按需求定义判断 Embedding 与 LLM 是否都已完成基础配置。
 */

import { useQuery } from '@tanstack/vue-query'

import { getSettings, type Settings } from '@/api/settings'

/**
 * 读取基础配置。
 *
 * - 每次挂载都重新读取，保证配置弹窗重新打开时拿到最新配置；
 * - 关闭窗口聚焦刷新，避免覆盖用户正在编辑的内容；
 * - 不自动重试，服务离线时尽快显示错误。
 */
export function useSettingsQuery() {
  return useQuery({
    queryKey: ['settings'],
    queryFn: getSettings,
    retry: false,
    refetchOnMount: 'always',
    refetchOnWindowFocus: false,
    staleTime: 0,
  })
}

/**
 * 判断基础配置是否完成。
 *
 * 需求口径：Embedding 与 LLM 均满足 Base URL 非空、模型名称非空、API Key 已配置。
 * 注意不能使用 health 的 API Key 标志，因为它不包含 Base URL 与模型名称。
 *
 * @param settings 配置接口返回的数据；未加载时传 undefined
 * @returns 两者都满足时返回 true
 */
export function isBasicConfigured(settings: Settings | undefined): boolean {
  if (!settings) return false
  return [settings.embedding, settings.llm].every(
    (item) =>
      item.base_url.trim().length > 0 &&
      item.model.trim().length > 0 &&
      item.api_key_configured,
  )
}
