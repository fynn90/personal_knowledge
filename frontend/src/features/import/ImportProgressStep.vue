<script setup lang="ts">
/**
 * 处理中状态：步骤列表、当前步骤说明、块级进度、已用时与相似检测降级说明。
 */

import { computed, onMounted, onUnmounted, ref } from 'vue'

import type { Document, StepStatus } from '@/api/documents'
import {
  formatFileSize,
  formatElapsed,
  formatNumber,
  IMPORT_STEPS,
} from '@/features/documents/format'

const props = defineProps<{
  /** 当前处理中文档 */
  document: Document
}>()

const now = ref(Date.now())
let timer: number | undefined

onMounted(() => {
  timer = window.setInterval(() => {
    now.value = Date.now()
  }, 1000)
})

onUnmounted(() => {
  if (timer !== undefined) window.clearInterval(timer)
})

const activeIndex = computed(() =>
  IMPORT_STEPS.findIndex((step) => step.key === props.document.current_step),
)

const elapsed = computed(() => {
  const started = new Date(props.document.created_at).getTime()
  if (Number.isNaN(started)) return '00:00'
  return formatElapsed(now.value - started)
})

const activeHint = computed(() => {
  if (props.document.step_status !== 'running') return ''
  const index = activeIndex.value
  return index >= 0 ? IMPORT_STEPS[index].hint : ''
})

const currentProgress = computed(() => {
  const { progress_done: done, progress_total: total } = props.document
  if (done == null || total == null || total <= 0) return null
  return { done, total, percent: Math.min(100, Math.round((done / total) * 100)) }
})

const progressLabel = computed(() =>
  props.document.current_step === 'storing' ? '已写入' : '已处理',
)

/** 计算每个步骤的展示状态 */
function stepState(index: number): StepStatus {
  const current = props.document.current_step
  if (!current) {
    return props.document.status === 'completed' ? 'completed' : 'pending'
  }
  if (activeIndex.value < 0) return 'pending'
  if (index < activeIndex.value) return 'completed'
  if (index > activeIndex.value) return 'pending'
  return props.document.step_status ?? 'pending'
}

function stateLabel(state: StepStatus): string {
  switch (state) {
    case 'running':
      return '进行中'
    case 'completed':
      return '已完成'
    case 'failed':
      return '失败'
    default:
      return '等待中'
  }
}

function stateIcon(state: StepStatus): string {
  switch (state) {
    case 'running':
      return 'h-icon-all-loading-o animate-spin motion-reduce:animate-none'
    case 'completed':
      return 'h-icon-all-check-circle'
    case 'failed':
      return 'h-icon-all-close-circle'
    default:
      return 'h-icon-all-info-cirlce-o'
  }
}

function stateClass(state: StepStatus): string {
  switch (state) {
    case 'running':
      return 'text-brand-700'
    case 'completed':
      return 'text-success-700'
    case 'failed':
      return 'text-danger-700'
    default:
      return 'text-ink-400'
  }
}
</script>

<template>
  <div class="space-y-5">
    <div class="rounded-xl border border-ink-200 bg-ink-50/60 px-4 py-3">
      <p class="truncate text-sm font-semibold text-ink-900" :title="document.name">
        {{ document.name }}
      </p>
      <p class="mt-1 truncate text-xs text-ink-500">
        {{ document.original_filename }} ·
        {{ formatFileSize(document.file_size) }}
      </p>
    </div>

    <ol class="space-y-1" aria-label="导入步骤">
      <li
        v-for="(step, index) in IMPORT_STEPS"
        :key="step.key"
        class="flex items-start gap-3 rounded-lg px-3 py-2 transition-colors"
        :class="stepState(index) === 'running' ? 'bg-brand-50' : ''"
        :aria-current="step.key === document.current_step ? 'step' : undefined"
      >
        <i
          class="mt-0.5 shrink-0 text-base"
          :class="[stateIcon(stepState(index)), stateClass(stepState(index))]"
          aria-hidden="true"
        ></i>
        <div class="min-w-0 flex-1">
          <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
            <span
              class="text-sm font-medium"
              :class="stepState(index) === 'running' ? 'text-ink-900' : 'text-ink-600'"
            >
              {{ step.label }}
            </span>
            <span
              class="text-xs tabular-nums"
              :class="stateClass(stepState(index))"
            >
              {{ stateLabel(stepState(index)) }}
            </span>
          </div>

          <p
            v-if="step.key === document.current_step && activeHint"
            class="mt-1 text-xs leading-5 text-ink-500"
            aria-live="polite"
          >
            {{ activeHint }}
          </p>

          <p
            v-if="
              (step.key === 'embedding' || step.key === 'storing') &&
              step.key === document.current_step &&
              currentProgress
            "
            class="mt-1 text-xs tabular-nums text-ink-500"
          >
            {{ progressLabel }} {{ formatNumber(currentProgress.done) }}/{{
              formatNumber(currentProgress.total)
            }}
            块
          </p>
          <div
            v-if="
              (step.key === 'embedding' || step.key === 'storing') &&
              step.key === document.current_step &&
              currentProgress
            "
            class="mt-2 h-1.5 overflow-hidden rounded-full bg-ink-200"
            role="progressbar"
            :aria-label="progressLabel + '进度'"
            :aria-valuenow="currentProgress.percent"
            aria-valuemin="0"
            aria-valuemax="100"
          >
            <div
              class="h-full rounded-full bg-brand-600 transition-[width] duration-300"
              :style="{ width: `${currentProgress.percent}%` }"
            ></div>
          </div>

          <p
            v-if="step.key === 'duplicate_check' && document.similarity_check_note"
            class="mt-1 text-xs leading-5 text-warning-800"
          >
            {{ document.similarity_check_note }}
          </p>
        </div>
      </li>
    </ol>

    <div class="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-500">
      <span class="tabular-nums">已用时 {{ elapsed }}</span>
      <span>关闭弹窗后导入会在后台继续，可在文档列表查看进度。</span>
    </div>
  </div>
</template>
