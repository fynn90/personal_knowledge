/**
 * 前端路由：本版本只保留首页，其他旧地址统一回到首页。
 */

import { createRouter, createWebHistory } from 'vue-router'

import HomePage from '@/features/home/HomePage.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [{ path: '/', name: 'home', component: HomePage }],
})

// 旧文档列表、配置页、文档对话等地址不再提供，统一回到首页。
router.beforeEach((to) => (to.path === '/' ? true : { path: '/' }))

export default router
