/**
 * 后台导入状态提示测试。
 */

import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { defineComponent, nextTick, ref, type Ref } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { Document } from '@/api/documents'
import { useImportNotifications } from '@/features/documents/useImportNotifications'
import { useToastStore } from '@/stores/toast'
import { buildDocument } from '@/test/fixtures'

const api = vi.hoisted(() => ({
  getDocument: vi.fn(),
  deleteDocument: vi.fn(),
}))

vi.mock('@/api/documents', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/documents')>()
  return {
    ...actual,
    getDocument: api.getDocument,
    deleteDocument: api.deleteDocument,
  }
})

function mountComposable(
  initial: Document[],
  dialogOpen = false,
): {
  documents: Ref<Document[]>
  toast: ReturnType<typeof useToastStore>
  openDialog: Ref<boolean>
} {
  const documents = ref(initial)
  const openDialog = ref(dialogOpen)
  const TestComponent = defineComponent({
    setup() {
      useImportNotifications(documents, openDialog)
      return () => null
    },
  })
  const pinia = createPinia()
  mount(TestComponent, { global: { plugins: [pinia] } })
  return { documents, toast: useToastStore(pinia), openDialog }
}

beforeEach(() => {
  api.getDocument.mockReset()
  api.deleteDocument.mockReset()
})

describe('useImportNotifications', () => {
  it('弹窗关闭时提示后台完成', async () => {
    const processing = buildDocument({ status: 'processing' })
    const { documents, toast } = mountComposable([processing])

    documents.value = [buildDocument({ status: 'completed', name: '后台文档' })]
    await nextTick()

    expect(toast.items.map((item) => item.message)).toContain('《后台文档》导入成功')
  })

  it('弹窗打开时不重复提示', async () => {
    const processing = buildDocument({ status: 'processing' })
    const { documents } = mountComposable([processing], true)

    documents.value = [buildDocument({ status: 'completed' })]

    expect(api.getDocument).not.toHaveBeenCalled()
  })

  it('活动记录消失时识别正文重复并清理瞬态记录', async () => {
    const processing = buildDocument({ id: 'dup-id', status: 'processing' })
    const duplicate = buildDocument({
      id: 'dup-id',
      status: 'duplicate',
      name: '重复文档',
    })
    api.getDocument.mockResolvedValue(duplicate)
    api.deleteDocument.mockResolvedValue(undefined)
    const { documents, toast } = mountComposable([processing])

    documents.value = []
    await flushPromises()

    expect(api.getDocument).toHaveBeenCalledWith('dup-id')
    expect(api.deleteDocument).toHaveBeenCalledWith('dup-id')
    expect(toast.items.map((item) => item.message)).toContain(
      '《重复文档》已导入过，本次导入已停止。',
    )
  })
})
