<script setup lang="ts">
/**
 * 文档对话占位页：保留文档上下文入口，业务对话能力后续版本接入。
 */
import { computed } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
const documentId = computed(() => String(route.params.documentId ?? ''))
</script>

<template>
  <div class="mx-auto max-w-3xl space-y-6">
    <RouterLink
      to="/documents"
      class="inline-flex items-center gap-1 text-sm font-medium text-indigo-600 transition hover:text-indigo-500"
    >
      ← 返回文档列表
    </RouterLink>

    <section class="card">
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p class="text-[11px] font-medium uppercase tracking-wider text-slate-400">
            Document Chat
          </p>
          <h2 class="mt-1 text-lg font-semibold text-slate-900">文档对话</h2>
        </div>
        <span class="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-500">
          文档 ID：{{ documentId }}
        </span>
      </div>

      <div
        class="mt-8 space-y-3 rounded-2xl border border-dashed border-slate-300 bg-slate-50/60 px-6 py-12 text-center"
      >
        <div
          class="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-white text-indigo-600 shadow-sm"
        >
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.8"
            class="h-6 w-6"
          >
            <path
              d="M4.75 6.75h14.5v9.5H12l-4.25 3v-3h-3z"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
            <path d="M8 10.5h8M8 13h5" stroke-linecap="round" />
          </svg>
        </div>
        <h3 class="text-base font-semibold text-slate-800">文档对话即将上线</h3>
        <p class="mx-auto max-w-lg text-sm leading-6 text-slate-500">
          Agent 将基于当前文档检索证据，评估证据是否充分，并给出带页码与章节的引用；
          问题存在歧义时会主动追问。
        </p>
      </div>

      <div class="mt-6 flex gap-3 opacity-60">
        <input class="input" placeholder="文档对话将在后续版本开放" disabled />
        <button type="button" class="btn-primary" disabled>发送</button>
      </div>
    </section>
  </div>
</template>
