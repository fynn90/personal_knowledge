/**
 * 模型配置 API 类型与调用。
 */

import { apiFetch } from './client'

export interface EmbeddingSettings {
  provider: string
  base_url: string
  model: string
  dimension: number
  api_key_configured: boolean
}

export interface LLMSettings {
  provider: string
  base_url: string
  model: string
  api_key_configured: boolean
}

export interface Settings {
  embedding: EmbeddingSettings
  llm: LLMSettings
}

export interface EmbeddingUpdate {
  provider: string
  base_url: string
  model: string
  dimension: number
  api_key?: string
}

export interface LLMUpdate {
  provider: string
  base_url: string
  model: string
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
