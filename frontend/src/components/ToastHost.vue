<script setup lang="ts">
/**
 * 全局提示浮层：渲染 Pinia toast 队列并支持手动关闭。
 */
import type { ToastType } from '@/stores/toast'
import { useToastStore } from '@/stores/toast'

const toast = useToastStore()

const toneClasses: Record<ToastType, string> = {
  success: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  error: 'border-rose-200 bg-rose-50 text-rose-800',
  info: 'border-slate-200 bg-white text-slate-700',
}
</script>

<template>
  <div class="pointer-events-none fixed bottom-5 right-5 z-50 flex w-full max-w-sm flex-col gap-2">
    <TransitionGroup name="toast">
      <div
        v-for="item in toast.items"
        :key="item.id"
        class="pointer-events-auto flex items-start gap-3 rounded-xl border px-4 py-3 text-sm shadow-lg"
        :class="toneClasses[item.type]"
      >
        <span
          class="mt-0.5 h-2 w-2 shrink-0 rounded-full"
          :class="item.type === 'success' ? 'bg-emerald-500' : item.type === 'error' ? 'bg-rose-500' : 'bg-slate-400'"
        ></span>
        <p class="flex-1 leading-5">{{ item.message }}</p>
        <button
          type="button"
          class="text-xs opacity-60 transition hover:opacity-100"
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
