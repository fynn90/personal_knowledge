<script setup lang="ts">
/**
 * 导入失败详情：展示失败步骤、原因与下一步建议。
 */

import { computed } from 'vue'

import type { Document } from '@/api/documents'
import { stepLabel } from '@/features/documents/format'
import { failureSuggestion } from '@/features/import/errors'

const props = defineProps<{
  /** 失败文档 */
  document: Document
}>()

const failedStep = computed(
  () => stepLabel(props.document.failed_step) || '导入流程',
)
const suggestion = computed(() => failureSuggestion(props.document.error_code))
</script>

<template>
  <div class="space-y-4">
    <div class="text-center">
      <span
        class="inline-flex h-12 w-12 items-center justify-center rounded-full border border-danger-200 bg-danger-50 text-danger-600"
        aria-hidden="true"
      >
        <i class="h-icon-all-close-circle text-2xl"></i>
      </span>
      <h2 class="mt-3 break-words text-base font-semibold text-ink-900">
        《{{ document.name }}》导入失败
      </h2>
    </div>

    <div class="rounded-xl border border-ink-200 bg-ink-50/60 px-4 py-3">
      <p class="text-xs font-medium text-ink-500">失败步骤：{{ failedStep }}</p>
      <p class="mt-2 break-words text-sm leading-6 text-ink-800">
        {{ document.error_message || '导入失败，请稍后重试。' }}
      </p>
    </div>

    <div class="rounded-xl border border-warning-200 bg-warning-50 px-4 py-3">
      <p class="text-sm font-medium text-warning-800">建议</p>
      <p class="mt-1 text-xs leading-5 text-warning-800">{{ suggestion }}</p>
    </div>
  </div>
</template>
