"""文档 API 集成测试：真实 SQLite/Qdrant + 确定性模型替身。"""

from __future__ import annotations

import threading
from pathlib import Path

from fastapi.testclient import TestClient

from klg_agent.api.app import create_app
from klg_agent.container import AppContainer, ContainerOverrides, build_container
from klg_agent.core.paths import AppPaths
from klg_agent.domain.document import Document, DocumentStatus
from klg_agent.domain.importing import SimilarityMatch
from tests.support import (
    FakeEmbeddingProviderFactory,
    FakeSimilarityCheckerFactory,
    make_pdf,
    run_async,
    seed_settings,
    upload_pdf,
    wait_for_status,
)


def test_upload_completes_with_real_metadata(
    document_client: tuple[
        TestClient, AppContainer, FakeEmbeddingProviderFactory, FakeSimilarityCheckerFactory
    ],
    tmp_path: Path,
) -> None:
    """上传 PDF 后完成解析、分块、向量化与入库，列表返回真实数据。"""
    client, container, embedding, _ = document_client
    data = make_pdf(tmp_path / "source.pdf")

    response = upload_pdf(client, data, filename="source.pdf")
    assert response.status_code == 202
    created = response.json()
    assert created["status"] == "processing"
    assert created["name"] == "source"

    final = wait_for_status(client, created["id"], {"completed"})
    assert final["name"] == "测试文档"
    assert final["title_source"] == "main_title"
    assert final["page_count"] == 1
    assert final["character_count"] and final["character_count"] > 0
    assert final["chunk_count"] and final["chunk_count"] > 0

    listing = client.get("/api/v1/documents").json()
    assert listing["total"] == 1
    assert listing["active_import_id"] is None
    assert listing["items"][0]["id"] == created["id"]

    record = run_async(client, container.document_repository.get, created["id"])
    assert record is not None
    stored = container.vector_store.count_document(
        record.collection_name, record.id, record.index_version
    )
    assert stored == final["chunk_count"]
    assert embedding.calls and all(embedding.calls[0])


def test_duplicate_file_is_rejected_with_existing_document(
    document_client: tuple[
        TestClient, AppContainer, FakeEmbeddingProviderFactory, FakeSimilarityCheckerFactory
    ],
    tmp_path: Path,
) -> None:
    """文件指纹命已完成文档时返回 409 与已有文档，不新增记录。"""
    client, _, _, _ = document_client
    data = make_pdf(tmp_path / "first.pdf")
    first = upload_pdf(client, data).json()
    wait_for_status(client, first["id"], {"completed"})

    response = upload_pdf(client, data, filename="复制.pdf")

    assert response.status_code == 409
    body = response.json()
    assert body["error"]["code"] == "DUPLICATE_DOCUMENT"
    assert body["error"]["details"]["document"]["id"] == first["id"]
    assert client.get("/api/v1/documents").json()["total"] == 1


def test_same_text_with_different_file_hits_text_fingerprint(
    document_client: tuple[
        TestClient, AppContainer, FakeEmbeddingProviderFactory, FakeSimilarityCheckerFactory
    ],
    tmp_path: Path,
) -> None:
    """同正文不同文件在清洗后转为内部 duplicate，列表不可见。"""
    client, _, _, _ = document_client
    body = "这一段正文在两个文件中完全一致，用于验证正文指纹检测。" * 4
    first_data = make_pdf(tmp_path / "a.pdf", body=body, metadata_title="元数据一")
    second_data = make_pdf(tmp_path / "b.pdf", body=body, metadata_title="元数据二")
    first = upload_pdf(client, first_data).json()
    wait_for_status(client, first["id"], {"completed"})

    second = upload_pdf(client, second_data, filename="b.pdf").json()
    duplicate = wait_for_status(client, second["id"], {"duplicate"})

    assert duplicate["duplicate_of"]["id"] == first["id"]
    assert client.get("/api/v1/documents").json()["total"] == 1

    response = client.delete(f"/api/v1/documents/{second['id']}")
    assert response.status_code == 204
    assert client.get(f"/api/v1/documents/{second['id']}").status_code == 404


def test_similar_document_continue_imports(
    document_client: tuple[
        TestClient, AppContainer, FakeEmbeddingProviderFactory, FakeSimilarityCheckerFactory
    ],
    tmp_path: Path,
) -> None:
    """相似检测命中进入待确认，选择继续后正常完成。"""
    client, _, _, similarity = document_client
    first = upload_pdf(client, make_pdf(tmp_path / "a.pdf")).json()
    wait_for_status(client, first["id"], {"completed"})
    similarity.matches = [
        SimilarityMatch(first["id"], "主标题、目录与内容摘要高度相似", "high")
    ]

    second = upload_pdf(
        client,
        make_pdf(tmp_path / "b.pdf", body="另一份完全不同主题的正文内容。" * 6),
        filename="b.pdf",
    ).json()
    pending = wait_for_status(client, second["id"], {"pending_confirmation"})

    assert pending["similar_documents"][0]["id"] == first["id"]
    assert pending["similarity_check_status"] == "completed"

    response = client.post(
        f"/api/v1/documents/{second['id']}/similar-decision",
        json={"action": "continue"},
    )
    assert response.status_code == 202
    wait_for_status(client, second["id"], {"completed"})
    assert client.get("/api/v1/documents").json()["total"] == 2


def test_similar_document_cancel_removes_record(
    document_client: tuple[
        TestClient, AppContainer, FakeEmbeddingProviderFactory, FakeSimilarityCheckerFactory
    ],
    tmp_path: Path,
) -> None:
    """待确认选择取消后记录与文件被清理。"""
    client, container, _, similarity = document_client
    first = upload_pdf(client, make_pdf(tmp_path / "a.pdf")).json()
    wait_for_status(client, first["id"], {"completed"})
    similarity.matches = [SimilarityMatch(first["id"], "高度相似", "high")]

    second = upload_pdf(
        client,
        make_pdf(tmp_path / "c.pdf", body="第三份文档的正文，内容同样不同。" * 6),
        filename="c.pdf",
    ).json()
    wait_for_status(client, second["id"], {"pending_confirmation"})

    response = client.post(
        f"/api/v1/documents/{second['id']}/similar-decision",
        json={"action": "cancel"},
    )

    assert response.status_code == 204
    assert client.get(f"/api/v1/documents/{second['id']}").status_code == 404
    assert not (container.paths.documents_dir / second["id"]).exists()
    assert client.get("/api/v1/documents").json()["total"] == 1


def test_retry_after_embedding_failure_reuses_artifact(
    document_client: tuple[
        TestClient, AppContainer, FakeEmbeddingProviderFactory, FakeSimilarityCheckerFactory
    ],
    tmp_path: Path,
) -> None:
    """向量化临时失败可重试，重试成功后复用解析分块产物。"""
    client, _, embedding, _ = document_client
    embedding.fail_times = 1

    created = upload_pdf(client, make_pdf(tmp_path / "retry.pdf")).json()
    failed = wait_for_status(client, created["id"], {"failed"})

    assert failed["error_code"] == "EMBEDDING_UNAVAILABLE"
    assert failed["retryable"] is True
    assert failed["failed_step"] == "embedding"

    response = client.post(f"/api/v1/documents/{created['id']}/retry")
    assert response.status_code == 202
    completed = wait_for_status(client, created["id"], {"completed"})
    assert completed["chunk_count"] and completed["chunk_count"] > 0


def test_confirm_name_updates_only_once(
    document_client: tuple[
        TestClient, AppContainer, FakeEmbeddingProviderFactory, FakeSimilarityCheckerFactory
    ],
    tmp_path: Path,
) -> None:
    """成功确认允许修正一次名称，二次确认被拒绝。"""
    client, _, _, _ = document_client
    created = upload_pdf(client, make_pdf(tmp_path / "name.pdf")).json()
    wait_for_status(client, created["id"], {"completed"})

    response = client.post(
        f"/api/v1/documents/{created['id']}/confirm",
        json={"name": "  修正后的名称  "},
    )
    assert response.status_code == 200
    assert response.json()["name"] == "修正后的名称"
    assert response.json()["name_confirmed_at"] is not None

    second = client.post(
        f"/api/v1/documents/{created['id']}/confirm",
        json={"name": "再次修改"},
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "NAME_ALREADY_CONFIRMED"

    empty = client.post(
        f"/api/v1/documents/{created['id']}/confirm",
        json={"name": "   "},
    )
    assert empty.status_code == 422


def test_delete_completed_cleans_files_and_vectors(
    document_client: tuple[
        TestClient, AppContainer, FakeEmbeddingProviderFactory, FakeSimilarityCheckerFactory
    ],
    tmp_path: Path,
) -> None:
    """删除文档后文件、向量与记录一致清理，可重新导入同一文件。"""
    client, container, _, _ = document_client
    data = make_pdf(tmp_path / "delete.pdf")
    created = upload_pdf(client, data).json()
    wait_for_status(client, created["id"], {"completed"})
    record = run_async(client, container.document_repository.get, created["id"])
    assert record is not None

    response = client.delete(f"/api/v1/documents/{created['id']}")

    assert response.status_code == 204
    assert client.get("/api/v1/documents").json()["total"] == 0
    assert not (container.paths.documents_dir / created["id"]).exists()
    assert (
        container.vector_store.count_document(
            record.collection_name, record.id, record.index_version
        )
        == 0
    )

    reimported = upload_pdf(client, data, filename="再次导入.pdf")
    assert reimported.status_code == 202
    wait_for_status(client, reimported.json()["id"], {"completed"})


def test_active_import_blocks_second_upload(
    document_client: tuple[
        TestClient, AppContainer, FakeEmbeddingProviderFactory, FakeSimilarityCheckerFactory
    ],
    tmp_path: Path,
) -> None:
    """已有处理中任务时上传返回 409 ACTIVE_IMPORT_EXISTS。"""
    client, _, embedding, _ = document_client
    hold = threading.Event()
    embedding.hold_event = hold
    first = upload_pdf(client, make_pdf(tmp_path / "a.pdf")).json()

    second = upload_pdf(client, make_pdf(tmp_path / "b.pdf"), filename="b.pdf")

    assert second.status_code == 409
    assert second.json()["error"]["code"] == "ACTIVE_IMPORT_EXISTS"
    assert second.json()["error"]["details"]["document"]["id"] == first["id"]

    hold.set()
    wait_for_status(client, first["id"], {"completed"})


def test_cancel_processing_removes_record(
    document_client: tuple[
        TestClient, AppContainer, FakeEmbeddingProviderFactory, FakeSimilarityCheckerFactory
    ],
    tmp_path: Path,
) -> None:
    """取消处理中任务会移除记录与文件。"""
    client, container, embedding, _ = document_client
    hold = threading.Event()
    embedding.hold_event = hold
    created = upload_pdf(client, make_pdf(tmp_path / "cancel.pdf")).json()

    response = client.post(f"/api/v1/documents/{created['id']}/cancel")

    assert response.status_code == 204
    assert client.get(f"/api/v1/documents/{created['id']}").status_code == 404
    assert client.get("/api/v1/documents").json()["total"] == 0
    assert not (container.paths.documents_dir / created["id"]).exists()
    hold.set()


def test_config_missing_blocks_import(client: TestClient, tmp_path: Path) -> None:
    """默认空配置下导入返回 422 CONFIG_INCOMPLETE。"""
    response = upload_pdf(client, make_pdf(tmp_path / "config.pdf"))

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "CONFIG_INCOMPLETE"
    assert body["error"]["details"]["missing"]["embedding"]


def test_llm_missing_skips_similarity(
    paths: AppPaths,
    tmp_path: Path,
) -> None:
    """只缺 LLM 时允许导入，并跳过相似检测。"""
    seed_settings(paths, llm_configured=False)
    embedding = FakeEmbeddingProviderFactory()
    similarity = FakeSimilarityCheckerFactory()
    container = build_container(
        paths,
        ContainerOverrides(
            embedding_provider_factory=embedding,
            similarity_checker_factory=similarity,
        ),
    )

    with TestClient(create_app(container)) as client:
        created = upload_pdf(client, make_pdf(tmp_path / "llm.pdf")).json()
        final = wait_for_status(client, created["id"], {"completed"})

    assert final["similarity_check_status"] == "skipped"
    assert final["similarity_check_note"]
    assert similarity.calls == []


async def test_startup_marks_unfinished_as_failed(paths: AppPaths) -> None:
    """服务启动时处理中/待确认记录转为可重试失败。"""
    seed_settings(paths)
    container = build_container(paths)
    await container.database.configure()
    document = Document(
        id="interrupted-doc",
        name="中断文档",
        original_filename="a.pdf",
        file_path="documents/interrupted-doc/original.pdf",
        file_size=10,
        file_fingerprint="f" * 64,
        status=DocumentStatus.PROCESSING,
    )
    deleting = Document(
        id="deleting-doc",
        name="删除中断文档",
        original_filename="b.pdf",
        file_path="documents/deleting-doc/original.pdf",
        file_size=10,
        file_fingerprint="e" * 64,
        status=DocumentStatus.DELETING,
    )
    await container.document_repository.create(document)
    await container.document_repository.create(deleting)

    await container.startup()

    failed = await container.document_repository.get(document.id)
    assert failed is not None
    assert failed.status == DocumentStatus.FAILED
    assert failed.error_code == "SERVICE_INTERRUPTED"
    assert failed.retryable is True

    interrupted_delete = await container.document_repository.get(deleting.id)
    assert interrupted_delete is not None
    assert interrupted_delete.status == DocumentStatus.DELETE_FAILED
    assert interrupted_delete.error_code == "DELETE_FAILED"
    await container.shutdown()
