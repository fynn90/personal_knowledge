/**
 * 选择文件步骤：格式/大小/空文件/多文件校验与上传进度展示。
 */

import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ImportSelectStep from '@/features/import/ImportSelectStep.vue'

function mountStep(overrides: Record<string, unknown> = {}) {
  return mount(ImportSelectStep, {
    props: {
      selectedFile: null,
      uploading: false,
      uploadProgress: null,
      uploadError: null,
      llmConfigured: true,
      ...overrides,
    },
  })
}

async function chooseFiles(
  wrapper: ReturnType<typeof mountStep>,
  files: File[],
): Promise<void> {
  const input = wrapper.get('input[type="file"]')
  Object.defineProperty(input.element, 'files', {
    value: files,
    configurable: true,
  })
  await input.trigger('change')
}

describe('ImportSelectStep', () => {
  it('展示隐私说明与文件限制', () => {
    const wrapper = mountStep()

    expect(wrapper.text()).toContain('选择或拖拽 PDF 文件')
    expect(wrapper.text()).toContain('不超过 50MB、650')
    expect(wrapper.text()).toContain('页')
    expect(wrapper.text()).toContain('Embedding 服务')
    expect(wrapper.text()).toContain('只保存在本机')
  })

  it('未配置 LLM 时展示降级提示', () => {
    const wrapper = mountStep({ llmConfigured: false })

    expect(wrapper.text()).toContain('未配置 LLM')
    expect(wrapper.text()).toContain('无法识别相似文档')
  })

  it('有效 PDF 向上传递文件', async () => {
    const wrapper = mountStep()
    const file = new File(['%PDF-1.4'], '文档.pdf', { type: 'application/pdf' })

    await chooseFiles(wrapper, [file])

    expect(wrapper.emitted('select')?.[0]).toEqual([file])
  })

  it('非 PDF、空文件与超限文件被拒绝', async () => {
    const wrapper = mountStep()
    const text = new File(['hello'], 'note.txt', { type: 'text/plain' })
    await chooseFiles(wrapper, [text])
    expect(wrapper.text()).toContain('仅支持 PDF 文件')
    expect(wrapper.emitted('clear')).toBeTruthy()

    const empty = new File([], 'empty.pdf', { type: 'application/pdf' })
    await chooseFiles(wrapper, [empty])
    expect(wrapper.text()).toContain('文件内容为空')

    const large = new File(['%PDF-1.4'], 'large.pdf', { type: 'application/pdf' })
    Object.defineProperty(large, 'size', { value: 51 * 1024 * 1024 })
    await chooseFiles(wrapper, [large])
    expect(wrapper.text()).toContain('超过 50MB')
  })

  it('一次选择多个文件被拒绝', async () => {
    const wrapper = mountStep()
    const first = new File(['%PDF-1.4'], 'a.pdf')
    const second = new File(['%PDF-1.4'], 'b.pdf')

    await chooseFiles(wrapper, [first, second])

    expect(wrapper.text()).toContain('一次只能导入一个 PDF 文件')
    expect(wrapper.emitted('select')).toBeUndefined()
  })

  it('上传中展示进度与后台提示', () => {
    const wrapper = mountStep({
      selectedFile: new File(['%PDF-1.4'], '文档.pdf'),
      uploading: true,
      uploadProgress: 42,
    })

    expect(wrapper.text()).toContain('正在上传文件…')
    expect(wrapper.text()).toContain('已上传 42%')
    expect(wrapper.text()).toContain('上传完成前关闭弹窗将取消本次导入')
  })
})
