<script setup lang="ts">
/**
 * 应用根组件：渲染当前路由页面与全局提示浮层。
 */

import { RouterView } from 'vue-router'

import ToastHost from '@/components/ToastHost.vue'
</script>

<template>
  <RouterView />
  <ToastHost />
</template>
