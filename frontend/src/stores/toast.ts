/**
 * 轻量全局提示状态：保存、错误与信息提示。
 */

import { defineStore } from 'pinia'
import { ref } from 'vue'

export type ToastType = 'success' | 'error' | 'info'

export interface ToastItem {
  id: number
  type: ToastType
  message: string
}

export const useToastStore = defineStore('toast', () => {
  const items = ref<ToastItem[]>([])
  let nextId = 1

  function remove(id: number) {
    items.value = items.value.filter((item) => item.id !== id)
  }

  function push(type: ToastType, message: string, timeout = 3500) {
    const id = nextId++
    items.value.push({ id, type, message })
    window.setTimeout(() => remove(id), timeout)
  }

  return { items, push, remove }
})
