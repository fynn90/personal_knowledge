/**
 * 文档 API：上传进度、中止与错误 details 测试。
 */

import { afterEach, describe, expect, it, vi } from 'vitest'

import { ApiError, apiFetch } from '@/api/client'
import { uploadDocument } from '@/api/documents'
import { buildDocument } from '@/test/fixtures'

class FakeXhr {
  static last: FakeXhr

  upload = {
    onprogress: null as ((event: ProgressEvent) => void) | null,
  }

  status = 0
  responseText = ''
  onload: (() => void) | null = null
  onerror: (() => void) | null = null
  onabort: (() => void) | null = null
  open = vi.fn()
  send = vi.fn()
  abort = vi.fn(() => this.onabort?.())

  constructor() {
    FakeXhr.last = this
  }

  emitProgress(loaded: number, total: number): void {
    this.upload.onprogress?.({
      lengthComputable: true,
      loaded,
      total,
    } as ProgressEvent)
  }

  respond(status: number, body: unknown): void {
    this.status = status
    this.responseText = JSON.stringify(body)
    this.onload?.()
  }
}

const file = new File(['%PDF-1.4'], '文档.pdf', { type: 'application/pdf' })

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('uploadDocument', () => {
  it('上报上传进度并解析成功响应', async () => {
    vi.stubGlobal('XMLHttpRequest', FakeXhr)
    const progress: number[] = []

    const promise = uploadDocument(file, {
      onProgress: (percent) => progress.push(percent),
    })
    const xhr = FakeXhr.last
    xhr.emitProgress(50, 100)
    const document = buildDocument()
    xhr.respond(202, document)

    await expect(promise).resolves.toMatchObject({ id: document.id })
    expect(progress).toEqual([50])
    expect(xhr.open).toHaveBeenCalledWith('POST', '/api/v1/documents')
  })

  it('把非 2xx 响应转换为带 details 的 ApiError', async () => {
    vi.stubGlobal('XMLHttpRequest', FakeXhr)
    const promise = uploadDocument(file)

    FakeXhr.last.respond(409, {
      error: {
        code: 'DUPLICATE_DOCUMENT',
        message: '该文档已导入过',
        details: { document: { id: 'doc-existing' } },
      },
    })

    await expect(promise).rejects.toMatchObject({
      status: 409,
      code: 'DUPLICATE_DOCUMENT',
      details: { document: { id: 'doc-existing' } },
    })
  })

  it('中止信号会取消上传', async () => {
    vi.stubGlobal('XMLHttpRequest', FakeXhr)
    const controller = new AbortController()
    const promise = uploadDocument(file, { signal: controller.signal })

    controller.abort()

    await expect(promise).rejects.toMatchObject({ name: 'AbortError' })
    expect(FakeXhr.last.abort).toHaveBeenCalled()
  })
})

describe('apiFetch', () => {
  it('错误响应保留 code 与 details', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: {
              code: 'CONFIG_INCOMPLETE',
              message: '导入文档需要先完成 Embedding 模型配置。',
              details: { missing: { embedding: ['api_key'] } },
            },
          }),
          { status: 422, headers: { 'content-type': 'application/json' } },
        ),
      ),
    )

    const error = await apiFetch('/documents').catch((reason: unknown) => reason)

    expect(error).toBeInstanceOf(ApiError)
    const apiError = error as ApiError
    expect(apiError.code).toBe('CONFIG_INCOMPLETE')
    expect(apiError.details.missing).toEqual({ embedding: ['api_key'] })
  })
})
