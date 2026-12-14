"""Day 10 tests: 'My Day' Role-Tailored Action Hub, 3-Step Setup Checklist & Simple Sidebar Mode."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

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
def reset_state_each_test():
    store._mongo_checked = True
    store._db = None
    store.reset_memory()
    connection_repo._mem_connections = {}
    app.state.emergency_stop = False
    yield
    app.state.emergency_stop = False
    connection_repo._mem_connections = {}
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
                    "email": f"u{crm_user_id}_org{company_id}@example.com",
                    "fullname": f"User {crm_user_id}",
                    "role_id": 1 if role_name in {"Admin", "Super Admin"} else 5,
                    "role_name": role_name,
                    "company_id": company_id,
                    "company_name": f"Org {company_id}",
                    "company_slug": f"org_{company_id}",
                    "plan_slug": "enterprise",
                    "selected_ai": "both",
                    "wesal_workspace_id": f"ws_crm_{company_id}",
                    "monthly_run_limit": 500,
                    "can_access_wesal": True,
                },
            },
        )

    mock_sync = MagicMock()
    mock_sync.__enter__.return_value.get.side_effect = fake_crm_sso_get
    sso_tok = f"sso_{company_id}_{crm_user_id}_{crm_token}_123456"
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_sync):
        exch = client.post("/api/v1/auth/sso-exchange", json={"sso_token": sso_tok})
        assert exch.status_code == 200
        return exch.json()["token"]


def _mock_crm_client(approvals: list[dict] | None = None, whatsapp: bool = False, email: bool = False):
    inst = MagicMock()
    inst.list_approvals = AsyncMock(return_value={"status": "ok", "data": {"items": approvals or []}})
    inst.get_channel_status = AsyncMock(
        return_value={
            "status": "ok",
            "data": {
                "whatsapp": {"connected": whatsapp, "display_phone": "+919999999999" if whatsapp else ""},
                "email": {"connected": email, "email": "sales@org.test" if email else ""},
            },
        }
    )
    return inst


def test_my_day_requires_auth_and_enforces_tenant_isolation():
    client = TestClient(app)
    assert client.get("/api/v1/crm/my-day").status_code == 401

    tok_101 = _create_crm_session(company_id=101, crm_user_id=11, role_name="Super Admin", crm_token="crm_tok_101")
    tok_202 = _create_crm_session(company_id=202, crm_user_id=22, role_name="Super Admin", crm_token="crm_tok_202")

    store.business_cases.insert_one(
        {
            "company_id": 101,
            "case_id": "case_101_blocked",
            "title": "Acme Valves PO",
            "status": "missing_information",
            "workflow_stage": "waiting_clarification_reply",
        }
    )
    store.sla_alerts.insert_one(
        {
            "alert_id": "sla_101",
            "alert_key": "case_101_blocked:internal_wait:pending_approval",
            "company_id": 101,
            "case_id": "case_101_blocked",
            "case_title": "Acme Valves PO",
            "level": "escalated",
            "status": "open",
            "summary": "Waiting past target time",
        }
    )

    with patch("app.api.v1.crm_autonomy_day8.CrmApiClient", return_value=_mock_crm_client(approvals=[{"id": "a1"}])):
        r101 = client.get("/api/v1/crm/my-day", headers={"Authorization": f"Bearer {tok_101}"})
        assert r101.status_code == 200
        d101 = r101.json()
        cards_101 = {c["key"]: c for c in d101["action_cards"]}
        assert cards_101["pending_approvals"]["count"] == 1
        assert cards_101["needs_attention"]["count"] == 1
        assert cards_101["overdue_followups"]["count"] == 1

    with patch("app.api.v1.crm_autonomy_day8.CrmApiClient", return_value=_mock_crm_client(approvals=[])):
        r202 = client.get("/api/v1/crm/my-day", headers={"Authorization": f"Bearer {tok_202}"})
        assert r202.status_code == 200
        d202 = r202.json()
        cards_202 = {c["key"]: c for c in d202["action_cards"]}
        assert cards_202["needs_attention"]["count"] == 0
        assert cards_202["overdue_followups"]["count"] == 0
        assert d202["priority_items"] == []

        # Tenant spoofing header must be rejected
        spoof = client.get(
            "/api/v1/crm/my-day",
            headers={"Authorization": f"Bearer {tok_202}", "X-Company-Id": "101"},
        )
        assert spoof.status_code == 403


def test_my_day_role_tailored_cards_for_admin_manager_and_member():
    client = TestClient(app)
    tok_admin = _create_crm_session(company_id=301, crm_user_id=1, role_name="Super Admin", crm_token="tok_a")
    tok_mgr = _create_crm_session(company_id=301, crm_user_id=2, role_name="Manager", crm_token="tok_m")
    tok_rep = _create_crm_session(company_id=301, crm_user_id=3, role_name="Sales Executive", crm_token="tok_r")

    with patch("app.api.v1.crm_autonomy_day8.CrmApiClient", return_value=_mock_crm_client()):
        res_admin = client.get("/api/v1/crm/my-day", headers={"Authorization": f"Bearer {tok_admin}"}).json()
        res_mgr = client.get("/api/v1/crm/my-day", headers={"Authorization": f"Bearer {tok_mgr}"}).json()
        res_rep = client.get("/api/v1/crm/my-day", headers={"Authorization": f"Bearer {tok_rep}"}).json()

    assert res_admin["role_tier"] == "admin"
    assert [c["key"] for c in res_admin["action_cards"]] == [
        "pending_approvals",
        "needs_attention",
        "overdue_followups",
        "safety_rules",
    ]

    assert res_mgr["role_tier"] == "manager"
    assert [c["key"] for c in res_mgr["action_cards"]] == [
        "pending_approvals",
        "needs_attention",
        "overdue_followups",
        "team_work",
    ]

    assert res_rep["role_tier"] == "member"
    assert [c["key"] for c in res_rep["action_cards"]] == [
        "needs_attention",
        "my_work",
        "pending_approvals",
        "help_ask",
    ]


def test_my_day_setup_checklist_transitions_from_1_to_3_ready():
    client = TestClient(app)
    tok = _create_crm_session(company_id=401, crm_user_id=5, role_name="Super Admin", crm_token="tok_401")

    with patch("app.api.v1.crm_autonomy_day8.CrmApiClient", return_value=_mock_crm_client(whatsapp=False, email=False)):
        first = client.get("/api/v1/crm/my-day", headers={"Authorization": f"Bearer {tok}"}).json()
    assert first["setup_done_count"] == 1
    assert first["setup_total_count"] == 3
    assert first["setup_complete"] is False

    store.sla_policies.insert_one({"company_id": 401, "timezone": "Asia/Kolkata", "work_start_hhmm": "09:30"})
    store.automation_policies.insert_one({"company_id": 401, "policy_key": "company_default", "status": "active"})

    with patch("app.api.v1.crm_autonomy_day8.CrmApiClient", return_value=_mock_crm_client(whatsapp=True, email=False)):
        second = client.get("/api/v1/crm/my-day", headers={"Authorization": f"Bearer {tok}"}).json()
    assert second["setup_done_count"] == 3
    assert second["setup_complete"] is True
    assert all(step["done"] is True for step in second["setup_checklist"])


def test_my_day_degrades_gracefully_when_crm_is_unreachable():
    client = TestClient(app)
    tok = _create_crm_session(company_id=501, crm_user_id=9, role_name="Super Admin", crm_token="tok_501")
    store.workflow_exceptions.insert_one(
        {
            "exception_id": "exc_501",
            "company_id": 501,
            "action": "send_clarification",
            "status": "open",
            "readable_reason": "CRM timed out sending message",
        }
    )

    broken_crm = MagicMock()
    broken_crm.list_approvals = AsyncMock(side_effect=httpx.ConnectError("CRM offline"))
    broken_crm.get_channel_status = AsyncMock(side_effect=httpx.ConnectError("CRM offline"))

    with patch("app.api.v1.crm_autonomy_day8.CrmApiClient", return_value=broken_crm):
        res = client.get("/api/v1/crm/my-day", headers={"Authorization": f"Bearer {tok}"})

    assert res.status_code == 200
    body = res.json()
    assert body["crm_degraded"] is True
    cards = {c["key"]: c for c in body["action_cards"]}
    assert cards["overdue_followups"]["count"] == 1
    assert len(body["priority_items"]) == 1
    assert body["priority_items"][0]["kind"] == "send_issue"


def test_day10_ui_shell_has_simple_sidebar_and_my_day_sections():
    client = TestClient(app)
    res = client.get("/admin")
    assert res.status_code == 200
    html = res.text
    assert 'id="side-more-toggle"' in html
    assert 'id="side-more-group"' in html
    assert 'id="myday-setup-card"' in html
    assert 'id="myday-hub-card"' in html
    assert 'id="myday-actions-grid"' in html
    assert 'id="myday-priority-list"' in html
