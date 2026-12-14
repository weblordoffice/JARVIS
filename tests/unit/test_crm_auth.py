"""Unit, multi-tenant isolation, and security tests for Wesal.ai CRM authentication."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.core.db import store  # noqa: E402


def _import_app_with_mock_mongo():
    mock_client = MagicMock()
    mock_client.admin.command.return_value = {"ok": 1}
    mock_col = MagicMock()
    mock_col.find_one.return_value = None
    mock_client.__getitem__.return_value.__getitem__.return_value = mock_col
    with patch("pymongo.MongoClient", return_value=mock_client):
        from main import app as fastapi_app

        return fastapi_app


app = _import_app_with_mock_mongo()


@pytest.fixture(autouse=True)
def reset_store():
    """Ensure clean in-memory workspace state per test."""
    store._mongo_checked = True
    store._db = None
    store.reset_memory()
    yield
    store.reset_memory()


@pytest.mark.security
def test_internal_provision_requires_valid_key():
    client = TestClient(app)
    resp = client.post(
        "/api/v1/internal/workspaces/provision",
        headers={"X-Internal-API-Key": "wrong-key"},
        json={
            "company_id": 10,
            "company_name": "Acme Corp",
            "slug": "acme",
            "plan_slug": "enterprise",
            "selected_ai": "both",
            "users": [],
        },
    )
    assert resp.status_code == 401


@pytest.mark.isolation
def test_multi_tenant_provision_and_crm_login_isolation():
    client = TestClient(app)
    settings = get_settings()

    # Provision two separate CRM companies
    for cid, cname, email, role in [
        (101, "Alpha Steel Pvt Ltd", "exec@alpha.test", "Sales Executive"),
        (202, "Beta Polymers LLP", "mgr@beta.test", "Sales Manager"),
    ]:
        prov = client.post(
            "/api/v1/internal/workspaces/provision",
            headers={"X-Internal-API-Key": settings.internal_service_key},
            json={
                "company_id": cid,
                "company_name": cname,
                "slug": f"co-{cid}",
                "plan_slug": "professional",
                "selected_ai": "wesal_ai",
                "monthly_run_limit": 500,
                "users": [
                    {
                        "crm_user_id": cid * 10 + 1,
                        "email": email,
                        "fullname": f"User {cid}",
                        "role_id": 3,
                        "role_name": role,
                        "is_active": True,
                    }
                ],
            },
        )
        assert prov.status_code == 200
        assert prov.json()["workspace_id"] == f"wesal_co_{cid}"

    assert store.workspaces.find_one({"company_id": 101})["company_name"] == "Alpha Steel Pvt Ltd"
    assert store.workspaces.find_one({"company_id": 202})["company_name"] == "Beta Polymers LLP"

    def fake_crm_post(url: str, headers: dict | None = None, json: dict | None = None, **_kw) -> httpx.Response:
        if json and json.get("email") == "exec@alpha.test" and json.get("password") == "Pass@123":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={
                    "success": True,
                    "token": "crm_tok_alpha",
                    "context": {
                        "user_id": 1011,
                        "email": "exec@alpha.test",
                        "fullname": "User 101",
                        "role_id": 3,
                        "role_name": "Sales Executive",
                        "company_id": 101,
                        "company_name": "Alpha Steel Pvt Ltd",
                        "company_slug": "co-101",
                        "plan_slug": "professional",
                        "selected_ai": "wesal_ai",
                        "wesal_workspace_id": "wesal_co_101",
                        "monthly_run_limit": 500,
                        "can_access_wesal": True,
                    },
                },
            )
        return httpx.Response(
            403,
            headers={"content-type": "application/json"},
            json={"success": False, "detail": "Access denied for organization."},
        )

    mock_crm_client = MagicMock()
    mock_crm_client.__enter__.return_value.post.side_effect = fake_crm_post
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_crm_client):
        login_resp = client.post(
            "/api/account/login",
            json={"email": "exec@alpha.test", "password": "Pass@123", "name": ""},
        )
        assert login_resp.status_code == 200
        login_data = login_resp.json()
        assert login_data["company_id"] == 101
        assert login_data["company_name"] == "Alpha Steel Pvt Ltd"
        assert login_data["role_name"] == "Sales Executive"
        assert login_data["auth_mode"] == "crm"

        # Active session returns isolated company context on /api/account/me
        me_resp = client.get(
            "/api/account/me",
            headers={"Authorization": f"Bearer {login_data['token']}"},
        )
        assert me_resp.status_code == 200
        assert me_resp.json()["company_id"] == 101
        assert me_resp.json()["role_name"] == "Sales Executive"

        # Denied user cannot sign in
        denied_resp = client.post(
            "/api/account/login",
            json={"email": "blocked@beta.test", "password": "wrong", "name": ""},
        )
        assert denied_resp.status_code == 403

    # Logout revokes session cleanly
    logout_resp = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {login_data['token']}"},
    )
    assert logout_resp.status_code == 200
    assert logout_resp.json()["revoked"] is True

    me_after = client.get(
        "/api/account/me",
        headers={"Authorization": f"Bearer {login_data['token']}"},
    )
    assert me_after.status_code == 401


@pytest.mark.security
def test_sso_exchange_and_rejection():
    client = TestClient(app)

    def fake_crm_get(url: str, params: dict | None = None, headers: dict | None = None, **_kw) -> httpx.Response:
        if params and params.get("token") == "valid_sso_token_123456":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={
                    "success": True,
                    "context": {
                        "user_id": 55,
                        "email": "mgr@company.test",
                        "fullname": "Sales Manager",
                        "role_id": 2,
                        "role_name": "Sales Manager",
                        "company_id": 88,
                        "company_name": "Gamma Enterprises",
                        "company_slug": "gamma",
                        "plan_slug": "enterprise",
                        "selected_ai": "both",
                        "wesal_workspace_id": "wesal_co_88",
                        "monthly_run_limit": 2000,
                        "can_access_wesal": True,
                    },
                },
            )
        return httpx.Response(
            401,
            headers={"content-type": "application/json"},
            json={"success": False, "detail": "Invalid or expired token"},
        )

    mock_crm_client = MagicMock()
    mock_crm_client.__enter__.return_value.get.side_effect = fake_crm_get
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_crm_client):
        ok_resp = client.post("/api/v1/auth/sso-exchange", json={"sso_token": "valid_sso_token_123456"})
        assert ok_resp.status_code == 200
        data = ok_resp.json()
        assert data["company_id"] == 88
        assert data["role_name"] == "Sales Manager"

        bad_resp = client.post("/api/v1/auth/sso-exchange", json={"sso_token": "expired_sso_token_0000"})
        assert bad_resp.status_code == 401


@pytest.mark.security
def test_root_redirects_browser_to_admin_login_and_serves_json_to_api():
    client = TestClient(app)

    html_resp = client.get("/", headers={"Accept": "text/html,application/xhtml+xml"}, follow_redirects=False)
    assert html_resp.status_code == 302
    assert html_resp.headers["location"] == "/admin"

    sso_resp = client.get("/?sso_token=tok123", follow_redirects=False)
    assert sso_resp.status_code == 302
    assert sso_resp.headers["location"] == "/admin?sso_token=tok123"

    json_resp = client.get("/", headers={"Accept": "application/json"})
    assert json_resp.status_code == 200
    assert json_resp.json()["status"] == "online"
