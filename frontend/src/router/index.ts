/**
 * 前端路由：文档占位页、文档对话占位页与模型配置页。
 */

import { createRouter, createWebHistory } from 'vue-router'

import ChatPage from '@/features/chat/ChatPage.vue'
import DocumentListPage from '@/features/documents/DocumentListPage.vue'
import SettingsPage from '@/features/settings/SettingsPage.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/documents' },
    {
      path: '/documents',
      name: 'documents',
      component: DocumentListPage,
      meta: { title: '文档知识库' },
    },
    {
      path: '/documents/:documentId/chat',
      name: 'chat',
      component: ChatPage,
      meta: { title: '文档对话' },
    },
    {
      path: '/settings',
      name: 'settings',
      component: SettingsPage,
      meta: { title: '模型配置' },
    },
    { path: '/:pathMatch(.*)*', redirect: '/documents' },
  ],
})

export default router
