/**
 * 模型配置 API 类型与调用。
 */

import type { ModelProtocol } from './connectivity'
import { apiFetch } from './client'

export interface EmbeddingSettings {
  protocol: ModelProtocol
  provider: string
  base_url: string
  model: string
  dimension: number
  api_version: string
  api_key_configured: boolean
}

export interface LLMSettings {
  protocol: ModelProtocol
  provider: string
  base_url: string
  model: string
  api_version: string
  api_key_configured: boolean
}

export interface Settings {
  embedding: EmbeddingSettings
  llm: LLMSettings
}

export interface EmbeddingUpdate {
  protocol: ModelProtocol
  provider: string
  base_url: string
  model: string
  dimension: number
  api_version: string
  api_key?: string
}

export interface LLMUpdate {
  protocol: ModelProtocol
  provider: string
  base_url: string
  model: string
  api_version: string
  api_key?: string
}

export interface SettingsUpdate {
  embedding: EmbeddingUpdate
  llm: LLMUpdate
}

export function getSettings(): Promise<Settings> {
  return apiFetch<Settings>('/settings')
}

export function updateSettings(payload: SettingsUpdate): Promise<Settings> {
  return apiFetch<Settings>('/settings', {
    method: 'PUT',
    body: JSON.stringify(payload),
  })
}
