/**
 * 导入弹窗状态机：配置门控、选择、上传、重复、相似、成功与失败。
 */

import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from '@/api/client'
import type { Document } from '@/api/documents'
import ImportDialog from '@/features/import/ImportDialog.vue'
import { buildDocument, buildDocumentRef } from '@/test/fixtures'

const mocks = vi.hoisted(() => ({
  documentData: { value: null as Document | null } as { value: Document | null },
  documentError: { value: null as unknown },
  settingsData: { value: null as unknown },
  settingsPending: { value: false },
  settingsFetching: { value: false },
  settingsError: { value: false },
  settingsRefetchError: { value: false },
  refetchSettings: vi.fn(),
  refetchDocument: vi.fn(),
  healthError: { value: false },
  configuration: null as unknown,
  uploadDocument: vi.fn(),
  deleteDocument: vi.fn(),
  cancelMutate: vi.fn(),
  retryMutate: vi.fn(),
  decideMutate: vi.fn(),
  confirmMutate: vi.fn(),
}))

vi.mock('@/composables/useDocuments', () => ({
  useDocumentQuery: () => ({
    data: mocks.documentData,
    isError: mocks.documentError,
    error: mocks.documentError,
    refetch: mocks.refetchDocument,
  }),
  useCancelDocumentMutation: () => ({
    isPending: { value: false },
    mutateAsync: mocks.cancelMutate,
  }),
  useRetryDocumentMutation: () => ({
    isPending: { value: false },
    mutateAsync: mocks.retryMutate,
  }),
  useDecideSimilarityMutation: () => ({
    isPending: { value: false },
    mutateAsync: mocks.decideMutate,
  }),
  useConfirmDocumentMutation: () => ({
    isPending: { value: false },
    mutateAsync: mocks.confirmMutate,
  }),
  setDocumentCache: vi.fn(),
  invalidateDocuments: vi.fn(),
}))

vi.mock('@/composables/useSettings', () => ({
  useSettingsQuery: () => ({
    data: mocks.settingsData,
    isPending: mocks.settingsPending,
    isFetching: mocks.settingsFetching,
    isError: mocks.settingsError,
    isRefetchError: mocks.settingsRefetchError,
    refetch: mocks.refetchSettings,
  }),
  getConfigurationState: () => mocks.configuration,
}))

vi.mock('@/composables/useHealth', () => ({
  useHealth: () => ({ isError: mocks.healthError }),
}))

vi.mock('@/api/documents', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/documents')>()
  return {
    ...actual,
    uploadDocument: mocks.uploadDocument,
    deleteDocument: mocks.deleteDocument,
  }
})

function configuredState(embedding = true, llm = true) {
  return {
    embedding: { key: 'embedding', configured: embedding, missingFields: [] },
    llm: { key: 'llm', configured: llm, missingFields: [] },
    completedCount: Number(embedding) + Number(llm),
    missingServices: [],
    firstUnconfigured: null,
    allConfigured: embedding && llm,
  }
}

function mountDialog(initialDocumentId: string | null = null) {
  const queryClient = new QueryClient()
  return mount(ImportDialog, {
    props: { initialDocumentId },
    global: {
      plugins: [createPinia(), [VueQueryPlugin, { queryClient }]],
    },
    attachTo: document.body,
  })
}

function findButton(text: string): HTMLButtonElement | undefined {
  return Array.from(document.querySelectorAll('button')).find(
    (button) => button.textContent?.trim() === text,
  ) as HTMLButtonElement | undefined
}

async function chooseFile(name = '文档.pdf'): Promise<void> {
  const input = document.querySelector('input[type="file"]') as HTMLInputElement
  const file = new File(['%PDF-1.4'], name, { type: 'application/pdf' })
  Object.defineProperty(input, 'files', { value: [file], configurable: true })
  input.dispatchEvent(new Event('change', { bubbles: true }))
  await flushPromises()
}

beforeEach(() => {
  vi.clearAllMocks()
  mocks.documentData.value = null
  mocks.documentError.value = null
  mocks.settingsData.value = {}
  mocks.settingsPending.value = false
  mocks.settingsFetching.value = false
  mocks.settingsError.value = false
  mocks.settingsRefetchError.value = false
  mocks.healthError.value = false
  mocks.configuration = configuredState()
})

afterEach(() => {
  vi.restoreAllMocks()
  document.body.innerHTML = ''
})

describe('ImportDialog', () => {
  it('缺少 Embedding 配置时阻断导入并可去配置', async () => {
    mocks.configuration = configuredState(false)
    const wrapper = mountDialog()
    await flushPromises()

    expect(document.body.textContent).toContain('无法导入文档')
    expect(document.body.textContent).toContain('Embedding 模型配置')

    findButton('去配置')?.click()
    expect(wrapper.emitted('configure')).toBeTruthy()
    wrapper.unmount()
  })

  it('配置就绪时进入选择文件，上传后进入任务读取', async () => {
    const processing = buildDocument({ status: 'processing', name: '新文档' })
    mocks.uploadDocument.mockResolvedValue(processing)
    const wrapper = mountDialog()
    await flushPromises()

    expect(document.body.textContent).toContain('选择或拖拽 PDF 文件')
    expect(findButton('开始导入')?.disabled).toBe(true)

    await chooseFile()
    expect(findButton('开始导入')?.disabled).toBe(false)
    findButton('开始导入')?.click()
    await flushPromises()

    expect(mocks.uploadDocument).toHaveBeenCalledTimes(1)
    expect(document.body.textContent).toContain('正在读取任务状态')
    wrapper.unmount()
  })

  it('上传命中完全重复时展示已有文档并可定位', async () => {
    const existing = buildDocumentRef()
    mocks.uploadDocument.mockRejectedValue(
      new ApiError('该文档已导入过', 409, 'DUPLICATE_DOCUMENT', {
        document: existing,
      }),
    )
    const wrapper = mountDialog()
    await flushPromises()

    await chooseFile()
    findButton('开始导入')?.click()
    await flushPromises()

    expect(document.body.textContent).toContain('该文档已导入过')
    expect(document.body.textContent).toContain('《已有文档》')

    findButton('查看已有文档')?.click()
    expect(wrapper.emitted('locate')?.[0]).toEqual([existing.id])
    wrapper.unmount()
  })

  it('成功确认展示名称/字数/页数，确认后通知父组件', async () => {
    const completed = buildDocument({ name: '识别名称' })
    mocks.documentData.value = completed
    mocks.confirmMutate.mockResolvedValue({ ...completed, name: '识别名称' })
    const wrapper = mountDialog('doc-1')
    await flushPromises()

    expect(document.body.textContent).toContain('导入成功')
    expect(document.body.textContent).toContain('1,234 字')
    expect(document.body.textContent).toContain('10 页')
    expect(
      (document.querySelector('#document-name') as HTMLInputElement).value,
    ).toBe('识别名称')

    findButton('确认')?.click()
    await flushPromises()

    expect(mocks.confirmMutate).toHaveBeenCalledWith({
      id: 'doc-1',
      name: '识别名称',
    })
    expect(wrapper.emitted('confirmed')?.[0]?.[0]).toEqual(
      expect.objectContaining({ id: 'doc-1' }),
    )
    wrapper.unmount()
  })

  it('待确认时仍然导入会提交继续决策', async () => {
    const pending = buildDocument({
      status: 'pending_confirmation',
      current_step: 'duplicate_check',
      similar_documents: [buildDocumentRef()],
    })
    mocks.documentData.value = pending
    mocks.decideMutate.mockResolvedValue({
      ...pending,
      status: 'processing',
    })
    const wrapper = mountDialog('doc-1')
    await flushPromises()

    expect(document.body.textContent).toContain('发现相似文档')
    findButton('仍然导入')?.click()
    await flushPromises()

    expect(mocks.decideMutate).toHaveBeenCalledWith({
      id: 'doc-1',
      action: 'continue',
    })
    wrapper.unmount()
  })

  it('失败记录可重试', async () => {
    const failed = buildDocument({
      status: 'failed',
      failed_step: 'embedding',
      error_code: 'EMBEDDING_UNAVAILABLE',
      error_message: '无法连接 Embedding 服务，请检查 Base URL 和网络。',
      retryable: true,
    })
    mocks.documentData.value = failed
    mocks.retryMutate.mockResolvedValue({ ...failed, status: 'processing' })
    const wrapper = mountDialog('doc-1')
    await flushPromises()

    expect(document.body.textContent).toContain('失败步骤：向量化')
    findButton('重试导入')?.click()
    await flushPromises()

    expect(mocks.retryMutate).toHaveBeenCalledWith('doc-1')
    wrapper.unmount()
  })
})
