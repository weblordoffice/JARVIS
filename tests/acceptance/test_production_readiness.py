"""Production Readiness, Subscription Permissions, Run Quotas, Security Headers & Health Probes."""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings, get_settings, validate_production_config  # noqa: E402
from app.core.db import store  # noqa: E402
from app.repositories.connections import connection_repo  # noqa: E402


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
def reset_state():
    store._mongo_checked = True
    store._db = None
    store.reset_memory()
    connection_repo._mem_connections = {}
    app.state.emergency_stop = False
    app.state.company_emergency_stops = {}
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
    app.state.emergency_stop = False
    app.state.company_emergency_stops = {}
    connection_repo._mem_connections = {}
    store.reset_memory()


def _provision_and_login(
    client: TestClient,
    *,
    company_id: int = 88,
    user_id: int = 501,
    email: str = "owner@prodco.test",
    plan_slug: str = "starter",
    selected_ai: str = "wesal_ai",
    monthly_run_limit: int = 200,
    subscription_status: str = "active",
    subscription_expires_at: str = "",
) -> str:
    settings = get_settings()
    prov = client.post(
        "/api/v1/internal/workspaces/provision",
        headers={"X-Internal-API-Key": settings.internal_service_key},
        json={
            "company_id": company_id,
            "company_name": "ProdCo Pvt Ltd",
            "slug": "prodco",
            "plan_slug": plan_slug,
            "selected_ai": selected_ai,
            "monthly_run_limit": monthly_run_limit,
            "subscription_status": subscription_status,
            "subscription_expires_at": subscription_expires_at,
            "crm_base_url": "https://crm.prodco.test",
            "users": [
                {
                    "crm_user_id": user_id,
                    "email": email,
                    "fullname": "Prod Owner",
                    "role_id": 1,
                    "role_name": "Admin",
                    "is_active": True,
                }
            ],
        },
    )
    assert prov.status_code == 200

    def fake_crm_get(url: str, **_kw) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={
                "success": True,
                "context": {
                    "user_id": user_id,
                    "email": email,
                    "fullname": "Prod Owner",
                    "role_id": 1,
                    "role_name": "Admin",
                    "company_id": company_id,
                    "company_name": "ProdCo Pvt Ltd",
                    "company_slug": "prodco",
                    "plan_slug": plan_slug,
                    "selected_ai": selected_ai,
                    "wesal_workspace_id": f"wesal_co_{company_id}",
                    "monthly_run_limit": monthly_run_limit,
                    "subscription_status": subscription_status,
                    "subscription_expires_at": subscription_expires_at,
                    "crm_base_url": "https://crm.prodco.test",
                    "can_access_wesal": True,
                },
            },
        )

    mock_crm = MagicMock()
    mock_crm.__enter__.return_value.get.side_effect = fake_crm_get
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_crm):
        exch = client.post("/api/v1/auth/sso-exchange", json={"sso_token": f"sso_prod_{company_id}_{user_id}_abcdef"})
    assert exch.status_code == 200
    return exch.json()["token"]


def test_health_probes_and_security_headers():
    client = TestClient(app)
    hz = client.get("/healthz")
    assert hz.status_code == 200
    assert hz.json()["status"] == "ok"
    assert hz.headers["x-content-type-options"] == "nosniff"
    assert hz.headers["x-frame-options"] == "SAMEORIGIN"

    rz = client.get("/readyz")
    assert rz.status_code == 200
    assert rz.json()["ready"] is True

    apih = client.get("/api/v1/health")
    assert apih.status_code == 200
    assert apih.json()["status"] == "ok"
    assert apih.headers["cache-control"] == "no-store"


def test_production_config_validation_blocks_dev_defaults():
    insecure_prod = Settings(
        app_env="production",
        strict_prod_checks=True,
        wesal_public_url="",
        crm_base_url="http://localhost:8000",
        allow_standalone_auth=True,
    )
    with pytest.raises(RuntimeError, match="Production security check failed"):
        validate_production_config(insecure_prod)

    valid_prod = Settings(
        app_env="production",
        strict_prod_checks=True,
        internal_service_key="a" * 48,
        webhook_hmac_secret="b" * 48,
        wesal_public_url="https://ai.example.com",
        crm_base_url="https://crm.example.com",
        allow_standalone_auth=False,
    )
    assert validate_production_config(valid_prod) == []


def test_subscription_expiry_and_member_revocation_blocked_immediately():
    client = TestClient(app)
    future_iso = (datetime.now(UTC) + timedelta(days=7)).isoformat()
    tok = _provision_and_login(
        client,
        company_id=91,
        subscription_status="active",
        subscription_expires_at=future_iso,
    )

    ok_res = client.get("/api/v1/crm/pitch/workspace", headers={"Authorization": f"Bearer {tok}"})
    assert ok_res.status_code == 200

    # Sync expired subscription timestamp -> immediately blocks 403
    past_iso = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    connection_repo.upsert_connection(
        company_id=91,
        workspace_id="wesal_co_91",
        company_name="ProdCo Pvt Ltd",
        slug="prodco",
        plan_slug="starter",
        selected_ai="wesal_ai",
        monthly_run_limit=200,
        subscription_status="active",
        subscription_expires_at=past_iso,
        crm_base_url="https://crm.prodco.test",
    )
    exp_res = client.get("/api/v1/crm/pitch/workspace", headers={"Authorization": f"Bearer {tok}"})
    assert exp_res.status_code == 403
    assert "expired" in exp_res.json()["detail"].lower()

    # Renew subscription -> access restored, then deactivate member -> blocked 403
    connection_repo.upsert_connection(
        company_id=91,
        workspace_id="wesal_co_91",
        company_name="ProdCo Pvt Ltd",
        slug="prodco",
        plan_slug="starter",
        selected_ai="wesal_ai",
        monthly_run_limit=200,
        subscription_status="active",
        subscription_expires_at=future_iso,
        crm_base_url="https://crm.prodco.test",
    )
    store.workspace_members.update_one(
        {"company_id": 91, "email": "owner@prodco.test"},
        {"$set": {"is_active": False}},
    )
    revoked_member = client.get("/api/v1/crm/pitch/workspace", headers={"Authorization": f"Bearer {tok}"})
    assert revoked_member.status_code == 403
    assert "no longer has access" in revoked_member.json()["detail"].lower()


def test_monthly_run_limit_enforced_with_upgrade_link(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    client = TestClient(app)
    tok = _provision_and_login(
        client,
        company_id=92,
        plan_slug="starter",
        monthly_run_limit=2,
    )

    r1 = client.post(
        "/api/v1/crm/pitch/generate",
        headers={"Authorization": f"Bearer {tok}"},
        json={"profession": "SaaS", "weekly_ask": "Founders", "target_seconds": 30},
    )
    assert r1.status_code == 200

    r2 = client.post(
        "/api/v1/crm/pitch/generate",
        headers={"Authorization": f"Bearer {tok}"},
        json={"profession": "SaaS", "weekly_ask": "CEOs", "target_seconds": 30},
    )
    assert r2.status_code == 200

    status_res = client.get("/api/v1/connection/status", headers={"Authorization": f"Bearer {tok}"})
    assert status_res.status_code == 200
    assert status_res.json()["runs_used_month"] == 2
    assert status_res.json()["runs_remaining_month"] == 0

    # 3rd run exceeds Starter limit (2) -> 402 with CRM upgrade link
    r3 = client.post(
        "/api/v1/crm/pitch/generate",
        headers={"Authorization": f"Bearer {tok}"},
        json={"profession": "SaaS", "weekly_ask": "CTOs", "target_seconds": 30},
    )
    assert r3.status_code == 402
    assert "https://crm.prodco.test/prodco/subscription" in r3.json()["detail"]


def test_standalone_auth_disabled_in_production(monkeypatch):
    client = TestClient(app)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ALLOW_STANDALONE_AUTH", "false")
    get_settings.cache_clear()

    res = client.post(
        "/api/account/register",
        json={"email": "bypass@evil.test", "password": "Password123", "name": "Bypass"},
    )
    assert res.status_code == 403
    assert "production" in res.json()["detail"].lower()

    for blocked_path in ("/register", "/signup", "/create-account", "/admin/register", "/admin/signup"):
        blk = client.get(blocked_path)
        assert blk.status_code == 403


def test_distributed_scheduler_lock_prevents_double_execution():
    assert store.try_acquire_scheduler_lock("bg_reminder_cron", "worker_a", ttl_seconds=30) is True
    assert store.try_acquire_scheduler_lock("bg_reminder_cron", "worker_b", ttl_seconds=30) is False
    assert store.try_acquire_scheduler_lock("bg_reminder_cron", "worker_a", ttl_seconds=30) is True


def test_crm_read_cache_isolation_and_write_invalidation(monkeypatch):
    import asyncio

    from app.connectors.crm_client import CrmApiClient
    from app.services.crm_cache import crm_read_cache

    monkeypatch.setenv("CRM_READ_CACHE_FORCE", "1")
    monkeypatch.setenv("CRM_READ_CACHE_TTL_SECONDS", "60")
    crm_read_cache.clear()

    calls = {"get_leads": 0, "post_leads": 0}

    async def fake_request(method: str, url: str, **_kw) -> httpx.Response:
        if method == "GET" and url.endswith("/api/v1/leads"):
            calls["get_leads"] += 1
            return httpx.Response(
                200,
                json={"ok": True, "data": {"items": [{"id": 1}], "count": 1, "total": 142}},
            )
        if method == "POST" and url.endswith("/api/v1/leads"):
            calls["post_leads"] += 1
            return httpx.Response(201, json={"ok": True, "id": 99, "data": {"id": 99}})
        return httpx.Response(200, json={"ok": True})

    mock_http = MagicMock()
    mock_http.__aenter__.return_value.request.side_effect = fake_request

    async def _exercise():
        with patch("app.connectors.crm_client.httpx.AsyncClient", return_value=mock_http):
            c_admin = CrmApiClient(crm_token="tok_admin_co10", company_id=10)
            r1 = await c_admin.list_leads(limit=250)
            r2 = await c_admin.list_leads(limit=250)
            assert r1["data"]["total"] == 142
            assert r2["data"]["total"] == 142
            assert calls["get_leads"] == 1  # Cache hit on 2nd read!

            # Different user token (restricted rep) gets isolated cache key -> must not reuse admin cache
            c_rep = CrmApiClient(crm_token="tok_rep_co10", company_id=10)
            await c_rep.list_leads(limit=250)
            assert calls["get_leads"] == 2

            # Write mutation invalidates company 10 cache -> next GET fetches fresh from CRM
            await c_admin.create_lead({"name": "New Lead"}, idempotency_key="idem_cache_test_1")
            assert calls["post_leads"] == 1
            await c_admin.list_leads(limit=250)
            assert calls["get_leads"] == 3

            # Explicit bypass_cache skips cached entry
            c_admin.bypass_cache = True
            await c_admin.list_leads(limit=250)
            assert calls["get_leads"] == 4

    asyncio.run(_exercise())
    crm_read_cache.clear()
