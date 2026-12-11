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

import type {
  ConnectivityTestRequest,
  ModelProtocol,
} from '@/api/connectivity'
import { updateSettings, type Settings, type SettingsUpdate } from '@/api/settings'
import FormField from '@/components/FormField.vue'
import {
  useSettingsQuery,
  type ModelServiceField,
  type ModelServiceKey,
} from '@/composables/useSettings'
import ConnectivityTestPanel from '@/features/settings/ConnectivityTestPanel.vue'
import {
  buildConnectivitySnapshot,
  failureCopy,
} from '@/features/settings/connectivity'
import ServiceConfigFields from '@/features/settings/ServiceConfigFields.vue'
import SettingsReviewStep from '@/features/settings/SettingsReviewStep.vue'
import {
  protocolOption,
  protocolOptionsFor,
} from '@/features/settings/protocols'
import type { SettingsStepKey } from '@/features/settings/steps'
import { useConnectivityTest } from '@/features/settings/useConnectivityTest'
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

/** 供应商标识只允许字母、数字、下划线或中划线 */
const PROVIDER_PATTERN = /^[a-zA-Z0-9_-]+$/

const form = reactive({
  embedding: {
    protocol: 'openai_compatible' as ModelProtocol,
    provider: '',
    base_url: '',
    model: '',
    dimension: 1536,
    api_version: '',
  },
  llm: {
    protocol: 'openai_compatible' as ModelProtocol,
    provider: '',
    base_url: '',
    model: '',
    api_version: '',
  },
})

/** 记录上一协议，用于判断 Base URL 是否仍是默认值 */
const previousProtocol = reactive<Record<ModelServiceKey, ModelProtocol>>({
  embedding: 'openai_compatible',
  llm: 'openai_compatible',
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
    protocol: value.embedding.protocol,
    provider: value.embedding.provider,
    base_url: value.embedding.base_url,
    model: value.embedding.model,
    dimension: value.embedding.dimension,
    api_version: value.embedding.api_version,
  })
  Object.assign(form.llm, {
    protocol: value.llm.protocol,
    provider: value.llm.provider,
    base_url: value.llm.base_url,
    model: value.llm.model,
    api_version: value.llm.api_version,
  })
  previousProtocol.embedding = value.embedding.protocol
  previousProtocol.llm = value.llm.protocol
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
  protocol: '协议',
  base_url: 'Base URL',
  model: '模型名称',
  api_key: 'API Key',
  api_version: 'API 版本',
}

/** 把缺失字段转换为界面文案；没有缺失时返回空字符串 */
function formatFieldList(fields: ModelServiceField[]): string {
  if (fields.length === 0) return ''
  return `缺少：${fields.map((field) => FIELD_LABELS[field]).join('、')}`
}

/** 协议是否属于当前服务可选项（Embedding 不允许 Anthropic） */
function isProtocolAllowed(
  service: ModelServiceKey,
  protocol: ModelProtocol,
): boolean {
  return protocolOptionsFor(service).some((item) => item.value === protocol)
}

/** 判断当前协议是否要求 API 版本 */
function requiresApiVersion(protocol: ModelProtocol): boolean {
  return protocolOption(protocol).requiresApiVersion
}

/** 供应商可选：留空合法，非空时必须符合字符规则 */
function isProviderValid(value: string): boolean {
  const normalized = value.trim()
  return !normalized || PROVIDER_PATTERN.test(normalized)
}

/** 当前 Embedding 表单缺失字段：随输入实时更新 */
const embeddingFormMissingText = computed(() => {
  const fields: ModelServiceField[] = []
  if (!isProtocolAllowed('embedding', form.embedding.protocol)) fields.push('protocol')
  if (!form.embedding.base_url.trim() || !isValidBaseUrl(form.embedding.base_url)) {
    fields.push('base_url')
  }
  if (!form.embedding.model.trim()) fields.push('model')
  if (
    requiresApiVersion(form.embedding.protocol) &&
    !form.embedding.api_version.trim()
  ) {
    fields.push('api_version')
  }
  if (!embeddingApiKeyConfigured.value && !embeddingApiKey.value.trim()) {
    fields.push('api_key')
  }
  return formatFieldList(fields)
})

/** 当前 LLM 表单缺失字段：随输入实时更新 */
const llmFormMissingText = computed(() => {
  const fields: ModelServiceField[] = []
  if (!isProtocolAllowed('llm', form.llm.protocol)) fields.push('protocol')
  if (!form.llm.base_url.trim() || !isValidBaseUrl(form.llm.base_url)) {
    fields.push('base_url')
  }
  if (!form.llm.model.trim()) fields.push('model')
  if (requiresApiVersion(form.llm.protocol) && !form.llm.api_version.trim()) {
    fields.push('api_version')
  }
  if (!llmApiKeyConfigured.value && !llmApiKey.value.trim()) {
    fields.push('api_key')
  }
  return formatFieldList(fields)
})

/** 当前表单输入是否完整：用于步骤状态与确认页，与已保存配置状态区分 */
const embeddingFormConfigured = computed(
  () =>
    isProtocolAllowed('embedding', form.embedding.protocol) &&
    isProviderValid(form.embedding.provider) &&
    Boolean(form.embedding.base_url.trim()) &&
    isValidBaseUrl(form.embedding.base_url) &&
    Boolean(form.embedding.model.trim()) &&
    Number.isInteger(Number(form.embedding.dimension)) &&
    Number(form.embedding.dimension) > 0 &&
    Number(form.embedding.dimension) <= 65536 &&
    (!requiresApiVersion(form.embedding.protocol) ||
      Boolean(form.embedding.api_version.trim())) &&
    (embeddingApiKeyConfigured.value || Boolean(embeddingApiKey.value.trim())),
)
const llmFormConfigured = computed(
  () =>
    isProtocolAllowed('llm', form.llm.protocol) &&
    isProviderValid(form.llm.provider) &&
    Boolean(form.llm.base_url.trim()) &&
    isValidBaseUrl(form.llm.base_url) &&
    Boolean(form.llm.model.trim()) &&
    (!requiresApiVersion(form.llm.protocol) ||
      Boolean(form.llm.api_version.trim())) &&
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

/** 用户修改任意输入：清除旧摘要，并中止已失效的在途测试 */
function handleInput() {
  clearValidationMessage()
  connectivity.cancelIfStale('embedding')
  connectivity.cancelIfStale('llm')
}

/**
 * 切换协议：Base URL 为空或仍是上一协议默认值时，替换为新协议默认值。
 *
 * 自定义地址、模型与密钥保持不变；已有测试结果会因快照变化而失效。
 */
function handleProtocolChange(service: ModelServiceKey) {
  const target = service === 'embedding' ? form.embedding : form.llm
  const previous = protocolOption(previousProtocol[service])
  const next = protocolOption(target.protocol)
  const currentBase = target.base_url.trim()
  if (!currentBase || currentBase === previous.defaultBaseUrl) {
    target.base_url = next.defaultBaseUrl
  }
  previousProtocol[service] = target.protocol
  clearValidationMessage()
  clearErrors()
  connectivity.cancelIfStale(service)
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

// 测试状态完全在表单内部：不参与 dirty、saving、ready 与保存流程。
const connectivity = useConnectivityTest({
  snapshotOf: (service) =>
    service === 'embedding'
      ? buildConnectivitySnapshot({
          protocol: form.embedding.protocol,
          baseUrl: form.embedding.base_url,
          model: form.embedding.model,
          dimension: Number(form.embedding.dimension),
          apiVersion: form.embedding.api_version,
          apiKeyInput: embeddingApiKey.value,
          apiKeyConfigured: embeddingApiKeyConfigured.value,
        })
      : buildConnectivitySnapshot({
          protocol: form.llm.protocol,
          baseUrl: form.llm.base_url,
          model: form.llm.model,
          apiVersion: form.llm.api_version,
          apiKeyInput: llmApiKey.value,
          apiKeyConfigured: llmApiKeyConfigured.value,
        }),
  canRun: () => ready.value && !isSaving.value,
})

const embeddingDisplay = computed(() => connectivity.display('embedding'))
const llmDisplay = computed(() => connectivity.display('llm'))

/** 用当前表单值构造测试请求；密钥留空时不发送，由后端取已保存密钥 */
function buildConnectivityRequest(service: ModelServiceKey): ConnectivityTestRequest {
  if (service === 'embedding') {
    const payload: ConnectivityTestRequest = {
      service,
      protocol: form.embedding.protocol,
      provider: form.embedding.provider.trim() || undefined,
      base_url: form.embedding.base_url.trim(),
      model: form.embedding.model.trim(),
      api_version: form.embedding.api_version.trim(),
      dimension: Number(form.embedding.dimension),
    }
    if (embeddingApiKey.value.trim()) payload.api_key = embeddingApiKey.value.trim()
    return payload
  }
  const payload: ConnectivityTestRequest = {
    service,
    protocol: form.llm.protocol,
    provider: form.llm.provider.trim() || undefined,
    base_url: form.llm.base_url.trim(),
    model: form.llm.model.trim(),
    api_version: form.llm.api_version.trim(),
  }
  if (llmApiKey.value.trim()) payload.api_key = llmApiKey.value.trim()
  return payload
}

/** 点击“测试连接”：先按“下一步”同一规则校验，再发起一次测试 */
async function runConnectivityTest(service: ModelServiceKey) {
  if (!ready.value || isSaving.value) return

  resetSaveError()
  clearValidationMessage()
  clearErrors()

  const valid = service === 'embedding' ? validateEmbedding() : validateLlm()
  if (!valid) {
    // 与“下一步”同一套字段校验，但摘要文案用于测试场景
    validationMessage.value = '请补全当前步骤的必填项后再测试。'
    emit('validation-error', validationMessage.value)
    nextTick(focusFirstError)
    return
  }

  await connectivity.run(service, buildConnectivityRequest(service))
}

/** 确认页只读测试状态；测试中与失效都按“未测试”展示 */
function reviewTestLabel(service: ModelServiceKey): string {
  const display = connectivity.display(service)
  if (display.status === 'success') return '连接正常'
  if (display.status === 'failure' && display.outcome?.failure) {
    return `连接失败：${failureCopy(display.outcome.failure, display.outcome).title}`
  }
  return '未测试'
}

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

  if (!isProtocolAllowed('embedding', embedding.protocol)) {
    errors.value['embedding-protocol'] = '该协议不支持 Embedding，请选择其他协议'
  }

  if (!isProviderValid(embedding.provider)) {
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

  if (requiresApiVersion(embedding.protocol) && !embedding.api_version.trim()) {
    errors.value['embedding-api-version'] = '请填写 API 版本'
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

  if (!isProtocolAllowed('llm', llm.protocol)) {
    errors.value['llm-protocol'] = '请选择有效的协议'
  }

  if (!isProviderValid(llm.provider)) {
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

  if (requiresApiVersion(llm.protocol) && !llm.api_version.trim()) {
    errors.value['llm-api-version'] = '请填写 API 版本'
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
      protocol: form.embedding.protocol,
      provider: form.embedding.provider.trim(),
      base_url: form.embedding.base_url.trim(),
      model: form.embedding.model.trim(),
      dimension: Number(form.embedding.dimension),
      api_version: form.embedding.api_version.trim(),
    },
    llm: {
      protocol: form.llm.protocol,
      provider: form.llm.provider.trim(),
      base_url: form.llm.base_url.trim(),
      model: form.llm.model.trim(),
      api_version: form.llm.api_version.trim(),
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

        <ServiceConfigFields
          service="embedding"
          :model="form.embedding"
          :errors="errors"
          v-model:api-key="embeddingApiKey"
          :api-key-configured="embeddingApiKeyConfigured"
          @protocol-change="handleProtocolChange('embedding')"
        />

        <ConnectivityTestPanel
          service="embedding"
          :display="embeddingDisplay"
          :disabled="!ready || isSaving"
          @test="runConnectivityTest('embedding')"
        />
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

        <ServiceConfigFields
          service="llm"
          :model="form.llm"
          :errors="errors"
          v-model:api-key="llmApiKey"
          :api-key-configured="llmApiKeyConfigured"
          @protocol-change="handleProtocolChange('llm')"
        />

        <ConnectivityTestPanel
          service="llm"
          :display="llmDisplay"
          :disabled="!ready || isSaving"
          @test="runConnectivityTest('llm')"
        />
      </section>

      <SettingsReviewStep
        v-else
        :embedding="form.embedding"
        :llm="form.llm"
        :embedding-configured="embeddingFormConfigured"
        :llm-configured="llmFormConfigured"
        :embedding-api-key-label="embeddingApiKeyLabel"
        :llm-api-key-label="llmApiKeyLabel"
        :embedding-test-label="reviewTestLabel('embedding')"
        :llm-test-label="reviewTestLabel('llm')"
        @edit="emit('edit-step', $event)"
      />
    </form>
  </div>
</template>
