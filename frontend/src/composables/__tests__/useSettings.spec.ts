/**
 * 基础配置判定测试。
 */

import { describe, expect, it } from 'vitest'

import type { Settings } from '@/api/settings'
import { isBasicConfigured } from '@/composables/useSettings'

/** 构造一份完整配置，便于按用例覆盖单个字段 */
function buildSettings(overrides: {
  embedding?: Partial<Settings['embedding']>
  llm?: Partial<Settings['llm']>
} = {}): Settings {
  return {
    embedding: {
      provider: 'openai_compatible',
      base_url: 'https://api.example.com/v1',
      model: 'text-embedding-3-small',
      dimension: 1536,
      api_key_configured: true,
      ...overrides.embedding,
    },
    llm: {
      provider: 'openai_compatible',
      base_url: 'https://api.example.com/v1',
      model: 'gpt-4.1-mini',
      api_key_configured: true,
      ...overrides.llm,
    },
  }
}

describe('isBasicConfigured', () => {
  it('未加载配置时返回 false', () => {
    expect(isBasicConfigured(undefined)).toBe(false)
  })

  it('Embedding 与 LLM 都满足时返回 true', () => {
    expect(isBasicConfigured(buildSettings())).toBe(true)
  })

  it('缺少 Base URL 时返回 false', () => {
    expect(isBasicConfigured(buildSettings({ embedding: { base_url: '' } }))).toBe(false)
  })

  it('模型名称为空白时返回 false', () => {
    expect(isBasicConfigured(buildSettings({ llm: { model: '   ' } }))).toBe(false)
  })

  it('API Key 未配置时返回 false', () => {
    expect(isBasicConfigured(buildSettings({ embedding: { api_key_configured: false } }))).toBe(
      false,
    )
  })
})
