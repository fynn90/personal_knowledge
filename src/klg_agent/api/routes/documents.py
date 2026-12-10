"""文档导入、列表、详情、重试、取消、相似决策、确认与删除路由。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, Response, UploadFile, status

from klg_agent.api.dependencies import ContainerDep
from klg_agent.api.schemas.documents import (
    ConfirmDocumentRequest,
    DocumentListResponse,
    DocumentView,
    SimilarityDecisionRequest,
    to_document_view,
)
from klg_agent.domain.document import Document

router = APIRouter(prefix="/documents", tags=["documents"])

FileDep = Annotated[UploadFile, File(...)]


async def _view_with_related(container: ContainerDep, document: Document) -> DocumentView:
    """补齐重复/相似文档引用后生成响应视图。"""
    related_ids = [document.duplicate_of_id, *document.similar_document_ids]
    related = await container.document_repository.get_many(
        [item for item in related_ids if item]
    )
    return to_document_view(document, related)


@router.post("", response_model=DocumentView, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(file: FileDep, container: ContainerDep) -> DocumentView:
    """上传 PDF 并创建导入任务。

    Args:
        file: multipart 上传字段 ``file``。
        container: 应用组合根。

    Returns:
        DocumentView: 新创建（或复用失败记录）的文档。
    """
    document = await container.document_service.upload(file)
    return await _view_with_related(container, document)


@router.get("", response_model=DocumentListResponse)
async def list_documents(container: ContainerDep) -> DocumentListResponse:
    """列出文档（不含内部 duplicate 瞬态记录）。"""
    items, active_id = await container.document_service.list_documents()
    related = await container.document_repository.get_many(
        [doc_id for item in items for doc_id in item.similar_document_ids]
    )
    views = [to_document_view(item, related) for item in items]
    return DocumentListResponse(
        items=views,
        total=len(views),
        active_import_id=active_id,
    )


@router.get("/{document_id}", response_model=DocumentView)
async def get_document(document_id: str, container: ContainerDep) -> DocumentView:
    """查看文档详情与导入进度（包含 duplicate 瞬态状态）。"""
    document = await container.document_service.get_document(document_id)
    return await _view_with_related(container, document)


@router.post(
    "/{document_id}/retry",
    response_model=DocumentView,
    status_code=status.HTTP_202_ACCEPTED,
)
async def retry_document(document_id: str, container: ContainerDep) -> DocumentView:
    """重试可恢复的失败记录。"""
    document = await container.document_service.retry(document_id)
    return await _view_with_related(container, document)


@router.post("/{document_id}/cancel", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_import(document_id: str, container: ContainerDep) -> Response:
    """取消处理中/待确认导入并清理记录。"""
    await container.document_service.cancel_import(document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{document_id}/similar-decision",
    response_model=None,
    status_code=status.HTTP_202_ACCEPTED,
)
async def decide_similar(
    document_id: str,
    payload: SimilarityDecisionRequest,
    container: ContainerDep,
) -> DocumentView | Response:
    """处理相似确认：继续返回 202 文档，取消返回 204。"""
    document = await container.document_service.decide_similar(
        document_id, payload.action
    )
    if document is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return await _view_with_related(container, document)


@router.post("/{document_id}/confirm", response_model=DocumentView)
async def confirm_document(
    document_id: str,
    payload: ConfirmDocumentRequest,
    container: ContainerDep,
) -> DocumentView:
    """保存成功确认中的一次性名称修正。"""
    document = await container.document_service.confirm_name(document_id, payload.name)
    return await _view_with_related(container, document)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(document_id: str, container: ContainerDep) -> Response:
    """删除任意状态的文档；活动任务先取消。"""
    await container.document_service.delete(document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
