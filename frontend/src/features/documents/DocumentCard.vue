<script setup lang="ts">
/**
 * 文档卡片：展示标题、上传时间、页数、字数与状态。
 *
 * 已完成卡片不可点击；处理中/待确认/失败卡片可点击打开导入弹窗。删除按钮
 * 与卡片主体为兄弟节点，避免嵌套交互控件。
 */

import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import type { Document } from '@/api/documents'
import DocumentStatusBadge from '@/features/documents/DocumentStatusBadge.vue'
import {
  formatCharacters,
  formatDateTime,
  formatNumber,
  formatPages,
  statusLabel,
} from '@/features/documents/format'

const props = withDefaults(
  defineProps<{
    /** 要展示的文档 */
    document: Document
    /** 定位后短暂高亮 */
    highlighted?: boolean
  }>(),
  { highlighted: false },
)

const emit = defineEmits<{
  /** 打开导入弹窗查看进度/确认/失败详情 */
  open: [document: Document]
  /** 请求删除文档 */
  delete: [document: Document]
}>()

const clickable = computed(() =>
  ['processing', 'pending_confirmation', 'failed'].includes(props.document.status),
)

const badgeLabel = computed(() => statusLabel(props.document))

/** 元信息：上传时间始终展示，页数在已知时展示，字数仅完成时展示 */
const metaParts = computed(() => {
  const parts = [`上传于 ${formatDateTime(props.document.created_at)}`]
  if (props.document.page_count != null) {
    parts.push(formatPages(props.document.page_count))
  }
  if (props.document.status === 'completed' && props.document.character_count != null) {
    parts.push(formatCharacters(props.document.character_count))
  }
  return parts
})

/** 处理中/入库的块级进度文案 */
const progressText = computed(() => {
  const document = props.document
  if (
    document.progress_done == null ||
    document.progress_total == null ||
    document.progress_total <= 0
  ) {
    return ''
  }
  const prefix = document.current_step === 'storing' ? '已写入' : '已处理'
  return `${prefix} ${formatNumber(document.progress_done)}/${formatNumber(
    document.progress_total,
  )} 块`
})

/** 待确认卡片的相似文档说明 */
const similarText = computed(() => {
  const similar = props.document.similar_documents
  if (!similar.length) return ''
  const first = similar[0]
  if (similar.length > 1) {
    return `发现相似文档《${first.name}》等 ${similar.length} 篇`
  }
  return `发现相似文档《${first.name}》`
})

const detailText = computed(() => {
  switch (props.document.status) {
    case 'processing':
      return progressText.value
    case 'pending_confirmation':
      return similarText.value
    case 'delete_failed':
      return '删除失败，请重试。'
    case 'deleting':
      return '正在清理原始文件与向量数据…'
    default:
      return ''
  }
})

function handleOpen(): void {
  if (!clickable.value) return
  emit('open', props.document)
}

function handleKeydown(event: KeyboardEvent): void {
  if (!clickable.value) return
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault()
    handleOpen()
  }
}

/** 标题元素；用于测量是否折行，决定图标垂直居中还是顶部对齐 */
const titleRef = ref<HTMLElement | null>(null)
/** 标题是否为两行 */
const titleMultiline = ref(false)
let titleObserver: ResizeObserver | null = null

/** 按实际渲染高度判断标题行数 */
function measureTitleLines(): void {
  const element = titleRef.value
  if (!element) return
  const computedStyle = getComputedStyle(element)
  const lineHeight = Number.parseFloat(computedStyle.lineHeight)
  const height = element.getBoundingClientRect().height
  const effectiveLineHeight = Number.isFinite(lineHeight) && lineHeight > 0 ? lineHeight : 24
  titleMultiline.value = height > effectiveLineHeight * 1.5
}

onMounted(async () => {
  await nextTick()
  measureTitleLines()
  // 卡片宽度随网格变化时重新判断是否折行
  if (titleRef.value && typeof ResizeObserver !== 'undefined') {
    titleObserver = new ResizeObserver(measureTitleLines)
    titleObserver.observe(titleRef.value)
  }
})

onBeforeUnmount(() => {
  titleObserver?.disconnect()
})

watch(
  () => props.document.name,
  async () => {
    await nextTick()
    measureTitleLines()
  },
)
</script>

<template>
  <div class="group relative h-full">
    <article
      class="flex h-full flex-col rounded-2xl border bg-white p-5 shadow-card transition-colors duration-500"
      :class="[
        highlighted ? 'border-brand-300 bg-brand-50 ring-2 ring-brand-400 ring-offset-2' : 'border-ink-200',
        clickable
          ? 'cursor-pointer hover:border-brand-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-2'
          : '',
      ]"
      :tabindex="clickable ? 0 : undefined"
      :role="clickable ? 'button' : undefined"
      @click="handleOpen"
      @keydown="handleKeydown"
    >
      <div class="grid grid-cols-[2.25rem_minmax(0,1fr)] gap-x-3">
        <div class="relative row-start-1" aria-hidden="true">
          <span
            class="absolute left-0 flex h-9 w-9 items-center justify-center rounded-lg border border-brand-100 bg-brand-50 text-brand-600"
            :class="titleMultiline ? 'top-0.5' : '-top-1.5'"
          >
            <i class="h-icon-all-pdf-file-o text-base"></i>
          </span>
        </div>

        <div class="row-start-1 flex min-h-12 items-start justify-between gap-2 pr-8">
          <h3
            ref="titleRef"
            class="line-clamp-2 min-w-0 flex-1 break-words text-base font-semibold leading-6 tracking-tight text-ink-900"
            :title="document.name"
          >
            {{ document.name }}
          </h3>
          <DocumentStatusBadge
            v-if="document.status !== 'completed'"
            class="mt-0.5 shrink-0"
            :status="document.status"
            :label="badgeLabel"
          />
        </div>

        <p
          v-if="detailText"
          class="col-start-2 row-start-2 mt-2 line-clamp-2 text-[13px] leading-5 text-ink-500"
        >
          {{ detailText }}
        </p>
      </div>

      <div
        class="mt-auto flex flex-wrap items-center gap-x-2 gap-y-1 pt-4 text-[13px] leading-5 text-ink-500"
      >
        <template v-for="(part, index) in metaParts" :key="part">
          <span v-if="index > 0" class="h-1 w-1 rounded-full bg-ink-300" aria-hidden="true"></span>
          <span class="tabular-nums">{{ part }}</span>
        </template>
      </div>
    </article>

    <button
      type="button"
      class="absolute right-3 top-3 inline-flex h-8 w-8 items-center justify-center rounded-lg text-ink-400 opacity-0 transition hover:bg-danger-50 hover:text-danger-600 focus-visible:opacity-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-danger-400 group-hover:opacity-100 group-focus-within:opacity-100 disabled:cursor-not-allowed disabled:opacity-40 max-sm:opacity-100"
      :aria-label="`删除文档《${document.name}》`"
      :disabled="document.status === 'deleting'"
      @click.stop="emit('delete', document)"
    >
      <i class="h-icon-all-delete-o text-base" aria-hidden="true"></i>
    </button>
  </div>
</template>
