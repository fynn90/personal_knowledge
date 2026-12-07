/**
 * 配置弹窗测试：步骤条、副标题、未保存提示、校验摘要与保存错误。
 */

import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { Settings } from '@/api/settings'
import SettingsDialog from '@/features/settings/SettingsDialog.vue'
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

/** 挂载弹窗并提供独立的 QueryClient 与 Pinia */
function mountDialog(props: Record<string, unknown> = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const wrapper = mount(SettingsDialog, {
    props,
    global: {
      plugins: [createPinia(), [VueQueryPlugin, { queryClient }]],
    },
    attachTo: document.body,
  })
  return { wrapper, queryClient }
}

/** 等待配置查询完成并渲染指定步骤的输入框 */
async function waitForForm(selector = '#embedding-base-url') {
  await vi.waitFor(() => {
    expect(document.querySelector(selector)).not.toBeNull()
  })
}

/** 修改输入框并触发 Vue 的 v-model 更新 */
async function setInputValue(selector: string, value: string) {
  const input = document.querySelector(selector) as HTMLInputElement
  input.value = value
  input.dispatchEvent(new Event('input', { bubbles: true }))
  await nextTick()
}

/** 按可见文字查找按钮 */
function findButton(text: string): HTMLButtonElement | null {
  return (
    Array.from(document.querySelectorAll('button')).find(
      (button) => button.textContent?.trim() === text,
    ) ?? null
  )
}

beforeEach(() => {
  apiMocks.getSettings.mockReset()
  apiMocks.updateSettings.mockReset()
})

afterEach(() => {
  vi.restoreAllMocks()
  document.body.innerHTML = ''
})

describe('SettingsDialog', () => {
  it('副标题说明两类模型分工且不能互相替代', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings())
    const { wrapper, queryClient } = mountDialog()
    await waitForForm()

    expect(document.body.textContent).toContain('Embedding 与 LLM 模型服务')
    expect(document.body.textContent).toContain('两者不能互相替代')

    wrapper.unmount()
    queryClient.clear()
  })

  it('步骤条按 Embedding → LLM → 确认保存推进', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings())
    const { wrapper, queryClient } = mountDialog()
    await waitForForm()

    const stepper = document.querySelector('[aria-label="配置步骤"]')
    expect(stepper?.textContent).toContain('Embedding')
    expect(stepper?.textContent).toContain('LLM')
    expect(stepper?.textContent).toContain('确认保存')

    findButton('下一步')?.click()
    await flushPromises()
    await nextTick()

    expect(document.querySelector('[aria-current="step"]')?.textContent).toContain(
      'LLM',
    )
    expect(document.querySelector('#llm-base-url')).not.toBeNull()

    findButton('下一步')?.click()
    await flushPromises()
    await nextTick()

    expect(document.querySelector('[aria-current="step"]')?.textContent).toContain(
      '确认保存',
    )
    expect(findButton('保存配置')).not.toBeNull()

    wrapper.unmount()
    queryClient.clear()
  })

  it('initialSection 映射到初始步骤', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings())
    const { wrapper, queryClient } = mountDialog({ initialSection: 'llm' })
    await waitForForm('#llm-base-url')

    expect(wrapper.findComponent(SettingsForm).props('activeStep')).toBe('llm')
    expect(document.querySelector('[aria-current="step"]')?.textContent).toContain(
      'LLM',
    )

    wrapper.unmount()
    queryClient.clear()
  })

  it('修改表单后显示未保存提示', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings())
    const { wrapper, queryClient } = mountDialog()
    await waitForForm()

    await setInputValue('#embedding-base-url', 'https://api.changed.com/v1')

    expect(document.body.textContent).toContain('有未保存的修改')

    wrapper.unmount()
    queryClient.clear()
  })

  it('校验失败时在底部显示摘要，修改输入后消失', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(false))
    const { wrapper, queryClient } = mountDialog()
    await waitForForm()

    const form = wrapper.findComponent(SettingsForm).vm as unknown as {
      submit: () => void
    }
    form.submit()
    await flushPromises()
    await nextTick()

    expect(document.body.textContent).toContain('请补全标红的必填项后再保存。')

    await setInputValue('#embedding-api-key', 'sk-embedding')

    expect(document.body.textContent).not.toContain('请补全标红的必填项后再保存。')

    wrapper.unmount()
    queryClient.clear()
  })

  it('保存失败时显示保存错误，不同时显示校验摘要', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings())
    apiMocks.updateSettings.mockRejectedValue(new Error('模型配置不完整，无法保存。'))
    const { wrapper, queryClient } = mountDialog()
    await waitForForm()

    const form = wrapper.findComponent(SettingsForm).vm as unknown as {
      submit: () => void
    }
    form.submit()
    await flushPromises()
    await nextTick()

    expect(document.body.textContent).toContain('模型配置不完整，无法保存。')
    expect(document.body.textContent).not.toContain('请补全标红的必填项后再保存。')

    wrapper.unmount()
    queryClient.clear()
  })
})
