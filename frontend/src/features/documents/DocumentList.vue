<script setup lang="ts">
/**
 * 文档列表：标题、数量、名称搜索、骨架/错误/空/无结果状态与卡片网格。
 */

import { computed } from 'vue'

import type { Document } from '@/api/documents'
import DocumentCard from '@/features/documents/DocumentCard.vue'

const props = withDefaults(
  defineProps<{
    /** 全部文档（未过滤） */
    documents: Document[]
    /** 首次加载中 */
    loading: boolean
    /** 列表加载失败 */
    error: boolean
    /** 当前搜索词 */
    searchTerm: string
    /** 定位后高亮的文档 ID */
    highlightedId?: string | null
  }>(),
  { highlightedId: null },
)

const emit = defineEmits<{
  /** 更新搜索词 */
  'update:searchTerm': [value: string]
  /** 重新加载列表 */
  retry: []
  /** 打开导入弹窗 */
  import: []
  /** 打开文档状态弹窗 */
  open: [document: Document]
  /** 请求删除文档 */
  delete: [document: Document]
}>()

const normalizedSearch = computed(() => props.searchTerm.trim().toLowerCase())

const filteredDocuments = computed(() => {
  if (!normalizedSearch.value) return props.documents
  return props.documents.filter((document) =>
    document.name.toLowerCase().includes(normalizedSearch.value),
  )
})

const hasDocuments = computed(() => props.documents.length > 0)
const searching = computed(() => normalizedSearch.value.length > 0)
// 首次加载失败时没有文档，搜索框自然不显示；已有列表的刷新失败保留搜索。
const showSearch = computed(() => !props.loading && hasDocuments.value)
const showSkeleton = computed(() => props.loading && !hasDocuments.value)
const showError = computed(() => props.error && !hasDocuments.value)
const showEmpty = computed(
  () => !props.loading && !props.error && !hasDocuments.value,
)
const showNoResults = computed(
  () => hasDocuments.value && searching.value && filteredDocuments.value.length === 0,
)

const countText = computed(() =>
  searching.value
    ? `找到 ${filteredDocuments.value.length} 篇`
    : `共 ${props.documents.length} 篇`,
)

function updateSearch(event: Event): void {
  emit('update:searchTerm', (event.target as HTMLInputElement).value)
}

function clearSearch(): void {
  emit('update:searchTerm', '')
}
</script>

<template>
  <section aria-labelledby="documents-heading" class="space-y-5">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div class="flex flex-wrap items-center gap-3">
        <h1
          id="documents-heading"
          tabindex="-1"
          class="text-2xl font-semibold tracking-tight text-ink-900 outline-none"
        >
          文档
        </h1>
        <span
          v-if="hasDocuments"
          class="inline-flex items-center rounded-full border border-brand-100 bg-brand-50 px-3 py-1 text-xs font-medium tabular-nums text-brand-700"
        >
          {{ countText }}
        </span>
      </div>

      <div v-if="showSearch" class="relative w-full sm:w-72">
        <i
          class="h-icon-all-search-o pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-base text-ink-400"
          aria-hidden="true"
        ></i>
        <input
          :value="searchTerm"
          type="search"
          class="input py-2 pl-9 pr-9"
          placeholder="搜索文档名称"
          aria-label="搜索文档名称"
          @input="updateSearch"
          @keydown.esc.prevent="clearSearch"
        />
        <button
          v-if="searchTerm"
          type="button"
          class="absolute right-2 top-1/2 inline-flex h-6 w-6 -translate-y-1/2 items-center justify-center rounded-md text-ink-400 transition hover:bg-ink-100 hover:text-ink-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
          aria-label="清除搜索"
          @click="clearSearch"
        >
          <i class="h-icon-all-close text-sm" aria-hidden="true"></i>
        </button>
      </div>
    </div>

    <p class="sr-only" aria-live="polite">
      {{ hasDocuments ? countText : '' }}
    </p>

    <ul
      v-if="showSkeleton"
      class="grid gap-5 md:grid-cols-2 lg:grid-cols-3"
      aria-label="正在加载文档"
    >
      <li
        v-for="index in 3"
        :key="index"
        class="h-48 animate-pulse rounded-2xl border border-ink-200 bg-white p-5 motion-reduce:animate-none"
      >
        <div class="h-9 w-9 rounded-lg bg-ink-100"></div>
        <div class="mt-4 h-4 w-3/4 rounded bg-ink-100"></div>
        <div class="mt-2 h-4 w-1/2 rounded bg-ink-100"></div>
        <div class="mt-8 h-3 w-2/3 rounded bg-ink-100"></div>
      </li>
    </ul>

    <div
      v-else-if="showError"
      class="rounded-2xl border border-danger-200 bg-danger-50 px-5 py-8 text-center"
      role="alert"
    >
      <i
        class="h-icon-all-warning-o text-3xl text-danger-600"
        aria-hidden="true"
      ></i>
      <h2 class="mt-3 text-base font-semibold text-danger-700">无法加载文档列表</h2>
      <p class="mt-1 text-sm leading-6 text-danger-700">
        请确认本地服务已启动，然后重试。
      </p>
      <button type="button" class="btn-secondary mt-4" @click="emit('retry')">
        <i class="h-icon-all-refresh-o" aria-hidden="true"></i>
        重试
      </button>
    </div>

    <div
      v-else-if="showEmpty"
      class="rounded-2xl border border-dashed border-ink-300 bg-white/70 px-6 py-14 text-center"
    >
      <i
        class="h-icon-all-a-emptypage_color text-5xl text-brand-600"
        aria-hidden="true"
      ></i>
      <h2 class="mt-4 text-base font-semibold tracking-tight text-ink-900">还没有文档</h2>
      <p class="mx-auto mt-2 max-w-md text-sm leading-6 text-ink-500">
        导入第一份 PDF 文档，开始构建你的个人知识库。
      </p>
      <button type="button" class="btn-primary mt-5" @click="emit('import')">
        <i class="h-icon-all-upload-o" aria-hidden="true"></i>
        导入文档
      </button>
    </div>

    <template v-else-if="hasDocuments">
      <div
        v-if="error"
        class="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-danger-200 bg-danger-50 px-4 py-2 text-sm text-danger-700"
        role="alert"
      >
        <span>列表刷新失败，当前展示上次加载的内容。</span>
        <button type="button" class="font-semibold underline" @click="emit('retry')">
          重试
        </button>
      </div>

      <div
        v-if="showNoResults"
        class="rounded-2xl border border-dashed border-ink-300 bg-white/70 px-6 py-14 text-center"
      >
        <i
          class="h-icon-all-file-searching-o text-5xl text-brand-600"
          aria-hidden="true"
        ></i>
        <h2 class="mt-4 text-base font-semibold tracking-tight text-ink-900">
          没有找到匹配的文档
        </h2>
        <p class="mx-auto mt-2 max-w-md text-sm leading-6 text-ink-500">
          试试其他关键词，或清除搜索后查看全部文档。
        </p>
        <button type="button" class="btn-secondary mt-5" @click="clearSearch">
          <i class="h-icon-all-close" aria-hidden="true"></i>
          清除搜索
        </button>
      </div>

      <ul v-else class="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
        <li
          v-for="document in filteredDocuments"
          :key="document.id"
          :data-document-id="document.id"
          tabindex="-1"
          class="outline-none"
        >
          <DocumentCard
            :document="document"
            :highlighted="document.id === highlightedId"
            @open="emit('open', $event)"
            @delete="emit('delete', $event)"
          />
        </li>
      </ul>
    </template>
  </section>
</template>
