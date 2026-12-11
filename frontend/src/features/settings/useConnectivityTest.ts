/**
 * 管理两组模型服务的测试状态与请求生命周期。
 *
 * - 每服务同时只允许一个请求；
 * - 请求结束前字段变化则丢弃结果，状态回到未测试；
 * - 组件卸载或弹窗关闭时中止未完成请求。
 */

import { onScopeDispose, reactive } from 'vue'

import {
  testConnectivity,
  type ConnectivityServiceKey,
  type ConnectivityTestRequest,
} from '@/api/connectivity'
import {
  CONNECTIVITY_LOCAL_TIMEOUT_MS,
  deriveConnectivityDisplay,
  sameSnapshot,
  type ConnectivityDisplay,
  type ConnectivityOutcomeView,
  type ConnectivitySnapshot,
  type ConnectivityTestRecord,
} from '@/features/settings/connectivity'

/** 本地兜底超时的结论形状，与后端超时响应保持一致 */
const LOCAL_TIMEOUT_OUTCOME: ConnectivityOutcomeView = {
  status: 'failure',
  failure: 'timeout',
  configured_dimension: null,
  actual_dimension: null,
  empty_content: false,
  error_detail: null,
}

export function useConnectivityTest(options: {
  snapshotOf: (service: ConnectivityServiceKey) => ConnectivitySnapshot
  canRun: () => boolean
}) {
  const records = reactive<Record<ConnectivityServiceKey, ConnectivityTestRecord | null>>({
    embedding: null,
    llm: null,
  })
  const testing = reactive({ embedding: false, llm: false })
  const controllers: Partial<Record<ConnectivityServiceKey, AbortController>> = {}
  /** 在途请求对应的快照，用于“字段变化立即中止” */
  const inflight: Partial<Record<ConnectivityServiceKey, ConnectivitySnapshot>> = {}

  function display(service: ConnectivityServiceKey): ConnectivityDisplay {
    return deriveConnectivityDisplay(
      options.snapshotOf(service),
      records[service],
      testing[service],
    )
  }

  async function run(
    service: ConnectivityServiceKey,
    request: ConnectivityTestRequest,
  ): Promise<void> {
    if (!options.canRun() || testing[service]) return

    const snapshot = options.snapshotOf(service)
    const controller = new AbortController()
    controllers[service] = controller
    inflight[service] = snapshot
    testing[service] = true
    records[service] = null // 重新测试覆盖旧结果

    // 仅作本地兜底：后端 14.5 秒内会先返回 timeout 结论
    let timedOut = false
    const timer = window.setTimeout(() => {
      timedOut = true
      controller.abort()
    }, CONNECTIVITY_LOCAL_TIMEOUT_MS)

    let outcome: ConnectivityOutcomeView | null = null
    try {
      outcome = await testConnectivity(request, controller.signal)
    } catch (error) {
      if (!sameSnapshot(snapshot, options.snapshotOf(service))) {
        // 字段已变化：丢弃结果，保持未测试，不展示失效提示
        return
      }
      if (timedOut) {
        // 本地兜底超时：展示超时分类，按钮恢复可用
        outcome = { ...LOCAL_TIMEOUT_OUTCOME }
      } else if (controller.signal.aborted) {
        // 组件卸载或主动中止：不写入任何结果
        return
      } else {
        outcome = toLocalFailure(error)
      }
    } finally {
      window.clearTimeout(timer)
      delete controllers[service]
      delete inflight[service]
      testing[service] = false
    }

    // 主动中止时 outcome 保持 null；写入前再比较一次，等待期间字段可能已被修改
    if (outcome === null) return
    if (!sameSnapshot(snapshot, options.snapshotOf(service))) return
    records[service] = { snapshot, outcome }
  }

  /**
   * 字段变化时立即中止在途请求。
   * 中止后 catch 分支直接返回，不写结果，也不显示失效提示。
   */
  function cancelIfStale(service: ConnectivityServiceKey): void {
    const controller = controllers[service]
    const snapshot = inflight[service]
    if (!controller || !snapshot) return
    if (!sameSnapshot(snapshot, options.snapshotOf(service))) controller.abort()
  }

  function abortAll(): void {
    Object.values(controllers).forEach((controller) => controller?.abort())
  }

  onScopeDispose(abortAll)

  return { display, run, cancelIfStale, abortAll }
}

/** 把本地请求异常（非模型服务结论）转换为展示视图 */
function toLocalFailure(error: unknown): ConnectivityOutcomeView {
  return {
    status: 'failure',
    // fetch 网络失败表现为 TypeError：本机服务不可达，与模型服务不可达区分
    failure: error instanceof TypeError ? 'local_service_unavailable' : 'unknown',
    configured_dimension: null,
    actual_dimension: null,
    empty_content: false,
    error_detail: null,
  }
}
