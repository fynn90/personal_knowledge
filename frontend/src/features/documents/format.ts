/**
 * 文档展示格式化：时间、页数、字数、文件大小与导入步骤文案。
 *
 * 所有展示口径与 PRD v4 保持一致：时间按本地时区显示为 YYYY-MM-DD HH:mm，
 * 页数/字数使用千分位。
 */

import type { DocumentStatus, ImportStep } from '@/api/documents'

export const DOCUMENT_LIST_LIMIT = {
  maxFileSizeBytes: 50 * 1024 * 1024,
  maxFileSizeLabel: '50MB',
  maxPages: 650,
  maxTitleLength: 120,
} as const

export const IMPORT_STEPS: ReadonlyArray<{
  key: ImportStep
  label: string
  hint: string
}> = [
  { key: 'parsing', label: '文档解析', hint: '正在提取文字、页码与标题结构…' },
  { key: 'cleaning', label: '数据清洗', hint: '正在清理空白与噪声内容…' },
  { key: 'duplicate_check', label: '重复检测', hint: '正在检查是否已导入过…' },
  { key: 'chunking', label: '分块', hint: '正在把文档切分为便于检索的片段…' },
  { key: 'embedding', label: '向量化', hint: '正在把文本转换为向量…' },
  { key: 'storing', label: '向量入库', hint: '正在把内容保存到本地知识库…' },
]

/** 步骤对应的中文名称 */
export function stepLabel(step: ImportStep | null | undefined): string {
  if (!step) return ''
  return IMPORT_STEPS.find((item) => item.key === step)?.label ?? ''
}

/** 状态徽标文案；处理中与失败会拼接当前/失败步骤 */
export function statusLabel(document: {
  status: DocumentStatus
  current_step: ImportStep | null
  failed_step: ImportStep | null
}): string {
  switch (document.status) {
    case 'processing': {
      const step = stepLabel(document.current_step)
      return step ? `处理中 · ${step}` : '处理中'
    }
    case 'pending_confirmation':
      return '待确认'
    case 'failed': {
      const step = stepLabel(document.failed_step)
      return step ? `导入失败 · ${step}` : '导入失败'
    }
    case 'deleting':
      return '删除中'
    case 'delete_failed':
      return '删除失败'
    default:
      return ''
  }
}

/**
 * 把 ISO 时间格式化为本地 `YYYY-MM-DD HH:mm`。
 *
 * @param value ISO 8601 时间字符串
 * @returns 格式化结果；无效时间返回空字符串
 */
export function formatDateTime(value: string | null | undefined): string {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const pad = (part: number) => String(part).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(
    date.getHours(),
  )}:${pad(date.getMinutes())}`
}

/** 千分位数字 */
export function formatNumber(value: number): string {
  return value.toLocaleString('zh-CN')
}

/** 页数文案：`N 页` */
export function formatPages(value: number | null | undefined): string {
  return value == null ? '' : `${formatNumber(value)} 页`
}

/** 字数文案：`N 字` */
export function formatCharacters(value: number | null | undefined): string {
  return value == null ? '' : `${formatNumber(value)} 字`
}

/**
 * 文件大小：KB / MB，保留一位小数。
 *
 * @param bytes 字节数
 */
export function formatFileSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 KB'
  const kb = bytes / 1024
  if (kb < 1024) return `${kb.toFixed(1)} KB`
  return `${(kb / 1024).toFixed(1)} MB`
}

/** 已用时 mm:ss */
export function formatElapsed(milliseconds: number): string {
  const totalSeconds = Math.max(0, Math.floor(milliseconds / 1000))
  const minutes = Math.floor(totalSeconds / 60)
  const seconds = totalSeconds % 60
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`
}
