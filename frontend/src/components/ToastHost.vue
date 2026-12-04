<script setup lang="ts">
/**
 * 全局提示浮层：渲染 Pinia toast 队列并支持手动关闭。
 */
import type { ToastType } from '@/stores/toast'
import { useToastStore } from '@/stores/toast'

const toast = useToastStore()

/** 提示统一使用白色浮层，仅用图标颜色区分语义，避免彩色底堆积 */
const toneClasses: Record<ToastType, string> = {
  success: 'border-ink-200 bg-white text-ink-800',
  error: 'border-danger-200 bg-white text-ink-800',
  info: 'border-ink-200 bg-white text-ink-800',
}

const iconClasses: Record<ToastType, string> = {
  success: 'h-icon-all-check-circle text-success-600',
  error: 'h-icon-all-warning-o text-danger-600',
  info: 'h-icon-all-info-cirlce-o text-brand-600',
}
</script>

<template>
  <div
    class="pointer-events-none fixed bottom-5 left-5 right-5 z-50 flex flex-col gap-2 sm:left-auto sm:w-full sm:max-w-sm"
    aria-live="polite"
  >
    <TransitionGroup name="toast">
      <div
        v-for="item in toast.items"
        :key="item.id"
        class="pointer-events-auto flex items-start gap-3 rounded-xl border px-4 py-3 text-sm shadow-raised"
        :class="toneClasses[item.type]"
        :role="item.type === 'error' ? 'alert' : 'status'"
      >
        <i
          class="mt-0.5 shrink-0 text-base"
          :class="iconClasses[item.type]"
          aria-hidden="true"
        ></i>
        <p class="flex-1 leading-5">{{ item.message }}</p>
        <button
          type="button"
          class="rounded px-1 text-xs opacity-60 transition hover:opacity-100 active:scale-95 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-current"
          @click="toast.remove(item.id)"
        >
          关闭
        </button>
      </div>
    </TransitionGroup>
  </div>
</template>

<style scoped>
.toast-enter-active,
.toast-leave-active {
  transition: all 0.2s ease;
}

.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateY(6px);
}
</style>
