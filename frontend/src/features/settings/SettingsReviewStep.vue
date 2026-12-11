<script setup lang="ts">
/**
 * 确认保存步骤：只读展示两组服务配置与本次会话的测试状态。
 *
 * 不提供测试按钮；需要重新测试时通过“修改”返回对应步骤。
 */

import type { ModelServiceKey } from '@/composables/useSettings'
import type { ModelServiceFormModel } from '@/features/settings/formTypes'
import { protocolOption } from '@/features/settings/protocols'

defineProps<{
  embedding: ModelServiceFormModel
  llm: ModelServiceFormModel
  embeddingConfigured: boolean
  llmConfigured: boolean
  embeddingApiKeyLabel: string
  llmApiKeyLabel: string
  /** 只读测试状态：未测试 / 连接正常 / 连接失败：原因 */
  embeddingTestLabel: string
  llmTestLabel: string
}>()

const emit = defineEmits<{ edit: [service: ModelServiceKey] }>()
</script>

<template>
  <div class="step-panel space-y-5">
    <section class="rounded-xl border border-ink-200 bg-white p-4">
      <header class="flex flex-wrap items-start justify-between gap-3">
        <div class="min-w-0 flex-1">
          <div class="flex flex-wrap items-center gap-2">
            <h3 class="text-base font-semibold tracking-tight text-ink-900">
              Embedding 模型服务
            </h3>
            <span
              class="rounded-full bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-700"
            >
              必需
            </span>
          </div>
          <p class="mt-1 text-sm text-ink-500">用于文档索引与知识库检索。</p>
        </div>

        <div class="flex shrink-0 items-center gap-3">
          <span
            class="rounded-full px-3 py-1 text-xs font-medium"
            :class="
              embeddingConfigured
                ? 'bg-success-50 text-success-700'
                : 'bg-warning-50 text-warning-700'
            "
          >
            {{ embeddingConfigured ? '已填写完整' : '未填写完整' }}
          </span>
          <button
            type="button"
            class="rounded px-2 py-1 text-sm font-medium text-brand-700 transition hover:bg-brand-50 hover:text-brand-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
            @click="emit('edit', 'embedding')"
          >
            修改
          </button>
        </div>
      </header>

      <dl class="mt-4 grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
        <div>
          <dt class="text-xs text-ink-500">协议</dt>
          <dd class="mt-0.5 text-ink-900">{{ protocolOption(embedding.protocol).label }}</dd>
        </div>
        <div>
          <dt class="text-xs text-ink-500">供应商</dt>
          <dd class="mt-0.5 break-all text-ink-900">
            {{ embedding.provider || protocolOption(embedding.protocol).label }}
          </dd>
        </div>
        <div>
          <dt class="text-xs text-ink-500">向量维度</dt>
          <dd class="mt-0.5 text-ink-900">{{ embedding.dimension || '—' }}</dd>
        </div>
        <div v-if="protocolOption(embedding.protocol).requiresApiVersion">
          <dt class="text-xs text-ink-500">API 版本</dt>
          <dd class="mt-0.5 break-all text-ink-900">{{ embedding.api_version || '—' }}</dd>
        </div>
        <div class="sm:col-span-2">
          <dt class="text-xs text-ink-500">Base URL</dt>
          <dd class="mt-0.5 break-all text-ink-900">{{ embedding.base_url || '—' }}</dd>
        </div>
        <div>
          <dt class="text-xs text-ink-500">模型名称</dt>
          <dd class="mt-0.5 break-all text-ink-900">{{ embedding.model || '—' }}</dd>
        </div>
        <div>
          <dt class="text-xs text-ink-500">API Key</dt>
          <dd class="mt-0.5 text-ink-900">{{ embeddingApiKeyLabel }}</dd>
        </div>
        <div class="sm:col-span-2">
          <dt class="text-xs text-ink-500">测试状态</dt>
          <dd class="mt-0.5 truncate text-ink-900" :title="embeddingTestLabel">
            {{ embeddingTestLabel }}
          </dd>
        </div>
      </dl>
    </section>

    <section class="rounded-xl border border-ink-200 bg-white p-4">
      <header class="flex flex-wrap items-start justify-between gap-3">
        <div class="min-w-0 flex-1">
          <div class="flex flex-wrap items-center gap-2">
            <h3 class="text-base font-semibold tracking-tight text-ink-900">
              LLM 模型服务
            </h3>
            <span
              class="rounded-full bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-700"
            >
              必需
            </span>
          </div>
          <p class="mt-1 text-sm text-ink-500">用于 Agent 问题理解与答案生成。</p>
        </div>

        <div class="flex shrink-0 items-center gap-3">
          <span
            class="rounded-full px-3 py-1 text-xs font-medium"
            :class="
              llmConfigured ? 'bg-success-50 text-success-700' : 'bg-warning-50 text-warning-700'
            "
          >
            {{ llmConfigured ? '已填写完整' : '未填写完整' }}
          </span>
          <button
            type="button"
            class="rounded px-2 py-1 text-sm font-medium text-brand-700 transition hover:bg-brand-50 hover:text-brand-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
            @click="emit('edit', 'llm')"
          >
            修改
          </button>
        </div>
      </header>

      <dl class="mt-4 grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
        <div>
          <dt class="text-xs text-ink-500">协议</dt>
          <dd class="mt-0.5 text-ink-900">{{ protocolOption(llm.protocol).label }}</dd>
        </div>
        <div>
          <dt class="text-xs text-ink-500">供应商</dt>
          <dd class="mt-0.5 break-all text-ink-900">
            {{ llm.provider || protocolOption(llm.protocol).label }}
          </dd>
        </div>
        <div v-if="protocolOption(llm.protocol).requiresApiVersion">
          <dt class="text-xs text-ink-500">API 版本</dt>
          <dd class="mt-0.5 break-all text-ink-900">{{ llm.api_version || '—' }}</dd>
        </div>
        <div class="sm:col-span-2">
          <dt class="text-xs text-ink-500">Base URL</dt>
          <dd class="mt-0.5 break-all text-ink-900">{{ llm.base_url || '—' }}</dd>
        </div>
        <div>
          <dt class="text-xs text-ink-500">模型名称</dt>
          <dd class="mt-0.5 break-all text-ink-900">{{ llm.model || '—' }}</dd>
        </div>
        <div>
          <dt class="text-xs text-ink-500">API Key</dt>
          <dd class="mt-0.5 text-ink-900">{{ llmApiKeyLabel }}</dd>
        </div>
        <div class="sm:col-span-2">
          <dt class="text-xs text-ink-500">测试状态</dt>
          <dd class="mt-0.5 truncate text-ink-900" :title="llmTestLabel">
            {{ llmTestLabel }}
          </dd>
        </div>
      </dl>
    </section>

    <div class="rounded-xl border border-ink-200 bg-ink-50 px-4 py-3 text-xs leading-5 text-ink-600">
      <p>保存只校验填写格式；可在上一步用“测试连接”验证服务是否可用。</p>
      <p class="mt-1">
        调用模型时，文档片段和问题会发送到配置的服务地址；API Key 只保存在本机，不会回显。
      </p>
    </div>
  </div>
</template>
