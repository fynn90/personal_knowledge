<script setup lang="ts">
/**
 * 模型配置页：管理 Embedding 与 LLM 的供应商、地址、模型、维度与 API Key。
 * API Key 只写不读，页面只展示是否已配置。
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { computed, reactive, ref, watch } from 'vue'

import {
  getSettings,
  updateSettings,
  type Settings,
  type SettingsUpdate,
} from '@/api/settings'
import FormField from '@/components/FormField.vue'
import { useHealth } from '@/composables/useHealth'
import { useToastStore } from '@/stores/toast'

const queryClient = useQueryClient()
const toast = useToastStore()

const {
  data: settings,
  isLoading,
  isError,
  error: loadError,
} = useQuery({
  queryKey: ['settings'],
  queryFn: getSettings,
})
const { data: health } = useHealth()

const providers = [
  { value: 'openai_compatible', label: 'OpenAI 兼容 API' },
  { value: 'openai', label: 'OpenAI 官方' },
] as const

const form = reactive({
  embedding: {
    provider: 'openai_compatible',
    base_url: '',
    model: '',
    dimension: 1536,
  },
  llm: {
    provider: 'openai_compatible',
    base_url: '',
    model: '',
  },
})
const embeddingApiKey = ref('')
const llmApiKey = ref('')
const validationError = ref('')

watch(
  settings,
  (value) => {
    if (!value) return
    Object.assign(form.embedding, {
      provider: value.embedding.provider,
      base_url: value.embedding.base_url,
      model: value.embedding.model,
      dimension: value.embedding.dimension,
    })
    Object.assign(form.llm, {
      provider: value.llm.provider,
      base_url: value.llm.base_url,
      model: value.llm.model,
    })
  },
  { immediate: true },
)

const embeddingConfigured = computed(() => settings.value?.embedding.api_key_configured ?? false)
const llmConfigured = computed(() => settings.value?.llm.api_key_configured ?? false)
const embeddingKeyPlaceholder = computed(() =>
  embeddingConfigured.value ? '已配置，留空保持不变' : '输入 API Key',
)
const llmKeyPlaceholder = computed(() => (llmConfigured.value ? '已配置，留空保持不变' : '输入 API Key'))

const {
  mutate: saveSettings,
  isPending: isSaving,
  error: saveError,
} = useMutation({
  mutationFn: (payload: SettingsUpdate) => updateSettings(payload),
  onSuccess: (data: Settings) => {
    queryClient.setQueryData(['settings'], data)
    embeddingApiKey.value = ''
    llmApiKey.value = ''
    toast.push('success', '模型配置已保存')
  },
  onError: (error: Error) => {
    toast.push('error', error.message || '保存失败')
  },
})

function submit() {
  validationError.value = ''

  if (!form.embedding.base_url.trim() || !form.llm.base_url.trim()) {
    validationError.value = '请填写 Embedding 与 LLM 的 Base URL'
    return
  }
  if (!Number.isInteger(form.embedding.dimension) || form.embedding.dimension <= 0) {
    validationError.value = '向量维度必须是正整数'
    return
  }

  const payload: SettingsUpdate = {
    embedding: {
      provider: form.embedding.provider,
      base_url: form.embedding.base_url.trim(),
      model: form.embedding.model.trim(),
      dimension: form.embedding.dimension,
    },
    llm: {
      provider: form.llm.provider,
      base_url: form.llm.base_url.trim(),
      model: form.llm.model.trim(),
    },
  }
  if (embeddingApiKey.value.trim()) {
    payload.embedding.api_key = embeddingApiKey.value.trim()
  }
  if (llmApiKey.value.trim()) {
    payload.llm.api_key = llmApiKey.value.trim()
  }
  saveSettings(payload)
}
</script>

<template>
  <div class="mx-auto max-w-5xl space-y-6">
    <section class="card">
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 class="text-lg font-semibold text-slate-900">模型配置</h2>
          <p class="mt-1 text-sm text-slate-500">
            配置 Embedding 与 LLM 服务。保存后用于后续文档索引与文档对话。
          </p>
        </div>
        <span class="rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
          v1 骨架
        </span>
      </div>
      <p
        class="mt-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs leading-5 text-amber-800"
      >
        API Key 只保存在本机配置文件，不会回显到页面。输入框留空表示保持已有密钥不变。
      </p>
    </section>

    <div v-if="isLoading" class="card text-sm text-slate-500">正在读取配置…</div>

    <div
      v-else-if="isError"
      class="card border-rose-200 bg-rose-50 text-sm text-rose-700"
    >
      读取配置失败：{{ loadError?.message }}
    </div>

    <form v-else class="space-y-6" @submit.prevent="submit">
      <datalist id="provider-options">
        <option v-for="item in providers" :key="item.value" :value="item.value">
          {{ item.label }}
        </option>
      </datalist>

      <section class="card">
        <header class="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 class="text-base font-semibold text-slate-900">Embedding</h3>
            <p class="mt-1 text-sm text-slate-500">用于文档切片向量化与检索查询向量化。</p>
          </div>
          <span
            class="rounded-full px-3 py-1 text-xs font-medium"
            :class="
              embeddingConfigured
                ? 'bg-emerald-50 text-emerald-700'
                : 'bg-amber-50 text-amber-700'
            "
          >
            {{ embeddingConfigured ? 'API Key 已配置' : 'API Key 未配置' }}
          </span>
        </header>

        <div class="mt-5 grid gap-4 sm:grid-cols-2">
          <FormField
            label="供应商"
            for-id="embedding-provider"
            hint="可输入 openai_compatible、openai 或自定义标识"
          >
            <input
              id="embedding-provider"
              v-model="form.embedding.provider"
              type="text"
              list="provider-options"
              placeholder="openai_compatible"
              required
              class="input"
            />
          </FormField>

          <FormField
            label="向量维度"
            for-id="embedding-dimension"
            hint="需与模型输出维度一致，例如 text-embedding-3-small 为 1536"
          >
            <input
              id="embedding-dimension"
              v-model.number="form.embedding.dimension"
              type="number"
              min="1"
              required
              class="input"
            />
          </FormField>

          <FormField label="Base URL" for-id="embedding-base-url" class="sm:col-span-2">
            <input
              id="embedding-base-url"
              v-model="form.embedding.base_url"
              type="url"
              placeholder="https://api.openai.com/v1"
              required
              class="input"
            />
          </FormField>

          <FormField label="模型名称" for-id="embedding-model">
            <input
              id="embedding-model"
              v-model="form.embedding.model"
              type="text"
              placeholder="text-embedding-3-small"
              class="input"
            />
          </FormField>

          <FormField
            label="API Key"
            for-id="embedding-api-key"
            :hint="embeddingConfigured ? '已配置；留空保持原密钥' : '尚未配置'"
          >
            <input
              id="embedding-api-key"
              v-model="embeddingApiKey"
              type="password"
              autocomplete="new-password"
              :placeholder="embeddingKeyPlaceholder"
              class="input"
            />
          </FormField>
        </div>
      </section>

      <section class="card">
        <header class="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 class="text-base font-semibold text-slate-900">LLM</h3>
            <p class="mt-1 text-sm text-slate-500">用于 Agent 问题理解、检索决策与答案生成。</p>
          </div>
          <span
            class="rounded-full px-3 py-1 text-xs font-medium"
            :class="llmConfigured ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-700'"
          >
            {{ llmConfigured ? 'API Key 已配置' : 'API Key 未配置' }}
          </span>
        </header>

        <div class="mt-5 grid gap-4 sm:grid-cols-2">
          <FormField
            label="供应商"
            for-id="llm-provider"
            hint="可输入 openai_compatible、openai 或自定义标识"
          >
            <input
              id="llm-provider"
              v-model="form.llm.provider"
              type="text"
              list="provider-options"
              placeholder="openai_compatible"
              required
              class="input"
            />
          </FormField>

          <FormField label="模型名称" for-id="llm-model">
            <input
              id="llm-model"
              v-model="form.llm.model"
              type="text"
              placeholder="gpt-4.1-mini"
              class="input"
            />
          </FormField>

          <FormField label="Base URL" for-id="llm-base-url" class="sm:col-span-2">
            <input
              id="llm-base-url"
              v-model="form.llm.base_url"
              type="url"
              placeholder="https://api.openai.com/v1"
              required
              class="input"
            />
          </FormField>

          <FormField
            label="API Key"
            for-id="llm-api-key"
            :hint="llmConfigured ? '已配置；留空保持原密钥' : '尚未配置'"
            class="sm:col-span-2"
          >
            <input
              id="llm-api-key"
              v-model="llmApiKey"
              type="password"
              autocomplete="new-password"
              :placeholder="llmKeyPlaceholder"
              class="input"
            />
          </FormField>
        </div>
      </section>

      <div
        v-if="validationError || saveError"
        class="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700"
      >
        {{ validationError || saveError?.message }}
      </div>

      <div
        class="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white px-4 py-3 shadow-sm"
      >
        <p class="text-xs text-slate-400">
          配置文件：{{ health?.config_path ?? '~/.klgagent/config/config.yaml' }}
        </p>
        <button type="submit" class="btn-primary" :disabled="isSaving">
          {{ isSaving ? '保存中…' : '保存配置' }}
        </button>
      </div>
    </form>
  </div>
</template>
