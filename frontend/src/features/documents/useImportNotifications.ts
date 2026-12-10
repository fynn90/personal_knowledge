/**
 * 后台导入状态轻提示：仅在导入弹窗关闭时提示关键状态变化。
 *
 * 正文指纹命中的内部 duplicate 记录不会进入列表；当活动记录从列表中消失时，
 * 主动查询一次详情确认是否为重复拦截，并清理该瞬态记录。
 */

import { watch, type Ref } from 'vue'

import {
  deleteDocument,
  getDocument,
  type Document,
  type DocumentStatus,
} from '@/api/documents'
import { useToastStore } from '@/stores/toast'

const ACTIVE_STATUSES: DocumentStatus[] = ['processing', 'pending_confirmation']

/**
 * 监听文档状态变化并弹出轻提示。
 *
 * @param documents 当前文档列表
 * @param dialogOpen 导入弹窗是否打开；打开时不重复提示
 */
export function useImportNotifications(
  documents: Ref<Document[] | undefined>,
  dialogOpen: Ref<boolean>,
): void {
  const toast = useToastStore()
  let previousStatuses: Map<string, DocumentStatus> | null = null
  const inspecting = new Set<string>()

  watch(
    [documents, dialogOpen],
    ([items, isOpen]) => {
      const current = new Map<string, DocumentStatus>(
        (items ?? []).map((document) => [document.id, document.status]),
      )
      if (!isOpen && previousStatuses) {
        const currentIds = new Set(current.keys())
        for (const [documentId, status] of previousStatuses) {
          if (ACTIVE_STATUSES.includes(status) && !currentIds.has(documentId)) {
            void inspectRemoved(documentId)
          }
        }
        for (const document of items ?? []) {
          const before = previousStatuses.get(document.id)
          if (!before || before === document.status) continue
          if (before !== 'processing' && before !== 'pending_confirmation') continue
          notify(document, before)
        }
      }
      previousStatuses = current
    },
    { immediate: true },
  )

  function notify(document: Document, before: DocumentStatus): void {
    if (document.status === 'completed') {
      toast.push('success', `《${document.name}》导入成功`)
      return
    }
    if (document.status === 'failed') {
      toast.push('error', `《${document.name}》导入失败，点击查看原因。`)
      return
    }
    if (document.status === 'pending_confirmation' && before !== 'pending_confirmation') {
      toast.push('info', `《${document.name}》发现相似文档，等待确认。`)
    }
  }

  /** 活动记录从列表消失时确认是否被正文指纹拦截为 duplicate。 */
  async function inspectRemoved(documentId: string): Promise<void> {
    if (inspecting.has(documentId)) return
    inspecting.add(documentId)
    try {
      const document = await getDocument(documentId)
      if (document.status !== 'duplicate') return
      toast.push('info', `《${document.name}》已导入过，本次导入已停止。`)
      try {
        await deleteDocument(documentId)
      } catch {
        // 瞬态记录清理失败时由服务端启动/超时兜底。
      }
    } catch {
      // 记录已被其他操作删除或网络失败：不打扰用户。
    } finally {
      inspecting.delete(documentId)
    }
  }
}
