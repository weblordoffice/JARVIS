"""Day 2 tests: CrmApiClient retry rules (429/503 vs 403/422), RBAC read proxy, and chat lookup."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.connectors.crm_client import CrmApiClient, CrmClientError  # noqa: E402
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
def reset_store():
    store._mongo_checked = True
    store._db = None
    store.reset_memory()
    yield
    store.reset_memory()


@pytest.mark.security
def test_503_triggers_bounded_retry_while_403_and_422_fail_fast():
    async def run_503_recovery():
        calls = 0

        async def fake_request(method, url, **_kw):
            nonlocal calls
            calls += 1
            if calls < 3:
                return httpx.Response(
                    503,
                    headers={"content-type": "application/json"},
                    json={"detail": "Temporary overload"},
                )
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={"status": "ok", "id": 42, "version": 1, "data": {"id": 42, "quote_number": "QT-0042"}},
            )

        client = CrmApiClient(crm_token="tok_test", max_retries=2, backoff_seconds=0.0)
        mock_async = MagicMock()
        mock_async.__aenter__.return_value.request = fake_request
        with (
            patch("app.connectors.crm_client._candidate_crm_urls", return_value=["http://localhost:8000"]),
            patch("app.connectors.crm_client.httpx.AsyncClient", return_value=mock_async),
        ):
            res = await client.get_quotation(42)
        assert calls == 3
        assert res["data"]["quote_number"] == "QT-0042"

    asyncio.run(run_503_recovery())

    for code in (403, 422):

        async def run_fail_fast(status_code=code):
            calls = 0

            async def fake_request(method, url, **_kw):
                nonlocal calls
                calls += 1
                return httpx.Response(
                    status_code,
                    headers={"content-type": "application/json"},
                    json={"detail": f"Denied {status_code}"},
                )

            client = CrmApiClient(crm_token="tok_test", max_retries=2, backoff_seconds=0.0)
            mock_async = MagicMock()
            mock_async.__aenter__.return_value.request = fake_request
            with (
                patch("app.connectors.crm_client._candidate_crm_urls", return_value=["http://localhost:8000"]),
                patch("app.connectors.crm_client.httpx.AsyncClient", return_value=mock_async),
            ):
                with pytest.raises(CrmClientError) as exc_info:
                    await client.get_lead(99)
            assert calls == 1
            assert exc_info.value.status_code == status_code
            assert exc_info.value.retryable is False

        asyncio.run(run_fail_fast())


@pytest.mark.isolation
def test_chat_crm_read_and_proxy_enforce_session_and_propagate_citations():
    client = TestClient(app)

    # Create CRM-linked Wesal session via SSO exchange
    def fake_crm_sso_get(url: str, params: dict | None = None, headers: dict | None = None, **_kw) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={
                "success": True,
                "context": {
                    "user_id": 8,
                    "email": "exec@tenant1.test",
                    "fullname": "Sales Exec",
                    "role_id": 3,
                    "role_name": "Sales Executive",
                    "company_id": 1,
                    "company_name": "Acme Pvt Ltd",
                    "company_slug": "acme",
                    "plan_slug": "enterprise",
                    "selected_ai": "both",
                    "wesal_workspace_id": "wesal_co_1",
                    "monthly_run_limit": 2000,
                    "can_access_wesal": True,
                },
            },
        )

    mock_sync = MagicMock()
    mock_sync.__enter__.return_value.get.side_effect = fake_crm_sso_get
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_sync):
        exch = client.post("/api/v1/auth/sso-exchange", json={"sso_token": "sso_token_exec_123456"})
        assert exch.status_code == 200
        tok = exch.json()["token"]

    async def fake_async_request(method, url, params=None, headers=None, **_kw):
        assert headers["Authorization"] == "Bearer sso_token_exec_123456"
        assert "X-Request-Id" in headers
        if url.endswith("/api/v1/quotations"):
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={
                    "status": "ok",
                    "data": {
                        "items": [
                            {
                                "id": 15,
                                "quote_number": "QT-2026-0015",
                                "record_version": 2,
                                "customer_name": "Rahul Traders",
                                "status": "Pending",
                                "valid_until": "2026-12-31",
                                "totals": {"item_count": 2, "grand_total": 45000.0},
                            }
                        ]
                    },
                },
            )
        return httpx.Response(403, headers={"content-type": "application/json"}, json={"detail": "Access denied"})

    mock_async = MagicMock()
    mock_async.__aenter__.return_value.request = fake_async_request
    with (
        patch("app.connectors.crm_client._candidate_crm_urls", return_value=["http://localhost:8000"]),
        patch("app.connectors.crm_client.httpx.AsyncClient", return_value=mock_async),
    ):
        from app.services.crm_reader import try_answer_crm_read_query

        # Day 2 read helper returns formatted quotations with separated canonical id & QT- code
        body = asyncio.run(try_answer_crm_read_query("Mere pending quotations dikhao", tok))
        assert body is not None
        assert body["source"] == "crm_api"
        assert "QT-2026-0015" in body["reply"]
        assert "ID #15" in body["reply"]
        assert body["citations"][0]["id"] == 15

        # Proxy REST endpoint returns quotations and rejects unauthorized lead with exact 403
        q_proxy = client.get("/api/v1/crm/quotations", headers={"Authorization": f"Bearer {tok}"})
        assert q_proxy.status_code == 200
        assert q_proxy.json()["data"]["items"][0]["quote_number"] == "QT-2026-0015"

        denied_lead = client.get("/api/v1/crm/leads/999", headers={"Authorization": f"Bearer {tok}"})
        assert denied_lead.status_code == 403


@pytest.mark.security
@pytest.mark.isolation
def test_phase1_crm_channels_messages_leads_activities_and_tasks_proxies():
    client = TestClient(app)

    def fake_crm_sso_get(url: str, params: dict | None = None, headers: dict | None = None, **_kw) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={
                "success": True,
                "context": {
                    "user_id": 12,
                    "email": "mgr@acme.test",
                    "fullname": "Sales Manager",
                    "role_id": 2,
                    "role_name": "Sales Manager",
                    "company_id": 5,
                    "company_name": "Acme Ltd",
                    "company_slug": "acme",
                    "plan_slug": "enterprise",
                    "selected_ai": "both",
                    "wesal_workspace_id": "wesal_co_5",
                    "monthly_run_limit": 1000,
                    "can_access_wesal": True,
                },
            },
        )

    mock_sync = MagicMock()
    mock_sync.__enter__.return_value.get.side_effect = fake_crm_sso_get
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_sync):
        tok = client.post("/api/v1/auth/sso-exchange", json={"sso_token": "sso_phase1_tok_55"}).json()["token"]

    async def fake_async_request(method, url, params=None, json=None, headers=None, **_kw):
        if url.endswith("/api/v1/messages/channel-status"):
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={"status": "ok", "data": {"whatsapp": {"connected": True}, "email": {"connected": False}}},
            )
        if url.endswith("/api/v1/messages"):
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={"status": "ok", "data": {"items": [{"message_id": "m1", "channel": "whatsapp"}]}},
            )
        if url.endswith("/api/v1/leads/77") and method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={"status": "ok", "data": {"id": 77, "record_version": 4, "status": "New"}},
            )
        if url.endswith("/api/v1/leads/77") and method == "PATCH":
            assert json["expected_version"] == 4
            assert json["status"] == "Qualified"
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={"status": "ok", "data": {"id": 77, "record_version": 5, "status": "Qualified"}},
            )
        if url.endswith("/api/v1/leads/meta") and method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {"lead_types": [{"id": 2, "name": "Warm"}], "sources": [{"id": 1, "name": "Website"}]},
                },
            )
        if url.endswith("/api/v1/leads") and method == "POST":
            assert json["gst"] == "27AAAPA1234A1Z5"
            assert json["pin_code"] == "400001"
            assert json["lead_type"] == 2
            return httpx.Response(
                201,
                headers={"content-type": "application/json"},
                json={"status": "ok", "data": {"id": 88, "name": json["name"]}},
            )
        if url.endswith("/api/v1/activities") and method == "POST":
            return httpx.Response(
                201,
                headers={"content-type": "application/json"},
                json={"status": "ok", "data": {"id": 101, "title": json["title"]}},
            )
        if "/api/v1/tasks" in url and method == "GET" and not url.endswith("/202"):
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={"ok": True, "data": {"items": [{"id": 202, "title": "Send revised PI", "status": "pending"}]}},
            )
        if url.endswith("/api/v1/tasks/202") and method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={"ok": True, "data": {"id": 202, "record_version": 2, "status": "pending"}},
            )
        if url.endswith("/api/v1/tasks/202") and method == "PATCH":
            assert json["expected_version"] == 2
            assert json["status"] == "completed"
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={"ok": True, "data": {"id": 202, "record_version": 3, "status": "completed"}},
            )
        if url.endswith("/api/v1/tasks") and method == "POST":
            return httpx.Response(
                201,
                headers={"content-type": "application/json"},
                json={"status": "ok", "data": {"id": 202, "title": json["title"]}},
            )
        return httpx.Response(404, headers={"content-type": "application/json"}, json={"detail": "Not found"})

    mock_async = MagicMock()
    mock_async.__aenter__.return_value.request = fake_async_request
    hdr = {"Authorization": f"Bearer {tok}"}
    with (
        patch("app.connectors.crm_client._candidate_crm_urls", return_value=["http://localhost:8000"]),
        patch("app.connectors.crm_client.httpx.AsyncClient", return_value=mock_async),
    ):
        assert client.get("/api/v1/crm/channels/status", headers=hdr).json()["data"]["whatsapp"]["connected"] is True
        assert client.get("/api/v1/crm/leads/meta", headers=hdr).json()["data"]["lead_types"][0]["name"] == "Warm"
        assert len(client.get("/api/v1/crm/messages", headers=hdr).json()["data"]["items"]) == 1
        assert (
            client.post(
                "/api/v1/crm/leads",
                headers=hdr,
                json={
                    "name": "Priya",
                    "mobile": "9820012345",
                    "gst": "27AAAPA1234A1Z5",
                    "pin_code": "400001",
                    "lead_type": 2,
                    "address": "Andheri East, Mumbai",
                    "description": "500 units inquiry",
                },
            ).status_code
            == 200
        )
        assert (
            client.patch("/api/v1/crm/leads/77", headers=hdr, json={"status": "Qualified"}).json()["data"]["status"]
            == "Qualified"
        )
        assert (
            client.post(
                "/api/v1/crm/activities", headers=hdr, json={"lead_id": 77, "title": "Called client"}
            ).status_code
            == 200
        )
        assert client.post("/api/v1/crm/tasks", headers=hdr, json={"title": "Send revised PI"}).status_code == 200
        assert client.get("/api/v1/crm/tasks", headers=hdr).json()["data"]["items"][0]["id"] == 202
        assert (
            client.patch("/api/v1/crm/tasks/202", headers=hdr, json={"status": "completed"}).json()["data"]["status"]
            == "completed"
        )

        # Emergency stop blocks CRM mutations cleanly
        app.state.company_emergency_stops = {5: True}
        assert client.patch("/api/v1/crm/leads/77", headers=hdr, json={"status": "Lost"}).status_code == 403
        app.state.company_emergency_stops = {}
