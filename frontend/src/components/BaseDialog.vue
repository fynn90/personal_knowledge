<script setup lang="ts">
/**
 * 通用对话框：基于 Reka UI Dialog 封装统一的视觉、可访问性与关闭行为。
 *
 * 能力：
 * - 焦点陷阱、滚动锁、Esc/遮罩关闭与对话框语义由 Reka UI 提供；
 * - 通过受控 open 把关闭请求交给父组件，便于拦截“未保存修改”确认；
 * - busy 状态下禁止任何关闭方式；
 * - 固定 header/footer，内容区独立滚动。
 */

import {
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogOverlay,
  DialogPortal,
  DialogRoot,
  DialogTitle,
} from 'reka-ui'
import { computed, onUnmounted } from 'vue'

const props = withDefaults(
  defineProps<{
    /** 对话框标题，同时作为读屏可识别的名称 */
    title: string
    /** 可选副标题，用于补充说明 */
    description?: string
    /** 对话框宽度：sm 为 max-w-md，lg 为 max-w-2xl，xl 为 max-w-4xl */
    size?: 'sm' | 'lg' | 'xl'
    /** 保存中：禁止 Esc、遮罩、关闭按钮退出 */
    busy?: boolean
    /** 受控打开状态；设为 false 时播放退出动画，由父组件在动画后卸载 */
    open?: boolean
  }>(),
  {
    description: undefined,
    size: 'sm',
    busy: false,
    open: true,
  },
)

const emit = defineEmits<{
  /** 请求关闭；由父组件决定是否真正卸载弹窗 */
  close: []
}>()

defineSlots<{
  /** 可滚动的主体内容 */
  default: () => unknown
  /** 固定在底部的操作区 */
  footer?: () => unknown
}>()

/** 打开弹窗前获得焦点的元素，用于关闭后归还焦点 */
const previouslyFocused =
  typeof document !== 'undefined' ? (document.activeElement as HTMLElement | null) : null

const sizeClass = computed(() => {
  if (props.size === 'xl') return 'max-w-4xl'
  if (props.size === 'lg') return 'max-w-2xl'
  return 'max-w-md'
})

/** 无描述时显式覆盖 aria-describedby，避免 Reka UI 输出缺失描述警告 */
const contentAttrs = computed(() =>
  props.description ? {} : { 'aria-describedby': undefined },
)

/**
 * 关闭后恢复焦点。
 * 若原触发元素已从文档移除（例如保存成功后“去配置”提醒消失），回退到 body。
 * 在 onUnmounted 阶段执行，确保晚于子组件 FocusScope 的卸载聚焦。
 */
function restoreFocus() {
  if (previouslyFocused?.isConnected) {
    previouslyFocused.focus()
    return
  }
  if (typeof document !== 'undefined') {
    document.body.focus()
  }
}

/**
 * 处理 Reka UI 的 open 状态变化。
 * 受控模式下不直接关闭，而是发出 close 请求，交给父组件拦截或卸载。
 */
function handleOpenChange(open: boolean) {
  if (open) return
  if (props.busy) return
  emit('close')
}

/** busy 时阻止 Esc 关闭 */
function handleEscapeKeyDown(event: KeyboardEvent) {
  if (props.busy) event.preventDefault()
}

/** busy 时阻止点击遮罩关闭 */
function handlePointerDownOutside(event: Event) {
  if (props.busy) event.preventDefault()
}

/**
 * 打开弹窗时优先聚焦带 data-autofocus 的元素（例如删除确认的“取消”）。
 * 未标记时保持 Reka UI 的默认聚焦行为。
 */
function handleOpenAutoFocus(event: Event) {
  const target = (event.target as HTMLElement | null)?.querySelector<HTMLElement>(
    '[data-autofocus]',
  )
  if (!target) return
  event.preventDefault()
  target.focus()
}

/** 阻止 Reka 默认的关闭后聚焦，统一由 restoreFocus 处理 */
function handleCloseAutoFocus(event: Event) {
  event.preventDefault()
  restoreFocus()
}

onUnmounted(restoreFocus)
</script>

<template>
  <DialogRoot :open="open" @update:open="handleOpenChange">
    <DialogPortal>
      <DialogOverlay
        class="dialog-overlay fixed inset-0 z-50 bg-ink-900/45 backdrop-blur-[3px]"
        aria-hidden="true"
      />

      <DialogContent
        v-bind="contentAttrs"
        class="dialog-content fixed left-1/2 top-1/2 z-50 flex max-h-[90vh] w-[calc(100%-2rem)] -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden rounded-2xl border border-ink-200 bg-white shadow-raised outline-none"
        :class="sizeClass"
        @escape-key-down="handleEscapeKeyDown"
        @pointer-down-outside="handlePointerDownOutside"
        @open-auto-focus="handleOpenAutoFocus"
        @close-auto-focus="handleCloseAutoFocus"
      >
        <header class="flex shrink-0 items-start justify-between gap-4 border-b border-ink-200 px-6 py-4">
          <div class="min-w-0">
            <DialogTitle class="text-lg font-semibold tracking-tight text-ink-900">
              {{ title }}
            </DialogTitle>
            <DialogDescription v-if="description" class="mt-1 text-sm leading-5 text-ink-500">
              {{ description }}
            </DialogDescription>
          </div>

          <DialogClose
            type="button"
            class="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-ink-400 transition hover:bg-ink-100 hover:text-ink-700 active:scale-95 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 disabled:cursor-not-allowed disabled:opacity-40"
            aria-label="关闭"
            :disabled="busy"
          >
            <i class="h-icon-all-close text-lg" aria-hidden="true"></i>
          </DialogClose>
        </header>

        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <slot />
        </div>

        <footer
          v-if="$slots.footer"
          class="shrink-0 border-t border-ink-200 bg-ink-50/80 px-6 py-4"
        >
          <slot name="footer" />
        </footer>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>
</template>
