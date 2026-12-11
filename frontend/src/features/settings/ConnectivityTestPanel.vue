<script setup lang="ts">
/**
 * 连通测试操作区：说明、状态胶囊、测试按钮与失败详情。
 *
 * 纯展示组件，不发起请求；测试动作通过 test 事件交给表单处理。
 */

import { computed, ref, watch } from 'vue'

import type { ConnectivityServiceKey } from '@/api/connectivity'
import {
  CAPSULE_LABEL,
  EMPTY_CONTENT_HINT,
  STALE_HINT,
  TEST_DESCRIPTION,
  failureCopy,
  type ConnectivityDisplay,
} from '@/features/settings/connectivity'

const props = defineProps<{
  service: ConnectivityServiceKey
  display: ConnectivityDisplay
  disabled: boolean
}>()

const emit = defineEmits<{ test: [] }>()

const expanded = ref(false)

/** 失败文案；仅在状态为 failure 且带分类时存在 */
const failure = computed(() => {
  const code = props.display.outcome?.failure
  return props.display.status === 'failure' && code
    ? failureCopy(code, props.display.outcome)
    : null
})

/** 脱敏后的原始错误；为空时不展示详情入口 */
const detail = computed(() =>
  props.display.status === 'failure' ? props.display.outcome?.error_detail : null,
)

// 状态或服务变化时收起详情，避免旧内容停留在新的测试结果下
watch(
  () => [props.service, props.display.status, detail.value] as const,
  () => {
    expanded.value = false
  },
)

const capsuleClass = computed(() => {
  switch (props.display.status) {
    case 'testing':
      return 'border-brand-200 bg-brand-50 text-brand-700'
    case 'success':
      return 'border-success-200 bg-success-50 text-success-700'
    case 'failure':
      return 'border-danger-200 bg-danger-50 text-danger-700'
    default:
      return 'border-ink-300 bg-white text-ink-600'
  }
})

const dotClass = computed(() => {
  switch (props.display.status) {
    case 'testing':
      return 'bg-brand-500 animate-pulse motion-reduce:animate-none'
    case 'success':
      return 'bg-success-600'
    case 'failure':
      return 'bg-danger-600'
    default:
      return 'bg-ink-400'
  }
})
</script>

<template>
  <div class="mt-4 rounded-xl border border-ink-200 bg-ink-50/70 px-4 py-3">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <p class="max-w-xl text-xs leading-5 text-ink-500">{{ TEST_DESCRIPTION[service] }}</p>
      <div class="flex shrink-0 items-center gap-2">
        <span
          class="connectivity-capsule inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition-colors duration-150"
          :class="capsuleClass"
        >
          <span class="h-1.5 w-1.5 rounded-full" :class="dotClass" aria-hidden="true"></span>
          <Transition name="fade" mode="out-in">
            <span :key="display.status" role="status" aria-live="polite">
              {{ CAPSULE_LABEL[display.status] }}
            </span>
          </Transition>
        </span>
        <button
          type="button"
          class="btn-secondary"
          :disabled="disabled || display.status === 'testing'"
          @click="emit('test')"
        >
          <i
            v-if="display.status === 'testing'"
            class="h-icon-all-loading-o animate-spin motion-reduce:animate-none"
            aria-hidden="true"
          ></i>
          {{ display.status === 'testing' ? '测试中…' : '测试连接' }}
        </button>
      </div>
    </div>

    <p v-if="display.stale" class="mt-2 text-xs text-ink-500" role="status">
      {{ STALE_HINT }}
    </p>

    <div
      v-if="failure"
      class="mt-3 rounded-lg border border-danger-200 bg-danger-50 px-3 py-2.5"
      role="alert"
    >
      <p class="text-sm font-medium text-danger-700">连接失败：{{ failure.title }}</p>
      <p class="mt-1 text-sm leading-6 text-ink-700">{{ failure.suggestion }}</p>

      <template v-if="detail">
        <button
          :id="`${service}-connectivity-detail-toggle`"
          type="button"
          class="mt-2 text-xs font-medium text-danger-700 underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-danger-400"
          :aria-expanded="expanded"
          :aria-controls="`${service}-connectivity-detail`"
          @click="expanded = !expanded"
        >
          {{ expanded ? '收起错误详情' : '查看错误详情' }}
        </button>
        <Transition name="collapse">
          <pre
            v-if="expanded"
            :id="`${service}-connectivity-detail`"
            class="mt-2 max-h-40 overflow-auto whitespace-pre-wrap break-words rounded-md bg-white/80 p-2 font-mono text-xs leading-5 text-ink-600"
          >{{ detail }}</pre>
        </Transition>
      </template>
    </div>

    <p
      v-else-if="display.status === 'success' && display.outcome?.empty_content"
      class="mt-2 text-xs text-ink-500"
    >
      {{ EMPTY_CONTENT_HINT }}
    </p>
  </div>
</template>
