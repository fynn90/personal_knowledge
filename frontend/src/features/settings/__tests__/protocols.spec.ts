/**
 * 协议选项测试：按服务过滤、能力、默认地址与未知协议兜底。
 */

import { describe, expect, it } from 'vitest'

import { PROTOCOLS, protocolOption, protocolOptionsFor } from '@/features/settings/protocols'

describe('protocolOptionsFor', () => {
  it('Embedding 不含 Anthropic，LLM 包含全部六项', () => {
    const embedding = protocolOptionsFor('embedding')
    const llm = protocolOptionsFor('llm')

    expect(llm).toHaveLength(PROTOCOLS.length)
    expect(embedding).toHaveLength(PROTOCOLS.length - 1)
    expect(embedding.some((item) => item.value === 'anthropic')).toBe(false)
    expect(llm.some((item) => item.value === 'anthropic')).toBe(true)
  })

  it('只有 Azure 要求 API 版本', () => {
    const requiring = PROTOCOLS.filter((item) => item.requiresApiVersion)

    expect(requiring.map((item) => item.value)).toEqual(['azure_openai'])
  })

  it('默认地址与占位符符合协议文档', () => {
    expect(protocolOption('openai_compatible').defaultBaseUrl).toBe(
      'https://api.openai.com/v1',
    )
    expect(protocolOption('azure_openai').defaultBaseUrl).toBe('')
    expect(protocolOption('dashscope_native').defaultBaseUrl).toBe(
      'https://dashscope.aliyuncs.com/api/v1',
    )
    expect(protocolOption('cohere_native').defaultBaseUrl).toBe(
      'https://api.cohere.com',
    )
    expect(protocolOption('gemini_native').defaultBaseUrl).toBe(
      'https://generativelanguage.googleapis.com',
    )
    expect(protocolOption('anthropic').defaultBaseUrl).toBe(
      'https://api.anthropic.com',
    )
    expect(protocolOption('azure_openai').placeholder).toContain('openai.azure.com')
  })

  it('未知协议回退到 OpenAI 兼容', () => {
    expect(protocolOption('unknown' as never).value).toBe('openai_compatible')
  })
})
