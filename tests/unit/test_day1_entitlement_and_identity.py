"""Day 1 Exit Criteria tests: security, entitlement gating, tenant isolation, and standalone fallback."""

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


def _get_app():
    mock_client = MagicMock()
    mock_client.admin.command.return_value = {"ok": 1}
    mock_col = MagicMock()
    mock_col.find_one.return_value = None
    mock_client.__getitem__.return_value.__getitem__.return_value = mock_col
    with patch("pymongo.MongoClient", return_value=mock_client):
        from main import app as fastapi_app

        return fastapi_app


app = _get_app()


@pytest.fixture(autouse=True)
def reset_db_and_state():
    store._mongo_checked = True
    store._db = None
    store.reset_memory()
    yield
    store.reset_memory()


@pytest.mark.security
def test_unauthenticated_requests_rejected_401():
    client = TestClient(app)
    assert client.get("/api/v1/connection/status").status_code == 401
    assert client.get("/api/v1/connection/entitlement").status_code == 401
    assert (
        client.post("/api/v1/internal/workspaces/provision", json={"company_id": 1, "company_name": "X"}).status_code
        == 401
    )


@pytest.mark.security
def test_management_copilot_only_company_denied_entitlement_403():
    client = TestClient(app)
    settings = get_settings()
    resp = client.post(
        "/api/v1/internal/workspaces/provision",
        headers={"X-Internal-API-Key": settings.internal_service_key},
        json={
            "company_id": 303,
            "company_name": "Copilot Only Ltd",
            "slug": "copilot-only",
            "plan_slug": "starter",
            "selected_ai": "management_copilot",
            "monthly_run_limit": 0,
            "users": [],
        },
    )
    assert resp.status_code == 403
    assert "Entitlement Denied" in resp.json()["detail"]


@pytest.mark.isolation
def test_spoofed_company_id_rejected_and_runtime_revocation_enforced():
    client = TestClient(app)

    def fake_crm_get(url: str, params: dict | None = None, headers: dict | None = None, **_kw) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={
                "success": True,
                "context": {
                    "user_id": 12,
                    "email": "admin@tenant10.test",
                    "fullname": "Tenant 10 Admin",
                    "role_id": 19,
                    "role_name": "Admin",
                    "company_id": 10,
                    "company_name": "Tenant 10 Corp",
                    "company_slug": "tenant10",
                    "plan_slug": "enterprise",
                    "selected_ai": "both",
                    "wesal_workspace_id": "wesal_co_10",
                    "monthly_run_limit": 2000,
                    "can_access_wesal": True,
                },
            },
        )

    mock_crm = MagicMock()
    mock_crm.__enter__.return_value.get.side_effect = fake_crm_get
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_crm):
        exch = client.post("/api/v1/auth/sso-exchange", json={"sso_token": "sso_valid_tenant_10_abcdef"})
        assert exch.status_code == 200
        tok = exch.json()["token"]

        # Matching tenant passes
        ok_status = client.get("/api/v1/connection/status", headers={"Authorization": f"Bearer {tok}"})
        assert ok_status.status_code == 200
        assert ok_status.json()["connected"] is True
        assert ok_status.json()["company_id"] == 10

        # Spoofed company_id header or query fails with 403
        spoof_hdr = client.get(
            "/api/v1/connection/status",
            headers={"Authorization": f"Bearer {tok}", "X-Company-Id": "999"},
        )
        assert spoof_hdr.status_code == 403

        spoof_qs = client.get(
            "/api/v1/connection/status?company_id=999",
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert spoof_qs.status_code == 403

        # Live entitlement passes initially
        ent_ok = client.get("/api/v1/connection/entitlement", headers={"Authorization": f"Bearer {tok}"})
        assert ent_ok.status_code == 200
        assert ent_ok.json()["entitled"] is True

        # Pause connection -> runtime check blocks execution immediately (403)
        pause = client.post(
            "/api/v1/connection/status",
            headers={"Authorization": f"Bearer {tok}"},
            json={"status": "paused", "reason": "Admin emergency pause"},
        )
        assert pause.status_code == 200
        ent_paused = client.get("/api/v1/connection/entitlement", headers={"Authorization": f"Bearer {tok}"})
        assert ent_paused.status_code == 403

        # Resume, then simulate CRM expiring/revoking subscription mid-session
        client.post(
            "/api/v1/connection/status",
            headers={"Authorization": f"Bearer {tok}"},
            json={"status": "active"},
        )

    def fake_crm_expired(url: str, params: dict | None = None, headers: dict | None = None, **_kw) -> httpx.Response:
        return httpx.Response(
            403,
            headers={"content-type": "application/json"},
            json={"success": False, "detail": "Organization subscription is expired."},
        )

    mock_expired = MagicMock()
    mock_expired.__enter__.return_value.get.side_effect = fake_crm_expired
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_expired):
        ent_exp = client.get("/api/v1/connection/entitlement", headers={"Authorization": f"Bearer {tok}"})
        assert ent_exp.status_code == 403

    # Session was revoked on 403 -> /api/account/me also rejected cleanly
    assert client.get("/api/account/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401


@pytest.mark.security
def test_standalone_mode_still_works_without_crm():
    client = TestClient(app)
    resp = client.post("/message", json={"text": "hello wesal"})
    assert resp.status_code == 200
    assert resp.json()["reply"]
