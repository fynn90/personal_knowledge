<script setup lang="ts">
/**
 * 首页：顶部栏、配置提醒、示例文档卡片与导入/配置弹窗入口。
 *
 * 本版本文档数据为前端示例数据，不调用文档接口；基础配置状态基于
 * GET /settings 计算，配置保存后通过 Query 缓存立即更新。
 */

import { computed, ref } from 'vue'

import DocumentCard from '@/components/DocumentCard.vue'
import { useHealth } from '@/composables/useHealth'
import { getConfigurationState, useSettingsQuery } from '@/composables/useSettings'
import ImportDialog from '@/features/home/ImportDialog.vue'
import { getHomeReminder } from '@/features/home/reminder'
import { sampleDocuments } from '@/features/home/sampleDocuments'
import SettingsDialog from '@/features/settings/SettingsDialog.vue'

type DialogName = 'import' | 'config'

const activeDialog = ref<DialogName | null>(null)
const documents = sampleDocuments

const {
  data: settings,
  isPending: settingsPending,
  isFetching: settingsFetching,
  isError: settingsIsError,
  isRefetchError: settingsIsRefetchError,
  refetch: refetchSettings,
} = useSettingsQuery()

const { data: health, isPending: healthPending, isError: healthError } = useHealth()

/** 首次读取失败与后台刷新失败都视为配置读取失败 */
const hasSettingsError = computed(
  () => settingsIsError.value || settingsIsRefetchError.value,
)

/** 统一计算每个模型服务的完整性、缺失字段与缺失服务 */
const configuration = computed(() => getConfigurationState(settings.value))

/** 两组服务都满足 Base URL、模型名称和 API Key 才算已配置 */
const configured = computed(() => configuration.value?.allConfigured ?? false)

/** 打开配置弹窗时定位到第一个未配置分组 */
const firstUnconfiguredService = computed(
  () => configuration.value?.firstUnconfigured ?? undefined,
)

/** 首页差异化提醒文案 */
const reminder = computed(() => getHomeReminder(configuration.value))

/** 配置加载中不显示提醒，避免闪烁 */
const showReminder = computed(
  () =>
    !settingsPending.value &&
    !hasSettingsError.value &&
    configuration.value !== null &&
    !configured.value,
)

/** 顶部栏服务状态 */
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

/** 打开指定弹窗；同一时间只允许一个 */
function openDialog(name: DialogName) {
  activeDialog.value = name
}

/** 关闭当前弹窗 */
function closeDialog() {
  activeDialog.value = null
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
          <button
            type="button"
            class="btn-primary px-3 sm:px-4"
            @click="openDialog('import')"
          >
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

        <section aria-labelledby="documents-heading">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <h1
              id="documents-heading"
              class="text-2xl font-semibold tracking-tight text-ink-900"
            >
              文档
            </h1>
            <span
              v-if="documents.length"
              class="inline-flex items-center gap-1.5 rounded-full border border-brand-100 bg-brand-50 px-3 py-1 text-xs font-medium text-brand-700"
            >
              <i class="h-icon-all-info-cirlce-o" aria-hidden="true"></i>
              示例数据
            </span>
          </div>

          <p v-if="documents.length" class="mt-2 text-sm text-ink-500">
            当前展示示例文档，文档导入功能上线后将展示真实数据。
          </p>

          <ul v-if="documents.length" class="mt-5 grid gap-5 md:grid-cols-2 lg:grid-cols-3">
            <li v-for="item in documents" :key="item.title">
              <DocumentCard :document="item" />
            </li>
          </ul>

          <div
            v-else
            class="mt-8 rounded-2xl border border-dashed border-ink-300 bg-white/70 px-6 py-14 text-center"
          >
            <i
              class="h-icon-all-a-emptypage_color text-5xl text-brand-600"
              aria-hidden="true"
            ></i>
            <h2 class="mt-4 text-base font-semibold tracking-tight text-ink-900">还没有文档</h2>
            <p class="mx-auto mt-2 max-w-md text-sm leading-6 text-ink-500">
              导入第一份文档，开始构建你的个人知识库。
            </p>
            <button type="button" class="btn-primary mt-5" @click="openDialog('import')">
              <i class="h-icon-all-upload-o" aria-hidden="true"></i>
              导入文档
            </button>
          </div>
        </section>
      </div>
    </main>

    <ImportDialog v-if="activeDialog === 'import'" @close="closeDialog" />
    <SettingsDialog
      v-if="activeDialog === 'config'"
      :config-path="health?.config_path"
      :initial-section="firstUnconfiguredService"
      @close="closeDialog"
    />
  </div>
</template>
