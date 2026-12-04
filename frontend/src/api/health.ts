/**
 * 健康检查 API 类型与调用。
 */

import { apiFetch } from './client'

export interface Health {
  status: 'ok' | 'degraded'
  version: string
  database: 'ok' | 'error'
  config_path: string
  embedding_configured: boolean
  llm_configured: boolean
}

export function getHealth(): Promise<Health> {
  return apiFetch<Health>('/health')
}
