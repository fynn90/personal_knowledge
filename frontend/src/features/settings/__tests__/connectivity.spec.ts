/**
 * 连通测试纯逻辑测试：快照、有效期、状态派生与文案映射。
 */

import { describe, expect, it } from 'vitest'

import type { ConnectivityFailure, ConnectivityFailureCode } from '@/api/connectivity'
import {
  buildConnectivitySnapshot,
  deriveConnectivityDisplay,
  failureCopy,
  fingerprintKey,
  sameSnapshot,
  type ConnectivityOutcomeView,
  type ConnectivityTestRecord,
} from '@/features/settings/connectivity'

const BASE_INPUT = {
  protocol: 'openai_compatible' as const,
  baseUrl: ' https://api.example.com/v1 ',
  model: ' text-embedding-3-small ',
  dimension: 1536,
  apiKeyInput: '',
  apiKeyConfigured: true,
}

function outcome(overrides: Partial<ConnectivityOutcomeView> = {}): ConnectivityOutcomeView {
  return {
    status: 'success',
    failure: null,
    configured_dimension: null,
    actual_dimension: null,
    empty_content: false,
    error_detail: null,
    ...overrides,
  }
}

describe('buildConnectivitySnapshot', () => {
  it('填写密钥时只保存指纹，不包含原文', () => {
    const snapshot = buildConnectivitySnapshot({
      ...BASE_INPUT,
      apiKeyInput: 'sk-secret',
    })

    expect(snapshot.apiKey.startsWith('key:')).toBe(true)
    expect(snapshot.apiKey).not.toContain('sk-secret')
  })

  it('留空且已配置时为 saved，未配置时为 missing', () => {
    expect(buildConnectivitySnapshot(BASE_INPUT).apiKey).toBe('saved')
    expect(
      buildConnectivitySnapshot({ ...BASE_INPUT, apiKeyConfigured: false }).apiKey,
    ).toBe('missing')
  })

  it('字段首尾空白被 trim，指纹稳定', () => {
    const snapshot = buildConnectivitySnapshot(BASE_INPUT)

    expect(snapshot.baseUrl).toBe('https://api.example.com/v1')
    expect(snapshot.model).toBe('text-embedding-3-small')
    expect(fingerprintKey('a')).toBe(fingerprintKey('a'))
    expect(fingerprintKey('a')).not.toBe(fingerprintKey('b'))
  })

  it('协议与 API 版本进入快照，非 Azure 的 API 版本恒为空', () => {
    const openai = buildConnectivitySnapshot({
      ...BASE_INPUT,
      apiVersion: '2024-10-21',
    })
    const azure = buildConnectivitySnapshot({
      ...BASE_INPUT,
      protocol: 'azure_openai',
      apiVersion: '2024-10-21',
    })

    expect(openai.apiVersion).toBe('')
    expect(azure.apiVersion).toBe('2024-10-21')
    expect(azure.protocol).toBe('azure_openai')
  })
})

describe('sameSnapshot', () => {
  it('任一参与字段不同即不相等', () => {
    const base = buildConnectivitySnapshot(BASE_INPUT)
    const changed = buildConnectivitySnapshot({
      ...BASE_INPUT,
      protocol: 'azure_openai',
    })

    expect(sameSnapshot(base, { ...base })).toBe(true)
    expect(sameSnapshot(base, changed)).toBe(false)
    expect(sameSnapshot(base, { ...base, dimension: 1024 })).toBe(false)
    expect(sameSnapshot(base, { ...base, apiKey: 'missing' })).toBe(false)
  })
})

describe('deriveConnectivityDisplay', () => {
  const snapshot = buildConnectivitySnapshot(BASE_INPUT)

  it('无记录时为未测试', () => {
    expect(deriveConnectivityDisplay(snapshot, null, false)).toEqual({
      status: 'untested',
      stale: false,
      outcome: null,
    })
  })

  it('测试中优先显示 testing', () => {
    const record: ConnectivityTestRecord = { snapshot, outcome: outcome() }
    expect(deriveConnectivityDisplay(snapshot, record, true).status).toBe('testing')
  })

  it('快照一致时展示成功或失败', () => {
    const success = deriveConnectivityDisplay(
      snapshot,
      { snapshot, outcome: outcome() },
      false,
    )
    const failure = deriveConnectivityDisplay(
      snapshot,
      {
        snapshot,
        outcome: outcome({ status: 'failure', failure: 'auth' }),
      },
      false,
    )

    expect(success.status).toBe('success')
    expect(failure.status).toBe('failure')
    expect(failure.outcome?.failure).toBe('auth')
  })

  it('快照不一致时回到未测试并标记失效，不展示旧原因', () => {
    const record: ConnectivityTestRecord = {
      snapshot: { ...snapshot, model: 'old-model' },
      outcome: outcome({ status: 'failure', failure: 'auth', error_detail: 'old' }),
    }

    expect(deriveConnectivityDisplay(snapshot, record, false)).toEqual({
      status: 'untested',
      stale: true,
      outcome: null,
    })
  })
})

describe('failureCopy', () => {
  const failures: ConnectivityFailure[] = [
    'auth',
    'model_not_found',
    'path_or_route',
    'unreachable',
    'timeout',
    'rate_limited',
    'server_error',
    'dimension_mismatch',
    'invalid_response',
    'unknown',
  ]

  it('每个分类都有标题与建议', () => {
    for (const failure of failures) {
      const copy = failureCopy(failure)
      expect(copy.title.length).toBeGreaterThan(0)
      expect(copy.suggestion.length).toBeGreaterThan(0)
    }
  })

  it('维度不一致标题包含实际值与配置值', () => {
    const copy = failureCopy(
      'dimension_mismatch',
      outcome({
        status: 'failure',
        failure: 'dimension_mismatch',
        actual_dimension: 1024,
        configured_dimension: 1536,
      }),
    )

    expect(copy.title).toContain('1024')
    expect(copy.title).toContain('1536')
  })

  it('本地服务不可达使用专属文案', () => {
    const copy = failureCopy('local_service_unavailable' as ConnectivityFailureCode)
    expect(copy.title).toBe('本地服务未启动')
  })

  it('未知值兜底到 unknown 文案', () => {
    expect(failureCopy('something-else' as ConnectivityFailureCode).title).toBe(
      '未知错误',
    )
  })
})
