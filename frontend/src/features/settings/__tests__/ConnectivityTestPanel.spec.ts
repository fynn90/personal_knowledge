/**
 * 测试操作区组件：四种状态、按钮禁用、失败详情展开与失效提示。
 */

import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ConnectivityTestPanel from '@/features/settings/ConnectivityTestPanel.vue'
import type {
  ConnectivityDisplay,
  ConnectivityOutcomeView,
} from '@/features/settings/connectivity'

function display(overrides: Partial<ConnectivityDisplay> = {}): ConnectivityDisplay {
  return {
    status: 'untested',
    stale: false,
    outcome: null,
    ...overrides,
  }
}

function outcome(overrides: Partial<ConnectivityOutcomeView> = {}): ConnectivityOutcomeView {
  return {
    status: 'success',
    failure: null,
    configured_dimension: null,
    actual_dimension: null,
    empty_content: false,
    error_detail: null,
    ...overrides,
  }
}

function mountPanel(
  value: ConnectivityDisplay,
  service: 'embedding' | 'llm' = 'embedding',
  disabled = false,
) {
  return mount(ConnectivityTestPanel, {
    props: { service, display: value, disabled },
  })
}

function buttonByText(wrapper: ReturnType<typeof mountPanel>, text: string) {
  return wrapper.findAll('button').find((button) => button.text() === text)
}

describe('ConnectivityTestPanel', () => {
  it('未测试时展示说明、状态与可用按钮', () => {
    const wrapper = mountPanel(display())

    expect(wrapper.text()).toContain('未测试')
    expect(wrapper.text()).toContain('测试只验证当前填写内容')
    const button = buttonByText(wrapper, '测试连接')
    expect(button?.attributes('disabled')).toBeUndefined()
    expect(button?.attributes('type')).toBe('button')
  })

  it('测试中禁用按钮并显示进行中', () => {
    const wrapper = mountPanel(display({ status: 'testing' }))

    const button = buttonByText(wrapper, '测试中…')
    expect(button?.attributes('disabled')).toBeDefined()
    expect(wrapper.find('.animate-spin').exists()).toBe(true)
  })

  it('成功时展示连接正常，不渲染失败区', () => {
    const wrapper = mountPanel(display({ status: 'success', outcome: outcome() }))

    expect(wrapper.text()).toContain('连接正常')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  })

  it('空内容成功时附中性提示', () => {
    const wrapper = mountPanel(
      display({
        status: 'success',
        outcome: outcome({ empty_content: true }),
      }),
    )

    expect(wrapper.text()).toContain('服务已连通，但模型未返回文本内容。')
  })

  it('失败时展示分类与建议，并可展开、收起错误详情', async () => {
    const wrapper = mountPanel(
      display({
        status: 'failure',
        outcome: outcome({
          status: 'failure',
          failure: 'auth',
          error_detail: 'Invalid API-key provided.',
        }),
      }),
    )

    expect(wrapper.find('[role="alert"]').text()).toContain('连接失败：鉴权失败')
    expect(wrapper.text()).toContain('请检查密钥')

    const toggle = buttonByText(wrapper, '查看错误详情')
    expect(toggle?.attributes('aria-expanded')).toBe('false')
    await toggle?.trigger('click')
    expect(wrapper.text()).toContain('收起错误详情')
    expect(wrapper.find('pre').text()).toContain('Invalid API-key provided.')

    await buttonByText(wrapper, '收起错误详情')?.trigger('click')
    expect(wrapper.find('pre').exists()).toBe(false)
  })

  it('没有脱敏详情时不渲染详情入口', () => {
    const wrapper = mountPanel(
      display({
        status: 'failure',
        outcome: outcome({ status: 'failure', failure: 'unreachable' }),
      }),
    )

    expect(wrapper.text()).toContain('无法连接服务地址')
    expect(wrapper.text()).not.toContain('查看错误详情')
  })

  it('失效时显示提示且不展示旧失败原因', () => {
    const wrapper = mountPanel(display({ stale: true }))

    expect(wrapper.text()).toContain('配置已修改，测试结果已失效')
    expect(wrapper.text()).not.toContain('连接失败')
  })

  it('点击按钮只发出 test 事件', async () => {
    const wrapper = mountPanel(display())

    await buttonByText(wrapper, '测试连接')?.trigger('click')

    expect(wrapper.emitted('test')).toHaveLength(1)
  })
})
