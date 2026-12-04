/**
 * 配置表单测试：校验、密钥条件必填、请求载荷与保存结果。
 */

import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { Settings } from '@/api/settings'
import SettingsForm from '@/features/settings/SettingsForm.vue'

const apiMocks = vi.hoisted(() => ({
  getSettings: vi.fn(),
  updateSettings: vi.fn(),
}))

vi.mock('@/api/settings', () => ({
  getSettings: apiMocks.getSettings,
  updateSettings: apiMocks.updateSettings,
}))

/** 构造配置响应 */
function buildSettings(apiKeyConfigured = true): Settings {
  return {
    embedding: {
      provider: 'openai_compatible',
      base_url: 'https://api.example.com/v1',
      model: 'text-embedding-3-small',
      dimension: 1536,
      api_key_configured: apiKeyConfigured,
    },
    llm: {
      provider: 'openai_compatible',
      base_url: 'https://api.example.com/v1',
      model: 'gpt-4.1-mini',
      api_key_configured: apiKeyConfigured,
    },
  }
}

/** 挂载表单并提供独立的 QueryClient 与 Pinia */
function mountForm() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const wrapper = mount(SettingsForm, {
    global: {
      plugins: [createPinia(), [VueQueryPlugin, { queryClient }]],
    },
    attachTo: document.body,
  })
  return { wrapper, queryClient }
}

/** 等待配置查询完成并渲染表单 */
async function waitForForm(wrapper: VueWrapper) {
  await vi.waitFor(() => {
    expect(wrapper.find('#embedding-base-url').exists()).toBe(true)
  })
}

/** 触发表单暴露的 submit */
function submit(wrapper: VueWrapper) {
  ;(wrapper.vm as unknown as { submit: () => void }).submit()
}

beforeEach(() => {
  apiMocks.getSettings.mockReset()
  apiMocks.updateSettings.mockReset()
})

afterEach(() => {
  document.body.innerHTML = ''
})

describe('SettingsForm', () => {
  it('校验失败时显示字段错误、聚焦第一个错误且不提交', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(true))
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    await wrapper.find('#embedding-base-url').setValue('')
    submit(wrapper)
    await flushPromises()
    await nextTick()

    expect(wrapper.text()).toContain('请填写 Base URL')
    expect((document.activeElement as HTMLElement | null)?.id).toBe('embedding-base-url')

    expect(apiMocks.updateSettings).not.toHaveBeenCalled()

    wrapper.unmount()
    queryClient.clear()
  })

  it('未配置 API Key 时必填，填写后随请求发送', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(false))
    apiMocks.updateSettings.mockResolvedValue(buildSettings(true))
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    submit(wrapper)
    await flushPromises()
    await nextTick()
    expect(wrapper.text()).toContain('请输入 API Key')
    expect(apiMocks.updateSettings).not.toHaveBeenCalled()

    await wrapper.find('#embedding-api-key').setValue('sk-embedding')
    await wrapper.find('#llm-api-key').setValue('sk-llm')
    submit(wrapper)
    await vi.waitFor(() => expect(apiMocks.updateSettings).toHaveBeenCalledTimes(1))

    const payload = apiMocks.updateSettings.mock.calls[0]?.[0] as {
      embedding: { api_key?: string }
      llm: { api_key?: string }
    }
    expect(payload.embedding.api_key).toBe('sk-embedding')
    expect(payload.llm.api_key).toBe('sk-llm')

    wrapper.unmount()
    queryClient.clear()
  })

  it('保存成功后清空密钥并发出 saved', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(false))
    apiMocks.updateSettings.mockResolvedValue(buildSettings(true))
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    await wrapper.find('#embedding-api-key').setValue('sk-embedding')
    await wrapper.find('#llm-api-key').setValue('sk-llm')
    submit(wrapper)

    await vi.waitFor(() => expect(wrapper.emitted('saved')).toBeTruthy())
    const embeddingKey = wrapper.find('#embedding-api-key').element as HTMLInputElement
    const llmKey = wrapper.find('#llm-api-key').element as HTMLInputElement
    expect(embeddingKey.value).toBe('')
    expect(llmKey.value).toBe('')

    wrapper.unmount()
    queryClient.clear()
  })

  it('保存失败时保留输入并发出 save-error', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(true))
    apiMocks.updateSettings.mockRejectedValue(new Error('网络错误'))
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    submit(wrapper)

    await vi.waitFor(() => {
      const events = wrapper.emitted('save-error') as [string | null][] | undefined
      expect(events?.at(-1)?.[0]).toBe('网络错误')
    })
    const baseUrl = wrapper.find('#embedding-base-url').element as HTMLInputElement
    expect(baseUrl.value).toBe('https://api.example.com/v1')

    wrapper.unmount()
    queryClient.clear()
  })
})
