/**
 * 文档 API 类型与调用。
 *
 * 上传使用 XMLHttpRequest 以获取字节级进度并支持中止；其余接口复用统一
 * apiFetch 与 ApiError。
 */

import { API_BASE, ApiError, apiFetch, type ApiErrorPayload } from './client'

export type DocumentStatus =
  | 'processing'
  | 'pending_confirmation'
  | 'failed'
  | 'completed'
  | 'deleting'
  | 'delete_failed'
  | 'duplicate'

export type ImportStep =
  | 'parsing'
  | 'cleaning'
  | 'duplicate_check'
  | 'chunking'
  | 'embedding'
  | 'storing'

export type StepStatus = 'pending' | 'running' | 'completed' | 'failed'

export type TitleSource = 'main_title' | 'filename' | 'unnamed' | 'user'

export type SimilarityCheckStatus = 'not_checked' | 'completed' | 'failed' | 'skipped'

export interface DocumentRef {
  id: string
  name: string
  page_count: number | null
  created_at: string
}

export interface Document {
  id: string
  name: string
  title_source: TitleSource
  original_filename: string
  file_size: number
  page_count: number | null
  character_count: number | null
  chunk_count: number | null
  status: DocumentStatus
  current_step: ImportStep | null
  step_status: StepStatus | null
  progress_done: number | null
  progress_total: number | null
  error_code: string | null
  error_message: string | null
  failed_step: ImportStep | null
  retryable: boolean | null
  duplicate_of: DocumentRef | null
  similar_documents: DocumentRef[]
  similarity_reason: string | null
  similarity_check_status: SimilarityCheckStatus | null
  similarity_check_note: string | null
  created_at: string
  updated_at: string
  completed_at: string | null
  name_confirmed_at: string | null
}

export interface DocumentListResponse {
  items: Document[]
  total: number
  active_import_id: string | null
}

export type SimilarityAction = 'continue' | 'cancel'

export function listDocuments(): Promise<DocumentListResponse> {
  return apiFetch<DocumentListResponse>('/documents')
}

export function getDocument(id: string): Promise<Document> {
  return apiFetch<Document>(`/documents/${id}`)
}

export function retryDocument(id: string): Promise<Document> {
  return apiFetch<Document>(`/documents/${id}/retry`, { method: 'POST' })
}

export async function cancelDocument(id: string): Promise<void> {
  await apiFetch<null>(`/documents/${id}/cancel`, { method: 'POST' })
}

export async function decideSimilarity(
  id: string,
  action: SimilarityAction,
): Promise<Document | null> {
  return apiFetch<Document | null>(`/documents/${id}/similar-decision`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
}

export function confirmDocument(id: string, name: string): Promise<Document> {
  return apiFetch<Document>(`/documents/${id}/confirm`, {
    method: 'POST',
    body: JSON.stringify({ name }),
  })
}

export async function deleteDocument(id: string): Promise<void> {
  await apiFetch<null>(`/documents/${id}`, { method: 'DELETE' })
}

export interface UploadOptions {
  /** 上传字节进度百分比 */
  onProgress?: (percent: number) => void
  /** 中止上传信号 */
  signal?: AbortSignal
}

/**
 * 上传单个 PDF 并返回创建/复用的文档记录。
 *
 * @param file 用户选择的文件
 * @param options 进度回调与中止信号
 * @returns 服务端返回的文档记录
 */
export function uploadDocument(file: File, options: UploadOptions = {}): Promise<Document> {
  return new Promise<Document>((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${API_BASE}/documents`)
    xhr.responseType = 'text'

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) {
        options.onProgress?.(Math.round((event.loaded / event.total) * 100))
      }
    }

    xhr.onload = () => {
      let body: (Document & ApiErrorPayload) | null = null
      try {
        body = xhr.responseText ? JSON.parse(xhr.responseText) : null
      } catch {
        body = null
      }
      if (xhr.status >= 200 && xhr.status < 300 && body) {
        resolve(body as Document)
        return
      }
      reject(
        new ApiError(
          body?.error?.message ?? `上传失败（HTTP ${xhr.status}）`,
          xhr.status,
          body?.error?.code,
          body?.error?.details ?? {},
        ),
      )
    }

    xhr.onerror = () => {
      reject(new ApiError('上传失败，请检查本地服务后重试。', 0, 'NETWORK_ERROR'))
    }

    xhr.onabort = () => {
      reject(new DOMException('上传已取消', 'AbortError'))
    }

    options.signal?.addEventListener(
      'abort',
      () => {
        xhr.abort()
      },
      { once: true },
    )

    const form = new FormData()
    form.append('file', file)
    xhr.send(form)
  })
}
