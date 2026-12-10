<script setup lang="ts">
/**
 * 导入阻断状态：配置读取中、配置读取失败或缺少 Embedding 配置。
 */

defineProps<{
  /** 阻断原因 */
  mode: 'loading' | 'error' | 'missing'
}>()
</script>

<template>
  <div class="py-6 text-center">
    <template v-if="mode === 'loading'">
      <i
        class="h-icon-all-loading-o inline-block text-4xl text-brand-600 animate-spin motion-reduce:animate-none"
        aria-hidden="true"
      ></i>
      <p class="mt-4 text-sm font-medium text-ink-700" role="status">正在读取配置…</p>
    </template>

    <template v-else-if="mode === 'error'">
      <i
        class="h-icon-all-warning-o text-4xl text-danger-600"
        aria-hidden="true"
      ></i>
      <h2 class="mt-4 text-base font-semibold text-ink-900">无法读取配置状态</h2>
      <p class="mx-auto mt-2 max-w-sm text-sm leading-6 text-ink-500">
        请确认本地服务已启动，然后重试。
      </p>
    </template>

    <template v-else>
      <i
        class="h-icon-all-warning-o text-4xl text-warning-700"
        aria-hidden="true"
      ></i>
      <h2 class="mt-4 text-base font-semibold text-ink-900">无法导入文档</h2>
      <p class="mx-auto mt-2 max-w-md text-sm leading-6 text-ink-500">
        导入文档需要先完成 Embedding 模型配置。配置后才能解析、向量化并保存文档。
      </p>
    </template>
  </div>
</template>
