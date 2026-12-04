/**
 * 弹窗退场控制测试。
 */

import { mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { useDialogClose } from '@/composables/useDialogClose'

afterEach(() => {
  vi.useRealTimers()
})

describe('useDialogClose', () => {
  it('先关闭 open，动画结束后再通知父组件', () => {
    vi.useFakeTimers()
    const onClosed = vi.fn()
    let controller: ReturnType<typeof useDialogClose> | undefined

    const Probe = defineComponent({
      setup() {
        controller = useDialogClose(onClosed)
        return () => h('div')
      },
    })

    const wrapper = mount(Probe)
    expect(controller?.open.value).toBe(true)

    controller?.closeWithAnimation()
    expect(controller?.open.value).toBe(false)
    expect(onClosed).not.toHaveBeenCalled()

    vi.advanceTimersByTime(200)
    expect(onClosed).toHaveBeenCalledTimes(1)

    // 重复调用不应重复触发关闭
    controller?.closeWithAnimation()
    vi.advanceTimersByTime(200)
    expect(onClosed).toHaveBeenCalledTimes(1)

    wrapper.unmount()
  })
})
