<script setup lang="ts">
/**
 * 基础配置表单：按步骤读取、校验并保存 Embedding 与 LLM 模型配置。
 *
 * 设计要点：
 * - 弹窗层控制当前步骤，表单只渲染当前步骤内容，降低一次性铺开的信息量；
 * - API Key 只写不读，已配置时不回显，留空表示保持原值；
 * - 表单未修改时不覆盖用户输入；修改后通过 dirty 事件通知父组件；
 * - 步骤校验与最终保存分离，最终保存由父组件调用 submit() 触发；
 * - 读取失败时禁用保存，避免用空表单覆盖已有配置。
 */

import { useMutation, useQueryClient } from '@tanstack/vue-query'
import { computed, nextTick, reactive, ref, watch } from 'vue'

import { updateSettings, type Settings, type SettingsUpdate } from '@/api/settings'
import FormField from '@/components/FormField.vue'
import {
  useSettingsQuery,
  type ModelServiceField,
  type ModelServiceKey,
} from '@/composables/useSettings'
import type { SettingsStepKey } from '@/features/settings/steps'
import { useToastStore } from '@/stores/toast'

withDefaults(
  defineProps<{
    /** 当前步骤：Embedding、LLM 或确认保存 */
    activeStep: SettingsStepKey
  }>(),
  { activeStep: 'embedding' },
)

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
  /** 校验失败时通知底部摘要；null 表示清除 */
  'validation-error': [message: string | null]
  /** 保存前校验失败，携带第一个有错误的步骤 */
  'validation-failed': [step: ModelServiceKey]
  /** 表单回车请求进入下一步或保存 */
  'request-next': []
  /** 确认页请求修改某个服务 */
  'edit-step': [step: ModelServiceKey]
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

/** 供应商字段说明 */
const PROVIDER_HINT =
  '接口协议类型；兼容 OpenAI 协议时保持默认 openai_compatible，OpenAI 官方可填 openai。'

/** Base URL 字段说明 */
const BASE_URL_HINT =
  '模型服务的接口地址，程序会把请求发送到这里；请填写服务商 API 文档中的地址。'

/** 供应商标识只允许字母、数字、下划线或中划线 */
const PROVIDER_PATTERN = /^[a-zA-Z0-9_-]+$/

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

/** API Key 是否已配置：只用于密钥提示与条件必填，不代表整个服务已填写完整 */
const embeddingApiKeyConfigured = computed(
  () => settings.value?.embedding.api_key_configured ?? false,
)
const llmApiKeyConfigured = computed(
  () => settings.value?.llm.api_key_configured ?? false,
)

const FIELD_LABELS: Record<ModelServiceField, string> = {
  base_url: 'Base URL',
  model: '模型名称',
  api_key: 'API Key',
}

/** 把缺失字段转换为界面文案；没有缺失时返回空字符串 */
function formatFieldList(fields: ModelServiceField[]): string {
  if (fields.length === 0) return ''
  return `缺少：${fields.map((field) => FIELD_LABELS[field]).join('、')}`
}

/** 当前 Embedding 表单缺失字段：随输入实时更新 */
const embeddingFormMissingText = computed(() => {
  const fields: ModelServiceField[] = []
  if (!form.embedding.base_url.trim() || !isValidBaseUrl(form.embedding.base_url)) {
    fields.push('base_url')
  }
  if (!form.embedding.model.trim()) fields.push('model')
  if (!embeddingApiKeyConfigured.value && !embeddingApiKey.value.trim()) {
    fields.push('api_key')
  }
  return formatFieldList(fields)
})

/** 当前 LLM 表单缺失字段：随输入实时更新 */
const llmFormMissingText = computed(() => {
  const fields: ModelServiceField[] = []
  if (!form.llm.base_url.trim() || !isValidBaseUrl(form.llm.base_url)) {
    fields.push('base_url')
  }
  if (!form.llm.model.trim()) fields.push('model')
  if (!llmApiKeyConfigured.value && !llmApiKey.value.trim()) {
    fields.push('api_key')
  }
  return formatFieldList(fields)
})

/** 当前表单输入是否完整：用于步骤状态与确认页，与已保存配置状态区分 */
const embeddingFormConfigured = computed(
  () =>
    PROVIDER_PATTERN.test(form.embedding.provider.trim()) &&
    Boolean(form.embedding.base_url.trim()) &&
    isValidBaseUrl(form.embedding.base_url) &&
    Boolean(form.embedding.model.trim()) &&
    Number.isInteger(Number(form.embedding.dimension)) &&
    Number(form.embedding.dimension) > 0 &&
    Number(form.embedding.dimension) <= 65536 &&
    (embeddingApiKeyConfigured.value || Boolean(embeddingApiKey.value.trim())),
)
const llmFormConfigured = computed(
  () =>
    PROVIDER_PATTERN.test(form.llm.provider.trim()) &&
    Boolean(form.llm.base_url.trim()) &&
    isValidBaseUrl(form.llm.base_url) &&
    Boolean(form.llm.model.trim()) &&
    (llmApiKeyConfigured.value || Boolean(llmApiKey.value.trim())),
)

/** 确认页 API Key 状态；永不回显密钥内容 */
const embeddingApiKeyLabel = computed(() =>
  embeddingApiKeyConfigured.value || Boolean(embeddingApiKey.value.trim())
    ? '已配置'
    : '未配置',
)
const llmApiKeyLabel = computed(() =>
  llmApiKeyConfigured.value || Boolean(llmApiKey.value.trim())
    ? '已配置'
    : '未配置',
)

const validationMessage = ref<string | null>(null)

/** 清除校验摘要并通知弹窗 */
function clearValidationMessage() {
  if (validationMessage.value === null) return
  validationMessage.value = null
  emit('validation-error', null)
}

/** 用户修改任意输入后清除旧摘要 */
function handleInput() {
  clearValidationMessage()
}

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
 * 校验 Embedding 分组。
 * 调用方负责先清空 errors。
 *
 * @returns 该分组通过校验时返回 true
 */
function validateEmbedding(): boolean {
  const embedding = form.embedding

  if (!embedding.provider.trim()) {
    errors.value['embedding-provider'] = '请填写供应商'
  } else if (!PROVIDER_PATTERN.test(embedding.provider.trim())) {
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

  if (!embeddingApiKeyConfigured.value && !embeddingApiKey.value.trim()) {
    errors.value['embedding-api-key'] = '请输入 API Key'
  }

  return !Object.keys(errors.value).some((key) => key.startsWith('embedding-'))
}

/**
 * 校验 LLM 分组。
 * 调用方负责先清空 errors。
 *
 * @returns 该分组通过校验时返回 true
 */
function validateLlm(): boolean {
  const llm = form.llm

  if (!llm.provider.trim()) {
    errors.value['llm-provider'] = '请填写供应商'
  } else if (!PROVIDER_PATTERN.test(llm.provider.trim())) {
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

  if (!llmApiKeyConfigured.value && !llmApiKey.value.trim()) {
    errors.value['llm-api-key'] = '请输入 API Key'
  }

  return !Object.keys(errors.value).some((key) => key.startsWith('llm-'))
}

/** 校验两组服务；用于最终保存 */
function validateAll(): boolean {
  clearErrors()
  const embeddingValid = validateEmbedding()
  const llmValid = validateLlm()
  return embeddingValid && llmValid
}

/**
 * 校验当前步骤；用于“下一步”。
 *
 * @param step 当前步骤对应的模型服务
 * @returns 通过时返回 true；失败时写入 errors 并发出校验摘要
 */
function validateStep(step: ModelServiceKey): boolean {
  if (!ready.value || isSaving.value) return false

  resetSaveError()
  clearValidationMessage()
  clearErrors()

  const valid = step === 'embedding' ? validateEmbedding() : validateLlm()
  if (!valid) {
    validationMessage.value = '请补全当前步骤的必填项后再继续。'
    emit('validation-error', validationMessage.value)
    nextTick(focusFirstError)
  }
  return valid
}

/** 返回第一个存在字段错误的步骤 */
function firstInvalidStep(): ModelServiceKey | null {
  const keys = Object.keys(errors.value)
  if (keys.some((key) => key.startsWith('embedding-'))) return 'embedding'
  if (keys.some((key) => key.startsWith('llm-'))) return 'llm'
  return null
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

/** 表单回车：请求弹窗进入下一步或保存 */
function requestNext() {
  emit('request-next')
}

/**
 * 校验全部并保存。由 SettingsDialog 最终步骤的保存按钮调用。
 * 读取中、读取失败或保存中时直接忽略。
 */
function submit() {
  if (!ready.value || isSaving.value) return

  resetSaveError()
  clearValidationMessage()

  if (!validateAll()) {
    validationMessage.value = '请补全标红的必填项后再保存。'
    emit('validation-error', validationMessage.value)
    const step = firstInvalidStep()
    if (step) emit('validation-failed', step)
    nextTick(focusFirstError)
    return
  }

  saveSettings(buildPayload())
}

defineExpose({
  /** 校验指定步骤；用于“下一步” */
  validateStep,
  /** 校验全部并保存 */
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

    <form
      v-else
      class="space-y-5"
      novalidate
      @submit.prevent="requestNext"
      @input="handleInput"
    >
      <section
        v-if="activeStep === 'embedding'"
        class="step-panel rounded-xl border border-ink-200 bg-white p-4"
      >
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

            <p class="mt-2 text-sm leading-6 text-ink-600">
              把文档内容和用户问题转换成向量，用于文档索引与知识库检索。未配置时，文档无法建立索引，知识库问答也不可用。
            </p>

            <p v-if="embeddingFormMissingText" class="mt-1 text-xs font-medium text-warning-700">
              {{ embeddingFormMissingText }}
            </p>
          </div>

          <span
            class="shrink-0 rounded-full px-3 py-1 text-xs font-medium transition-colors"
            :class="
              embeddingFormConfigured
                ? 'bg-success-50 text-success-700'
                : 'bg-warning-50 text-warning-700'
            "
          >
            {{ embeddingFormConfigured ? '已填写完整' : '未填写完整' }}
          </span>
        </header>

        <div class="mt-4 grid gap-4 sm:grid-cols-2">
          <FormField
            label="供应商"
            for-id="embedding-provider"
            :error="errors['embedding-provider']"
            :hint="PROVIDER_HINT"
            v-slot="{ invalid, described }"
          >
            <input
              id="embedding-provider"
              v-model="form.embedding.provider"
              type="text"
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
            hint="模型输出向量的长度，必须与模型真实维度一致；填错会导致检索结果异常。"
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
            :hint="BASE_URL_HINT"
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
            hint="要调用的 Embedding 模型；名称错误或账号无权访问会导致调用失败。"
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
            :hint="
              embeddingApiKeyConfigured
                ? '已配置；留空保持原密钥'
                : '在服务商控制台创建；只保存在本机，不会回显。'
            "
            v-slot="{ invalid, described }"
          >
            <input
              id="embedding-api-key"
              v-model="embeddingApiKey"
              type="password"
              autocomplete="new-password"
              :placeholder="embeddingApiKeyConfigured ? '已配置，留空保持不变' : '请输入 API Key'"
              class="input"
              :aria-invalid="invalid"
              :aria-describedby="described"
            />
          </FormField>
        </div>
      </section>

      <section
        v-else-if="activeStep === 'llm'"
        class="step-panel rounded-xl border border-ink-200 bg-white p-4"
      >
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

            <p class="mt-2 text-sm leading-6 text-ink-600">
              理解用户问题，决定是否检索或追问，并基于检索内容生成回答。未配置时，文档可以导入，但无法进行 Agent 问答。
            </p>

            <p v-if="llmFormMissingText" class="mt-1 text-xs font-medium text-warning-700">
              {{ llmFormMissingText }}
            </p>
          </div>

          <span
            class="shrink-0 rounded-full px-3 py-1 text-xs font-medium transition-colors"
            :class="llmFormConfigured ? 'bg-success-50 text-success-700' : 'bg-warning-50 text-warning-700'"
          >
            {{ llmFormConfigured ? '已填写完整' : '未填写完整' }}
          </span>
        </header>

        <div class="mt-4 grid gap-4 sm:grid-cols-2">
          <FormField
            label="供应商"
            for-id="llm-provider"
            :error="errors['llm-provider']"
            :hint="PROVIDER_HINT"
            v-slot="{ invalid, described }"
          >
            <input
              id="llm-provider"
              v-model="form.llm.provider"
              type="text"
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
            hint="要调用的对话模型；名称错误或账号无权访问会导致调用失败。"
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
            :hint="BASE_URL_HINT"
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
            :hint="
              llmApiKeyConfigured
                ? '已配置；留空保持原密钥'
                : '在服务商控制台创建；只保存在本机，不会回显。'
            "
            class="sm:col-span-2"
            v-slot="{ invalid, described }"
          >
            <input
              id="llm-api-key"
              v-model="llmApiKey"
              type="password"
              autocomplete="new-password"
              :placeholder="llmApiKeyConfigured ? '已配置，留空保持不变' : '请输入 API Key'"
              class="input"
              :aria-invalid="invalid"
              :aria-describedby="described"
            />
          </FormField>
        </div>
      </section>

      <div v-else class="step-panel space-y-5">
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
                  embeddingFormConfigured
                    ? 'bg-success-50 text-success-700'
                    : 'bg-warning-50 text-warning-700'
                "
              >
                {{ embeddingFormConfigured ? '已填写完整' : '未填写完整' }}
              </span>
              <button
                type="button"
                class="rounded px-2 py-1 text-sm font-medium text-brand-700 transition hover:bg-brand-50 hover:text-brand-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
                @click="emit('edit-step', 'embedding')"
              >
                修改
              </button>
            </div>
          </header>

          <dl class="mt-4 grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
            <div>
              <dt class="text-xs text-ink-500">供应商</dt>
              <dd class="mt-0.5 break-all text-ink-900">{{ form.embedding.provider || '—' }}</dd>
            </div>
            <div>
              <dt class="text-xs text-ink-500">向量维度</dt>
              <dd class="mt-0.5 text-ink-900">{{ form.embedding.dimension || '—' }}</dd>
            </div>
            <div class="sm:col-span-2">
              <dt class="text-xs text-ink-500">Base URL</dt>
              <dd class="mt-0.5 break-all text-ink-900">{{ form.embedding.base_url || '—' }}</dd>
            </div>
            <div>
              <dt class="text-xs text-ink-500">模型名称</dt>
              <dd class="mt-0.5 break-all text-ink-900">{{ form.embedding.model || '—' }}</dd>
            </div>
            <div>
              <dt class="text-xs text-ink-500">API Key</dt>
              <dd class="mt-0.5 text-ink-900">{{ embeddingApiKeyLabel }}</dd>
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
                  llmFormConfigured
                    ? 'bg-success-50 text-success-700'
                    : 'bg-warning-50 text-warning-700'
                "
              >
                {{ llmFormConfigured ? '已填写完整' : '未填写完整' }}
              </span>
              <button
                type="button"
                class="rounded px-2 py-1 text-sm font-medium text-brand-700 transition hover:bg-brand-50 hover:text-brand-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
                @click="emit('edit-step', 'llm')"
              >
                修改
              </button>
            </div>
          </header>

          <dl class="mt-4 grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
            <div>
              <dt class="text-xs text-ink-500">供应商</dt>
              <dd class="mt-0.5 break-all text-ink-900">{{ form.llm.provider || '—' }}</dd>
            </div>
            <div>
              <dt class="text-xs text-ink-500">模型名称</dt>
              <dd class="mt-0.5 break-all text-ink-900">{{ form.llm.model || '—' }}</dd>
            </div>
            <div class="sm:col-span-2">
              <dt class="text-xs text-ink-500">Base URL</dt>
              <dd class="mt-0.5 break-all text-ink-900">{{ form.llm.base_url || '—' }}</dd>
            </div>
            <div>
              <dt class="text-xs text-ink-500">API Key</dt>
              <dd class="mt-0.5 text-ink-900">{{ llmApiKeyLabel }}</dd>
            </div>
          </dl>
        </section>

        <div
          class="rounded-xl border border-ink-200 bg-ink-50 px-4 py-3 text-xs leading-5 text-ink-600"
        >
          <p>保存只校验填写格式，不会验证模型是否可用。</p>
          <p class="mt-1">
            调用模型时，文档片段和问题会发送到配置的服务地址；API Key 只保存在本机，不会回显。
          </p>
        </div>
      </div>
    </form>
  </div>
</template>
