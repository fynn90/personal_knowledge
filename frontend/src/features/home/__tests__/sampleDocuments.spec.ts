/**
 * 首页示例数据与格式化测试。
 */

import { describe, expect, it } from 'vitest'

import {
  formatUploadedAt,
  formatWordCount,
  sampleDocuments,
} from '@/features/home/sampleDocuments'

describe('sampleDocuments', () => {
  it('按上传时间倒序排列', () => {
    const times = sampleDocuments.map((item) => item.uploadedAt)
    expect(times).toEqual([...times].sort((a, b) => b.localeCompare(a)))
  })
})

describe('formatUploadedAt', () => {
  it('格式化为 YYYY-MM-DD HH:mm', () => {
    expect(formatUploadedAt('2026-12-03T14:20:00')).toBe('2026-12-03 14:20')
  })

  it('无法解析时原样返回', () => {
    expect(formatUploadedAt('2026-12-03')).toBe('2026-12-03')
  })
})

describe('formatWordCount', () => {
  it('使用千分位并追加“字”', () => {
    expect(formatWordCount(86420)).toBe('86,420 字')
  })
})
