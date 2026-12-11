/**
 * 配置表单测试：步骤校验、密钥条件必填、请求载荷与保存结果。
 */

import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { Settings } from '@/api/settings'
import BaseSelect from '@/components/BaseSelect.vue'
import ConnectivityTestPanel from '@/features/settings/ConnectivityTestPanel.vue'
import SettingsForm from '@/features/settings/SettingsForm.vue'
import type { SettingsStepKey } from '@/features/settings/steps'

const apiMocks = vi.hoisted(() => ({
  getSettings: vi.fn(),
  updateSettings: vi.fn(),
}))

const connectivityMocks = vi.hoisted(() => ({
  testConnectivity: vi.fn(),
}))

vi.mock('@/api/settings', () => ({
  getSettings: apiMocks.getSettings,
  updateSettings: apiMocks.updateSettings,
}))

vi.mock('@/api/connectivity', () => ({
  testConnectivity: connectivityMocks.testConnectivity,
}))

/** 构造一次成功的测试结论 */
function successOutcome() {
  return {
    status: 'success',
    failure: null,
    configured_dimension: null,
    actual_dimension: null,
    empty_content: false,
    error_detail: null,
  }
}

/** 构造配置响应 */
function buildSettings(apiKeyConfigured = true): Settings {
  return {
    embedding: {
      protocol: 'openai_compatible',
      provider: 'openai_compatible',
      base_url: 'https://api.example.com/v1',
      model: 'text-embedding-3-small',
      dimension: 1536,
      api_version: '',
      api_key_configured: apiKeyConfigured,
    },
    llm: {
      protocol: 'openai_compatible',
      provider: 'openai_compatible',
      base_url: 'https://api.example.com/v1',
      model: 'gpt-4.1-mini',
      api_version: '',
      api_key_configured: apiKeyConfigured,
    },
  }
}

/** 挂载表单并提供独立的 QueryClient 与 Pinia */
function mountForm(activeStep: SettingsStepKey = 'embedding') {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const wrapper = mount(SettingsForm, {
    props: { activeStep },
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

/** 切换步骤并等待渲染 */
async function goToStep(wrapper: VueWrapper, step: SettingsStepKey) {
  await wrapper.setProps({ activeStep: step })
  await nextTick()
}

/** 触发一次校验与保存 */
function submit(wrapper: VueWrapper) {
  ;(wrapper.vm as unknown as { submit: () => void }).submit()
}

/** 触发单步校验 */
function validateStep(wrapper: VueWrapper, step: 'embedding' | 'llm'): boolean {
  return (
    wrapper.vm as unknown as {
      validateStep: (step: 'embedding' | 'llm') => boolean
    }
  ).validateStep(step)
}

/** 点击当前步骤的“测试连接”按钮 */
async function clickTest(wrapper: VueWrapper) {
  const panel = wrapper.findComponent(ConnectivityTestPanel)
  await panel.find('button').trigger('click')
}

/** 通过 BaseSelect 组件修改协议并触发 change */
async function selectProtocol(wrapper: VueWrapper, value: string) {
  const select = wrapper.findComponent(BaseSelect)
  select.vm.$emit('update:modelValue', value)
  select.vm.$emit('change', value)
  await nextTick()
}

beforeEach(() => {
  apiMocks.getSettings.mockReset()
  apiMocks.updateSettings.mockReset()
  connectivityMocks.testConnectivity.mockReset()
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
    expect(validateStep(wrapper, 'embedding')).toBe(true)

    await goToStep(wrapper, 'llm')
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
    expect(validateStep(wrapper, 'embedding')).toBe(true)

    await goToStep(wrapper, 'llm')
    await wrapper.find('#llm-api-key').setValue('sk-llm')
    submit(wrapper)

    await vi.waitFor(() => expect(wrapper.emitted('saved')).toBeTruthy())
    const llmKey = wrapper.find('#llm-api-key').element as HTMLInputElement
    expect(llmKey.value).toBe('')

    await goToStep(wrapper, 'embedding')
    const embeddingKey = wrapper.find('#embedding-api-key').element as HTMLInputElement
    expect(embeddingKey.value).toBe('')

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

  it('按步骤展示必需标签、用途说明与确认页信息', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(true))
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    const embeddingSection = wrapper.find('section')
    expect(embeddingSection.text()).toContain('Embedding 模型服务')
    expect(embeddingSection.text()).toContain('必需')
    expect(embeddingSection.text()).toContain('把文档内容和用户问题转换成向量')

    await goToStep(wrapper, 'llm')
    const llmSection = wrapper.find('section')
    expect(llmSection.text()).toContain('LLM 模型服务')
    expect(llmSection.text()).toContain('理解用户问题，决定是否检索或追问')

    await goToStep(wrapper, 'review')
    expect(wrapper.text()).toContain('text-embedding-3-small')
    expect(wrapper.text()).toContain('gpt-4.1-mini')
    expect(wrapper.text()).toContain('已填写完整')
    expect(wrapper.text()).toContain('调用模型时，文档片段和问题会发送到配置的服务地址')
    expect(wrapper.text()).toContain('保存只校验填写格式')

    const editButtons = wrapper.findAll('button').filter((button) => button.text() === '修改')
    expect(editButtons).toHaveLength(2)
    await editButtons[0]?.trigger('click')
    expect(wrapper.emitted('edit-step')?.[0]).toEqual(['embedding'])

    wrapper.unmount()
    queryClient.clear()
  })

  it('展示当前表单缺失项', async () => {
    const settings = buildSettings(true)
    settings.llm.model = ''
    settings.llm.api_key_configured = false
    apiMocks.getSettings.mockResolvedValue(settings)
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    await goToStep(wrapper, 'llm')
    const llmSection = wrapper.find('section')
    expect(llmSection.text()).toContain('未填写完整')
    expect(llmSection.text()).toContain('缺少：模型名称、API Key')

    wrapper.unmount()
    queryClient.clear()
  })

  it('填写后步骤状态与缺失项实时更新', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(false))
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    expect(wrapper.find('section').text()).toContain('未填写完整')
    expect(wrapper.find('section').text()).toContain('缺少：API Key')

    await wrapper.find('#embedding-api-key').setValue('sk-embedding')
    await nextTick()

    expect(wrapper.find('section').text()).toContain('已填写完整')
    expect(wrapper.find('section').text()).not.toContain('缺少：')

    wrapper.unmount()
    queryClient.clear()
  })

  it('API Key 已配置但模型缺失时，分组未配置且保存只要求补模型', async () => {
    const settings = buildSettings(true)
    settings.llm.model = ''
    apiMocks.getSettings.mockResolvedValue(settings)
    apiMocks.updateSettings.mockResolvedValue(buildSettings(true))

    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)
    await goToStep(wrapper, 'llm')

    const llmSection = wrapper.find('section')
    expect(llmSection.text()).toContain('未填写完整')
    expect(llmSection.text()).toContain('缺少：模型名称')
    expect(wrapper.find('#llm-api-key').attributes('placeholder')).toBe(
      '已配置，留空保持不变',
    )

    submit(wrapper)
    await flushPromises()
    await nextTick()

    expect(wrapper.text()).toContain('请填写模型名称')
    expect(wrapper.text()).not.toContain('请输入 API Key')
    expect(apiMocks.updateSettings).not.toHaveBeenCalled()

    await wrapper.find('#llm-model').setValue('gpt-4.1-mini')
    submit(wrapper)
    await vi.waitFor(() => expect(apiMocks.updateSettings).toHaveBeenCalledTimes(1))

    const payload = apiMocks.updateSettings.mock.calls[0]?.[0] as {
      llm: { api_key?: string }
    }
    expect(payload.llm.api_key).toBeUndefined()

    wrapper.unmount()
    queryClient.clear()
  })

  it('校验失败时发出底部摘要，修改输入后清除', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(true))
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    await wrapper.find('#embedding-base-url').setValue('')
    submit(wrapper)
    await flushPromises()

    const events = wrapper.emitted('validation-error') as [string | null][] | undefined
    expect(events?.at(-1)?.[0]).toBe('请补全标红的必填项后再保存。')

    await wrapper.find('#embedding-base-url').setValue('https://api.example.com/v1')
    await nextTick()

    expect(
      (wrapper.emitted('validation-error') as [string | null][]).at(-1)?.[0],
    ).toBeNull()

    wrapper.unmount()
    queryClient.clear()
  })

  it('validateStep 只校验当前步骤', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(true))
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    await wrapper.find('#embedding-base-url').setValue('')
    expect(validateStep(wrapper, 'embedding')).toBe(false)
    await nextTick()
    expect(wrapper.text()).toContain('请填写 Base URL')

    const events = wrapper.emitted('validation-error') as [string | null][] | undefined
    expect(events?.at(-1)?.[0]).toBe('请补全当前步骤的必填项后再继续。')

    expect(validateStep(wrapper, 'llm')).toBe(true)
    await nextTick()
    expect(wrapper.text()).not.toContain('请填写 Base URL')

    wrapper.unmount()
    queryClient.clear()
  })

  it('步骤内展示测试区，确认页只读且没有测试按钮', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(true))
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    expect(wrapper.findComponent(ConnectivityTestPanel).props('service')).toBe('embedding')
    expect(wrapper.text()).toContain('测试连接')

    await goToStep(wrapper, 'llm')
    expect(wrapper.findComponent(ConnectivityTestPanel).props('service')).toBe('llm')

    await goToStep(wrapper, 'review')
    expect(wrapper.text()).toContain('测试状态')
    expect(wrapper.text()).toContain('未测试')
    expect(wrapper.findAll('button').some((button) => button.text() === '测试连接')).toBe(
      false,
    )

    wrapper.unmount()
    queryClient.clear()
  })

  it('Embedding 协议不含 Anthropic，LLM 包含全部六项', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(true))
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    const embeddingOptions = wrapper
      .findComponent(BaseSelect)
      .props('options') as Array<{ value: string; label: string }>
    expect(embeddingOptions.map((option) => option.label)).not.toContain(
      'Anthropic（仅对话）',
    )

    await goToStep(wrapper, 'llm')
    const llmOptions = wrapper
      .findComponent(BaseSelect)
      .props('options') as Array<{ value: string; label: string }>
    expect(llmOptions.map((option) => option.label)).toContain('Anthropic（仅对话）')
    expect(llmOptions).toHaveLength(6)

    wrapper.unmount()
    queryClient.clear()
  })

  it('选择 Azure 时显示并校验 API 版本，切换其他协议后隐藏', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(true))
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    await selectProtocol(wrapper, 'azure_openai')

    expect(wrapper.find('#embedding-api-version').exists()).toBe(true)
    expect(validateStep(wrapper, 'embedding')).toBe(false)
    await nextTick()
    expect(wrapper.text()).toContain('请填写 API 版本')

    await selectProtocol(wrapper, 'openai_compatible')
    expect(wrapper.find('#embedding-api-version').exists()).toBe(false)

    wrapper.unmount()
    queryClient.clear()
  })

  it('供应商留空仍通过校验，保存载荷中为空', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(true))
    apiMocks.updateSettings.mockResolvedValue(buildSettings(true))
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    await wrapper.find('#embedding-provider').setValue('')
    expect(validateStep(wrapper, 'embedding')).toBe(true)

    submit(wrapper)
    await vi.waitFor(() => expect(apiMocks.updateSettings).toHaveBeenCalledTimes(1))

    const payload = apiMocks.updateSettings.mock.calls[0]?.[0] as {
      embedding: { provider: string; protocol: string }
    }
    expect(payload.embedding.provider).toBe('')
    expect(payload.embedding.protocol).toBe('openai_compatible')

    wrapper.unmount()
    queryClient.clear()
  })

  it('切换协议时按默认值替换 Base URL，自定义地址保持不变', async () => {
    const settings = buildSettings(true)
    settings.embedding.base_url = 'https://api.openai.com/v1'
    apiMocks.getSettings.mockResolvedValue(settings)
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    await selectProtocol(wrapper, 'dashscope_native')
    expect(
      (wrapper.find('#embedding-base-url').element as HTMLInputElement).value,
    ).toBe('https://dashscope.aliyuncs.com/api/v1')

    await wrapper.find('#embedding-base-url').setValue('https://my-gateway.example.com/v1')
    await selectProtocol(wrapper, 'cohere_native')
    expect(
      (wrapper.find('#embedding-base-url').element as HTMLInputElement).value,
    ).toBe('https://my-gateway.example.com/v1')

    wrapper.unmount()
    queryClient.clear()
  })

  it('字段不完整时点击测试只校验，不发起请求', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(true))
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    await wrapper.find('#embedding-base-url').setValue('')
    await clickTest(wrapper)
    await flushPromises()

    expect(connectivityMocks.testConnectivity).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('请填写 Base URL')
    const events = wrapper.emitted('validation-error') as [string | null][] | undefined
    expect(events?.at(-1)?.[0]).toBe('请补全当前步骤的必填项后再测试。')

    wrapper.unmount()
    queryClient.clear()
  })

  it('字段完整时点击测试使用当前表单值，密钥留空不发送', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(true))
    connectivityMocks.testConnectivity.mockResolvedValue(successOutcome())
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    await clickTest(wrapper)
    await vi.waitFor(() =>
      expect(connectivityMocks.testConnectivity).toHaveBeenCalledTimes(1),
    )

    const payload = connectivityMocks.testConnectivity.mock.calls[0]?.[0] as Record<
      string,
      unknown
    >
    expect(payload.protocol).toBe('openai_compatible')
    expect(payload.base_url).toBe('https://api.example.com/v1')
    expect(payload.dimension).toBe(1536)
    expect(payload.api_version).toBe('')
    expect('api_key' in payload).toBe(false)

    wrapper.unmount()
    queryClient.clear()
  })

  it('成功后修改本组字段失效，改回后恢复且不新增请求', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(true))
    connectivityMocks.testConnectivity.mockResolvedValue(successOutcome())
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    await clickTest(wrapper)
    await flushPromises()
    expect(wrapper.text()).toContain('连接正常')

    await wrapper.find('#embedding-base-url').setValue('https://changed.example.com/v1')
    await nextTick()
    expect(wrapper.text()).toContain('未测试')
    expect(wrapper.text()).toContain('配置已修改，测试结果已失效')

    await wrapper.find('#embedding-base-url').setValue('https://api.example.com/v1')
    await nextTick()
    expect(wrapper.text()).toContain('连接正常')
    expect(connectivityMocks.testConnectivity).toHaveBeenCalledTimes(1)

    wrapper.unmount()
    queryClient.clear()
  })

  it('只修改供应商标识不使结果失效', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(true))
    connectivityMocks.testConnectivity.mockResolvedValue(successOutcome())
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    await clickTest(wrapper)
    await flushPromises()
    await wrapper.find('#embedding-provider').setValue('custom-label')
    await nextTick()

    expect(wrapper.text()).toContain('连接正常')

    wrapper.unmount()
    queryClient.clear()
  })

  it('修改 LLM 字段不影响 Embedding 结果', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(true))
    connectivityMocks.testConnectivity.mockResolvedValue(successOutcome())
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    await clickTest(wrapper)
    await flushPromises()
    await goToStep(wrapper, 'llm')
    await wrapper.find('#llm-model').setValue('other-llm')
    await goToStep(wrapper, 'embedding')

    expect(wrapper.text()).toContain('连接正常')

    wrapper.unmount()
    queryClient.clear()
  })

  it('在途修改字段后返回的结果被丢弃', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(true))
    let resolveRun: (value: unknown) => void = () => {}
    connectivityMocks.testConnectivity.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveRun = resolve
        }),
    )
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    await clickTest(wrapper)
    await nextTick()
    await wrapper.find('#embedding-base-url').setValue('https://changed.example.com/v1')
    resolveRun(successOutcome())
    await flushPromises()

    expect(wrapper.text()).not.toContain('配置已修改，测试结果已失效')
    expect(wrapper.findComponent(ConnectivityTestPanel).text()).toContain('未测试')

    wrapper.unmount()
    queryClient.clear()
  })

  it('测试中重复点击只发起一次请求', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(true))
    connectivityMocks.testConnectivity.mockImplementation(() => new Promise(() => {}))
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    const panel = wrapper.findComponent(ConnectivityTestPanel)
    await panel.find('button').trigger('click')
    await nextTick()
    await panel.find('button').trigger('click')
    await nextTick()

    expect(connectivityMocks.testConnectivity).toHaveBeenCalledTimes(1)
    expect(panel.find('button').attributes('disabled')).toBeDefined()

    wrapper.unmount()
    queryClient.clear()
  })

  it('测试失败仍可保存，且保存载荷不含测试字段', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(true))
    apiMocks.updateSettings.mockResolvedValue(buildSettings(true))
    connectivityMocks.testConnectivity.mockResolvedValue({
      status: 'failure',
      failure: 'auth',
      configured_dimension: null,
      actual_dimension: null,
      empty_content: false,
      error_detail: null,
    })
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    await clickTest(wrapper)
    await flushPromises()
    expect(wrapper.text()).toContain('鉴权失败')

    submit(wrapper)
    await vi.waitFor(() => expect(apiMocks.updateSettings).toHaveBeenCalledTimes(1))
    const payload = apiMocks.updateSettings.mock.calls[0]?.[0] as Record<string, unknown>
    expect('status' in payload).toBe(false)

    wrapper.unmount()
    queryClient.clear()
  })

  it('测试不产生未保存修改', async () => {
    apiMocks.getSettings.mockResolvedValue(buildSettings(true))
    connectivityMocks.testConnectivity.mockResolvedValue(successOutcome())
    const { wrapper, queryClient } = mountForm()
    await waitForForm(wrapper)

    await clickTest(wrapper)
    await flushPromises()

    const events = wrapper.emitted('dirty-change') as [boolean][] | undefined
    expect(events?.at(-1)?.[0]).toBe(false)

    wrapper.unmount()
    queryClient.clear()
  })
})
