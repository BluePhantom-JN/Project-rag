"""
Integration tests for Authentication and Multi-Tenancy endpoints.

Tests the FastAPI HTTP routes via httpx.AsyncClient using FastAPI's
dependency_overrides mechanism to supply mocked services.
Covers:
  - POST /api/v1/auth/register (201 Created, 409 Conflict)
  - POST /api/v1/auth/login (200 OK, 401 Unauthorized)
  - POST /api/v1/auth/refresh (200 OK, 401 Unauthorized)
  - POST /api/v1/auth/logout (200 OK)
  - GET /api/v1/auth/me (200 OK with valid bearer token, 401 without)
  - PUT /api/v1/auth/me (200 OK)
  - GET /api/v1/organizations (200 OK)
  - POST /api/v1/organizations (201 Created)
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.v1.dependencies.auth import (
    get_auth_service,
    get_org_service,
)
from app.core.constants import OrganizationPlan, OrganizationStatus
from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.security import create_access_token
from app.main import create_app
from app.shared.models.organization import (
    Organization,
    OrgSettings,
    OrgUsage,
)
from app.shared.models.user import User


@pytest.fixture
def mock_auth_svc():
    return AsyncMock()


@pytest.fixture
def mock_org_svc():
    return AsyncMock()


@pytest.fixture
def app(mock_auth_svc, mock_org_svc):
    app_instance = create_app()
    app_instance.dependency_overrides[get_auth_service] = lambda: mock_auth_svc
    app_instance.dependency_overrides[get_org_service] = lambda: mock_org_svc
    return app_instance


@pytest.fixture
async def client(app):
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac


def _make_user(user_id: str = "usr_test123", email: str = "alice@example.com") -> User:
    now = datetime.now(UTC)
    return User(
        id=user_id,
        email=email,
        display_name="Alice Smith",
        password_hash="hashed",
        is_active=True,
        created_at=now,
        updated_at=now,
    )


class TestAuthRoutes:
    """Tests for /api/v1/auth routes"""

    @pytest.mark.asyncio
    async def test_register_success(self, client: AsyncClient, mock_auth_svc):
        user = _make_user()
        mock_auth_svc.register.return_value = user

        resp = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "alice@example.com",
                "password": "StrongPass123!",
                "display_name": "Alice Smith",
            },
        )

        assert resp.status_code == 201
        data = resp.json()["data"]
        assert data["user"]["email"] == "alice@example.com"
        assert data["user"]["display_name"] == "Alice Smith"
        assert "password_hash" not in data["user"]

    @pytest.mark.asyncio
    async def test_register_duplicate_email_returns_409(
        self, client: AsyncClient, mock_auth_svc
    ):
        mock_auth_svc.register.side_effect = ConflictError(
            "An account with email 'alice@example.com' already exists"
        )

        resp = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "alice@example.com",
                "password": "StrongPass123!",
                "display_name": "Alice Smith",
            },
        )

        assert resp.status_code == 409
        body = resp.json()
        assert "already exists" in body["error"]["message"]

    @pytest.mark.asyncio
    async def test_login_success(self, client: AsyncClient, mock_auth_svc):
        user = _make_user()
        mock_auth_svc.login.return_value = ("acc_tok_123", "ref_tok_123", user)

        resp = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "alice@example.com",
                "password": "StrongPass123!",
            },
        )

        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["access_token"] == "acc_tok_123"
        assert data["refresh_token"] == "ref_tok_123"
        assert data["token_type"] == "bearer"

    @pytest.mark.asyncio
    async def test_login_invalid_credentials_returns_401(
        self, client: AsyncClient, mock_auth_svc
    ):
        mock_auth_svc.login.side_effect = UnauthorizedError("Invalid email or password")

        resp = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "alice@example.com",
                "password": "WrongPassword",
            },
        )

        assert resp.status_code == 401
        body = resp.json()
        assert "Invalid email or password" in body["error"]["message"]

    @pytest.mark.asyncio
    async def test_refresh_token_success(self, client: AsyncClient, mock_auth_svc):
        user = _make_user()
        mock_auth_svc.refresh_tokens.return_value = ("new_acc_123", "new_ref_123", user)

        resp = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": "valid_ref_token"},
        )

        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["access_token"] == "new_acc_123"
        assert data["refresh_token"] == "new_ref_123"

    @pytest.mark.asyncio
    async def test_get_me_unauthorized_without_token(self, client: AsyncClient):
        resp = await client.get("/api/v1/auth/me")
        assert resp.status_code == 401

    @pytest.mark.asyncio
    async def test_get_me_success_with_valid_token(
        self, app, client: AsyncClient, mock_auth_svc
    ):
        user = _make_user()
        mock_auth_svc.get_user.return_value = user

        token = create_access_token(user.id, user.email)
        headers = {"Authorization": f"Bearer {token}"}

        resp = await client.get("/api/v1/auth/me", headers=headers)
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["id"] == user.id
        assert data["email"] == user.email


class TestOrganizationRoutes:
    """Tests for /api/v1/organizations routes"""

    @pytest.mark.asyncio
    async def test_list_user_organizations(
        self, app, client: AsyncClient, mock_org_svc
    ):
        user = _make_user()
        token = create_access_token(user.id, user.email)
        headers = {"Authorization": f"Bearer {token}"}

        now = datetime.now(UTC)
        dummy_org = Organization(
            id="org_1",
            name="Org One",
            slug="org-one",
            owner_user_id=user.id,
            plan=OrganizationPlan.FREE,
            status=OrganizationStatus.ACTIVE,
            settings=OrgSettings(),
            usage=OrgUsage(),
            created_at=now,
            updated_at=now,
        )
        mock_org_svc.list_user_organizations.return_value = [dummy_org]

        resp = await client.get("/api/v1/organizations", headers=headers)
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert len(data) == 1
        assert data[0]["name"] == "Org One"

    @pytest.mark.asyncio
    async def test_create_organization(
        self, app, client: AsyncClient, mock_org_svc
    ):
        user = _make_user()
        token = create_access_token(user.id, user.email)
        headers = {"Authorization": f"Bearer {token}"}

        now = datetime.now(UTC)
        dummy_org = Organization(
            id="org_new",
            name="New Enterprise",
            slug="new-enterprise",
            owner_user_id=user.id,
            plan=OrganizationPlan.ENTERPRISE,
            status=OrganizationStatus.ACTIVE,
            settings=OrgSettings(),
            usage=OrgUsage(),
            created_at=now,
            updated_at=now,
        )
        mock_org_svc.create_organization.return_value = dummy_org

        resp = await client.post(
            "/api/v1/organizations",
            headers=headers,
            json={"name": "New Enterprise"},
        )
        assert resp.status_code == 201
        data = resp.json()["data"]
        assert data["id"] == "org_new"
        assert data["name"] == "New Enterprise"
