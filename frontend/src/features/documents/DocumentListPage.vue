<script setup lang="ts">
/**
 * 文档列表占位页：展示 v1 骨架状态与后续阶段能力。
 */
const planned = [
  {
    badge: 'Stage 1',
    title: '文档解析与索引',
    description: 'PDF / Markdown / DOCX 解析、切片、Embedding 与 Qdrant 入库。',
  },
  {
    badge: 'Stage 2',
    title: 'Agentic RAG 对话',
    description: '文档范围检索、证据评估、主动追问与引用校验。',
  },
  {
    badge: 'Stage 4',
    title: '质量评估',
    description: '固定数据集回归、Recall@K、Faithfulness 与引用准确率。',
  },
]
</script>

<template>
  <div class="mx-auto max-w-5xl space-y-6">
    <section class="card">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 class="text-lg font-semibold text-slate-900">文档知识库</h2>
          <p class="mt-1 text-sm text-slate-500">
            上传 PDF、Markdown、DOCX 后自动解析、切片并建立索引。
          </p>
        </div>
        <button
          type="button"
          class="btn-primary opacity-60"
          disabled
          title="文档管理将在后续版本开放"
        >
          上传文档
        </button>
      </div>

      <div
        class="mt-8 rounded-2xl border border-dashed border-slate-300 bg-slate-50/60 px-6 py-14 text-center"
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
            <path d="M7 3.75h7l4 4V20.25H7z" stroke-linecap="round" stroke-linejoin="round" />
            <path d="M14 3.75v4h4" stroke-linecap="round" stroke-linejoin="round" />
            <path d="M9.5 12h5M9.5 15.5h3" stroke-linecap="round" />
          </svg>
        </div>
        <h3 class="mt-4 text-base font-semibold text-slate-800">文档管理即将上线</h3>
        <p class="mx-auto mt-2 max-w-md text-sm leading-6 text-slate-500">
          当前版本完成工程骨架与模型配置。文档上传、处理状态、Chunk 预览和文档对话将在后续版本开放。
        </p>
      </div>
    </section>

    <section class="grid gap-4 sm:grid-cols-3">
      <div v-for="item in planned" :key="item.title" class="card">
        <p class="text-[11px] font-medium uppercase tracking-wider text-slate-400">
          {{ item.badge }}
        </p>
        <h3 class="mt-2 text-sm font-semibold text-slate-800">{{ item.title }}</h3>
        <p class="mt-1 text-xs leading-5 text-slate-500">{{ item.description }}</p>
      </div>
    </section>
  </div>
</template>
