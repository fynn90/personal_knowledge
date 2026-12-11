/**
 * 基础配置判定测试。
 */

import { describe, expect, it } from 'vitest'

import type { Settings } from '@/api/settings'
import { getConfigurationState, isBasicConfigured } from '@/composables/useSettings'

/** 构造一份完整配置，便于按用例覆盖单个字段 */
function buildSettings(overrides: {
  embedding?: Partial<Settings['embedding']>
  llm?: Partial<Settings['llm']>
} = {}): Settings {
  return {
    embedding: {
      protocol: 'openai_compatible',
      provider: 'openai_compatible',
      base_url: 'https://api.example.com/v1',
      model: 'text-embedding-3-small',
      dimension: 1536,
      api_version: '',
      api_key_configured: true,
      ...overrides.embedding,
    },
    llm: {
      protocol: 'openai_compatible',
      provider: 'openai_compatible',
      base_url: 'https://api.example.com/v1',
      model: 'gpt-4.1-mini',
      api_version: '',
      api_key_configured: true,
      ...overrides.llm,
    },
  }
}

describe('getConfigurationState', () => {
  it('未加载配置时返回 null', () => {
    expect(getConfigurationState(undefined)).toBeNull()
  })

  it('两组服务都完整时返回全部完成', () => {
    const state = getConfigurationState(buildSettings())

    expect(state?.allConfigured).toBe(true)
    expect(state?.completedCount).toBe(2)
    expect(state?.missingServices).toEqual([])
    expect(state?.firstUnconfigured).toBeNull()
    expect(state?.embedding.configured).toBe(true)
    expect(state?.embedding.missingFields).toEqual([])
    expect(state?.llm.configured).toBe(true)
  })

  it('Embedding 缺失字段按 Base URL、模型名称、API Key 顺序返回', () => {
    const state = getConfigurationState(
      buildSettings({
        embedding: { base_url: '', model: '   ', api_key_configured: false },
      }),
    )

    expect(state?.embedding.configured).toBe(false)
    expect(state?.embedding.missingFields).toEqual(['base_url', 'model', 'api_key'])
    expect(state?.missingServices).toEqual(['embedding'])
    expect(state?.firstUnconfigured).toBe('embedding')
    expect(state?.completedCount).toBe(1)
  })

  it('仅 LLM 缺模型名称时定位到 LLM', () => {
    const state = getConfigurationState(buildSettings({ llm: { model: '' } }))

    expect(state?.llm.missingFields).toEqual(['model'])
    expect(state?.missingServices).toEqual(['llm'])
    expect(state?.firstUnconfigured).toBe('llm')
  })

  it('两组都缺时优先定位 Embedding', () => {
    const state = getConfigurationState(
      buildSettings({
        embedding: { model: '', api_key_configured: false },
        llm: { base_url: '', model: '', api_key_configured: false },
      }),
    )

    expect(state?.completedCount).toBe(0)
    expect(state?.missingServices).toEqual(['embedding', 'llm'])
    expect(state?.firstUnconfigured).toBe('embedding')
  })

  it('模型名称纯空白视为缺失', () => {
    const state = getConfigurationState(buildSettings({ embedding: { model: '   ' } }))

    expect(state?.embedding.missingFields).toEqual(['model'])
  })

  it('API Key 未配置时计入缺失字段', () => {
    const state = getConfigurationState(
      buildSettings({ llm: { api_key_configured: false } }),
    )

    expect(state?.llm.missingFields).toEqual(['api_key'])
    expect(state?.missingServices).toEqual(['llm'])
  })

  it('Azure OpenAI 缺少 API 版本时计入缺失字段', () => {
    const missing = getConfigurationState(
      buildSettings({ llm: { protocol: 'azure_openai', api_version: '' } }),
    )
    expect(missing?.llm.missingFields).toEqual(['api_version'])
    expect(missing?.missingServices).toEqual(['llm'])

    const complete = getConfigurationState(
      buildSettings({
        llm: { protocol: 'azure_openai', api_version: '2024-10-21' },
      }),
    )
    expect(complete?.llm.configured).toBe(true)
  })
})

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
