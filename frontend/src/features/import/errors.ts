/**
 * 导入失败错误的展示规则：配置类错误提供“去配置”，其余按文件/网络分类建议。
 */

const CONFIG_ERROR_CODES = new Set([
  'EMBEDDING_AUTH',
  'EMBEDDING_MODEL_NOT_FOUND',
  'EMBEDDING_UNAVAILABLE',
  'EMBEDDING_DIMENSION_MISMATCH',
])

const SUGGESTIONS: Record<string, string> = {
  PDF_ENCRYPTED: '请先解除密码保护后重新导入。',
  PDF_NO_TEXT: '当前版本不支持 OCR，请选择包含文本的 PDF。',
  PDF_CORRUPT: '请重新选择文件，或确认文件未损坏。',
  PDF_TOO_MANY_PAGES: '请拆分文档后重新导入。',
  PDF_EMPTY: '请选择包含页面的 PDF 文件。',
  FILE_MISSING: '请重新选择文件导入。',
  FINGERPRINT_FAILED: '请稍后重试。',
  EMBEDDING_AUTH: '请检查 API Key 后重试。',
  EMBEDDING_MODEL_NOT_FOUND: '请检查 Embedding 模型名称。',
  EMBEDDING_RATE_LIMITED: '服务请求过于频繁，请稍后重试。',
  EMBEDDING_UNAVAILABLE: '请检查 Base URL 与网络后重试。',
  EMBEDDING_DIMENSION_MISMATCH: '请在配置中核对 Embedding 向量维度。',
  EMBEDDING_FAILED: '请检查 Embedding 配置或网络后重试。',
  VECTOR_STORE_UNAVAILABLE: '请检查本地存储后重试。',
  VECTOR_STORE_WRITE_FAILED: '请检查本地存储空间后重试。',
  VECTOR_STORE_COUNT_MISMATCH: '请稍后重试。',
  STORAGE_FULL: '请清理本地空间后重试。',
  SERVICE_INTERRUPTED: '请重试导入。',
  UNKNOWN: '请稍后重试。',
}

/** 是否属于配置相关失败（展示“去配置”） */
export function isConfigError(code: string | null | undefined): boolean {
  return Boolean(code && CONFIG_ERROR_CODES.has(code))
}

/** 返回错误码对应的下一步建议 */
export function failureSuggestion(code: string | null | undefined): string {
  if (!code) return '请稍后重试。'
  return SUGGESTIONS[code] ?? '请稍后重试。'
}
