/**
 * 前端测试共享文档数据构造。
 */

import type { Document, DocumentRef } from '@/api/documents'

export function buildDocument(overrides: Partial<Document> = {}): Document {
  return {
    id: 'doc-1',
    name: '测试文档',
    title_source: 'main_title',
    original_filename: '测试文档.pdf',
    file_size: 1024,
    page_count: 10,
    character_count: 1234,
    chunk_count: 12,
    status: 'completed',
    current_step: null,
    step_status: null,
    progress_done: null,
    progress_total: null,
    error_code: null,
    error_message: null,
    failed_step: null,
    retryable: null,
    duplicate_of: null,
    similar_documents: [],
    similarity_reason: null,
    similarity_check_status: 'completed',
    similarity_check_note: null,
    created_at: '2026-12-08T10:00:00Z',
    updated_at: '2026-12-08T10:01:00Z',
    completed_at: '2026-12-08T10:01:00Z',
    name_confirmed_at: null,
    ...overrides,
  }
}

export function buildDocumentRef(overrides: Partial<DocumentRef> = {}): DocumentRef {
  return {
    id: 'doc-2',
    name: '已有文档',
    page_count: 3,
    created_at: '2026-12-07T09:00:00Z',
    ...overrides,
  }
}
