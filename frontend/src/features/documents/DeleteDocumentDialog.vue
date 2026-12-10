<script setup lang="ts">
/**
 * 删除文档确认弹窗：按状态展示删除范围，默认焦点在“取消”。
 */

import { computed, nextTick, ref } from 'vue'

import { ApiError } from '@/api/client'
import type { Document } from '@/api/documents'
import BaseDialog from '@/components/BaseDialog.vue'
import { useDialogClose } from '@/composables/useDialogClose'
import { useDeleteDocumentMutation } from '@/composables/useDocuments'

const props = defineProps<{
  /** 待删除文档 */
  document: Document
}>()

const emit = defineEmits<{
  /** 关闭弹窗 */
  close: []
  /** 删除成功 */
  deleted: [documentId: string]
}>()

const { open, closeWithAnimation } = useDialogClose(() => emit('close'))
const deleteMutation = useDeleteDocumentMutation()
const cancelButtonRef = ref<HTMLButtonElement | null>(null)
const errorMessage = ref<string | null>(null)

const deleting = computed(() => deleteMutation.isPending.value)

const description = computed(() => {
  const name = props.document.name
  switch (props.document.status) {
    case 'processing':
      return '该文档正在导入，删除将取消导入并移除已生成的数据。确定删除吗？'
    case 'pending_confirmation':
      return '该文档正在等待相似确认，删除将取消本次导入并移除临时数据。确定删除吗？'
    case 'failed':
      return `确定删除《${name}》的导入失败记录吗？删除后原始文件和处理数据将被移除。`
    case 'delete_failed':
      return `上次删除未完成，确定继续删除《${name}》吗？删除后无法恢复。`
    case 'deleting':
      return '文档正在删除，请稍候。'
    default:
      return `确定删除《${name}》吗？删除后将同时移除原始文件、文档信息和向量索引，且无法恢复。`
  }
})

function focusCancel(): void {
  nextTick(() => cancelButtonRef.value?.focus())
}

focusCancel()

function requestClose(): void {
  if (deleting.value) return
  closeWithAnimation()
}

async function confirmDelete(): Promise<void> {
  if (deleting.value) return
  errorMessage.value = null
  try {
    await deleteMutation.mutateAsync(props.document.id)
    emit('deleted', props.document.id)
    closeWithAnimation()
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      emit('deleted', props.document.id)
      closeWithAnimation()
      return
    }
    errorMessage.value =
      error instanceof ApiError ? error.message : '删除失败，请重试。'
  }
}
</script>

<template>
  <BaseDialog
    :open="open"
    title="删除文档"
    size="sm"
    :busy="deleting"
    @close="requestClose"
  >
    <div class="space-y-4">
      <div class="flex items-start gap-3">
        <span
          class="flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-danger-200 bg-danger-50 text-danger-600"
          aria-hidden="true"
        >
          <i class="h-icon-all-delete-o text-lg"></i>
        </span>
        <p class="text-sm leading-6 text-ink-700">{{ description }}</p>
      </div>

      <p
        v-if="errorMessage"
        class="rounded-lg border border-danger-200 bg-danger-50 px-3 py-2 text-sm text-danger-700"
        role="alert"
      >
        {{ errorMessage }}
      </p>
    </div>

    <template #footer>
      <div class="flex flex-wrap items-center justify-end gap-2">
        <button
          ref="cancelButtonRef"
          type="button"
          class="btn-secondary"
          data-autofocus
          :disabled="deleting"
          @click="requestClose"
        >
          取消
        </button>
        <button
          type="button"
          class="inline-flex items-center justify-center gap-2 rounded-lg border border-danger-600 bg-danger-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-danger-700 active:scale-[0.98] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-danger-400 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
          :disabled="deleting || document.status === 'deleting'"
          @click="confirmDelete"
        >
          <i v-if="deleting" class="h-icon-all-loading-o animate-spin" aria-hidden="true"></i>
          {{ deleting ? '删除中…' : '删除文档' }}
        </button>
      </div>
    </template>
  </BaseDialog>
</template>
