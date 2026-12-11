/**
 * 文档卡片：状态、元信息、点击与删除按钮测试。
 */

import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import DocumentCard from '@/features/documents/DocumentCard.vue'
import { buildDocument, buildDocumentRef } from '@/test/fixtures'

describe('DocumentCard', () => {
  it('已完成卡片展示页数与字数且不可点击', async () => {
    const wrapper = mount(DocumentCard, {
      props: { document: buildDocument() },
    })

    expect(wrapper.text()).toContain('测试文档')
    expect(wrapper.text()).toContain('10 页')
    expect(wrapper.text()).toContain('1,234 字')
    expect(wrapper.text()).toContain('上传于')
    expect(wrapper.find('article').attributes('role')).toBeUndefined()
    expect(wrapper.find('article').attributes('tabindex')).toBeUndefined()

    // 图标与标题位于同一行，标题最多两行，并可通过原生气泡查看全名
    const icon = wrapper.get('article div[aria-hidden="true"]')
    const title = wrapper.get('article h3')
    expect(icon.element.parentElement?.contains(title.element)).toBe(true)
    expect(title.classes()).toContain('line-clamp-2')
    expect(title.attributes('title')).toBe('测试文档')

    await wrapper.find('article').trigger('click')
    expect(wrapper.emitted('open')).toBeUndefined()
  })

  it('处理中卡片展示当前步骤与块级进度，点击可打开', async () => {
    const wrapper = mount(DocumentCard, {
      props: {
        document: buildDocument({
          status: 'processing',
          current_step: 'embedding',
          step_status: 'running',
          progress_done: 120,
          progress_total: 480,
          character_count: null,
          completed_at: null,
        }),
      },
    })

    expect(wrapper.text()).toContain('处理中 · 向量化')
    expect(wrapper.text()).toContain('已处理 120/480 块')
    expect(wrapper.text()).not.toContain('字')
    expect(wrapper.find('article').attributes('role')).toBe('button')

    await wrapper.find('article').trigger('click')
    expect(wrapper.emitted('open')?.[0]).toEqual([expect.objectContaining({ id: 'doc-1' })])

    await wrapper.find('article').trigger('keydown', { key: 'Enter' })
    expect(wrapper.emitted('open')?.length).toBe(2)
  })

  it('待确认卡片展示相似文档说明', () => {
    const wrapper = mount(DocumentCard, {
      props: {
        document: buildDocument({
          status: 'pending_confirmation',
          current_step: 'duplicate_check',
          similar_documents: [buildDocumentRef()],
        }),
      },
    })

    expect(wrapper.text()).toContain('待确认')
    expect(wrapper.text()).toContain('发现相似文档《已有文档》')
  })

  it('失败卡片展示失败步骤', () => {
    const wrapper = mount(DocumentCard, {
      props: {
        document: buildDocument({
          status: 'failed',
          failed_step: 'embedding',
          error_code: 'EMBEDDING_UNAVAILABLE',
          retryable: true,
        }),
      },
    })

    expect(wrapper.text()).toContain('导入失败 · 向量化')
  })

  it('删除按钮有可读名称且不触发卡片打开', async () => {
    const wrapper = mount(DocumentCard, {
      props: { document: buildDocument({ status: 'processing' }) },
    })
    const deleteButton = wrapper.get('button[aria-label="删除文档《测试文档》"]')

    await deleteButton.trigger('click')

    expect(wrapper.emitted('delete')?.[0]).toEqual([
      expect.objectContaining({ id: 'doc-1' }),
    ])
    expect(wrapper.emitted('open')).toBeUndefined()
  })
})
