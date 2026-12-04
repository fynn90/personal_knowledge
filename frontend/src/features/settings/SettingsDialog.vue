<script setup lang="ts">
/**
 * 基础配置弹窗：承载 SettingsForm，并处理底部操作、保存中锁定与未保存修改确认。
 *
 * 配置读取、校验与保存由 SettingsForm 负责；本组件只关心弹窗层交互。
 */

import { nextTick, ref } from 'vue'

import BaseDialog from '@/components/BaseDialog.vue'
import { useDialogClose } from '@/composables/useDialogClose'
import SettingsForm from '@/features/settings/SettingsForm.vue'

const props = withDefaults(
  defineProps<{
    /** 本地配置文件路径，仅用于底部辅助展示 */
    configPath?: string
  }>(),
  { configPath: '' },
)

const emit = defineEmits<{
  /** 请求关闭弹窗 */
  close: []
  /** 配置保存成功 */
  saved: []
}>()

const formRef = ref<InstanceType<typeof SettingsForm> | null>(null)
const cancelButtonRef = ref<HTMLButtonElement | null>(null)
const continueButtonRef = ref<HTMLButtonElement | null>(null)

const { open, closing, closeWithAnimation } = useDialogClose(() => emit('close'))

const dirty = ref(false)
const saving = ref(false)
const ready = ref(false)
const saveError = ref<string | null>(null)
const confirmingClose = ref(false)

/** 关闭确认区收起后，把焦点还给“取消”按钮 */
function focusCancel() {
  nextTick(() => cancelButtonRef.value?.focus())
}

/**
 * 处理所有关闭请求（取消、关闭按钮、Esc、遮罩）。
 * 保存中忽略；有未保存修改时先显示二次确认。
 */
function requestClose() {
  if (saving.value || closing.value) return

  if (confirmingClose.value) {
    confirmingClose.value = false
    focusCancel()
    return
  }

  if (dirty.value) {
    confirmingClose.value = true
    nextTick(() => continueButtonRef.value?.focus())
    return
  }

  closeWithAnimation()
}

/** “继续编辑”：收起确认区并回到表单 */
function continueEditing() {
  confirmingClose.value = false
  focusCancel()
}

/** “放弃修改”：关闭弹窗并丢弃未保存内容 */
function discardChanges() {
  closeWithAnimation()
}

/** 表单保存成功：通知父组件并播放退场动画 */
function handleSaved() {
  emit('saved')
  closeWithAnimation()
}

/** 同步表单未保存状态；表单变干净时收起关闭确认 */
function handleDirtyChange(value: boolean) {
  dirty.value = value
  if (!value) confirmingClose.value = false
}

/** 同步保存中状态，用于锁定弹窗关闭 */
function handleSavingChange(value: boolean) {
  saving.value = value
}

/** 同步表单是否可保存 */
function handleReadyChange(value: boolean) {
  ready.value = value
}

/** 同步保存失败信息到 footer */
function handleSaveError(message: string | null) {
  saveError.value = message
}
</script>

<template>
  <BaseDialog
    :open="open"
    title="配置基础信息"
    description="配置 Embedding 与 LLM 模型服务；保存后用于文档索引与知识库问答。"
    size="lg"
    :busy="saving"
    @close="requestClose"
  >
    <SettingsForm
      ref="formRef"
      @saved="handleSaved"
      @dirty-change="handleDirtyChange"
      @saving-change="handleSavingChange"
      @ready-change="handleReadyChange"
      @save-error="handleSaveError"
    />

    <template #footer>
      <div class="space-y-3">
        <p
          v-if="saveError && !confirmingClose"
          class="rounded-lg border border-danger-200 bg-danger-50 px-3 py-2 text-sm text-danger-700"
          role="alert"
        >
          {{ saveError }}
        </p>

        <div
          v-if="confirmingClose"
          class="flex flex-wrap items-center justify-between gap-3"
          role="alertdialog"
          aria-labelledby="discard-confirm-message"
        >
          <p id="discard-confirm-message" class="text-sm font-medium text-ink-700">
            有未保存的修改，确定关闭吗？
          </p>
          <div class="flex items-center gap-2">
            <button
              ref="continueButtonRef"
              type="button"
              class="btn-secondary"
              :disabled="closing"
              @click="continueEditing"
            >
              继续编辑
            </button>
            <button
              type="button"
              class="inline-flex items-center justify-center rounded-lg border border-danger-200 bg-white px-4 py-2 text-sm font-semibold text-danger-700 shadow-sm transition hover:bg-danger-50 active:scale-[0.98] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-danger-400 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
              :disabled="closing"
              @click="discardChanges"
            >
              放弃修改
            </button>
          </div>
        </div>

        <div v-else class="flex flex-wrap items-center justify-between gap-3">
          <p
            v-if="props.configPath"
            class="hidden max-w-[55%] truncate text-xs text-ink-400 sm:block"
            :title="props.configPath"
          >
            配置文件：{{ props.configPath }}
          </p>
          <div class="ml-auto flex items-center gap-2">
            <button
              ref="cancelButtonRef"
              type="button"
              class="btn-secondary"
              :disabled="saving || closing"
              @click="requestClose"
            >
              取消
            </button>
            <button
              type="button"
              class="btn-primary"
              :disabled="saving || closing || !ready"
              @click="formRef?.submit()"
            >
              {{ saving ? '保存中…' : '保存配置' }}
            </button>
          </div>
        </div>
      </div>
    </template>
  </BaseDialog>
</template>
