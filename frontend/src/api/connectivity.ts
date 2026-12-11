/**
 * 模型服务连通测试 API。
 *
 * 测试结论以 200 返回，失败分类在 body 中；只有字段非法或密钥缺失返回 4xx。
 */

import { apiFetch } from './client'

export type ConnectivityServiceKey = 'embedding' | 'llm'

export type ModelProtocol =
  | 'openai_compatible'
  | 'azure_openai'
  | 'dashscope_native'
  | 'cohere_native'
  | 'gemini_native'
  | 'anthropic'

export type ConnectivityFailure =
  | 'auth'
  | 'model_not_found'
  | 'path_or_route'
  | 'unreachable'
  | 'timeout'
  | 'rate_limited'
  | 'server_error'
  | 'dimension_mismatch'
  | 'invalid_response'
  | 'unknown'

/** 前端独有的失败分类：无法访问本机服务 */
export type ConnectivityFailureCode = ConnectivityFailure | 'local_service_unavailable'

export interface ConnectivityTestRequest {
  service: ConnectivityServiceKey
  protocol: ModelProtocol
  provider?: string
  base_url: string
  model: string
  api_key?: string
  api_version?: string
  dimension?: number
}

export interface ConnectivityTestResponse {
  status: 'success' | 'failure'
  failure: ConnectivityFailure | null
  configured_dimension: number | null
  actual_dimension: number | null
  empty_content: boolean
  error_detail: string | null
}

export function testConnectivity(
  payload: ConnectivityTestRequest,
  signal?: AbortSignal,
): Promise<ConnectivityTestResponse> {
  return apiFetch<ConnectivityTestResponse>('/settings/connectivity-test', {
    method: 'POST',
    body: JSON.stringify(payload),
    signal,
  })
}
