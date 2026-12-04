<script setup lang="ts">
/**
 * 导入提示弹窗：本版本只提示功能开发中，不提供文件选择或上传能力。
 */

import BaseDialog from '@/components/BaseDialog.vue'
import { useDialogClose } from '@/composables/useDialogClose'

const emit = defineEmits<{
  /** 关闭弹窗 */
  close: []
}>()

const { open, closeWithAnimation } = useDialogClose(() => emit('close'))
</script>

<template>
  <BaseDialog :open="open" title="导入文档" size="sm" @close="closeWithAnimation">
    <p class="text-sm leading-6 text-ink-600">
      文档导入功能正在开发中，当前版本暂不支持上传。后续将支持 PDF、Markdown、DOCX 格式。
    </p>

    <template #footer>
      <div class="flex justify-end">
        <button type="button" class="btn-primary" @click="closeWithAnimation">知道了</button>
      </div>
    </template>
  </BaseDialog>
</template>
