/**
 * 配置弹窗的步骤定义。
 *
 * 步骤顺序与产品交互一致：先配置 Embedding，再配置 LLM，最后确认保存。
 * 抽成独立模块，供弹窗步骤条与表单内容共用同一套步骤标识。
 */

export type SettingsStepKey = 'embedding' | 'llm' | 'review'

export interface SettingsStep {
  key: SettingsStepKey
  label: string
}

/** 配置步骤；数组顺序即展示顺序 */
export const SETTINGS_STEPS: readonly SettingsStep[] = [
  { key: 'embedding', label: 'Embedding' },
  { key: 'llm', label: 'LLM' },
  { key: 'review', label: '确认保存' },
]
