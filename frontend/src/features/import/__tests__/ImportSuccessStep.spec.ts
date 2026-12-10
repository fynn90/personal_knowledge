/**
 * 成功确认步骤：名称编辑、恢复识别名称、统计与校验错误展示。
 */

import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ImportSuccessStep from '@/features/import/ImportSuccessStep.vue'
import { buildDocument } from '@/test/fixtures'

function mountStep(overrides: Record<string, unknown> = {}) {
  return mount(ImportSuccessStep, {
    props: {
      document: buildDocument(),
      modelValue: '测试文档',
      ...overrides,
    },
  })
}

describe('ImportSuccessStep', () => {
  it('展示名称、字数与页数', () => {
    const wrapper = mountStep()

    expect(wrapper.get('input#document-name').element).toHaveProperty(
      'value',
      '测试文档',
    )
    expect(wrapper.text()).toContain('1,234 字')
    expect(wrapper.text()).toContain('10 页')
    expect(wrapper.text()).toContain('文档已成功导入')
  })

  it('输入名称时向上传递新值', async () => {
    const wrapper = mountStep()

    await wrapper.get('input#document-name').setValue('新名称')

    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual(['新名称'])
  })

  it('修改后显示恢复按钮并恢复识别名称', async () => {
    const wrapper = mountStep({ modelValue: '修改后的名称' })

    const restore = wrapper
      .findAll('button')
      .find((button) => button.text().includes('恢复识别名称'))
    expect(restore).toBeTruthy()

    await restore?.trigger('click')
    expect(wrapper.emitted('update:modelValue')?.at(-1)).toEqual(['测试文档'])
  })

  it('文件名回退时提示可修改名称', () => {
    const wrapper = mountStep({
      document: buildDocument({ title_source: 'filename', name: '文件名' }),
      modelValue: '文件名',
    })

    expect(wrapper.text()).toContain('未识别到文档主标题')
  })

  it('名称校验错误与输入框关联', () => {
    const wrapper = mountStep({ nameError: '文档名称不能为空' })

    expect(wrapper.get('input#document-name').attributes('aria-invalid')).toBe('true')
    expect(wrapper.text()).toContain('文档名称不能为空')
    expect(wrapper.get('#document-name-error').attributes('role')).toBe('alert')
  })
})
