/**
 * 协议选项、展示名、默认地址与能力声明。
 *
 * 协议决定实际请求方式；供应商只是展示标签。Embedding 不提供 Anthropic。
 */

import type { ModelProtocol } from '@/api/connectivity'

export interface ProtocolOption {
  value: ModelProtocol
  label: string
  supportsEmbedding: boolean
  supportsChat: boolean
  requiresApiVersion: boolean
  /** 选择协议时用于填充空 Base URL */
  defaultBaseUrl: string
  placeholder: string
}

export const PROTOCOLS: ProtocolOption[] = [
  {
    value: 'openai_compatible',
    label: 'OpenAI 兼容',
    supportsEmbedding: true,
    supportsChat: true,
    requiresApiVersion: false,
    defaultBaseUrl: 'https://api.openai.com/v1',
    placeholder: 'https://服务商地址/v1',
  },
  {
    value: 'azure_openai',
    label: 'Azure OpenAI',
    supportsEmbedding: true,
    supportsChat: true,
    requiresApiVersion: true,
    defaultBaseUrl: '',
    placeholder: 'https://<resource>.openai.azure.com',
  },
  {
    value: 'dashscope_native',
    label: '阿里云百炼（原生）',
    supportsEmbedding: true,
    supportsChat: true,
    requiresApiVersion: false,
    defaultBaseUrl: 'https://dashscope.aliyuncs.com/api/v1',
    placeholder: 'https://dashscope.aliyuncs.com/api/v1',
  },
  {
    value: 'cohere_native',
    label: 'Cohere',
    supportsEmbedding: true,
    supportsChat: true,
    requiresApiVersion: false,
    defaultBaseUrl: 'https://api.cohere.com',
    placeholder: 'https://api.cohere.com',
  },
  {
    value: 'gemini_native',
    label: 'Google Gemini',
    supportsEmbedding: true,
    supportsChat: true,
    requiresApiVersion: false,
    defaultBaseUrl: 'https://generativelanguage.googleapis.com',
    placeholder: 'https://generativelanguage.googleapis.com',
  },
  {
    value: 'anthropic',
    label: 'Anthropic（仅对话）',
    supportsEmbedding: false,
    supportsChat: true,
    requiresApiVersion: false,
    defaultBaseUrl: 'https://api.anthropic.com',
    placeholder: 'https://api.anthropic.com',
  },
]

/** 按服务过滤协议：Embedding 不出现 Anthropic */
export function protocolOptionsFor(
  service: 'embedding' | 'llm',
): ProtocolOption[] {
  return PROTOCOLS.filter((item) =>
    service === 'embedding' ? item.supportsEmbedding : item.supportsChat,
  )
}

export function protocolOption(value: ModelProtocol): ProtocolOption {
  return PROTOCOLS.find((item) => item.value === value) ?? PROTOCOLS[0]!
}
