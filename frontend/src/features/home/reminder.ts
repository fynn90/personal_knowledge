/**
 * 首页配置提醒文案。
 *
 * 根据必需模型服务的缺失情况返回提醒标题与说明；
 * 文案与产品需求 v3 的“未配置提醒”保持一致，避免散落在页面组件中。
 */

import type { ConfigurationState } from '@/composables/useSettings'

export interface HomeReminder {
  title: string
  body: string
}

/**
 * 根据必需模型服务的缺失情况生成首页提醒。
 *
 * @param state 配置状态；未加载或读取失败时传 null
 * @returns 需要提醒时返回标题与说明；两项均已配置或状态为空时返回 null
 */
export function getHomeReminder(
  state: ConfigurationState | null,
): HomeReminder | null {
  if (!state || state.allConfigured) return null

  if (state.missingServices.length === 2) {
    return {
      title: '尚未完成模型服务配置',
      body: 'Agent RAG 需要 Embedding 与 LLM：Embedding 负责文档检索，LLM 负责理解问题与生成回答。完成配置后才能导入文档并进行知识库问答。',
    }
  }

  if (state.missingServices[0] === 'embedding') {
    return {
      title: '缺少 Embedding 模型配置',
      body: '没有 Embedding，文档无法建立索引，也无法在问答中检索内容。请补全 Embedding 配置后再导入文档。',
    }
  }

  return {
    title: '缺少 LLM 模型配置',
    body: '文档可以导入，但无法进行 Agent 问答。请补全 LLM 配置后开始对话。',
  }
}
