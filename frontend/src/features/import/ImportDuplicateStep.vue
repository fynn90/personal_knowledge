<script setup lang="ts">
/**
 * 完全重复提示：展示已有文档名称与上传时间。
 */

import type { DocumentRef } from '@/api/documents'
import { formatDateTime } from '@/features/documents/format'

defineProps<{
  /** 命中的已有文档 */
  document: DocumentRef
}>()
</script>

<template>
  <div class="py-4 text-center">
    <span
      class="inline-flex h-12 w-12 items-center justify-center rounded-full border border-ink-200 bg-ink-100 text-ink-600"
      aria-hidden="true"
    >
      <i class="h-icon-all-info-cirlce-o text-2xl"></i>
    </span>
    <h2 class="mt-3 break-words text-base font-semibold text-ink-900">
      《{{ document.name }}》已于 {{ formatDateTime(document.created_at) }} 导入，无需重复导入。
    </h2>
    <p class="mx-auto mt-2 max-w-sm text-sm leading-6 text-ink-500">
      本次导入未创建新的文档记录，也没有产生新的向量数据。
    </p>
  </div>
</template>
