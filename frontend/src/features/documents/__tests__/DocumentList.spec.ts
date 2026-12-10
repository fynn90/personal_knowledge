/**
 * 文档列表：加载、空、错误、搜索与无结果状态测试。
 */

import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import DocumentList from '@/features/documents/DocumentList.vue'
import { buildDocument } from '@/test/fixtures'

function mountList(overrides: Record<string, unknown> = {}) {
  return mount(DocumentList, {
    props: {
      documents: [],
      loading: false,
      error: false,
      searchTerm: '',
      ...overrides,
    },
  })
}

describe('DocumentList', () => {
  it('首次加载展示骨架卡片而不是空状态', () => {
    const wrapper = mountList({ loading: true })

    expect(wrapper.find('ul[aria-label="正在加载文档"]').exists()).toBe(true)
    expect(wrapper.text()).not.toContain('还没有文档')
  })

  it('空列表展示空状态并可打开导入', async () => {
    const wrapper = mountList()

    expect(wrapper.text()).toContain('还没有文档')
    expect(wrapper.text()).toContain('导入第一份 PDF 文档')

    const button = wrapper
      .findAll('button')
      .find((item) => item.text().includes('导入文档'))
    await button?.trigger('click')
    expect(wrapper.emitted('import')).toBeTruthy()
  })

  it('加载失败展示错误与重试，不误报为空', async () => {
    const wrapper = mountList({ error: true })

    expect(wrapper.text()).toContain('无法加载文档列表')
    expect(wrapper.text()).not.toContain('还没有文档')

    const retry = wrapper.findAll('button').find((item) => item.text().includes('重试'))
    await retry?.trigger('click')
    expect(wrapper.emitted('retry')).toBeTruthy()
  })

  it('有文档时展示数量、搜索与卡片', async () => {
    const documents = [
      buildDocument({ id: 'a', name: 'Claude Code 源码解析' }),
      buildDocument({ id: 'b', name: 'RAG 评估笔记' }),
    ]
    const wrapper = mountList({ documents })

    expect(wrapper.text()).toContain('共 2 篇')
    expect(wrapper.find('input[aria-label="搜索文档名称"]').exists()).toBe(true)
    expect(wrapper.findAll('[data-document-id]')).toHaveLength(2)

    await wrapper.setProps({ searchTerm: 'RAG' })
    expect(wrapper.text()).toContain('找到 1 篇')
    expect(wrapper.findAll('[data-document-id]')).toHaveLength(1)
    expect(wrapper.text()).toContain('RAG 评估笔记')
  })

  it('搜索无结果展示专用空状态并可清除搜索', async () => {
    const wrapper = mountList({
      documents: [buildDocument({ name: 'Claude Code 源码解析' })],
      searchTerm: '不存在',
    })

    expect(wrapper.text()).toContain('没有找到匹配的文档')
    expect(wrapper.text()).not.toContain('还没有文档')

    const clear = wrapper.findAll('button').find((item) => item.text().includes('清除搜索'))
    await clear?.trigger('click')
    expect(wrapper.emitted('update:searchTerm')?.[0]).toEqual([''])
  })

  it('搜索输入与 Esc 清除会向上传递', async () => {
    const wrapper = mountList({
      documents: [buildDocument()],
      searchTerm: '测试',
    })
    const input = wrapper.get('input[aria-label="搜索文档名称"]')

    await input.setValue('架构')
    expect(wrapper.emitted('update:searchTerm')?.[0]).toEqual(['架构'])

    await input.trigger('keydown', { key: 'Escape' })
    expect(wrapper.emitted('update:searchTerm')?.at(-1)).toEqual([''])
  })
})
