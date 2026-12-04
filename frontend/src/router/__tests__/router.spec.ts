/**
 * 路由测试：只保留首页，旧地址统一回到首页。
 */

import { describe, expect, it } from 'vitest'

import router from '@/router'

describe('router', () => {
  it('只注册首页路由', () => {
    expect(router.getRoutes()).toHaveLength(1)
    expect(router.getRoutes()[0]?.path).toBe('/')
  })

  it('旧地址统一重定向到首页', async () => {
    await router.push('/')

    await router.push('/settings')
    expect(router.currentRoute.value.path).toBe('/')

    await router.push('/documents/demo/chat')
    expect(router.currentRoute.value.path).toBe('/')
  })
})
