/**
 * 连通测试纯逻辑：测试快照、结果有效期判定、展示状态派生与文案映射。
 *
 * 快照只保存密钥指纹，避免把密钥原文留在响应式状态中；指纹不参与网络请求。
 */

import type {
  ConnectivityFailure,
  ConnectivityFailureCode,
  ConnectivityServiceKey,
  ModelProtocol,
} from '@/api/connectivity'

/** 参与结果有效期比较的字段集合 */
export interface ConnectivitySnapshot {
  protocol: ModelProtocol
  baseUrl: string
  model: string
  /** 仅 Embedding 参与比较 */
  dimension: number | null
  /** 仅 Azure OpenAI 参与比较 */
  apiVersion: string
  /** 有效密钥标识：key:<指纹> / saved / missing */
  apiKey: string
}

/**
 * 计算密钥指纹，只用于判断“测试时的密钥是否仍是当前密钥”。
 *
 * 不在快照中保存密钥原文，避免响应式对象被调试工具或日志意外带出；
 * 指纹不参与任何网络请求，也不需要抗碰撞攻击强度。
 */
export function fingerprintKey(value: string): string {
  let hash = 0x811c9dc5
  for (let index = 0; index < value.length; index += 1) {
    hash ^= value.charCodeAt(index)
    hash = Math.imul(hash, 0x01000193) >>> 0
  }
  return hash.toString(36)
}

export function buildConnectivitySnapshot(input: {
  protocol: ModelProtocol
  baseUrl: string
  model: string
  dimension?: number
  apiVersion?: string
  apiKeyInput: string
  apiKeyConfigured: boolean
}): ConnectivitySnapshot {
  const trimmedKey = input.apiKeyInput.trim()
  const apiKey = trimmedKey
    ? `key:${fingerprintKey(trimmedKey)}`
    : input.apiKeyConfigured
      ? 'saved'
      : 'missing'
  return {
    protocol: input.protocol,
    baseUrl: input.baseUrl.trim(),
    model: input.model.trim(),
    dimension: input.dimension ?? null,
    apiVersion: input.protocol === 'azure_openai' ? (input.apiVersion ?? '').trim() : '',
    apiKey,
  }
}

export function sameSnapshot(a: ConnectivitySnapshot, b: ConnectivitySnapshot): boolean {
  return (
    a.protocol === b.protocol &&
    a.baseUrl === b.baseUrl &&
    a.model === b.model &&
    a.dimension === b.dimension &&
    a.apiVersion === b.apiVersion &&
    a.apiKey === b.apiKey
  )
}

export type ConnectivityStatus = 'untested' | 'testing' | 'success' | 'failure'

/** 前端展示用的结论视图：接口响应 + 前端本地失败分类 */
export interface ConnectivityOutcomeView {
  status: 'success' | 'failure'
  failure: ConnectivityFailureCode | null
  configured_dimension: number | null
  actual_dimension: number | null
  empty_content: boolean
  error_detail: string | null
}

export interface ConnectivityTestRecord {
  snapshot: ConnectivitySnapshot
  outcome: ConnectivityOutcomeView
}

export interface ConnectivityDisplay {
  status: ConnectivityStatus
  /** 有旧结果但当前字段已变化 */
  stale: boolean
  outcome: ConnectivityOutcomeView | null
}

export function deriveConnectivityDisplay(
  current: ConnectivitySnapshot,
  record: ConnectivityTestRecord | null,
  testing: boolean,
): ConnectivityDisplay {
  if (testing) return { status: 'testing', stale: false, outcome: null }
  if (!record) return { status: 'untested', stale: false, outcome: null }
  if (!sameSnapshot(record.snapshot, current)) {
    // 失效时隐藏旧的失败原因与错误详情
    return { status: 'untested', stale: true, outcome: null }
  }
  return {
    status: record.outcome.status === 'success' ? 'success' : 'failure',
    stale: false,
    outcome: record.outcome,
  }
}

export interface FailureCopy {
  /** 结果标题，例如“鉴权失败” */
  title: string
  /** 一条可执行建议 */
  suggestion: string
}

/** 不考虑维度值的通用文案 */
const FAILURE_COPY: Record<ConnectivityFailure, FailureCopy> = {
  auth: {
    title: '鉴权失败',
    suggestion: 'API Key 无效或没有访问该服务的权限，请检查密钥。',
  },
  model_not_found: {
    title: '模型不存在',
    suggestion: '请核对模型名称，并确认账号有权访问该模型。',
  },
  path_or_route: {
    title: 'Base URL 或接口路径不正确',
    suggestion:
      '请核对协议与 Base URL 是否匹配：百炼原生使用 `/api/v1`，OpenAI 兼容使用服务商提供的兼容地址。',
  },
  unreachable: {
    title: '无法连接服务地址',
    suggestion: '请检查 Base URL 是否正确，以及本机网络能否访问该地址。',
  },
  timeout: {
    title: '连接超时',
    suggestion: '服务响应过慢或网络不稳定，请稍后重试。',
  },
  rate_limited: {
    title: '请求被限流',
    suggestion: '服务商限制了请求频率，请稍后重试。',
  },
  server_error: {
    title: '服务端错误',
    suggestion: '模型服务暂时不可用，请稍后重试或联系服务商。',
  },
  dimension_mismatch: {
    title: '向量维度不一致',
    suggestion: '请把“向量维度”改为模型真实输出的维度。',
  },
  invalid_response: {
    title: '返回数据异常',
    suggestion: '服务返回内容不符合预期，请确认 Base URL 与模型类型。',
  },
  unknown: {
    title: '未知错误',
    suggestion: '请检查配置后重试；也可展开错误详情进一步排查。',
  },
}

/** 把失败分类转换为 PRD 第 12 章文案；维度不一致时拼接两个数值 */
export function failureCopy(
  failure: ConnectivityFailureCode,
  outcome?: ConnectivityOutcomeView | null,
): FailureCopy {
  if (failure === 'local_service_unavailable') {
    return {
      title: '本地服务未启动',
      suggestion: '请确认本地服务已启动，然后重试。',
    }
  }
  const copy = FAILURE_COPY[failure] ?? FAILURE_COPY.unknown
  if (failure === 'dimension_mismatch' && outcome) {
    const { actual_dimension: actual, configured_dimension: configured } = outcome
    if (actual != null && configured != null) {
      return {
        ...copy,
        title: `向量维度不一致：模型返回 ${actual}，配置为 ${configured}`,
      }
    }
  }
  return copy
}

export const TEST_DESCRIPTION: Record<ConnectivityServiceKey, string> = {
  embedding:
    '测试只验证当前填写内容，不会保存配置。测试会调用一次 Embedding 服务，可能产生少量费用。',
  llm: '测试只验证当前填写内容，不会保存配置。测试会调用一次 LLM 服务，可能产生少量费用。',
}
export const STALE_HINT = '配置已修改，测试结果已失效'
export const EMPTY_CONTENT_HINT = '服务已连通，但模型未返回文本内容。'
/** 前端本地兜底超时：后端 14.5 秒内应有结论，这里只防连接挂起 */
export const CONNECTIVITY_LOCAL_TIMEOUT_MS = 15_000
export const CAPSULE_LABEL = {
  untested: '未测试',
  testing: '测试中…',
  success: '连接正常',
  failure: '连接失败',
} as const
