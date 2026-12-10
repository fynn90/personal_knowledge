/**
 * 文档轮询条件测试。
 */

import { describe, expect, it } from 'vitest'

import {
  documentRefetchInterval,
  documentsRefetchInterval,
} from '@/composables/useDocuments'
import { buildDocument } from '@/test/fixtures'

describe('documentsRefetchInterval', () => {
  it('存在活动任务时每秒轮询', () => {
    expect(
      documentsRefetchInterval([
        buildDocument({ status: 'processing' }),
        buildDocument({ id: 'doc-2', status: 'completed' }),
      ]),
    ).toBe(1000)
    expect(
      documentsRefetchInterval([buildDocument({ status: 'pending_confirmation' })]),
    ).toBe(1000)
  })

  it('没有活动任务或数据为空时停止轮询', () => {
    expect(documentsRefetchInterval([buildDocument()])).toBe(false)
    expect(documentsRefetchInterval(undefined)).toBe(false)
  })
})

describe('documentRefetchInterval', () => {
  it('处理中与待确认详情每秒轮询', () => {
    expect(documentRefetchInterval(buildDocument({ status: 'processing' }))).toBe(
      1000,
    )
    expect(
      documentRefetchInterval(buildDocument({ status: 'pending_confirmation' })),
    ).toBe(1000)
  })

  it('其它状态停止轮询', () => {
    expect(documentRefetchInterval(buildDocument())).toBe(false)
    expect(documentRefetchInterval(undefined)).toBe(false)
  })
})
