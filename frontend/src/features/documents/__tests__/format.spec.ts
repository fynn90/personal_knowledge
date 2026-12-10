/**
 * 文档展示格式化测试。
 */

import { describe, expect, it } from 'vitest'

import {
  formatCharacters,
  formatDateTime,
  formatElapsed,
  formatFileSize,
  formatPages,
  stepLabel,
  statusLabel,
} from '@/features/documents/format'

describe('formatDateTime', () => {
  it('按本地时区格式化为 YYYY-MM-DD HH:mm', () => {
    const value = new Date(2026, 11, 8, 9, 5).toISOString()

    expect(formatDateTime(value)).toBe('2026-12-08 09:05')
  })

  it('无效时间返回空字符串', () => {
    expect(formatDateTime('not-a-date')).toBe('')
    expect(formatDateTime(null)).toBe('')
  })
})

describe('数字格式化', () => {
  it('页数与字数使用千分位', () => {
    expect(formatPages(1234)).toBe('1,234 页')
    expect(formatCharacters(86420)).toBe('86,420 字')
    expect(formatPages(null)).toBe('')
    expect(formatCharacters(null)).toBe('')
  })

  it('文件大小按 KB/MB 保留一位小数', () => {
    expect(formatFileSize(512)).toBe('0.5 KB')
    expect(formatFileSize(2.5 * 1024 * 1024)).toBe('2.5 MB')
  })

  it('已用时格式为 mm:ss', () => {
    expect(formatElapsed(65_000)).toBe('01:05')
    expect(formatElapsed(0)).toBe('00:00')
  })
})

describe('状态与步骤文案', () => {
  it('处理中与失败拼接步骤名', () => {
    expect(
      statusLabel({
        status: 'processing',
        current_step: 'embedding',
        failed_step: null,
      }),
    ).toBe('处理中 · 向量化')
    expect(
      statusLabel({
        status: 'failed',
        current_step: null,
        failed_step: 'parsing',
      }),
    ).toBe('导入失败 · 文档解析')
  })

  it('步骤名称映射完整', () => {
    expect(stepLabel('duplicate_check')).toBe('重复检测')
    expect(stepLabel('storing')).toBe('向量入库')
    expect(stepLabel(null)).toBe('')
  })
})
