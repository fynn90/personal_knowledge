/**
 * 弹窗退场动画控制：先关闭 open 状态，等动画结束后再通知父组件卸载。
 *
 * 与 `main.css` 中 dialog-content 的出场动画时长保持一致；父组件保持挂载
 * 期间 Reka UI 会保留关闭中的 DOM，从而让退出动画可见。
 */

import { onBeforeUnmount, ref } from 'vue'

/** 略大于 CSS 退出动画 140ms，留出首帧调度余量，确保动画完成后卸载 */
const DIALOG_CLOSE_ANIMATION_MS = 200

/**
 * 创建弹窗关闭控制器。
 *
 * @param onClosed 动画结束后的回调，通常用于向父组件发出 close 事件
 * @returns open 受控状态、closing 标记与带退场动画的关闭方法
 */
export function useDialogClose(onClosed: () => void) {
  const open = ref(true)
  const closing = ref(false)
  let closeTimer: number | undefined

  /** 播放退出动画，动画结束后通知父组件 */
  function closeWithAnimation() {
    if (closing.value) return
    closing.value = true
    open.value = false
    closeTimer = window.setTimeout(onClosed, DIALOG_CLOSE_ANIMATION_MS)
  }

  onBeforeUnmount(() => {
    if (closeTimer !== undefined) {
      window.clearTimeout(closeTimer)
    }
  })

  return { open, closing, closeWithAnimation }
}
