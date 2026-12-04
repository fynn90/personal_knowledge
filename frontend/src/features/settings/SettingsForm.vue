<script setup lang="ts">
/**
 * 基础配置表单：读取、校验并保存 Embedding 与 LLM 模型配置。
 *
 * 设计要点：
 * - API Key 只写不读，已配置时不回显，留空表示保持原值；
 * - 表单未修改时不覆盖用户输入；修改后通过 dirty 事件通知父组件；
 * - 保存按钮位于 SettingsDialog 的固定 footer，由父组件调用 submit() 触发；
 * - 读取失败时禁用保存，避免用空表单覆盖已有配置。
 */

import { useMutation, useQueryClient } from '@tanstack/vue-query'
import { computed, nextTick, reactive, ref, watch } from 'vue'

import { updateSettings, type Settings, type SettingsUpdate } from '@/api/settings'
import FormField from '@/components/FormField.vue'
import { useSettingsQuery } from '@/composables/useSettings'
import { useToastStore } from '@/stores/toast'

const emit = defineEmits<{
  /** 保存成功，携带最新脱敏配置 */
  saved: [settings: Settings]
  /** 表单是否有未保存修改 */
  'dirty-change': [dirty: boolean]
  /** 是否正在保存 */
  'saving-change': [saving: boolean]
  /** 是否已加载完成且可以保存 */
  'ready-change': [ready: boolean]
  /** 保存失败信息；null 表示清除错误 */
  'save-error': [message: string | null]
}>()

const queryClient = useQueryClient()
const toast = useToastStore()

const {
  data: settings,
  isPending,
  isFetching,
  isError,
  isRefetchError,
  error: loadError,
  refetch,
} = useSettingsQuery()

/** 首次加载失败或后台刷新失败都视为配置读取失败 */
const hasSettingsError = computed(() => isError.value || isRefetchError.value)

/** 配置读取错误文案 */
const loadErrorMessage = computed(
  () => loadError.value?.message || '请确认本地服务已启动，然后重试。',
)

/** 已配置的供应商预设 */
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
const errors = ref<Record<string, string>>({})
const loaded = ref(false)
const baseline = ref('')
const rootEl = ref<HTMLElement | null>(null)

/** 把表单值序列化为比较字符串，用于判断是否有未保存修改 */
function serializeForm(): string {
  return JSON.stringify({
    embedding: { ...form.embedding, apiKey: embeddingApiKey.value.trim() },
    llm: { ...form.llm, apiKey: llmApiKey.value.trim() },
  })
}

/**
 * 用接口数据回填表单并刷新基线。
 * API Key 始终清空，避免把已保存密钥回显到页面。
 */
function applySettings(value: Settings) {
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
  embeddingApiKey.value = ''
  llmApiKey.value = ''
  baseline.value = serializeForm()
  loaded.value = true
}

/** 表单是否有未保存修改 */
const isDirty = computed(() => loaded.value && serializeForm() !== baseline.value)

const embeddingConfigured = computed(() => settings.value?.embedding.api_key_configured ?? false)
const llmConfigured = computed(() => settings.value?.llm.api_key_configured ?? false)

/** 配置已加载、没有读取错误且不在刷新中时才允许保存 */
const ready = computed(
  () => Boolean(settings.value) && !hasSettingsError.value && !isFetching.value,
)

watch(
  settings,
  (value) => {
    if (!value) return
    // 首次加载必须回填；之后仅在用户未修改时同步后台数据。
    if (!loaded.value || !isDirty.value) {
      applySettings(value)
    }
  },
  { immediate: true },
)

watch(isDirty, (value) => emit('dirty-change', value), { immediate: true })
watch(ready, (value) => emit('ready-change', value), { immediate: true })

const {
  mutate: saveSettings,
  isPending: isSaving,
  error: saveError,
  reset: resetSaveError,
} = useMutation({
  mutationFn: updateSettings,
  onSuccess: (data) => {
    queryClient.setQueryData(['settings'], data)
    applySettings(data)
    toast.push('success', '配置已保存')
    emit('saved', data)
  },
})

watch(isSaving, (value) => emit('saving-change', value), { immediate: true })
watch(
  saveError,
  (error) => {
    emit('save-error', error ? error.message || '保存失败' : null)
  },
  { immediate: true },
)

/** 清空当前校验错误 */
function clearErrors() {
  errors.value = {}
}

/** 判断 Base URL 是否以 http:// 或 https:// 开头 */
function isValidBaseUrl(value: string): boolean {
  const normalized = value.trim()
  return normalized.startsWith('http://') || normalized.startsWith('https://')
}

/**
 * 校验全部必填字段与格式。
 *
 * @returns 全部通过返回 true；否则写入 errors 并返回 false
 */
function validate(): boolean {
  clearErrors()

  const embedding = form.embedding
  const llm = form.llm
  const providerPattern = /^[a-zA-Z0-9_-]+$/

  if (!embedding.provider.trim()) {
    errors.value['embedding-provider'] = '请填写供应商'
  } else if (!providerPattern.test(embedding.provider.trim())) {
    errors.value['embedding-provider'] = '供应商只能包含字母、数字、下划线或中划线'
  }

  if (!embedding.base_url.trim()) {
    errors.value['embedding-base-url'] = '请填写 Base URL'
  } else if (!isValidBaseUrl(embedding.base_url)) {
    errors.value['embedding-base-url'] = 'Base URL 必须以 http:// 或 https:// 开头'
  }

  if (!embedding.model.trim()) {
    errors.value['embedding-model'] = '请填写模型名称'
  }

  const dimension = Number(embedding.dimension)
  if (!Number.isInteger(dimension) || dimension < 1 || dimension > 65536) {
    errors.value['embedding-dimension'] = '向量维度必须是正整数'
  }

  if (!embeddingConfigured.value && !embeddingApiKey.value.trim()) {
    errors.value['embedding-api-key'] = '请输入 API Key'
  }

  if (!llm.provider.trim()) {
    errors.value['llm-provider'] = '请填写供应商'
  } else if (!providerPattern.test(llm.provider.trim())) {
    errors.value['llm-provider'] = '供应商只能包含字母、数字、下划线或中划线'
  }

  if (!llm.base_url.trim()) {
    errors.value['llm-base-url'] = '请填写 Base URL'
  } else if (!isValidBaseUrl(llm.base_url)) {
    errors.value['llm-base-url'] = 'Base URL 必须以 http:// 或 https:// 开头'
  }

  if (!llm.model.trim()) {
    errors.value['llm-model'] = '请填写模型名称'
  }

  if (!llmConfigured.value && !llmApiKey.value.trim()) {
    errors.value['llm-api-key'] = '请输入 API Key'
  }

  return Object.keys(errors.value).length === 0
}

/** 聚焦第一个校验失败的字段 */
function focusFirstError() {
  const firstId = Object.keys(errors.value)[0]
  if (!firstId) return
  rootEl.value?.querySelector<HTMLElement>(`#${firstId}`)?.focus()
}

/** 构造保存请求；空白 API Key 不发送，保持后端原值 */
function buildPayload(): SettingsUpdate {
  const payload: SettingsUpdate = {
    embedding: {
      provider: form.embedding.provider.trim(),
      base_url: form.embedding.base_url.trim(),
      model: form.embedding.model.trim(),
      dimension: Number(form.embedding.dimension),
    },
    llm: {
      provider: form.llm.provider.trim(),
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

  return payload
}

/**
 * 提交保存。由 SettingsDialog 的 footer 保存按钮调用。
 * 读取中、读取失败或保存中时直接忽略。
 */
function submit() {
  if (!ready.value || isSaving.value) return

  resetSaveError()
  if (!validate()) {
    nextTick(focusFirstError)
    return
  }
  saveSettings(buildPayload())
}

defineExpose({
  /** 触发一次校验与保存 */
  submit,
})
</script>

<template>
  <div ref="rootEl" class="space-y-4">
    <p
      v-if="isFetching && settings && !hasSettingsError"
      class="text-xs leading-5 text-ink-500"
      role="status"
    >
      正在读取最新配置…
    </p>

    <div
      v-if="hasSettingsError"
      class="rounded-xl border border-danger-200 bg-danger-50 p-4 text-sm text-danger-700"
      role="alert"
    >
      <p class="font-medium">无法读取配置</p>
      <p class="mt-1 leading-6">{{ loadErrorMessage }}</p>
      <button
        type="button"
        class="btn-secondary mt-3"
        :disabled="isFetching"
        @click="refetch()"
      >
        <i class="h-icon-all-refresh-o" aria-hidden="true"></i>
        {{ isFetching ? '重试中…' : '重试' }}
      </button>
    </div>

    <div v-else-if="isPending" class="space-y-4" aria-busy="true" aria-label="正在读取配置">
      <div class="h-16 animate-pulse rounded-xl bg-ink-100"></div>
      <div class="h-48 animate-pulse rounded-xl bg-ink-100"></div>
      <div class="h-48 animate-pulse rounded-xl bg-ink-100"></div>
    </div>

    <form v-else class="space-y-5" novalidate @submit.prevent="submit">
      <datalist id="provider-options">
        <option v-for="item in providers" :key="item.value" :value="item.value">
          {{ item.label }}
        </option>
      </datalist>

      <p
        class="rounded-xl border border-warning-200 bg-warning-50 px-4 py-3 text-xs leading-5 text-warning-800"
      >
        API Key 只保存在本机，不会回显；输入框留空表示保持已有密钥不变。
      </p>

      <section class="rounded-xl border border-ink-200 bg-white p-4">
        <header class="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 class="text-base font-semibold tracking-tight text-ink-900">Embedding 模型配置</h3>
            <p class="mt-1 text-sm text-ink-500">用于文档切片向量化与检索查询向量化。</p>
          </div>
          <span
            class="rounded-full px-3 py-1 text-xs font-medium"
            :class="
              embeddingConfigured
                ? 'bg-success-50 text-success-700'
                : 'bg-warning-50 text-warning-700'
            "
          >
            {{ embeddingConfigured ? 'API Key 已配置' : 'API Key 未配置' }}
          </span>
        </header>

        <div class="mt-4 grid gap-4 sm:grid-cols-2">
          <FormField
            label="供应商"
            for-id="embedding-provider"
            :error="errors['embedding-provider']"
            hint="可输入 openai_compatible、openai 或自定义标识"
            v-slot="{ invalid, described }"
          >
            <input
              id="embedding-provider"
              v-model="form.embedding.provider"
              type="text"
              list="provider-options"
              placeholder="openai_compatible"
              class="input"
              :aria-invalid="invalid"
              :aria-describedby="described"
            />
          </FormField>

          <FormField
            label="向量维度"
            for-id="embedding-dimension"
            :error="errors['embedding-dimension']"
            hint="需与模型输出维度一致，例如 text-embedding-3-small 为 1536"
            v-slot="{ invalid, described }"
          >
            <input
              id="embedding-dimension"
              v-model.number="form.embedding.dimension"
              type="number"
              min="1"
              max="65536"
              class="input"
              :aria-invalid="invalid"
              :aria-describedby="described"
            />
          </FormField>

          <FormField
            label="Base URL"
            for-id="embedding-base-url"
            :error="errors['embedding-base-url']"
            class="sm:col-span-2"
            v-slot="{ invalid, described }"
          >
            <input
              id="embedding-base-url"
              v-model="form.embedding.base_url"
              type="url"
              placeholder="https://api.openai.com/v1"
              class="input"
              :aria-invalid="invalid"
              :aria-describedby="described"
            />
          </FormField>

          <FormField
            label="模型名称"
            for-id="embedding-model"
            :error="errors['embedding-model']"
            v-slot="{ invalid, described }"
          >
            <input
              id="embedding-model"
              v-model="form.embedding.model"
              type="text"
              placeholder="text-embedding-3-small"
              class="input"
              :aria-invalid="invalid"
              :aria-describedby="described"
            />
          </FormField>

          <FormField
            label="API Key"
            for-id="embedding-api-key"
            :error="errors['embedding-api-key']"
            :hint="embeddingConfigured ? '已配置；留空保持原密钥' : '尚未配置'"
            v-slot="{ invalid, described }"
          >
            <input
              id="embedding-api-key"
              v-model="embeddingApiKey"
              type="password"
              autocomplete="new-password"
              :placeholder="embeddingConfigured ? '已配置，留空保持不变' : '请输入 API Key'"
              class="input"
              :aria-invalid="invalid"
              :aria-describedby="described"
            />
          </FormField>
        </div>
      </section>

      <section class="rounded-xl border border-ink-200 bg-white p-4">
        <header class="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 class="text-base font-semibold tracking-tight text-ink-900">LLM 模型配置</h3>
            <p class="mt-1 text-sm text-ink-500">用于 Agent 问题理解、检索决策与答案生成。</p>
          </div>
          <span
            class="rounded-full px-3 py-1 text-xs font-medium"
            :class="llmConfigured ? 'bg-success-50 text-success-700' : 'bg-warning-50 text-warning-700'"
          >
            {{ llmConfigured ? 'API Key 已配置' : 'API Key 未配置' }}
          </span>
        </header>

        <div class="mt-4 grid gap-4 sm:grid-cols-2">
          <FormField
            label="供应商"
            for-id="llm-provider"
            :error="errors['llm-provider']"
            hint="可输入 openai_compatible、openai 或自定义标识"
            v-slot="{ invalid, described }"
          >
            <input
              id="llm-provider"
              v-model="form.llm.provider"
              type="text"
              list="provider-options"
              placeholder="openai_compatible"
              class="input"
              :aria-invalid="invalid"
              :aria-describedby="described"
            />
          </FormField>

          <FormField
            label="模型名称"
            for-id="llm-model"
            :error="errors['llm-model']"
            v-slot="{ invalid, described }"
          >
            <input
              id="llm-model"
              v-model="form.llm.model"
              type="text"
              placeholder="gpt-4.1-mini"
              class="input"
              :aria-invalid="invalid"
              :aria-describedby="described"
            />
          </FormField>

          <FormField
            label="Base URL"
            for-id="llm-base-url"
            :error="errors['llm-base-url']"
            class="sm:col-span-2"
            v-slot="{ invalid, described }"
          >
            <input
              id="llm-base-url"
              v-model="form.llm.base_url"
              type="url"
              placeholder="https://api.openai.com/v1"
              class="input"
              :aria-invalid="invalid"
              :aria-describedby="described"
            />
          </FormField>

          <FormField
            label="API Key"
            for-id="llm-api-key"
            :error="errors['llm-api-key']"
            :hint="llmConfigured ? '已配置；留空保持原密钥' : '尚未配置'"
            class="sm:col-span-2"
            v-slot="{ invalid, described }"
          >
            <input
              id="llm-api-key"
              v-model="llmApiKey"
              type="password"
              autocomplete="new-password"
              :placeholder="llmConfigured ? '已配置，留空保持不变' : '请输入 API Key'"
              class="input"
              :aria-invalid="invalid"
              :aria-describedby="described"
            />
          </FormField>
        </div>
      </section>
    </form>
  </div>
</template>
