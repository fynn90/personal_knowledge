/**
 * 统一 HTTP 客户端：拼接 API 前缀、解析统一错误结构并抛出 ApiError。
 */

export const API_BASE = '/api/v1'

export interface ApiErrorPayload {
  error?: {
    code?: string
    message?: string
    details?: Record<string, unknown>
  }
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: Record<string, unknown>

  constructor(
    message: string,
    status: number,
    code = 'UNKNOWN_ERROR',
    details: Record<string, unknown> = {},
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (!headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const response = await fetch(`${API_BASE}${path}`, { ...init, headers })
  const isJson = response.headers.get('content-type')?.includes('application/json') ?? false
  const body = isJson ? ((await response.json()) as T | ApiErrorPayload) : null

  if (!response.ok) {
    const payload = body as ApiErrorPayload | null
    throw new ApiError(
      payload?.error?.message ?? `请求失败（HTTP ${response.status}）`,
      response.status,
      payload?.error?.code,
      payload?.error?.details ?? {},
    )
  }

  return body as T
}
