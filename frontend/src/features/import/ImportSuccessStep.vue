<script setup lang="ts">
/**
 * 导入成功确认：展示名称、页数与字数，允许修正一次名称。
 */

import { computed } from 'vue'

import type { Document } from '@/api/documents'
import {
  DOCUMENT_LIST_LIMIT,
  formatCharacters,
  formatPages,
} from '@/features/documents/format'

const props = defineProps<{
  /** 已完成文档 */
  document: Document
  /** 当前编辑中的名称 */
  modelValue: string
  /** 名称校验错误 */
  nameError?: string | null
}>()

const emit = defineEmits<{
  /** 更新名称输入 */
  'update:modelValue': [value: string]
}>()

const modified = computed(() => props.modelValue.trim() !== props.document.name)
const showFilenameHint = computed(() => props.document.title_source === 'filename')

function updateName(event: Event): void {
  emit('update:modelValue', (event.target as HTMLInputElement).value)
}

function restoreName(): void {
  emit('update:modelValue', props.document.name)
}
</script>

<template>
  <div class="space-y-5">
    <div class="text-center">
      <span
        class="inline-flex h-12 w-12 items-center justify-center rounded-full border border-success-200 bg-success-50 text-success-700"
        aria-hidden="true"
      >
        <i class="h-icon-all-check-circle text-2xl"></i>
      </span>
      <h2 class="mt-3 text-base font-semibold text-ink-900">文档已成功导入</h2>
    </div>

    <div class="space-y-2">
      <label for="document-name" class="block text-sm font-medium text-ink-700">
        文档名称
      </label>
      <input
        id="document-name"
        :value="modelValue"
        type="text"
        class="input"
        :maxlength="DOCUMENT_LIST_LIMIT.maxTitleLength"
        placeholder="请输入文档名称"
        autocomplete="off"
        :aria-invalid="Boolean(nameError)"
        :aria-describedby="nameError ? 'document-name-error' : 'document-name-hint'"
        @input="updateName"
      />
      <p
        v-if="nameError"
        id="document-name-error"
        class="text-xs text-danger-700"
        role="alert"
      >
        {{ nameError }}
      </p>
      <p v-else id="document-name-hint" class="text-xs leading-5 text-ink-500">
        名称已自动识别，可在此确认或修正。
      </p>
      <p
        v-if="showFilenameHint && !nameError"
        class="text-xs leading-5 text-warning-800"
      >
        未识别到文档主标题，当前使用文件名，可在此修改。
      </p>
      <button
        v-if="modified"
        type="button"
        class="text-xs font-medium text-brand-700 underline underline-offset-2 transition hover:text-brand-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
        @click="restoreName"
      >
        恢复识别名称
      </button>
    </div>

    <dl class="grid grid-cols-2 gap-3">
      <div class="rounded-xl border border-ink-200 bg-ink-50/60 px-4 py-3">
        <dt class="text-xs text-ink-500">字数</dt>
        <dd class="mt-1 text-lg font-semibold tabular-nums text-ink-900">
          {{ formatCharacters(document.character_count) || '—' }}
        </dd>
      </div>
      <div class="rounded-xl border border-ink-200 bg-ink-50/60 px-4 py-3">
        <dt class="text-xs text-ink-500">页数</dt>
        <dd class="mt-1 text-lg font-semibold tabular-nums text-ink-900">
          {{ formatPages(document.page_count) || '—' }}
        </dd>
      </div>
    </dl>

    <p class="text-xs leading-5 text-ink-500">
      请确认文档名称与信息无误；确认后可在知识库中查看。
    </p>
  </div>
</template>
