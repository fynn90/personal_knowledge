/**
 * 首页示例文档数据与展示格式化。
 *
 * 示例数据只用于本版本首页展示，不写入本地知识库，也不调用文档接口。
 * 上传时间使用本地时间字符串，格式化时直接取字段，避免测试环境时区差异。
 */

export interface SampleDocument {
  /** 文档标题 */
  title: string
  /** 本地上传时间，格式 YYYY-MM-DDTHH:mm:ss */
  uploadedAt: string
  /** 文档总字数（不含空白字符） */
  wordCount: number
}

export const sampleDocuments: SampleDocument[] = [
  {
    title: 'Claude Code 源码解析',
    uploadedAt: '2026-12-03T14:20:00',
    wordCount: 86420,
  },
  {
    title: 'RAG 评估方法笔记',
    uploadedAt: '2026-12-02T09:15:00',
    wordCount: 12380,
  },
  {
    title: 'Agentic RAG 技术选型',
    uploadedAt: '2026-11-28T21:05:00',
    wordCount: 23150,
  },
  {
    title: '个人知识库产品设计',
    uploadedAt: '2026-11-25T16:40:00',
    wordCount: 5760,
  },
].sort((a, b) => b.uploadedAt.localeCompare(a.uploadedAt))

/**
 * 把本地时间字符串格式化为 `YYYY-MM-DD HH:mm`。
 *
 * @param value 形如 `2026-12-03T14:20:00` 的本地时间字符串
 * @returns 格式化后的时间；无法解析时原样返回
 */
export function formatUploadedAt(value: string): string {
  const [datePart, timePart = ''] = value.split('T')
  if (!datePart || !timePart) return value
  return `${datePart} ${timePart.slice(0, 5)}`
}

/**
 * 把字数格式化为带千分位的展示文本。
 *
 * @param count 文档总字数
 * @returns 例如 `86,420 字`
 */
export function formatWordCount(count: number): string {
  return `${count.toLocaleString('zh-CN')} 字`
}
