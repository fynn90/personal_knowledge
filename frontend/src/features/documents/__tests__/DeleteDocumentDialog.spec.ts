/**
 * 删除确认弹窗：文案、默认焦点、删除成功与失败测试。
 */

import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from '@/api/client'
import DeleteDocumentDialog from '@/features/documents/DeleteDocumentDialog.vue'
import { buildDocument } from '@/test/fixtures'

const mutation = vi.hoisted(() => ({
  mutateAsync: vi.fn(),
  isPending: { value: false },
}))

vi.mock('@/composables/useDocuments', () => ({
  useDeleteDocumentMutation: () => mutation,
}))

function mountDialog(status = buildDocument().status) {
  return mount(DeleteDocumentDialog, {
    props: { document: buildDocument({ status }) },
    attachTo: document.body,
  })
}

function findButton(text: string): HTMLButtonElement | undefined {
  return Array.from(document.querySelectorAll('button')).find(
    (button) => button.textContent?.trim() === text,
  ) as HTMLButtonElement | undefined
}

beforeEach(() => {
  mutation.mutateAsync.mockReset()
  mutation.isPending.value = false
})

afterEach(() => {
  document.body.innerHTML = ''
})

describe('DeleteDocumentDialog', () => {
  it('已完成文档说明删除范围且默认焦点在取消', async () => {
    const wrapper = mountDialog('completed')
    await flushPromises()

    expect(document.body.textContent).toContain('删除后将同时移除原始文件、文档信息和向量索引')
    expect(document.body.textContent).toContain('无法恢复')
    await vi.waitFor(() => {
      expect(document.activeElement?.textContent?.trim()).toBe('取消')
    })

    wrapper.unmount()
  })

  it('处理中与待确认文档说明会先取消导入', async () => {
    const processing = mountDialog('processing')
    await flushPromises()
    expect(document.body.textContent).toContain('删除将取消导入并移除已生成的数据')
    processing.unmount()
    document.body.innerHTML = ''

    const pending = mountDialog('pending_confirmation')
    await flushPromises()
    expect(document.body.textContent).toContain('等待相似确认')
    pending.unmount()
  })

  it('删除成功通知父组件', async () => {
    mutation.mutateAsync.mockResolvedValue(undefined)
    const wrapper = mountDialog('completed')
    await flushPromises()

    findButton('删除文档')?.click()
    await flushPromises()

    expect(mutation.mutateAsync).toHaveBeenCalledWith('doc-1')
    expect(wrapper.emitted('deleted')?.[0]).toEqual(['doc-1'])
    wrapper.unmount()
  })

  it('删除失败保留弹窗并显示可读错误', async () => {
    mutation.mutateAsync.mockRejectedValue(
      new ApiError('删除失败，请重试。', 500, 'DELETE_FAILED'),
    )
    const wrapper = mountDialog('completed')
    await flushPromises()

    findButton('删除文档')?.click()
    await flushPromises()

    expect(document.body.textContent).toContain('删除失败，请重试。')
    expect(wrapper.emitted('deleted')).toBeUndefined()
    wrapper.unmount()
  })

  it('404 视为文档已删除并通知父组件', async () => {
    mutation.mutateAsync.mockRejectedValue(
      new ApiError('文档不存在', 404, 'DOCUMENT_NOT_FOUND'),
    )
    const wrapper = mountDialog('completed')
    await flushPromises()

    findButton('删除文档')?.click()
    await flushPromises()

    expect(wrapper.emitted('deleted')?.[0]).toEqual(['doc-1'])
    wrapper.unmount()
  })
})
