<script setup lang="ts">
/**
 * 应用外壳：侧边导航、页面标题、服务健康状态与内容区。
 */
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import ToastHost from '@/components/ToastHost.vue'
import { useHealth } from '@/composables/useHealth'

const route = useRoute()
const { data: health, isError } = useHealth()

const pageTitle = computed(() => (route.meta.title as string | undefined) ?? 'klgAgent')
const serviceOnline = computed(() => !isError.value && health.value?.status === 'ok')
const serviceLabel = computed(() => {
  if (isError.value) return '本地服务离线'
  if (!health.value) return '正在连接…'
  return health.value.status === 'ok' ? '本地服务正常' : '本地服务异常'
})

const navLinkClass =
  'block rounded-lg px-3 py-2 text-sm font-medium text-slate-600 transition hover:bg-slate-100 hover:text-slate-900'
const navActiveClass = 'bg-indigo-50 !text-indigo-700'
</script>

<template>
  <div class="min-h-screen bg-slate-50 text-slate-900">
    <div class="mx-auto flex min-h-screen max-w-[1440px]">
      <aside
        class="hidden w-64 shrink-0 flex-col border-r border-slate-200 bg-white px-4 py-6 lg:flex"
      >
        <div class="flex items-center gap-3 px-2">
          <div
            class="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-sm font-bold text-white"
          >
            KA
          </div>
          <div>
            <p class="text-sm font-semibold text-slate-900">klgAgent</p>
            <p class="text-xs text-slate-400">Agentic RAG</p>
          </div>
        </div>

        <nav class="mt-8 space-y-1">
          <RouterLink to="/documents" :class="navLinkClass" :active-class="navActiveClass">
            文档知识库
          </RouterLink>
          <RouterLink to="/settings" :class="navLinkClass" :active-class="navActiveClass">
            模型配置
          </RouterLink>
        </nav>

        <div class="mt-auto rounded-xl border border-slate-200 bg-slate-50 p-3">
          <div class="flex items-center gap-2 text-xs">
            <span
              class="h-2 w-2 rounded-full"
              :class="serviceOnline ? 'bg-emerald-500' : 'bg-rose-500'"
            ></span>
            <span class="font-medium text-slate-600">{{ serviceLabel }}</span>
          </div>
          <p class="mt-2 text-[11px] leading-5 text-slate-400">v1 工程骨架 · 业务功能占位</p>
        </div>
      </aside>

      <div class="flex min-w-0 flex-1 flex-col">
        <header
          class="flex h-16 items-center justify-between border-b border-slate-200 bg-white/80 px-4 backdrop-blur sm:px-6"
        >
          <div>
            <p class="text-[11px] font-medium uppercase tracking-wider text-slate-400">
              klgAgent
            </p>
            <h1 class="text-base font-semibold text-slate-900">{{ pageTitle }}</h1>
          </div>

          <div class="flex items-center gap-3">
            <nav class="flex items-center gap-1 lg:hidden">
              <RouterLink
                to="/documents"
                class="rounded-lg px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100"
                active-class="bg-indigo-50 !text-indigo-700"
              >
                文档
              </RouterLink>
              <RouterLink
                to="/settings"
                class="rounded-lg px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100"
                active-class="bg-indigo-50 !text-indigo-700"
              >
                配置
              </RouterLink>
            </nav>

            <div
              class="flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-500"
            >
              <span
                class="h-2 w-2 rounded-full"
                :class="serviceOnline ? 'bg-emerald-500' : 'bg-rose-500'"
              ></span>
              {{ serviceOnline ? 'API 已连接' : 'API 未连接' }}
            </div>
          </div>
        </header>

        <main class="flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <RouterView />
        </main>
      </div>
    </div>
    <ToastHost />
  </div>
</template>
