<script setup lang="ts">
/**
 * 文档状态徽标：颜色与图标共同表达状态，已完成不显示徽标。
 */

import { computed } from 'vue'

import type { DocumentStatus } from '@/api/documents'

const props = defineProps<{
  /** 文档状态 */
  status: DocumentStatus
  /** 覆盖默认文案（例如“处理中 · 向量化”） */
  label?: string
}>()

interface BadgeStyle {
  text: string
  icon: string
  classes: string
  spinning: boolean
}

const styles: Partial<Record<DocumentStatus, BadgeStyle>> = {
  processing: {
    text: '处理中',
    icon: 'h-icon-all-loading-o',
    classes: 'border-brand-200 bg-brand-50 text-brand-700',
    spinning: true,
  },
  pending_confirmation: {
    text: '待确认',
    icon: 'h-icon-all-warning-o',
    classes: 'border-warning-200 bg-warning-50 text-warning-800',
    spinning: false,
  },
  failed: {
    text: '导入失败',
    icon: 'h-icon-all-close-circle',
    classes: 'border-danger-200 bg-danger-50 text-danger-700',
    spinning: false,
  },
  deleting: {
    text: '删除中',
    icon: 'h-icon-all-loading-o',
    classes: 'border-ink-200 bg-ink-100 text-ink-600',
    spinning: true,
  },
  delete_failed: {
    text: '删除失败',
    icon: 'h-icon-all-close-circle',
    classes: 'border-danger-200 bg-danger-50 text-danger-700',
    spinning: false,
  },
  duplicate: {
    text: '该文档已导入过',
    icon: 'h-icon-all-info-cirlce-o',
    classes: 'border-ink-200 bg-ink-100 text-ink-600',
    spinning: false,
  },
}

const style = computed(() => styles[props.status])
const text = computed(() => props.label || style.value?.text || '')
</script>

<template>
  <span
    v-if="style && text"
    class="inline-flex max-w-full items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium"
    :class="style.classes"
  >
    <i
      class="shrink-0 text-sm"
      :class="[style.icon, style.spinning ? 'animate-spin motion-reduce:animate-none' : '']"
      aria-hidden="true"
    ></i>
    <span class="truncate">{{ text }}</span>
  </span>
</template>
