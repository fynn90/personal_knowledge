<script setup lang="ts">
/**
 * 相似文档确认：展示本次文档与最多 3 篇相似文档，由用户决定继续或取消。
 */

import type { Document } from '@/api/documents'
import { formatDateTime, formatFileSize } from '@/features/documents/format'

defineProps<{
  /** 待确认文档 */
  document: Document
}>()
</script>

<template>
  <div class="space-y-4">
    <div class="rounded-xl border border-warning-200 bg-warning-50 px-4 py-3">
      <div class="flex items-start gap-3">
        <i
          class="h-icon-all-warning-o mt-0.5 text-lg text-warning-700"
          aria-hidden="true"
        ></i>
        <div class="min-w-0">
          <p class="break-words text-sm font-semibold text-warning-800">
            《{{ document.name }}》可能与已有文档重复
          </p>
          <p class="mt-1 text-xs text-warning-800/80">
            {{ document.original_filename }} · {{ formatFileSize(document.file_size) }}
          </p>
        </div>
      </div>
    </div>

    <div v-if="document.similar_documents.length" class="space-y-2">
      <p class="text-sm font-medium text-ink-700">相似文档</p>
      <ul class="divide-y divide-ink-200 rounded-xl border border-ink-200 bg-white">
        <li
          v-for="similar in document.similar_documents"
          :key="similar.id"
          class="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5"
        >
          <span class="min-w-0 break-words text-sm text-ink-800">
            《{{ similar.name }}》
          </span>
          <span class="shrink-0 text-xs tabular-nums text-ink-500">
            {{ formatDateTime(similar.created_at) }}
          </span>
        </li>
      </ul>
      <p v-if="document.similarity_reason" class="text-xs leading-5 text-ink-500">
        相似原因：{{ document.similarity_reason }}
      </p>
    </div>
    <p v-else class="text-sm text-ink-500">相似文档已被删除，可继续导入。</p>

    <p class="rounded-lg border border-ink-200 bg-ink-50/70 px-3 py-2 text-xs leading-5 text-ink-500">
      该文档可能已经导入过。继续导入会在知识库中新增一份相似文档。
    </p>
  </div>
</template>
