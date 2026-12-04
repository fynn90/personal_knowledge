/**
 * 通用弹窗行为测试：焦点、滚动锁与关闭请求。
 */

import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { nextTick } from 'vue'

import BaseDialog from '@/components/BaseDialog.vue'

/** 等待查询与 Reka UI 的异步焦点逻辑完成 */
async function settle() {
  await flushPromises()
  await nextTick()
}

/** 挂载带默认插槽的弹窗，并附加到 body 以支持焦点断言 */
function mountDialog(props: Record<string, unknown> = {}) {
  return mount(BaseDialog, {
    props: { title: '测试弹窗', ...props },
    slots: {
      default: '<button id="inside" type="button">内容按钮</button>',
      footer: '<button id="footer" type="button">底部按钮</button>',
    },
    attachTo: document.body,
  })
}

afterEach(() => {
  document.body.innerHTML = ''
  document.body.style.overflow = ''
})

describe('BaseDialog', () => {
  it('打开后焦点进入弹窗并锁定页面滚动', async () => {
    const wrapper = mountDialog()
    await settle()

    const dialog = document.querySelector('[role="dialog"]')
    expect(dialog).not.toBeNull()
    expect(dialog?.contains(document.activeElement)).toBe(true)
    expect(document.body.style.overflow).toBe('hidden')

    wrapper.unmount()
  })

  it('点击关闭按钮发出 close 请求', async () => {
    const wrapper = mountDialog()
    await settle()

    const closeButton = document.querySelector('[aria-label="关闭"]') as HTMLButtonElement
    closeButton.click()
    await settle()

    expect(wrapper.emitted('close')).toHaveLength(1)
    wrapper.unmount()
  })

  it('按 Esc 发出 close 请求', async () => {
    const wrapper = mountDialog()
    await settle()

    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await settle()

    expect(wrapper.emitted('close')).toHaveLength(1)
    wrapper.unmount()
  })

  it('busy 时禁用关闭按钮并忽略 Esc', async () => {
    const wrapper = mountDialog({ busy: true })
    await settle()

    const closeButton = document.querySelector('[aria-label="关闭"]') as HTMLButtonElement
    expect(closeButton.disabled).toBe(true)

    closeButton.click()
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await settle()

    expect(wrapper.emitted('close')).toBeUndefined()
    wrapper.unmount()
  })

  it('卸载后恢复触发元素焦点与页面滚动', async () => {
    const trigger = document.createElement('button')
    trigger.id = 'dialog-trigger'
    document.body.appendChild(trigger)
    trigger.focus()

    const wrapper = mountDialog()
    await settle()
    wrapper.unmount()
    await settle()

    expect(document.activeElement).toBe(trigger)
    expect(document.body.style.overflow).toBe('')
  })
})
