"""Phase D tests: CRM 96-tool Copilot bridge, multi-tenant isolation, emergency stop, and UI assets."""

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
def reset_state_each_test():
    store._mongo_checked = True
    store._db = None
    store.reset_memory()
    app.state.emergency_stop = False
    yield
    app.state.emergency_stop = False
    store.reset_memory()


def _create_crm_session(*, company_id: int, crm_user_id: int, role_name: str, crm_token: str) -> str:
    client = TestClient(app)

    def fake_crm_sso_get(url: str, **_kw) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={
                "success": True,
                "context": {
                    "user_id": crm_user_id,
                    "email": f"user{crm_user_id}_org{company_id}@example.com",
                    "fullname": f"User {crm_user_id}",
                    "role_id": 1 if role_name == "Admin" else 3,
                    "role_name": role_name,
                    "company_id": company_id,
                    "company_name": f"Org {company_id}",
                    "company_slug": f"org_{company_id}",
                    "plan_slug": "enterprise",
                    "selected_ai": "both",
                    "wesal_workspace_id": f"ws_crm_{company_id}",
                    "monthly_run_limit": 5000,
                    "can_access_wesal": True,
                },
            },
        )

    mock_sync = MagicMock()
    mock_sync.__enter__.return_value.get.side_effect = fake_crm_sso_get
    sso_tok = crm_token if len(crm_token) >= 16 else f"sso_token_{crm_token}_123456"
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_sync):
        exch = client.post("/api/v1/auth/sso-exchange", json={"sso_token": sso_tok})
        assert exch.status_code == 200
        return exch.json()["token"]


@pytest.mark.isolation
def test_copilot_history_strictly_isolated_per_tenant_and_user():
    tok_c1_u1 = _create_crm_session(company_id=101, crm_user_id=1, role_name="Admin", crm_token="crm_t1")
    tok_c1_u2 = _create_crm_session(company_id=101, crm_user_id=2, role_name="Sales Executive", crm_token="crm_t2")
    tok_c2_u1 = _create_crm_session(company_id=202, crm_user_id=1, role_name="Admin", crm_token="crm_t3")

    client = TestClient(app)

    async def fake_ask(self, query: str, *, session_id=None):
        return {
            "status": "ok",
            "data": {
                "success": True,
                "session_id": 77,
                "answer": f"Scoped answer for {self.crm_token}: {query}",
                "renderer_type": "stale_leads_card",
                "data": {"leads": []},
                "response_blocks": [{"type": "narrative", "markdown": f"Result for {query}"}],
            },
        }

    with patch("app.connectors.crm_client.CrmApiClient.copilot_ask", new=fake_ask):
        r1 = client.post(
            "/api/v1/crm/copilot/ask",
            headers={"Authorization": f"Bearer {tok_c1_u1}"},
            json={"query": "Org101 User1 hot leads"},
        )
        r2 = client.post(
            "/api/v1/crm/copilot/ask",
            headers={"Authorization": f"Bearer {tok_c1_u2}"},
            json={"query": "Org101 User2 my quotes"},
        )
        r3 = client.post(
            "/api/v1/crm/copilot/ask",
            headers={"Authorization": f"Bearer {tok_c2_u1}"},
            json={"query": "Org202 User1 forecast"},
        )

    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r3.status_code == 200

    # User 1 in Org 101 sees ONLY their own turn
    h1 = client.get("/api/v1/crm/copilot/history", headers={"Authorization": f"Bearer {tok_c1_u1}"}).json()
    assert len(h1["turns"]) == 1
    assert h1["turns"][0]["query"] == "Org101 User1 hot leads"

    # User 2 in Org 101 sees ONLY their own turn (not User 1's)
    h2 = client.get("/api/v1/crm/copilot/history", headers={"Authorization": f"Bearer {tok_c1_u2}"}).json()
    assert len(h2["turns"]) == 1
    assert h2["turns"][0]["query"] == "Org101 User2 my quotes"

    # Org 202 User 1 is isolated from Org 101 even though crm_user_id is also 1
    h3 = client.get("/api/v1/crm/copilot/history", headers={"Authorization": f"Bearer {tok_c2_u1}"}).json()
    assert len(h3["turns"]) == 1
    assert h3["turns"][0]["query"] == "Org202 User1 forecast"

    # Cross-tenant X-Company-Id header spoofing rejected with 403
    spoof = client.get(
        "/api/v1/crm/copilot/history",
        headers={"Authorization": f"Bearer {tok_c1_u1}", "X-Company-Id": "202"},
    )
    assert spoof.status_code == 403

    # Clear for User 1 Org 101 does NOT affect User 2 Org 101 or Org 202
    del_res = client.delete("/api/v1/crm/copilot/history", headers={"Authorization": f"Bearer {tok_c1_u1}"})
    assert del_res.status_code == 200 and del_res.json()["deleted"] == 1
    assert (
        len(client.get("/api/v1/crm/copilot/history", headers={"Authorization": f"Bearer {tok_c1_u1}"}).json()["turns"])
        == 0
    )
    assert (
        len(client.get("/api/v1/crm/copilot/history", headers={"Authorization": f"Bearer {tok_c1_u2}"}).json()["turns"])
        == 1
    )
    assert (
        len(client.get("/api/v1/crm/copilot/history", headers={"Authorization": f"Bearer {tok_c2_u1}"}).json()["turns"])
        == 1
    )


@pytest.mark.security
def test_non_idempotent_copilot_posts_never_retry_after_connect():
    async def run_no_retry_on_503():
        calls = 0

        async def fake_request(method, url, **_kw):
            nonlocal calls
            calls += 1
            return httpx.Response(
                503,
                headers={"content-type": "application/json"},
                json={"errors": [{"message": "Overloaded"}]},
            )

        crm = CrmApiClient(crm_token="tok_post", max_retries=2, backoff_seconds=0.0)
        mock_async = MagicMock()
        mock_async.__aenter__.return_value.request = fake_request
        with (
            patch("app.connectors.crm_client._candidate_crm_urls", return_value=["http://localhost:8000"]),
            patch("app.connectors.crm_client.httpx.AsyncClient", return_value=mock_async),
        ):
            with pytest.raises(CrmClientError) as exc_info:
                await crm.copilot_confirm(
                    token="t1", nonce="n1", decision="execute", action_name="create-lead", entity_id=0
                )
        assert exc_info.value.status_code == 503
        assert calls == 1

    asyncio.run(run_no_retry_on_503())

    async def run_connect_error_fallback_succeeds():
        urls_tried: list[str] = []

        async def fake_request(method, url, **_kw):
            urls_tried.append(url)
            if "localhost" in url:
                raise httpx.ConnectError("IPv4 refused")
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={"status": "ok", "data": {"success": True, "answer": "Fallback worked"}},
            )

        crm = CrmApiClient(crm_token="tok_post", max_retries=2, backoff_seconds=0.0)
        mock_async = MagicMock()
        mock_async.__aenter__.return_value.request = fake_request
        with (
            patch(
                "app.connectors.crm_client._candidate_crm_urls",
                return_value=["http://localhost:8000", "http://[::1]:8000"],
            ),
            patch("app.connectors.crm_client.httpx.AsyncClient", return_value=mock_async),
        ):
            res = await crm.copilot_ask("Show hot leads")
        assert len(urls_tried) == 2
        assert res["data"]["answer"] == "Fallback worked"

    asyncio.run(run_connect_error_fallback_succeeds())


@pytest.mark.security
def test_emergency_stop_blocks_mutating_confirm_but_allows_dismiss():
    tok = _create_crm_session(company_id=8, crm_user_id=19, role_name="Admin", crm_token="crm_adm")
    client = TestClient(app)

    # Engage Emergency Stop via /api/control
    ctl = client.post("/api/control", json={"reply_mode": "approval", "emergency_stop": True})
    assert ctl.status_code == 200 and ctl.json()["emergency_stop"] is True

    confirm_calls = 0

    async def fake_confirm(self, **_kw):
        nonlocal confirm_calls
        confirm_calls += 1
        return {"status": "ok", "data": {"success": True, "message": "Executed"}}

    with patch("app.connectors.crm_client.CrmApiClient.copilot_confirm", new=fake_confirm):
        blocked = client.post(
            "/api/v1/crm/copilot/confirm",
            headers={"Authorization": f"Bearer {tok}"},
            json={
                "token": "hmac_tok",
                "nonce": "nonce_1",
                "decision": "execute",
                "action_name": "create-lead",
                "entity_id": 0,
                "params": {"company": "Test"},
            },
        )
        assert blocked.status_code == 403
        assert "emergency stop" in blocked.json()["detail"].lower()
        assert confirm_calls == 0

        # Dismiss remains allowed so user can cancel pending cards safely
        dismissed = client.post(
            "/api/v1/crm/copilot/confirm",
            headers={"Authorization": f"Bearer {tok}"},
            json={
                "token": "hmac_tok",
                "nonce": "nonce_1",
                "decision": "dismiss",
                "action_name": "create-lead",
                "entity_id": 0,
                "params": {},
            },
        )
        assert dismissed.status_code == 200
        assert confirm_calls == 1

    # Turn off emergency stop cleanly
    client.post("/api/control", json={"reply_mode": "approval", "emergency_stop": False})


def test_message_routes_crm_user_to_copilot_and_preserves_standalone():
    client = TestClient(app)

    # 1. Standalone user (no Bearer token) still hits local command handling cleanly
    standalone = client.post("/message", json={"text": "emergency stop"})
    assert standalone.status_code == 200
    assert standalone.json()["source"] == "local"
    assert app.state.emergency_stop is True
    client.post("/api/control", json={"reply_mode": "approval", "emergency_stop": False})

    # 2. CRM user query routes to CRM Management Copilot and stores full card payload
    tok = _create_crm_session(company_id=8, crm_user_id=19, role_name="Admin", crm_token="crm_adm")

    async def fake_ask(self, query: str, *, session_id=None):
        return {
            "status": "ok",
            "data": {
                "success": True,
                "session_id": 120,
                "answer": "Forecast revenue is ₹42.5L",
                "response_blocks": [
                    {"type": "widget", "renderer_type": "revenue_forecast_card", "data": {"total": 4250000}}
                ],
            },
        }

    with patch("app.connectors.crm_client.CrmApiClient.copilot_ask", new=fake_ask):
        res = client.post(
            "/message",
            headers={"Authorization": f"Bearer {tok}"},
            json={"text": "Forecast monthly revenue"},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["source"] == "crm_copilot"
    assert body["payload"]["response_blocks"][0]["renderer_type"] == "revenue_forecast_card"
    assert body["turn"]["query"] == "Forecast monthly revenue"


def test_desk_page_and_copilot_card_assets_served_without_sensitive_leaks():
    client = TestClient(app)
    page = client.get("/admin/desk")
    assert page.status_code == 200
    html = page.text
    assert 'id="desk-copilot-thread"' in html
    assert 'id="desk-pane-tools"' in html
    assert 'id="desk-tab-chat"' in html
    assert "/assets/css/copilot-cards.css" in html
    assert "/assets/js/copilot-cards.js" in html

    forbidden = (
        "96 CRM Tools",
        "LLM Model",
        "System Prompt",
        "gpt-4o-mini",
        "OpenAI is connected",
        "PBKDF2-SHA256",
        "FastAPI",
        "Deterministic Parse",
    )
    guided_routes = (
        "/admin",
        "/admin/desk",
        "/admin/guide",
        "/admin/inbox",
        "/admin/followups",
        "/admin/cases",
        "/admin/approval",
        "/admin/leads",
        "/admin/work",
        "/admin/reports",
        "/admin/channels",
        "/admin/rules",
        "/admin/brain",
        "/admin/people",
        "/admin/security",
        "/admin/stop",
        "/admin/health",
        "/admin/profile",
    )
    for route in guided_routes:
        resp = client.get(route)
        assert resp.status_code == 200
        assert "page-guide-box" in resp.text, f"Plain-English guide box missing on {route}"
        for leak in forbidden:
            assert leak not in resp.text, f"Sensitive or technical label '{leak}' leaked on {route}"

    css_resp = client.get("/assets/css/copilot-cards.css")
    assert css_resp.status_code == 200
    assert ".wesal-copilot-feed" in css_resp.text
    assert ".desk-view-tabs" in css_resp.text
    assert ".ent-card" in css_resp.text

    js_resp = client.get("/assets/js/copilot-cards.js")
    assert js_resp.status_code == 200
    assert "WesalCopilotCards" in js_resp.text
    assert "renderDomainGenerativeComponent" in js_resp.text

    admin_js = client.get("/assets/js/admin.js")
    assert admin_js.status_code == 200
    assert "OpenAI is connected" not in admin_js.text
    assert "96 CRM Tools" not in admin_js.text


def test_crm_token_expiry_returns_clean_reconnect_flag():
    client = TestClient(app)
    tok = _create_crm_session(company_id=8, crm_user_id=19, role_name="Admin", crm_token="crm_adm")

    async def fake_expired(self, query: str, *, session_id=None):
        raise CrmClientError(401, "Token expired", retryable=False)

    with patch("app.connectors.crm_client.CrmApiClient.copilot_ask", new=fake_expired):
        res = client.post(
            "/message",
            headers={"Authorization": f"Bearer {tok}"},
            json={"text": "Show hot leads"},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["source"] == "crm_copilot_error"
    assert body["auth_expired"] is True
    assert "Reconnect CRM Workspace" in body["reply"]


@pytest.mark.isolation
def test_activity_log_pagination_filtering_and_tenant_isolation():
    client = TestClient(app)

    # 1. Verify Activity Log UI toolbar & pagination controls on Desk & Brain + CSS/JS assets
    for route in ("/admin/desk", "/admin/brain"):
        r = client.get(route)
        assert r.status_code == 200
        assert 'id="alog-toolbar"' in r.text
        assert 'id="alog-search"' in r.text
        assert 'id="alog-page-size"' in r.text
        assert 'id="alog-pagination"' in r.text

    css_resp = client.get("/assets/css/copilot-cards.css")
    assert ".alog-card" in css_resp.text and ".alog-page-btn" in css_resp.text

    # 2. Seed 12 CRM Copilot turns for Org 101 User 1 and 1 turn for Org 202 User 1
    tok_org1 = _create_crm_session(company_id=101, crm_user_id=1, role_name="Admin", crm_token="crm_p1")
    tok_org2 = _create_crm_session(company_id=202, crm_user_id=1, role_name="Admin", crm_token="crm_p2")

    async def fake_ask(self, query: str, *, session_id=None):
        is_fail = "fail" in query.lower()
        return {
            "status": "ok",
            "data": {
                "success": not is_fail,
                "session_id": 55,
                "answer": f"Answer for {query}",
                "renderer_type": "stale_leads_card" if "lead" in query.lower() else "quotations_browser_card",
                "data": {},
            },
        }

    with patch("app.connectors.crm_client.CrmApiClient.copilot_ask", new=fake_ask):
        for i in range(1, 13):
            q = f"Fail check {i}" if i == 11 else (f"Lead item {i}" if i % 2 == 0 else f"Quote check {i}")
            r = client.post("/message", headers={"Authorization": f"Bearer {tok_org1}"}, json={"text": q})
            assert r.status_code == 200
        client.post("/message", headers={"Authorization": f"Bearer {tok_org2}"}, json={"text": "Secret Org 202 Lead"})

    # 3. Verify page=1 & page=2 with page_size=5 (newest-first!)
    p1 = client.get(
        "/api/admin/activity-log?page=1&page_size=5",
        headers={"Authorization": f"Bearer {tok_org1}"},
    ).json()
    assert p1["total"] == 12
    assert p1["total_pages"] == 3
    assert p1["page"] == 1
    assert len(p1["items"]) == 5
    assert p1["items"][0]["text"] == "Lead item 12"
    assert p1["counts"] == {"all": 12, "crm": 11, "local": 0, "errors": 1}

    p3 = client.get(
        "/api/admin/activity-log?page=3&page_size=5",
        headers={"Authorization": f"Bearer {tok_org1}"},
    ).json()
    assert len(p3["items"]) == 2
    assert p3["items"][-1]["text"] == "Quote check 1"

    # 4. Verify search q= and source= filter
    err_res = client.get(
        "/api/admin/activity-log?source=errors",
        headers={"Authorization": f"Bearer {tok_org1}"},
    ).json()
    assert err_res["total"] == 1
    assert err_res["items"][0]["text"] == "Fail check 11"

    search_res = client.get(
        "/api/admin/activity-log?q=Quote+check+5",
        headers={"Authorization": f"Bearer {tok_org1}"},
    ).json()
    assert search_res["total"] == 1
    assert search_res["items"][0]["text"] == "Quote check 5"

    # 5. Tenant isolation + scoped clear
    org2_log = client.get("/api/admin/activity-log", headers={"Authorization": f"Bearer {tok_org2}"}).json()
    assert org2_log["total"] == 1
    assert org2_log["items"][0]["text"] == "Secret Org 202 Lead"

    clr = client.delete("/api/admin/log", headers={"Authorization": f"Bearer {tok_org1}"})
    assert clr.status_code == 200
    assert client.get("/api/admin/activity-log", headers={"Authorization": f"Bearer {tok_org1}"}).json()["total"] == 0
    assert client.get("/api/admin/activity-log", headers={"Authorization": f"Bearer {tok_org2}"}).json()["total"] == 1
