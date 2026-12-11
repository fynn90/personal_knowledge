/**
 * 首页配置提醒文案测试。
 */

import { describe, expect, it } from 'vitest'

import type { Settings } from '@/api/settings'
import { getConfigurationState } from '@/composables/useSettings'
import { getHomeReminder } from '@/features/home/reminder'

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

describe('getHomeReminder', () => {
  it('配置状态为空时返回 null', () => {
    expect(getHomeReminder(null)).toBeNull()
  })

  it('两组服务都完整时返回 null', () => {
    expect(getHomeReminder(getConfigurationState(buildSettings()))).toBeNull()
  })

  it('两组都缺时返回统一提醒', () => {
    const reminder = getHomeReminder(
      getConfigurationState(
        buildSettings({
          embedding: { model: '', api_key_configured: false },
          llm: { model: '', api_key_configured: false },
        }),
      ),
    )

    expect(reminder?.title).toBe('尚未完成模型服务配置')
    expect(reminder?.body).toContain('Embedding 负责文档检索')
    expect(reminder?.body).toContain('LLM 负责理解问题与生成回答')
  })

  it('仅缺 Embedding 时返回对应提醒', () => {
    const reminder = getHomeReminder(
      getConfigurationState(buildSettings({ embedding: { model: '' } })),
    )

    expect(reminder?.title).toBe('缺少 Embedding 模型配置')
    expect(reminder?.body).toContain('文档无法建立索引')
  })

  it('仅缺 LLM 时返回对应提醒', () => {
    const reminder = getHomeReminder(
      getConfigurationState(buildSettings({ llm: { api_key_configured: false } })),
    )

    expect(reminder?.title).toBe('缺少 LLM 模型配置')
    expect(reminder?.body).toContain('无法进行 Agent 问答')
  })
})
