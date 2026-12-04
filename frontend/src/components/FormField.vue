<script setup lang="ts">
/**
 * 表单字段容器：统一标签、提示、错误样式与可访问性关联。
 *
 * 通过默认插槽向输入控件暴露 invalid / described 两个属性，
 * 便于设置 aria-invalid 与 aria-describedby。
 */

import { computed } from 'vue'

const props = defineProps<{
  /** 字段标签 */
  label: string
  /** 字段下方的辅助说明 */
  hint?: string
  /** 字段错误信息；存在时显示在标签右侧 */
  error?: string
  /** 输入控件 id，用于生成提示/错误元素的 id */
  forId?: string
}>()

/** 错误文本元素 id */
const errorId = computed(() => (props.error && props.forId ? `${props.forId}-error` : undefined))

/** 提示文本元素 id */
const hintId = computed(() => (props.hint && props.forId ? `${props.forId}-hint` : undefined))

/** 输入控件应关联的描述元素 id 列表 */
const describedBy = computed(
  () => [errorId.value, hintId.value].filter(Boolean).join(' ') || undefined,
)
</script>

<template>
  <div class="space-y-1.5">
    <label
      class="flex items-center justify-between gap-2 text-sm font-medium text-ink-700"
      :for="forId"
    >
      <span>{{ label }}</span>
      <span v-if="error" :id="errorId" class="text-xs font-normal text-danger-700">{{ error }}</span>
    </label>
    <slot :invalid="Boolean(error)" :described="describedBy" />
    <p v-if="hint" :id="hintId" class="text-xs leading-5 text-ink-400">{{ hint }}</p>
  </div>
</template>
