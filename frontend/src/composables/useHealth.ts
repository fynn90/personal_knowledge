/**
 * 轮询本地服务健康状态。
 */

import { useQuery } from '@tanstack/vue-query'

import { getHealth } from '@/api/health'

export function useHealth() {
  return useQuery({
    queryKey: ['health'],
    queryFn: getHealth,
    refetchInterval: 30_000,
    retry: false,
  })
}
