<script setup lang="ts">
/**
 * 基础配置弹窗：三步引导配置 Embedding、LLM 并确认保存。
 *
 * 弹窗层负责步骤导航、底部操作、保存中锁定与未保存修改确认；
 * 配置读取、字段校验与保存由 SettingsForm 负责。
 */

import { computed, nextTick, ref, watch } from 'vue'

import BaseDialog from '@/components/BaseDialog.vue'
import { useDialogClose } from '@/composables/useDialogClose'
import type { ModelServiceKey } from '@/composables/useSettings'
import SettingsForm from '@/features/settings/SettingsForm.vue'
import {
  SETTINGS_STEPS,
  type SettingsStepKey,
} from '@/features/settings/steps'

const props = withDefaults(
  defineProps<{
    /** 本地配置文件路径，仅用于底部辅助展示 */
    configPath?: string
    /** 打开弹窗时需要定位的分组；映射到初始步骤 */
    initialSection?: ModelServiceKey
    /** 是否有活动导入任务正在使用当前配置 */
    hasActiveImport?: boolean
  }>(),
  { configPath: '', hasActiveImport: false },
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

/** 当前步骤；从首页缺失服务打开时直接定位到对应步骤 */
const activeStep = ref<SettingsStepKey>(
  props.initialSection === 'llm' ? 'llm' : 'embedding',
)

const activeIndex = computed(() =>
  SETTINGS_STEPS.findIndex((step) => step.key === activeStep.value),
)

const dirty = ref(false)
const saving = ref(false)
const ready = ref(false)
const saveError = ref<string | null>(null)
const validationMessage = ref<string | null>(null)
const confirmingClose = ref(false)

/** 配置在弹窗打开后加载完成时，若仍未编辑，补定位到缺失服务步骤 */
watch(
  () => props.initialSection,
  (section) => {
    if (section === 'llm' && activeStep.value === 'embedding' && !dirty.value) {
      activeStep.value = 'llm'
    }
  },
)

/** 保存失败与校验失败共用底部错误区；保存错误优先 */
const footerError = computed(() => saveError.value || validationMessage.value)

/** 主按钮文案：步骤 1/2 为下一步，最后一步为保存 */
const primaryLabel = computed(() => {
  if (saving.value) return '保存中…'
  return activeStep.value === 'review' ? '保存配置' : '下一步'
})

/** 步骤圆点的视觉状态 */
function stepCircleClass(index: number): string {
  if (index < activeIndex.value) return 'bg-success-50 text-success-700'
  if (index === activeIndex.value) return 'bg-brand-600 text-white'
  return 'bg-ink-100 text-ink-400'
}

/** 步骤文字的视觉状态 */
function stepLabelClass(index: number): string {
  if (index === activeIndex.value) return 'text-ink-900'
  if (index < activeIndex.value) return 'text-ink-600'
  return 'text-ink-400'
}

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

/** 进入下一步；当前步骤校验失败时停留 */
function goNext(step: ModelServiceKey) {
  if (saving.value || closing.value) return
  validationMessage.value = null

  if (!formRef.value?.validateStep(step)) return
  activeStep.value = step === 'embedding' ? 'llm' : 'review'
}

/** 返回上一步；保留已填写内容 */
function goBack() {
  if (saving.value || closing.value) return
  validationMessage.value = null
  activeStep.value = activeStep.value === 'review' ? 'llm' : 'embedding'
}

/** 确认页“修改”入口：回到对应服务步骤 */
function handleEditStep(step: ModelServiceKey) {
  if (saving.value || closing.value) return
  validationMessage.value = null
  activeStep.value = step
}

/** 最终保存校验失败时跳到第一个有错误的步骤 */
function handleValidationFailed(step: ModelServiceKey) {
  activeStep.value = step
}

/** 主按钮 / 表单回车：下一步或保存 */
function handleRequestNext() {
  if (saving.value || closing.value) return

  const step = activeStep.value
  if (step === 'review') {
    formRef.value?.submit()
    return
  }
  goNext(step)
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

/** 同步表单校验摘要到 footer */
function handleValidationError(message: string | null) {
  validationMessage.value = message
}
</script>

<template>
  <BaseDialog
    :open="open"
    title="配置基础信息"
    description="按步骤配置 Embedding 与 LLM 模型服务；两者不能互相替代。"
    size="xl"
    :busy="saving"
    @close="requestClose"
  >
    <div class="space-y-6">
      <p
        v-if="props.hasActiveImport"
        class="rounded-lg border border-warning-200 bg-warning-50 px-3 py-2 text-xs leading-5 text-warning-800"
        role="status"
      >
        有导入任务正在使用当前 Embedding 配置；修改后本次任务仍使用旧配置，重试时使用新配置。
      </p>

      <ol class="flex items-center gap-2" aria-label="配置步骤">
        <template v-for="(step, index) in SETTINGS_STEPS" :key="step.key">
          <li
            class="flex min-w-0 items-center gap-2"
            :aria-current="step.key === activeStep ? 'step' : undefined"
          >
            <span
              class="flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold transition-colors"
              :class="stepCircleClass(index)"
            >
              <i
                v-if="index < activeIndex"
                class="h-icon-all-check text-sm"
                aria-hidden="true"
              ></i>
              <template v-else>{{ index + 1 }}</template>
            </span>
            <span
              class="truncate text-xs font-medium transition-colors"
              :class="stepLabelClass(index)"
            >
              {{ step.label }}
            </span>
          </li>
          <li
            v-if="index < SETTINGS_STEPS.length - 1"
            class="h-px min-w-4 flex-1 bg-ink-200"
            aria-hidden="true"
          ></li>
        </template>
      </ol>

      <SettingsForm
        ref="formRef"
        :active-step="activeStep"
        @saved="handleSaved"
        @dirty-change="handleDirtyChange"
        @saving-change="handleSavingChange"
        @ready-change="handleReadyChange"
        @save-error="handleSaveError"
        @validation-error="handleValidationError"
        @validation-failed="handleValidationFailed"
        @request-next="handleRequestNext"
        @edit-step="handleEditStep"
      />
    </div>

    <template #footer>
      <div class="space-y-3">
        <p
          v-if="footerError && !confirmingClose"
          class="rounded-lg border border-danger-200 bg-danger-50 px-3 py-2 text-sm text-danger-700"
          role="alert"
        >
          {{ footerError }}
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
          <div class="ml-auto flex flex-wrap items-center gap-2">
            <p v-if="dirty && !saving" class="text-xs text-ink-500" role="status">
              有未保存的修改
            </p>
            <button
              v-if="activeStep !== 'embedding'"
              type="button"
              class="btn-secondary"
              :disabled="saving || closing"
              @click="goBack"
            >
              上一步
            </button>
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
              @click="handleRequestNext"
            >
              {{ primaryLabel }}
            </button>
          </div>
        </div>
      </div>
    </template>
  </BaseDialog>
</template>
