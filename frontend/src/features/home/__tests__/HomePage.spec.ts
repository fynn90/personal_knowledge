/**
 * 首页：真实数据、搜索、空状态与删除入口测试。
 */

import { mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { ref } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { Document } from '@/api/documents'
import HomePage from '@/features/home/HomePage.vue'
import { buildDocument } from '@/test/fixtures'

const mocks = vi.hoisted(() => ({
  documents: { value: null as unknown },
  pending: { value: false },
  fetching: { value: false },
  listError: { value: false },
  refetchError: { value: false },
  refetchDocuments: vi.fn(),
  settingsPending: { value: false },
  settingsFetching: { value: false },
  settingsError: { value: false },
  settingsRefetchError: { value: false },
  refetchSettings: vi.fn(),
  healthData: { value: null as unknown },
  healthPending: { value: false },
  healthError: { value: false },
  configuration: {
    embedding: { key: 'embedding', configured: true, missingFields: [] },
    llm: { key: 'llm', configured: true, missingFields: [] },
    completedCount: 2,
    missingServices: [],
    firstUnconfigured: null,
    allConfigured: true,
  },
  deleteMutate: vi.fn(),
}))

vi.mock('@/composables/useDocuments', () => ({
  useDocumentsQuery: () => ({
    data: mocks.documents,
    isPending: mocks.pending,
    isFetching: mocks.fetching,
    isError: mocks.listError,
    isRefetchError: mocks.refetchError,
    refetch: mocks.refetchDocuments,
  }),
  useDeleteDocumentMutation: () => ({
    isPending: { value: false },
    mutateAsync: mocks.deleteMutate,
  }),
}))

vi.mock('@/composables/useSettings', () => ({
  useSettingsQuery: () => ({
    data: { value: {} },
    isPending: mocks.settingsPending,
    isFetching: mocks.settingsFetching,
    isError: mocks.settingsError,
    isRefetchError: mocks.settingsRefetchError,
    refetch: mocks.refetchSettings,
  }),
  getConfigurationState: () => mocks.configuration,
}))

vi.mock('@/composables/useHealth', () => ({
  useHealth: () => ({
    data: mocks.healthData,
    isPending: mocks.healthPending,
    isError: mocks.healthError,
  }),
}))

function setDocuments(items: Document[]): void {
  mocks.documents.value = {
    items,
    total: items.length,
    active_import_id: null,
  }
}

function mountPage() {
  return mount(HomePage, {
    global: { plugins: [createPinia()] },
    attachTo: document.body,
  })
}

beforeEach(() => {
  vi.clearAllMocks()
  // 必须是真正的 Vue ref，模板中才会自动解包布尔值/数据。
  mocks.documents = ref(null) as typeof mocks.documents
  mocks.pending = ref(false) as typeof mocks.pending
  mocks.fetching = ref(false) as typeof mocks.fetching
  mocks.listError = ref(false) as typeof mocks.listError
  mocks.refetchError = ref(false) as typeof mocks.refetchError
  mocks.settingsPending = ref(false) as typeof mocks.settingsPending
  mocks.settingsFetching = ref(false) as typeof mocks.settingsFetching
  mocks.settingsError = ref(false) as typeof mocks.settingsError
  mocks.settingsRefetchError = ref(false) as typeof mocks.settingsRefetchError
  mocks.healthPending = ref(false) as typeof mocks.healthPending
  mocks.healthError = ref(false) as typeof mocks.healthError
  mocks.healthData = ref({
    status: 'ok',
    version: '0.1.0',
    config_path: '',
  }) as typeof mocks.healthData
  setDocuments([buildDocument({ name: 'Claude Code 源码解析' })])
})

afterEach(() => {
  document.body.innerHTML = ''
})

describe('HomePage', () => {
  it('展示真实文档且不残留示例数据标识', () => {
    const wrapper = mountPage()

    expect(wrapper.text()).toContain('Claude Code 源码解析')
    expect(wrapper.text()).toContain('共 1 篇')
    expect(wrapper.text()).not.toContain('示例数据')
    expect(wrapper.text()).not.toContain('当前展示示例文档')
    wrapper.unmount()
  })

  it('名称搜索即时过滤并展示无结果状态', async () => {
    const wrapper = mountPage()
    const input = wrapper.get('input[aria-label="搜索文档名称"]')

    await input.setValue('RAG')

    expect(wrapper.text()).toContain('没有找到匹配的文档')
    expect(wrapper.text()).toContain('找到 0 篇')
    expect(wrapper.text()).not.toContain('Claude Code 源码解析')
    wrapper.unmount()
  })

  it('空列表展示空状态', () => {
    setDocuments([])
    const wrapper = mountPage()

    expect(wrapper.text()).toContain('还没有文档')
    wrapper.unmount()
  })

  it('点击卡片删除按钮打开删除确认弹窗', async () => {
    const processing = buildDocument({ status: 'processing', current_step: 'parsing' })
    setDocuments([processing])
    const wrapper = mountPage()

    const deleteButton = wrapper.get('button[aria-label="删除文档《测试文档》"]')
    await deleteButton.trigger('click')
    await vi.waitFor(() => {
      expect(document.body.textContent).toContain('删除文档')
    })

    expect(document.body.textContent).toContain('该文档正在导入')
    wrapper.unmount()
  })
})
