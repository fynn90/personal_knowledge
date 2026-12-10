<script setup lang="ts">
/**
 * 导入弹窗容器：配置门控、文件选择、上传进度、处理进度、相似确认、成功确认、
 * 失败与重复提示在同一弹窗内切换。
 */

import { useQueryClient } from '@tanstack/vue-query'
import { computed, nextTick, ref, watch } from 'vue'

import { ApiError } from '@/api/client'
import {
  deleteDocument,
  uploadDocument,
  type Document,
  type DocumentRef,
} from '@/api/documents'
import BaseDialog from '@/components/BaseDialog.vue'
import { useDialogClose } from '@/composables/useDialogClose'
import {
  invalidateDocuments,
  setDocumentCache,
  useCancelDocumentMutation,
  useConfirmDocumentMutation,
  useDecideSimilarityMutation,
  useDocumentQuery,
  useRetryDocumentMutation,
} from '@/composables/useDocuments'
import { useHealth } from '@/composables/useHealth'
import { getConfigurationState, useSettingsQuery } from '@/composables/useSettings'
import {
  DOCUMENT_LIST_LIMIT,
  formatFileSize,
} from '@/features/documents/format'
import ImportBlockedStep from '@/features/import/ImportBlockedStep.vue'
import ImportDuplicateStep from '@/features/import/ImportDuplicateStep.vue'
import ImportFailureStep from '@/features/import/ImportFailureStep.vue'
import ImportProgressStep from '@/features/import/ImportProgressStep.vue'
import ImportSelectStep from '@/features/import/ImportSelectStep.vue'
import ImportSimilarStep from '@/features/import/ImportSimilarStep.vue'
import ImportSuccessStep from '@/features/import/ImportSuccessStep.vue'
import { isConfigError } from '@/features/import/errors'
import { useToastStore } from '@/stores/toast'

const props = withDefaults(
  defineProps<{
    /** 打开弹窗时直接查看的现有任务 */
    initialDocumentId?: string | null
  }>(),
  { initialDocumentId: null },
)

const emit = defineEmits<{
  /** 关闭弹窗 */
  close: []
  /** 定位已有/新导入文档 */
  locate: [documentId: string]
  /** 打开配置弹窗 */
  configure: []
  /** 成功确认完成 */
  confirmed: [document: Document]
}>()

type ImportState =
  | 'select'
  | 'uploading'
  | 'detail-loading'
  | 'progress'
  | 'similar'
  | 'success'
  | 'failure'
  | 'duplicate'
  | 'blocked-loading'
  | 'blocked-error'
  | 'blocked-missing'

const { open, closing, closeWithAnimation } = useDialogClose(() => emit('close'))
const queryClient = useQueryClient()
const toast = useToastStore()

const {
  data: settings,
  isPending: settingsPending,
  isFetching: settingsFetching,
  isError: settingsIsError,
  isRefetchError: settingsIsRefetchError,
  refetch: refetchSettings,
} = useSettingsQuery()
const { isError: healthError } = useHealth()

const currentDocumentId = ref<string | null>(props.initialDocumentId ?? null)
const duplicateDocument = ref<DocumentRef | null>(null)
const selectedFile = ref<File | null>(null)
const uploading = ref(false)
const uploadProgress = ref<number | null>(null)
const uploadError = ref<string | null>(null)
const actionError = ref<string | null>(null)
const confirmingCancel = ref(false)
const confirmingDiscard = ref(false)
const backgroundToastShown = ref(false)
const nameDraft = ref('')
const nameError = ref<string | null>(null)
const draftInitializedId = ref<string | null>(null)
const continueButtonRef = ref<HTMLButtonElement | null>(null)
const nameInputContainer = ref<HTMLElement | null>(null)

let uploadController: AbortController | null = null

const detailQuery = useDocumentQuery(currentDocumentId)
const document = computed(() => detailQuery.data.value ?? null)

const cancelMutation = useCancelDocumentMutation()
const retryMutation = useRetryDocumentMutation()
const decideMutation = useDecideSimilarityMutation()
const confirmMutation = useConfirmDocumentMutation()

const configuration = computed(() => getConfigurationState(settings.value))
const embeddingConfigured = computed(
  () => configuration.value?.embedding.configured ?? false,
)
const llmConfigured = computed(() => configuration.value?.llm.configured ?? false)
const settingsFailed = computed(
  () => settingsIsError.value || settingsIsRefetchError.value,
)

const duplicateTarget = computed<DocumentRef | null>(
  () => duplicateDocument.value ?? document.value?.duplicate_of ?? null,
)

const state = computed<ImportState>(() => {
  if (uploading.value) return 'uploading'
  if (duplicateDocument.value) return 'duplicate'
  const current = document.value
  if (current) {
    switch (current.status) {
      case 'processing':
        return 'progress'
      case 'pending_confirmation':
        return 'similar'
      case 'completed':
        return 'success'
      case 'duplicate':
        return 'duplicate'
      default:
        return 'failure'
    }
  }
  if (currentDocumentId.value) {
    return detailQuery.isError.value ? 'blocked-error' : 'detail-loading'
  }
  if (settingsPending.value) return 'blocked-loading'
  if (settingsFailed.value) return 'blocked-error'
  if (healthError.value && !settings.value) return 'blocked-error'
  if (!embeddingConfigured.value) return 'blocked-missing'
  return 'select'
})

const dialogTitle = computed(() => {
  switch (state.value) {
    case 'uploading':
    case 'progress':
    case 'detail-loading':
      return '正在导入文档'
    case 'similar':
      return '发现相似文档'
    case 'success':
      return '导入成功'
    case 'failure':
      return '导入失败'
    case 'duplicate':
      return '该文档已导入过'
    case 'blocked-loading':
      return '导入文档'
    case 'blocked-error':
    case 'blocked-missing':
      return '无法导入文档'
    default:
      return '导入文档'
  }
})

const busy = computed(
  () =>
    cancelMutation.isPending.value ||
    retryMutation.isPending.value ||
    decideMutation.isPending.value ||
    confirmMutation.isPending.value,
)

const nameDirty = computed(
  () => Boolean(document.value) && nameDraft.value.trim() !== document.value?.name,
)

const failedRetryable = computed(
  () => document.value?.status === 'failed' && document.value.retryable === true,
)
const failedConfigRelated = computed(() =>
  isConfigError(document.value?.error_code),
)

watch(
  document,
  (current) => {
    if (!current) return
    if (current.status === 'completed' && draftInitializedId.value !== current.id) {
      nameDraft.value = current.name
      draftInitializedId.value = current.id
      nameError.value = null
    }
    if (current.status !== 'processing') {
      confirmingCancel.value = false
    }
  },
  { immediate: true },
)

watch(
  () => detailQuery.error.value,
  (error) => {
    if (closing.value || state.value === 'duplicate') return
    if (error instanceof ApiError && error.status === 404) {
      toast.push('error', '任务状态已变化，请刷新后重试。')
      invalidateDocuments(queryClient)
      emit('close')
    }
  },
)

watch(state, () => {
  actionError.value = null
  confirmingCancel.value = false
  if (state.value !== 'success') confirmingDiscard.value = false
})

function focusContinueButton(): void {
  nextTick(() => continueButtonRef.value?.focus())
}

/** 关闭弹窗；按状态执行上传中止、后台提示或放弃修改确认 */
function requestClose(): void {
  if (closing.value || busy.value) return
  switch (state.value) {
    case 'uploading':
      uploadController?.abort()
      closeWithAnimation()
      return
    case 'success':
      if (nameDirty.value) {
        confirmingDiscard.value = true
        focusContinueButton()
        return
      }
      closeWithAnimation()
      return
    case 'progress':
      showBackgroundToast()
      closeWithAnimation()
      return
    case 'duplicate':
      void cleanupTransientDuplicate()
      closeWithAnimation()
      return
    default:
      closeWithAnimation()
  }
}

function showBackgroundToast(): void {
  if (backgroundToastShown.value) return
  backgroundToastShown.value = true
  toast.push('info', '导入将在后台继续，可在文档列表查看进度。')
}

function handleSelect(file: File): void {
  uploadError.value = null
  selectedFile.value = file
}

function handleClearFile(): void {
  selectedFile.value = null
  uploadError.value = null
}

async function startUpload(): Promise<void> {
  const file = selectedFile.value
  if (!file || uploading.value) return
  uploadError.value = null
  actionError.value = null
  uploading.value = true
  uploadProgress.value = 0
  const controller = new AbortController()
  uploadController = controller
  try {
    const created = await uploadDocument(file, {
      signal: controller.signal,
      onProgress: (percent) => {
        uploadProgress.value = percent
      },
    })
    setDocumentCache(queryClient, created)
    currentDocumentId.value = created.id
    invalidateDocuments(queryClient)
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') return
    handleUploadError(error)
  } finally {
    uploading.value = false
    uploadController = null
  }
}

function handleUploadError(error: unknown): void {
  if (!(error instanceof ApiError)) {
    uploadError.value = '上传失败，请检查本地服务后重试。'
    return
  }
  if (error.code === 'DUPLICATE_DOCUMENT') {
    duplicateDocument.value = (error.details.document as DocumentRef) ?? null
    invalidateDocuments(queryClient)
    return
  }
  if (error.code === 'ACTIVE_IMPORT_EXISTS') {
    const active = error.details.document as Document | undefined
    if (active) {
      setDocumentCache(queryClient, active)
      currentDocumentId.value = active.id
    }
    invalidateDocuments(queryClient)
    return
  }
  if (error.code === 'CONFIG_INCOMPLETE') {
    uploadError.value = error.message
    void refetchSettings()
    return
  }
  uploadError.value = error.message
}

function cancelUpload(): void {
  uploadController?.abort()
  closeWithAnimation()
}

function requestCancelImport(): void {
  if (confirmingCancel.value) {
    confirmingCancel.value = false
    return
  }
  confirmingCancel.value = true
  focusContinueButton()
}

async function confirmCancelImport(): Promise<void> {
  const id = document.value?.id
  if (!id) return
  actionError.value = null
  try {
    await cancelMutation.mutateAsync(id)
    closeWithAnimation()
  } catch (error) {
    actionError.value =
      error instanceof ApiError ? error.message : '取消导入失败，请重试。'
  }
}

async function continueSimilar(): Promise<void> {
  const id = document.value?.id
  if (!id) return
  actionError.value = null
  try {
    const updated = await decideMutation.mutateAsync({ id, action: 'continue' })
    if (updated) setDocumentCache(queryClient, updated)
  } catch (error) {
    actionError.value =
      error instanceof ApiError ? error.message : '操作失败，请刷新后重试。'
  }
}

async function cancelSimilar(): Promise<void> {
  const id = document.value?.id
  if (!id) return
  actionError.value = null
  try {
    await decideMutation.mutateAsync({ id, action: 'cancel' })
    closeWithAnimation()
  } catch (error) {
    actionError.value =
      error instanceof ApiError ? error.message : '取消导入失败，请重试。'
  }
}

async function retryImport(): Promise<void> {
  const id = document.value?.id
  if (!id) return
  actionError.value = null
  try {
    const updated = await retryMutation.mutateAsync(id)
    setDocumentCache(queryClient, updated)
  } catch (error) {
    actionError.value =
      error instanceof ApiError ? error.message : '重试失败，请稍后再试。'
  }
}

function validateName(): boolean {
  const name = nameDraft.value.trim()
  if (!name) {
    nameError.value = '文档名称不能为空'
    focusNameInput()
    return false
  }
  if (name.length > DOCUMENT_LIST_LIMIT.maxTitleLength) {
    nameError.value = `文档名称不能超过 ${DOCUMENT_LIST_LIMIT.maxTitleLength} 字`
    focusNameInput()
    return false
  }
  nameError.value = null
  return true
}

function focusNameInput(): void {
  nextTick(() => {
    const input = nameInputContainer.value?.querySelector('input')
    input?.focus()
  })
}

async function submitSuccess(continueImport: boolean): Promise<void> {
  const current = document.value
  if (!current || !validateName()) return
  const cleaned = nameDraft.value.trim()
  actionError.value = null
  try {
    // 即使名称未修改也调用确认接口，以写入 name_confirmed_at 并锁定一次性确认。
    const updated = await confirmMutation.mutateAsync({
      id: current.id,
      name: cleaned,
    })
    if (continueImport) {
      resetToSelect()
      return
    }
    emit('confirmed', updated)
    closeWithAnimation()
  } catch (error) {
    const message =
      error instanceof ApiError ? error.message : '保存文档名称失败，请重试。'
    nameError.value = message
    focusNameInput()
  }
}

function continueEditing(): void {
  confirmingDiscard.value = false
}

function discardNameChanges(): void {
  confirmingDiscard.value = false
  closeWithAnimation()
}

function resetToSelect(): void {
  selectedFile.value = null
  uploadError.value = null
  uploadProgress.value = null
  duplicateDocument.value = null
  currentDocumentId.value = null
  nameDraft.value = ''
  nameError.value = null
  draftInitializedId.value = null
  actionError.value = null
  confirmingCancel.value = false
  invalidateDocuments(queryClient)
}

function locateDuplicate(): void {
  const target = duplicateTarget.value
  if (!target) {
    closeWithAnimation()
    return
  }
  emit('locate', target.id)
  closeWithAnimation()
}

async function cleanupTransientDuplicate(): Promise<void> {
  const current = document.value
  if (!current || current.status !== 'duplicate') return
  try {
    await deleteDocument(current.id)
    invalidateDocuments(queryClient)
  } catch {
    // 瞬态记录清理失败不阻塞关闭，服务启动或超时后会兜底清理。
  }
}

async function retryBlocked(): Promise<void> {
  actionError.value = null
  await refetchSettings()
  if (currentDocumentId.value) {
    await detailQuery.refetch()
  }
}

function openConfiguration(): void {
  emit('configure')
}
</script>

<template>
  <BaseDialog
    :open="open"
    :title="dialogTitle"
    size="lg"
    :busy="busy"
    @close="requestClose"
  >
    <div ref="nameInputContainer" :key="state" class="step-panel">
      <ImportBlockedStep
        v-if="state === 'blocked-loading'"
        mode="loading"
      />
      <ImportBlockedStep v-else-if="state === 'blocked-error'" mode="error" />
      <ImportBlockedStep
        v-else-if="state === 'blocked-missing'"
        mode="missing"
      />

      <ImportSelectStep
        v-else-if="state === 'select' || state === 'uploading'"
        :selected-file="selectedFile"
        :uploading="uploading"
        :upload-progress="uploadProgress"
        :upload-error="uploadError"
        :llm-configured="llmConfigured"
        @select="handleSelect"
        @clear="handleClearFile"
      />

      <div v-else-if="state === 'detail-loading'" class="py-10 text-center">
        <i
          class="h-icon-all-loading-o inline-block animate-spin text-3xl text-brand-600 motion-reduce:animate-none"
          aria-hidden="true"
        ></i>
        <p class="mt-3 text-sm text-ink-500" role="status">正在读取任务状态…</p>
      </div>

      <ImportProgressStep
        v-else-if="state === 'progress' && document"
        :document="document"
      />
      <ImportSimilarStep
        v-else-if="state === 'similar' && document"
        :document="document"
      />
      <ImportSuccessStep
        v-else-if="state === 'success' && document"
        v-model="nameDraft"
        :document="document"
        :name-error="nameError"
      />
      <ImportFailureStep
        v-else-if="state === 'failure' && document"
        :document="document"
      />
      <template v-else-if="state === 'duplicate'">
        <ImportDuplicateStep v-if="duplicateTarget" :document="duplicateTarget" />
        <div v-else class="py-6 text-center text-sm text-ink-600">
          该文档已导入过，已有文档可能已被删除。
        </div>
      </template>
    </div>

    <template #footer>
      <div class="space-y-3">
        <p
          v-if="actionError"
          class="rounded-lg border border-danger-200 bg-danger-50 px-3 py-2 text-sm text-danger-700"
          role="alert"
        >
          {{ actionError }}
        </p>

        <div
          v-if="confirmingDiscard"
          class="flex flex-wrap items-center justify-between gap-3"
          role="alertdialog"
          aria-labelledby="discard-name-message"
        >
          <p id="discard-name-message" class="text-sm font-medium text-ink-700">
            有未保存的名称修改，确定放弃吗？
          </p>
          <div class="flex flex-wrap items-center gap-2">
            <button
              ref="continueButtonRef"
              type="button"
              class="btn-secondary"
              @click="continueEditing"
            >
              继续编辑
            </button>
            <button
              type="button"
              class="inline-flex items-center justify-center rounded-lg border border-danger-200 bg-white px-4 py-2 text-sm font-semibold text-danger-700 transition hover:bg-danger-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-danger-400"
              @click="discardNameChanges"
            >
              放弃修改
            </button>
          </div>
        </div>

        <div
          v-else-if="confirmingCancel"
          class="space-y-2"
          role="alertdialog"
          aria-labelledby="cancel-import-message"
        >
          <p id="cancel-import-message" class="text-sm font-medium text-ink-700">
            取消导入？取消后本次导入的临时数据会被清理，需要重新选择文件导入。
          </p>
          <div class="flex flex-wrap items-center justify-end gap-2">
            <button
              ref="continueButtonRef"
              type="button"
              class="btn-primary"
              @click="requestCancelImport"
            >
              继续导入
            </button>
            <button
              type="button"
              class="inline-flex items-center justify-center rounded-lg border border-danger-200 bg-white px-4 py-2 text-sm font-semibold text-danger-700 transition hover:bg-danger-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-danger-400 disabled:cursor-not-allowed disabled:opacity-60"
              :disabled="cancelMutation.isPending.value"
              @click="confirmCancelImport"
            >
              {{ cancelMutation.isPending.value ? '取消中…' : '确认取消' }}
            </button>
          </div>
        </div>

        <div v-else class="flex flex-wrap items-center justify-end gap-2">
          <template v-if="state === 'blocked-error'">
            <button type="button" class="btn-secondary" @click="retryBlocked">
              <i
                class="h-icon-all-refresh-o"
                :class="settingsFetching ? 'animate-spin' : ''"
                aria-hidden="true"
              ></i>
              重试
            </button>
            <button type="button" class="btn-primary" @click="closeWithAnimation">
              关闭
            </button>
          </template>

          <template v-else-if="state === 'blocked-missing'">
            <button type="button" class="btn-secondary" @click="openConfiguration">
              去配置
            </button>
            <button type="button" class="btn-primary" @click="closeWithAnimation">
              关闭
            </button>
          </template>

          <template v-else-if="state === 'blocked-loading'">
            <button type="button" class="btn-secondary" @click="closeWithAnimation">
              关闭
            </button>
          </template>

          <template v-else-if="state === 'select'">
            <button type="button" class="btn-secondary" @click="closeWithAnimation">
              取消
            </button>
            <button
              type="button"
              class="btn-primary"
              :disabled="!selectedFile"
              @click="startUpload"
            >
              <i class="h-icon-all-upload-o" aria-hidden="true"></i>
              开始导入
            </button>
          </template>

          <template v-else-if="state === 'uploading'">
            <button type="button" class="btn-secondary" @click="cancelUpload">
              取消上传
            </button>
          </template>

          <template v-else-if="state === 'detail-loading'">
            <button type="button" class="btn-secondary" @click="closeWithAnimation">
              关闭
            </button>
          </template>

          <template v-else-if="state === 'progress'">
            <span class="mr-auto text-xs text-ink-500 tabular-nums">
              {{ document ? formatFileSize(document.file_size) : '' }}
            </span>
            <button type="button" class="btn-secondary" @click="requestCancelImport">
              取消导入
            </button>
          </template>

          <template v-else-if="state === 'similar'">
            <button
              type="button"
              class="btn-primary"
              :disabled="decideMutation.isPending.value"
              @click="cancelSimilar"
            >
              取消导入
            </button>
            <button
              type="button"
              class="btn-secondary"
              :disabled="decideMutation.isPending.value"
              @click="continueSimilar"
            >
              仍然导入
            </button>
          </template>

          <template v-else-if="state === 'success'">
            <button
              type="button"
              class="btn-secondary"
              :disabled="confirmMutation.isPending.value"
              @click="submitSuccess(true)"
            >
              继续导入
            </button>
            <button
              type="button"
              class="btn-primary"
              :disabled="confirmMutation.isPending.value"
              @click="submitSuccess(false)"
            >
              <i
                v-if="confirmMutation.isPending.value"
                class="h-icon-all-loading-o animate-spin"
                aria-hidden="true"
              ></i>
              {{ confirmMutation.isPending.value ? '保存中…' : '确认' }}
            </button>
          </template>

          <template v-else-if="state === 'failure'">
            <button type="button" class="btn-secondary" @click="closeWithAnimation">
              关闭
            </button>
            <button
              v-if="failedConfigRelated"
              type="button"
              class="btn-secondary"
              @click="openConfiguration"
            >
              去配置
            </button>
            <button
              v-if="failedRetryable"
              type="button"
              class="btn-primary"
              :disabled="retryMutation.isPending.value"
              @click="retryImport"
            >
              <i
                v-if="retryMutation.isPending.value"
                class="h-icon-all-loading-o animate-spin"
                aria-hidden="true"
              ></i>
              {{ retryMutation.isPending.value ? '重试中…' : '重试导入' }}
            </button>
            <button
              v-else
              type="button"
              class="btn-primary"
              @click="resetToSelect"
            >
              重新选择文件
            </button>
          </template>

          <template v-else-if="state === 'duplicate'">
            <button type="button" class="btn-secondary" @click="requestClose">
              关闭
            </button>
            <button type="button" class="btn-primary" @click="locateDuplicate">
              查看已有文档
            </button>
          </template>
        </div>
      </div>
    </template>
  </BaseDialog>
</template>
