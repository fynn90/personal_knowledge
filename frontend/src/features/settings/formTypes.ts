/**
 * 配置表单与子组件共享的字段结构。
 */

import type { ModelProtocol } from '@/api/connectivity'

/** 单个模型服务在表单中的可编辑字段；dimension 仅 Embedding 使用。 */
export interface ModelServiceFormModel {
  protocol: ModelProtocol
  provider: string
  base_url: string
  model: string
  api_version: string
  dimension?: number
}
