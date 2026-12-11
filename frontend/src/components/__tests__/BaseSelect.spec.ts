/**
 * 通用下拉选择：触发器渲染、无障碍属性、展开与选择事件。
 */

import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { afterEach, describe, expect, it } from 'vitest'

import BaseSelect from '@/components/BaseSelect.vue'

const OPTIONS = [
  { value: 'a', label: '选项 A' },
  { value: 'b', label: '选项 B' },
]

afterEach(() => {
  document.body.innerHTML = ''
})

describe('BaseSelect', () => {
  it('触发器复用 input 样式并关联无障碍属性', () => {
    const wrapper = mount(BaseSelect, {
      props: {
        modelValue: 'a',
        options: OPTIONS,
        id: 'demo-select',
        invalid: true,
        describedBy: 'demo-hint',
      },
      attachTo: document.body,
    })

    const trigger = wrapper.get('#demo-select')
    expect(trigger.classes()).toContain('input')
    expect(trigger.attributes('aria-invalid')).toBe('true')
    expect(trigger.attributes('aria-describedby')).toBe('demo-hint')
    expect(trigger.attributes('type')).toBe('button')

    wrapper.unmount()
  })

  it('展开后展示全部选项，点击选项发出 update 与 change', async () => {
    const wrapper = mount(BaseSelect, {
      props: { modelValue: 'a', options: OPTIONS, id: 'demo-select' },
      attachTo: document.body,
    })

    const trigger = wrapper.get('#demo-select')
    await trigger.trigger('pointerdown', { button: 0, pointerId: 1 })
    await nextTick()

    const items = Array.from(document.querySelectorAll('[role="option"]'))
    expect(items).toHaveLength(2)
    expect(items.map((item) => item.textContent?.trim())).toEqual(['选项 A', '选项 B'])

    const target = items.find((item) => item.textContent?.includes('选项 B'))
    target?.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    await nextTick()

    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual(['b'])
    expect(wrapper.emitted('change')?.[0]).toEqual(['b'])

    wrapper.unmount()
  })

  it('禁用时不展开弹层', async () => {
    const wrapper = mount(BaseSelect, {
      props: { modelValue: 'a', options: OPTIONS, id: 'demo-select', disabled: true },
      attachTo: document.body,
    })

    const trigger = wrapper.get('#demo-select')
    expect(trigger.attributes('disabled')).toBeDefined()
    await trigger.trigger('pointerdown', { button: 0, pointerId: 1 })
    await nextTick()

    expect(document.querySelectorAll('[role="option"]')).toHaveLength(0)

    wrapper.unmount()
  })
})
