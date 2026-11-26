"""
Integration tests for Document and Ingestion API routes.
"""

from __future__ import annotations

from unittest.mock import AsyncMock
import pytest
from httpx import ASGITransport, AsyncClient

from app.api.v1.dependencies.auth import get_tenant_context_from_header
from app.api.v1.dependencies.ingestion import get_document_service, get_ingestion_service
from app.core.constants import DocumentStatus, FileType, IngestionStage, UserRole
from app.main import create_app
from app.shared.models.document import Document, IngestionJob


@pytest.fixture
def mock_doc_svc():
    return AsyncMock()


@pytest.fixture
def mock_ingest_svc():
    return AsyncMock()


@pytest.fixture
def app(mock_doc_svc, mock_ingest_svc):
    app_instance = create_app()
    app_instance.dependency_overrides[get_document_service] = lambda: mock_doc_svc
    app_instance.dependency_overrides[get_ingestion_service] = lambda: mock_ingest_svc

    from app.api.v1.dependencies.auth import TenantContext
    app_instance.dependency_overrides[get_tenant_context_from_header] = lambda: TenantContext(
        user_id="usr_admin",
        email="admin@example.com",
        org_id="org_test123",
        role=UserRole.ORG_ADMIN,
    )
    return app_instance


@pytest.fixture
async def client(app):
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac


def _make_dummy_doc(doc_id: str = "doc_test123") -> Document:
    return Document(
        id=doc_id,
        org_id="org_test123",
        kb_id="kb_test123",
        filename="report.pdf",
        file_type=FileType.PDF,
        file_size_bytes=1024,
        content_checksum="sha256_hash",
        s3_storage_key="org_test123/kb_test123/docs/doc_test123/report.pdf",
        uploaded_by_user_id="usr_admin",
        processing_status=DocumentStatus.UPLOADED,
    )


class TestDocumentRoutes:
    @pytest.mark.asyncio
    async def test_upload_document(self, client: AsyncClient, mock_ingest_svc):
        doc = _make_dummy_doc()
        job = IngestionJob(
            id="job_test123",
            org_id="org_test123",
            kb_id="kb_test123",
            doc_id=doc.id,
            correlation_id="corr_test123",
            stage=IngestionStage.PARSE,
            status=DocumentStatus.UPLOADED,
        )
        mock_ingest_svc.ingest_document.return_value = (doc, job)

        files = {"file": ("report.pdf", b"%PDF-1.4 dummy pdf content", "application/pdf")}
        resp = await client.post(
            "/api/v1/knowledge-bases/kb_test123/documents",
            headers={"X-Organization-ID": "org_test123"},
            files=files,
        )

        assert resp.status_code == 202
        data = resp.json()["data"]
        assert data["document"]["id"] == "doc_test123"
        assert data["job"]["id"] == "job_test123"

    @pytest.mark.asyncio
    async def test_list_kb_documents(self, client: AsyncClient, mock_doc_svc):
        mock_doc_svc.list_documents.return_value = ([_make_dummy_doc()], 1)

        resp = await client.get(
            "/api/v1/knowledge-bases/kb_test123/documents",
            headers={"X-Organization-ID": "org_test123"},
        )

        assert resp.status_code == 200
        data = resp.json()["data"]
        assert len(data) == 1
        assert data[0]["filename"] == "report.pdf"

    @pytest.mark.asyncio
    async def test_get_document(self, client: AsyncClient, mock_doc_svc):
        mock_doc_svc.get_document.return_value = _make_dummy_doc()

        resp = await client.get(
            "/api/v1/documents/doc_test123",
            headers={"X-Organization-ID": "org_test123"},
        )

        assert resp.status_code == 200
        assert resp.json()["data"]["id"] == "doc_test123"

    @pytest.mark.asyncio
    async def test_delete_document(self, client: AsyncClient, mock_doc_svc):
        mock_doc_svc.delete_document.return_value = None

        resp = await client.delete(
            "/api/v1/documents/doc_test123",
            headers={"X-Organization-ID": "org_test123"},
        )

        assert resp.status_code == 200
        assert "deleted successfully" in resp.json()["data"]["message"]
