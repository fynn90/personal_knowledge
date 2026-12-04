<script setup lang="ts">
/**
 * 表单字段容器：统一标签、提示与错误样式。
 */
defineProps<{
  label: string
  hint?: string
  error?: string
  forId?: string
}>()
</script>

<template>
  <div class="space-y-1.5">
    <label
      class="flex items-center justify-between text-sm font-medium text-slate-700"
      :for="forId"
    >
      <span>{{ label }}</span>
      <span v-if="error" class="text-xs font-normal text-rose-600">{{ error }}</span>
    </label>
    <slot />
    <p v-if="hint" class="text-xs leading-5 text-slate-400">{{ hint }}</p>
  </div>
</template>
