<script setup lang="ts">
/**
 * 选择文件状态：拖拽/选择单个 PDF，客户端校验并展示上传进度与隐私说明。
 */

import { computed, ref } from 'vue'

import {
  DOCUMENT_LIST_LIMIT,
  formatFileSize,
} from '@/features/documents/format'

const props = defineProps<{
  /** 已选择文件 */
  selectedFile: File | null
  /** 上传中 */
  uploading: boolean
  /** 上传字节进度百分比；null 表示不确定进度 */
  uploadProgress: number | null
  /** 上传失败信息 */
  uploadError: string | null
  /** LLM 是否已配置 */
  llmConfigured: boolean
}>()

const emit = defineEmits<{
  /** 选择有效文件 */
  select: [file: File]
  /** 移除已选文件 */
  clear: []
}>()

const fileInput = ref<HTMLInputElement | null>(null)
const dragActive = ref(false)
const validationError = ref<string | null>(null)

const errorText = computed(() => validationError.value || props.uploadError)
const canInteract = computed(() => !props.uploading)

function openPicker(): void {
  if (!canInteract.value) return
  fileInput.value?.click()
}

function validate(file: File): string | null {
  if (!file.name.toLowerCase().endsWith('.pdf')) return '仅支持 PDF 文件'
  if (file.size === 0) return '文件内容为空，请选择其他文件'
  if (file.size > DOCUMENT_LIST_LIMIT.maxFileSizeBytes) {
    return `文件超过 ${DOCUMENT_LIST_LIMIT.maxFileSizeLabel}，暂不支持导入`
  }
  return null
}

function acceptFiles(files: FileList | null): void {
  if (!files || files.length === 0) return
  if (files.length > 1) {
    validationError.value = '一次只能导入一个 PDF 文件'
    emit('clear')
    return
  }
  const file = files[0]
  const error = validate(file)
  if (error) {
    validationError.value = error
    emit('clear')
    return
  }
  validationError.value = null
  emit('select', file)
}

function handleInput(event: Event): void {
  const input = event.target as HTMLInputElement
  acceptFiles(input.files)
  // 允许再次选择同一个文件。
  input.value = ''
}

function handleDrop(event: DragEvent): void {
  dragActive.value = false
  if (!canInteract.value) return
  acceptFiles(event.dataTransfer?.files ?? null)
}

function removeFile(): void {
  if (!canInteract.value) return
  validationError.value = null
  emit('clear')
}
</script>

<template>
  <div class="space-y-4">
    <div v-if="uploading" class="rounded-xl border border-ink-200 bg-ink-50/60 p-4">
      <div class="flex items-center gap-3">
        <i class="h-icon-all-pdf-file-o text-2xl text-brand-600" aria-hidden="true"></i>
        <div class="min-w-0 flex-1">
          <p class="truncate text-sm font-medium text-ink-900" :title="selectedFile?.name">
            {{ selectedFile?.name }}
          </p>
          <p class="mt-0.5 text-xs text-ink-500">
            {{ selectedFile ? formatFileSize(selectedFile.size) : '' }}
          </p>
        </div>
      </div>

      <div class="mt-4">
        <div class="flex items-center justify-between text-xs text-ink-500">
          <span role="status">正在上传文件…</span>
          <span v-if="uploadProgress !== null" class="tabular-nums">
            已上传 {{ uploadProgress }}%
          </span>
        </div>
        <div class="mt-2 h-1.5 overflow-hidden rounded-full bg-ink-200">
          <div
            v-if="uploadProgress !== null"
            class="h-full rounded-full bg-brand-600 transition-[width] duration-300"
            :style="{ width: `${uploadProgress}%` }"
            role="progressbar"
            aria-label="上传进度"
            :aria-valuenow="uploadProgress"
            aria-valuemin="0"
            aria-valuemax="100"
          ></div>
          <div
            v-else
            class="h-full w-1/3 animate-pulse rounded-full bg-brand-500 motion-reduce:animate-none"
            role="progressbar"
            aria-label="上传进度"
          ></div>
        </div>
        <p class="mt-3 text-xs leading-5 text-ink-500">
          上传完成前关闭弹窗将取消本次导入。
        </p>
      </div>
    </div>

    <div
      v-else-if="selectedFile"
      class="flex items-center gap-3 rounded-xl border border-ink-200 bg-white p-4"
    >
      <i class="h-icon-all-pdf-file-o text-2xl text-brand-600" aria-hidden="true"></i>
      <div class="min-w-0 flex-1">
        <p class="truncate text-sm font-medium text-ink-900" :title="selectedFile.name">
          {{ selectedFile.name }}
        </p>
        <p class="mt-0.5 text-xs text-ink-500">{{ formatFileSize(selectedFile.size) }}</p>
      </div>
      <div class="flex shrink-0 items-center gap-2">
        <button type="button" class="btn-secondary px-3 py-1.5" @click="openPicker">
          重新选择
        </button>
        <button
          type="button"
          class="rounded-md px-2 py-1 text-xs font-medium text-ink-500 transition hover:bg-ink-100 hover:text-ink-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
          @click="removeFile"
        >
          移除
        </button>
      </div>
    </div>

    <button
      v-else
      type="button"
      class="flex w-full flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-10 text-center transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-2"
      :class="
        dragActive
          ? 'border-brand-400 bg-brand-50'
          : 'border-ink-300 bg-white hover:border-brand-300 hover:bg-brand-50/40'
      "
      @click="openPicker"
      @dragover.prevent="dragActive = true"
      @dragleave.prevent="dragActive = false"
      @drop.prevent="handleDrop"
    >
      <i class="h-icon-all-cloud-upload-o text-4xl text-brand-600" aria-hidden="true"></i>
      <span class="mt-3 text-sm font-semibold text-ink-900">选择或拖拽 PDF 文件</span>
      <span class="mt-1 text-xs text-ink-500">
        仅支持 PDF，单个文件不超过 {{ DOCUMENT_LIST_LIMIT.maxFileSizeLabel }}、{{
          DOCUMENT_LIST_LIMIT.maxPages
        }}
        页
      </span>
      <span class="btn-primary mt-4 px-4 py-2" aria-hidden="true">选择文件</span>
    </button>

    <input
      ref="fileInput"
      type="file"
      class="sr-only"
      accept=".pdf,application/pdf"
      aria-label="选择 PDF 文件"
      @change="handleInput"
    />

    <p
      v-if="errorText"
      class="rounded-lg border border-danger-200 bg-danger-50 px-3 py-2 text-sm text-danger-700"
      role="alert"
    >
      {{ errorText }}
    </p>

    <p
      v-if="!llmConfigured"
      class="rounded-lg border border-warning-200 bg-warning-50 px-3 py-2 text-xs leading-5 text-warning-800"
    >
      未配置 LLM，本次导入只能按内容指纹查重，无法识别相似文档。
    </p>

    <p class="rounded-lg border border-ink-200 bg-ink-50/70 px-3 py-2 text-xs leading-5 text-ink-500">
      导入时，文档内容会发送到你配置的 Embedding 服务进行向量化；相似文档检查只发送主标题、目录和摘要片段到
      LLM 服务。原始文件、文档信息和向量索引只保存在本机。
    </p>
  </div>
</template>
