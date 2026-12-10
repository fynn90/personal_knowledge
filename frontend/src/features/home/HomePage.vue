<script setup lang="ts">
/**
 * 首页：真实文档列表、名称搜索、导入弹窗、日志定位、删除与后台状态提示。
 *
 * 顶部栏、服务状态与配置提醒沿用 v2/v3；本版本移除示例数据。
 */

import { computed, nextTick, onUnmounted, ref } from 'vue'

import type { Document } from '@/api/documents'
import { useDocumentsQuery } from '@/composables/useDocuments'
import { useHealth } from '@/composables/useHealth'
import { getConfigurationState, useSettingsQuery } from '@/composables/useSettings'
import DeleteDocumentDialog from '@/features/documents/DeleteDocumentDialog.vue'
import DocumentList from '@/features/documents/DocumentList.vue'
import { useImportNotifications } from '@/features/documents/useImportNotifications'
import ImportDialog from '@/features/import/ImportDialog.vue'
import { getHomeReminder } from '@/features/home/reminder'
import SettingsDialog from '@/features/settings/SettingsDialog.vue'
import { useToastStore } from '@/stores/toast'

type DialogName = 'import' | 'config' | 'delete'

const toast = useToastStore()
const activeDialog = ref<DialogName | null>(null)
const importInitialId = ref<string | null>(null)
const deleteTarget = ref<Document | null>(null)
const searchTerm = ref('')
const highlightedId = ref<string | null>(null)
const liveMessage = ref('')
let highlightTimer: number | undefined

const {
  data: documentsData,
  isPending: documentsPending,
  isError: documentsIsError,
  isRefetchError: documentsIsRefetchError,
  refetch: refetchDocuments,
} = useDocumentsQuery()

const documents = computed<Document[]>(() => documentsData.value?.items ?? [])

const {
  data: settings,
  isPending: settingsPending,
  isFetching: settingsFetching,
  isError: settingsIsError,
  isRefetchError: settingsIsRefetchError,
  refetch: refetchSettings,
} = useSettingsQuery()

const { data: health, isPending: healthPending, isError: healthError } = useHealth()

const hasSettingsError = computed(
  () => settingsIsError.value || settingsIsRefetchError.value,
)

const configuration = computed(() => getConfigurationState(settings.value))
const configured = computed(() => configuration.value?.allConfigured ?? false)
const firstUnconfiguredService = computed(
  () => configuration.value?.firstUnconfigured ?? undefined,
)
const reminder = computed(() => getHomeReminder(configuration.value))
const showReminder = computed(
  () =>
    !settingsPending.value &&
    !hasSettingsError.value &&
    configuration.value !== null &&
    !configured.value,
)

const activeDocument = computed<Document | null>(
  () =>
    documents.value.find(
      (document) =>
        document.status === 'processing' ||
        document.status === 'pending_confirmation',
    ) ?? null,
)

const importDialogOpen = computed(() => activeDialog.value === 'import')

useImportNotifications(documents, importDialogOpen)

const serviceState = computed<'checking' | 'online' | 'offline' | 'degraded'>(() => {
  if (healthPending.value) return 'checking'
  if (healthError.value) return 'offline'
  return health.value?.status === 'ok' ? 'online' : 'degraded'
})

const serviceLabel = computed(() => {
  switch (serviceState.value) {
    case 'online':
      return '本地服务正常'
    case 'offline':
      return '本地服务离线'
    case 'degraded':
      return '本地服务异常'
    default:
      return '正在检查本地服务'
  }
})

const serviceDotClass = computed(() => {
  if (serviceState.value === 'checking') return 'bg-ink-400 animate-pulse'
  return serviceState.value === 'online'
    ? 'bg-success-600 shadow-[0_0_0_3px_rgb(15_118_110/0.14)]'
    : 'bg-danger-600 shadow-[0_0_0_3px_rgb(180_35_24/0.12)]'
})

onUnmounted(() => {
  if (highlightTimer !== undefined) window.clearTimeout(highlightTimer)
})

function openDialog(name: DialogName): void {
  activeDialog.value = name
}

function openImport(): void {
  importInitialId.value = activeDocument.value?.id ?? null
  activeDialog.value = 'import'
}

function openDocument(document: Document): void {
  importInitialId.value = document.id
  activeDialog.value = 'import'
}

function requestDelete(document: Document): void {
  deleteTarget.value = document
  activeDialog.value = 'delete'
}

function closeDialog(): void {
  activeDialog.value = null
  deleteTarget.value = null
  importInitialId.value = null
}

function openConfigurationFromImport(): void {
  importInitialId.value = null
  activeDialog.value = 'config'
}

function findDocumentElement(documentId: string): HTMLElement | null {
  const elements = Array.from(
    window.document.querySelectorAll<HTMLElement>('[data-document-id]'),
  )
  return elements.find((element) => element.dataset.documentId === documentId) ?? null
}

function prefersReducedMotion(): boolean {
  return (
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  )
}

async function locateDocument(documentId: string, announcement?: string): Promise<void> {
  searchTerm.value = ''
  await nextTick()
  let element = findDocumentElement(documentId)
  if (!element) {
    await refetchDocuments()
    await nextTick()
    element = findDocumentElement(documentId)
  }
  if (!element) {
    toast.push('info', '文档已不存在')
    return
  }
  const target = documents.value.find((document) => document.id === documentId)
  element.scrollIntoView({
    behavior: prefersReducedMotion() ? 'auto' : 'smooth',
    block: 'center',
  })
  element.focus()
  highlightedId.value = documentId
  liveMessage.value = announcement ?? `已定位到《${target?.name ?? '文档'}》`
  if (highlightTimer !== undefined) window.clearTimeout(highlightTimer)
  highlightTimer = window.setTimeout(() => {
    highlightedId.value = null
  }, 2000)
}

function handleImportLocate(documentId: string): void {
  activeDialog.value = null
  importInitialId.value = null
  void nextTick(() => locateDocument(documentId))
}

function handleConfirmed(document: Document): void {
  activeDialog.value = null
  importInitialId.value = null
  void nextTick(() =>
    locateDocument(document.id, `已确认并定位到《${document.name}》`),
  )
}

function handleDeleted(): void {
  activeDialog.value = null
  deleteTarget.value = null
  toast.push('success', '文档已删除')
  liveMessage.value = '文档已删除'
  void refetchDocuments()
  void nextTick(() => {
    window.document.getElementById('documents-heading')?.focus()
  })
}
</script>

<template>
  <div class="min-h-screen text-ink-900">
    <header
      class="sticky top-0 z-30 border-b border-ink-200/80 bg-white/80 backdrop-blur-xl"
    >
      <div
        class="mx-auto flex h-16 max-w-7xl items-center justify-between gap-3 px-4 sm:px-6 lg:px-8"
      >
        <div class="flex min-w-0 items-center gap-2 sm:gap-3">
          <div
            class="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-linear-to-br from-brand-700 to-brand-900 text-sm font-bold tracking-tight text-white shadow-[0_1px_2px_rgb(18_42_49/0.2),0_8px_16px_-10px_rgb(15_110_130/0.7)] sm:h-9 sm:w-9"
            aria-hidden="true"
          >
            KA
          </div>
          <p class="whitespace-nowrap text-sm font-semibold tracking-tight text-ink-900 sm:text-base">
            KLG-Agent
          </p>

          <div
            class="ml-1 flex items-center gap-1.5 text-xs text-ink-500"
            role="status"
            aria-live="polite"
            :title="serviceLabel"
          >
            <span
              class="h-2 w-2 shrink-0 rounded-full"
              :class="serviceDotClass"
              aria-hidden="true"
            ></span>
            <span class="hidden sm:inline" aria-hidden="true">{{ serviceLabel }}</span>
            <span class="sr-only">{{ serviceLabel }}</span>
          </div>
        </div>

        <div class="flex shrink-0 items-center gap-1.5 sm:gap-2">
          <button type="button" class="btn-primary px-3 sm:px-4" @click="openImport">
            <i class="h-icon-all-upload-o text-base" aria-hidden="true"></i>
            导入
          </button>
          <button
            type="button"
            class="btn-secondary px-3 sm:px-4"
            @click="openDialog('config')"
          >
            <i class="h-icon-all-setting-o text-base" aria-hidden="true"></i>
            配置
          </button>
        </div>
      </div>
    </header>

    <main class="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <div class="space-y-6">
        <section
          v-if="hasSettingsError"
          class="rounded-2xl border border-danger-200 bg-danger-50 px-5 py-4 text-sm text-danger-700"
          role="alert"
        >
          <div class="flex flex-wrap items-start justify-between gap-3">
            <div class="flex items-start gap-3">
              <i
                class="h-icon-all-warning-o mt-0.5 text-lg text-danger-600"
                aria-hidden="true"
              ></i>
              <div>
                <p class="font-semibold">无法读取配置状态</p>
                <p class="mt-1 leading-6">请确认本地服务已启动，然后重试。</p>
              </div>
            </div>
            <button
              type="button"
              class="btn-secondary"
              :disabled="settingsFetching"
              @click="refetchSettings()"
            >
              <i class="h-icon-all-refresh-o" aria-hidden="true"></i>
              {{ settingsFetching ? '重试中…' : '重试' }}
            </button>
          </div>
        </section>

        <section
          v-else-if="showReminder && reminder"
          class="rounded-2xl border border-warning-200 bg-warning-50 px-5 py-4 text-sm text-warning-800"
        >
          <div class="flex flex-wrap items-start justify-between gap-3">
            <div class="flex items-start gap-3">
              <i
                class="h-icon-all-warning-o mt-0.5 text-lg text-warning-700"
                aria-hidden="true"
              ></i>
              <div>
                <p class="font-semibold">{{ reminder.title }}</p>
                <p class="mt-1 leading-6">{{ reminder.body }}</p>
              </div>
            </div>
            <button type="button" class="btn-secondary" @click="openDialog('config')">
              去配置
            </button>
          </div>
        </section>

        <DocumentList
          v-model:search-term="searchTerm"
          :documents="documents"
          :loading="documentsPending"
          :error="documentsIsError || documentsIsRefetchError"
          :highlighted-id="highlightedId"
          @retry="refetchDocuments"
          @import="openImport"
          @open="openDocument"
          @delete="requestDelete"
        />

        <p class="sr-only" aria-live="polite">{{ liveMessage }}</p>
      </div>
    </main>

    <ImportDialog
      v-if="activeDialog === 'import'"
      :initial-document-id="importInitialId"
      @close="closeDialog"
      @locate="handleImportLocate"
      @configure="openConfigurationFromImport"
      @confirmed="handleConfirmed"
    />

    <DeleteDocumentDialog
      v-if="activeDialog === 'delete' && deleteTarget"
      :document="deleteTarget"
      @close="closeDialog"
      @deleted="handleDeleted"
    />

    <SettingsDialog
      v-if="activeDialog === 'config'"
      :config-path="health?.config_path"
      :initial-section="firstUnconfiguredService"
      :has-active-import="Boolean(activeDocument)"
      @close="closeDialog"
    />
  </div>
</template>
