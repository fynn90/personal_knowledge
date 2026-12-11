/**
 * 基础配置查询与判定。
 *
 * useSettingsQuery 统一配置查询键与刷新策略，避免首页和配置弹窗出现两套口径；
 * getConfigurationState 计算每个模型服务的完整性、缺失字段与缺失服务；
 * isBasicConfigured 保留为两组服务都完成的兼容包装。
 */

import { useQuery } from '@tanstack/vue-query'

import { getSettings, type EmbeddingSettings, type Settings } from '@/api/settings'

/** 模型服务标识 */
export type ModelServiceKey = 'embedding' | 'llm'

/** 参与“是否已配置”判定的字段 */
export type ModelServiceField = 'protocol' | 'base_url' | 'model' | 'api_key' | 'api_version'

/** 单个模型服务的配置状态 */
export interface ModelServiceStatus {
  key: ModelServiceKey
  configured: boolean
  missingFields: ModelServiceField[]
}

/** Agent RAG 必需模型服务的整体配置状态 */
export interface ConfigurationState {
  embedding: ModelServiceStatus
  llm: ModelServiceStatus
  completedCount: number
  missingServices: ModelServiceKey[]
  firstUnconfigured: ModelServiceKey | null
  allConfigured: boolean
}

/** 参与完整性判定的公共字段 */
type ConfigurableService = Pick<
  EmbeddingSettings,
  'protocol' | 'base_url' | 'model' | 'api_version' | 'api_key_configured'
>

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

/** 计算单个模型服务的配置状态。 */
function buildServiceStatus(
  key: ModelServiceKey,
  service: ConfigurableService,
): ModelServiceStatus {
  const missingFields: ModelServiceField[] = []
  if (!service.base_url.trim()) missingFields.push('base_url')
  if (!service.model.trim()) missingFields.push('model')
  if (!service.api_key_configured) missingFields.push('api_key')
  // Azure OpenAI 额外要求 API 版本；其他协议不参与判定。
  if (service.protocol === 'azure_openai' && !service.api_version.trim()) {
    missingFields.push('api_version')
  }

  return {
    key,
    configured: missingFields.length === 0,
    missingFields,
  }
}

/**
 * 计算两组必需模型服务的配置状态。
 *
 * 口径：Base URL 非空、模型名称非空、API Key 已配置；Azure 额外要求 API 版本。
 * provider、协议默认值与向量维度由保存校验负责，不参与状态判定。
 *
 * @param settings 配置接口返回的数据；未加载时传 undefined
 * @returns 配置状态；settings 为空时返回 null
 */
export function getConfigurationState(
  settings: Settings | undefined,
): ConfigurationState | null {
  if (!settings) return null

  const embedding = buildServiceStatus('embedding', settings.embedding)
  const llm = buildServiceStatus('llm', settings.llm)
  const services = [embedding, llm]
  const missingServices = services
    .filter((item) => !item.configured)
    .map((item) => item.key)

  return {
    embedding,
    llm,
    completedCount: services.filter((item) => item.configured).length,
    missingServices,
    firstUnconfigured: missingServices[0] ?? null,
    allConfigured: missingServices.length === 0,
  }
}

/**
 * 判断基础配置是否完成。
 *
 * @param settings 配置接口返回的数据；未加载时传 undefined
 * @returns 两组服务都满足完整性口径时返回 true
 */
export function isBasicConfigured(settings: Settings | undefined): boolean {
  return getConfigurationState(settings)?.allConfigured ?? false
}
