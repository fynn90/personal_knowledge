<script setup lang="ts">
/**
 * 文档卡片：展示标题、上传时间与文档总字数。
 *
 * 本版本卡片只展示，不可点击，不提供进入对话等操作。
 */

import { formatUploadedAt, formatWordCount, type SampleDocument } from '@/features/home/sampleDocuments'

defineProps<{
  /** 要展示的文档 */
  document: SampleDocument
}>()
</script>

<template>
  <article class="flex h-full flex-col rounded-2xl border border-ink-200 bg-white p-5 shadow-card">
    <span
      class="flex h-9 w-9 items-center justify-center rounded-lg border border-brand-100 bg-brand-50 text-brand-600"
      aria-hidden="true"
    >
      <i class="h-icon-all-file-text text-base"></i>
    </span>

    <h3 class="mt-4 line-clamp-2 text-base font-semibold leading-6 tracking-tight text-ink-900">
      {{ document.title }}
    </h3>

    <div
      class="mt-auto flex flex-wrap items-center gap-x-2 gap-y-1 pt-6 text-[13px] leading-5 text-ink-500"
    >
      <span class="tabular-nums">上传于 {{ formatUploadedAt(document.uploadedAt) }}</span>
      <span class="h-1 w-1 rounded-full bg-ink-300" aria-hidden="true"></span>
      <span class="font-medium tabular-nums text-ink-600">
        {{ formatWordCount(document.wordCount) }}
      </span>
    </div>
  </article>
</template>
