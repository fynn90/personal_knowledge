/**
 * 文档查询与变更：列表/详情轮询、缓存写入与失效。
 *
 * 列表在存在活动任务时每秒轮询；详情仅在导入弹窗打开时启用，processing /
 * pending_confirmation 状态下每秒轮询。
 */

import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/vue-query'
import { computed, type Ref } from 'vue'

import {
  cancelDocument,
  confirmDocument,
  decideSimilarity,
  deleteDocument,
  getDocument,
  listDocuments,
  retryDocument,
  type Document,
  type DocumentStatus,
  type SimilarityAction,
} from '@/api/documents'

const ACTIVE_STATUSES: DocumentStatus[] = ['processing', 'pending_confirmation', 'deleting']
const POLLING_STATUSES: DocumentStatus[] = ['processing', 'pending_confirmation']

/** 列表查询键 */
export const DOCUMENTS_QUERY_KEY = ['documents'] as const

/** 单个文档查询键 */
export function documentQueryKey(id: string) {
  return ['documents', id] as const
}

/** 列表轮询间隔：存在活动任务时 1 秒 */
export function documentsRefetchInterval(items: Document[] | undefined): number | false {
  return items?.some((item) => ACTIVE_STATUSES.includes(item.status)) ? 1000 : false
}

/** 详情轮询间隔：处理中/待确认时 1 秒 */
export function documentRefetchInterval(document: Document | undefined): number | false {
  return document && POLLING_STATUSES.includes(document.status) ? 1000 : false
}

/** 文档列表查询 */
export function useDocumentsQuery() {
  return useQuery({
    queryKey: DOCUMENTS_QUERY_KEY,
    queryFn: listDocuments,
    retry: false,
    refetchInterval: (query) => documentsRefetchInterval(query.state.data?.items),
  })
}

/**
 * 文档详情查询；ID 为空时不启用。
 *
 * @param documentId 当前导入弹窗关注的文档 ID
 */
export function useDocumentQuery(documentId: Ref<string | null>) {
  return useQuery({
    queryKey: computed(() => ['documents', documentId.value] as const),
    queryFn: () => getDocument(documentId.value as string),
    enabled: computed(() => Boolean(documentId.value)),
    retry: false,
    refetchInterval: (query) => documentRefetchInterval(query.state.data),
  })
}

/** 写入详情缓存，供弹窗与列表共享最新状态 */
export function setDocumentCache(queryClient: QueryClient, document: Document): void {
  queryClient.setQueryData(documentQueryKey(document.id), document)
}

/** 使列表缓存失效 */
export function invalidateDocuments(queryClient: QueryClient): void {
  void queryClient.invalidateQueries({ queryKey: DOCUMENTS_QUERY_KEY })
}

/** 重试失败记录 */
export function useRetryDocumentMutation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: retryDocument,
    onSuccess: (document) => {
      setDocumentCache(queryClient, document)
      invalidateDocuments(queryClient)
    },
  })
}

/** 取消处理中/待确认导入 */
export function useCancelDocumentMutation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: cancelDocument,
    onSuccess: (_data, documentId) => {
      queryClient.removeQueries({ queryKey: documentQueryKey(documentId) })
      invalidateDocuments(queryClient)
    },
  })
}

/** 相似确认继续/取消 */
export function useDecideSimilarityMutation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (input: { id: string; action: SimilarityAction }) =>
      decideSimilarity(input.id, input.action),
    onSuccess: (document, input) => {
      if (document) {
        setDocumentCache(queryClient, document)
        invalidateDocuments(queryClient)
        return
      }
      queryClient.removeQueries({ queryKey: documentQueryKey(input.id) })
      invalidateDocuments(queryClient)
    },
  })
}

/** 成功确认与名称修正 */
export function useConfirmDocumentMutation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (input: { id: string; name: string }) =>
      confirmDocument(input.id, input.name),
    onSuccess: (document) => {
      setDocumentCache(queryClient, document)
      invalidateDocuments(queryClient)
    },
  })
}

/** 删除文档 */
export function useDeleteDocumentMutation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: deleteDocument,
    onSuccess: (_data, documentId) => {
      queryClient.removeQueries({ queryKey: documentQueryKey(documentId) })
      invalidateDocuments(queryClient)
    },
  })
}
