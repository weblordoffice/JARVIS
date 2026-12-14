"""Day 13, 14 & 15 tests: Notifications Bell, Safe Batch Approve, Digest, CSV Formula Sanitization, Self-Fix & Ctrl+K Shell."""

from __future__ import annotations

import csv
import io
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
from app.services.crm_auth import get_session_account  # noqa: E402
from app.services.notifications_digest import csv_safe_cell  # noqa: E402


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
    with patch("app.core.security.verify_runtime_crm_entitlement", side_effect=lambda tok: get_session_account(tok)):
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


def test_day13_notifications_tenant_isolated_and_graceful_on_crm_offline():
    client = TestClient(app)
    tok_101 = _create_crm_session(company_id=101, crm_user_id=1, role_name="Super Admin", crm_token="tok_101")
    tok_202 = _create_crm_session(company_id=202, crm_user_id=2, role_name="Super Admin", crm_token="tok_202")

    store.sla_alerts.insert_one(
        {
            "alert_id": "sla_a",
            "alert_key": "k_101",
            "company_id": 101,
            "case_title": "Urgent PO #101",
            "level": "escalated",
            "status": "open",
            "summary": "Past SLA time",
        }
    )
    store.workflow_exceptions.insert_one(
        {
            "exception_id": "exc_a",
            "company_id": 101,
            "action": "send_clarification",
            "status": "open",
            "readable_reason": "Gateway timeout",
        }
    )

    with patch(
        "app.connectors.crm_client.CrmApiClient.list_approvals",
        new=AsyncMock(return_value={"data": {"items": [{"approval_id": "apr_1", "title": "Reply to Rajesh"}]}}),
    ):
        r101 = client.get("/api/v1/crm/notifications", headers={"Authorization": f"Bearer {tok_101}"})
        assert r101.status_code == 200
        d101 = r101.json()
        assert d101["total_count"] == 3
        assert d101["crm_degraded"] is False

    # Company 202 sees zero from 101, even if CRM is offline
    with patch(
        "app.connectors.crm_client.CrmApiClient.list_approvals", new=AsyncMock(side_effect=httpx.ConnectError("down"))
    ):
        r202 = client.get("/api/v1/crm/notifications", headers={"Authorization": f"Bearer {tok_202}"})
        assert r202.status_code == 200
        d202 = r202.json()
        assert d202["total_count"] == 0
        assert d202["crm_degraded"] is True


def test_day13_batch_approve_allows_replies_and_blocks_commercial_orders():
    client = TestClient(app)
    tok = _create_crm_session(company_id=101, crm_user_id=10, role_name="Super Admin", crm_token="tok_101")

    pending_pool = [
        {"approval_id": "apr_rep_1", "action": "send_customer_reply", "requested_by_user_id": 2},
        {"approval_id": "apr_rep_2", "action": "send_clarification", "requested_by_user_id": 2},
        {"approval_id": "apr_pi_1", "action": "create_proforma_invoice", "requested_by_user_id": 2},
        {"approval_id": "apr_ord_1", "action": "create_sales_order", "requested_by_user_id": 2},
        {"approval_id": "apr_ov_1", "action": "approve_po_mismatch_override", "requested_by_user_id": 2},
    ]

    decide_exec_spy = AsyncMock(return_value={"result": {"status": "sent"}})

    with (
        patch(
            "app.connectors.crm_client.CrmApiClient.list_approvals",
            new=AsyncMock(return_value={"data": {"items": pending_pool}}),
        ),
        patch("app.services.notifications_digest.decide_and_execute_approval", new=decide_exec_spy),
    ):
        # 1. Mixed batch with a commercial PI/Order -> 403 and ZERO executions
        for bad_id in ("apr_pi_1", "apr_ord_1", "apr_ov_1"):
            bad_res = client.post(
                "/api/v1/crm/approvals/batch-decision",
                headers={"Authorization": f"Bearer {tok}"},
                json={"approval_ids": ["apr_rep_1", bad_id]},
            )
            assert bad_res.status_code == 403
            assert decide_exec_spy.call_count == 0

        # 2. Safe replies only -> approves both
        ok_res = client.post(
            "/api/v1/crm/approvals/batch-decision",
            headers={"Authorization": f"Bearer {tok}"},
            json={"approval_ids": ["apr_rep_1", "apr_rep_2"]},
        )
        assert ok_res.status_code == 200
        assert ok_res.json()["approved_count"] == 2
        assert decide_exec_spy.call_count == 2

        # 3. Two-person check active & requester == approver -> 403
        store.automation_policies.insert_one(
            {
                "company_id": 101,
                "policy_key": "company_default",
                "permission_guards": {"two_person_check": True, "require_live_crm_check": False},
            }
        )
        pending_self = [{"approval_id": "apr_self", "action": "send_customer_reply", "requested_by_user_id": 10}]
        with patch(
            "app.connectors.crm_client.CrmApiClient.list_approvals",
            new=AsyncMock(return_value={"data": {"items": pending_self}}),
        ):
            self_res = client.post(
                "/api/v1/crm/approvals/batch-decision",
                headers={"Authorization": f"Bearer {tok}"},
                json={"approval_ids": ["apr_self"]},
            )
            assert self_res.status_code == 403


def test_day13_daily_digest_and_role_permissions():
    client = TestClient(app)
    tok_mgr = _create_crm_session(company_id=301, crm_user_id=5, role_name="Manager", crm_token="tok_m")
    tok_rep = _create_crm_session(company_id=301, crm_user_id=6, role_name="Sales Executive", crm_token="tok_r")

    store.business_cases.insert_one(
        {
            "case_id": "c_blk",
            "company_id": 301,
            "status": "blocked",
            "handoff_task_id": 55,
            "handoff_task_status": "pending",
        }
    )

    with patch(
        "app.connectors.crm_client.CrmApiClient.list_approvals",
        new=AsyncMock(return_value={"data": {"items": [{"approval_id": "a1"}]}}),
    ):
        get_res = client.get("/api/v1/crm/digest", headers={"Authorization": f"Bearer {tok_rep}"})
        assert get_res.status_code == 200
        dig = get_res.json()["digest"]
        assert dig["counts"]["pending_approvals"] == 1
        assert dig["counts"]["blocked_pos"] == 1
        assert dig["counts"]["overdue_handoffs"] == 1
        assert "Morning Summary" in dig["summary_text"]

        # Member cannot save/dispatch digest; Manager can
        assert client.post("/api/v1/crm/digest", headers={"Authorization": f"Bearer {tok_rep}"}).status_code == 403
        post_res = client.post("/api/v1/crm/digest", headers={"Authorization": f"Bearer {tok_mgr}"})
        assert post_res.status_code == 200
        assert post_res.json()["digest"]["snapshot_key"].startswith("digest_")


def test_day14_csv_export_escapes_formulas_and_isolates_tenant():
    assert csv_safe_cell("=CMD|'/C calc'!A0") == "'=CMD|'/C calc'!A0"
    assert csv_safe_cell("+1+1") == "'+1+1"
    assert csv_safe_cell("-2+3") == "'-2+3"
    assert csv_safe_cell("@SUM(1,2)") == "'@SUM(1,2)"
    assert csv_safe_cell("Normal Title") == "Normal Title"

    client = TestClient(app)
    tok_101 = _create_crm_session(company_id=101, crm_user_id=1, role_name="Super Admin", crm_token="tok_101")

    store.business_cases.insert_one(
        {
            "case_id": "case_csv_1",
            "company_id": 101,
            "title": '=HYPERLINK("http://evil","Click")',
            "quote_number": "QT-101",
            "pi_number": "PI-101",
            "status": "completed",
            "workflow_stage": "completed",
        }
    )
    store.business_cases.insert_one(
        {
            "case_id": "case_csv_other",
            "company_id": 202,
            "title": "SECRET ORG 202 DEAL",
            "quote_number": "QT-202",
            "status": "completed",
            "workflow_stage": "completed",
        }
    )

    res = client.get("/api/v1/crm/metrics/export", headers={"Authorization": f"Bearer {tok_101}"})
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")
    assert res.headers.get("x-content-type-options") == "nosniff"
    text = res.content.decode("utf-8-sig")
    assert "SECRET ORG 202 DEAL" not in text
    assert "'=HYPERLINK" in text

    rows = list(csv.reader(io.StringIO(text)))
    assert any(r and r[0] == "case_csv_1" and r[1].startswith("'=") for r in rows)


def test_day14_15_self_fix_and_ui_shell_markers():
    client = TestClient(app)
    tok = _create_crm_session(company_id=401, crm_user_id=1, role_name="Super Admin", crm_token="tok_401")

    with patch(
        "app.connectors.crm_client.CrmApiClient.get_channel_status",
        new=AsyncMock(return_value={"data": {"whatsapp": {"connected": False}, "email": {"connected": False}}}),
    ):
        sf = client.get("/api/v1/crm/self-fix", headers={"Authorization": f"Bearer {tok}"})
    assert sf.status_code == 200
    keys = {c["key"] for c in sf.json()["cards"]}
    assert "channels_disconnected" in keys
    assert "rules_paused" in keys

    home_html = client.get("/admin").text
    assert 'id="top-bell-popover"' in home_html
    assert 'id="quick-jump-modal"' in home_html
    assert 'id="desk-slash-menu"' in home_html
    assert 'id="mobile-bottom-dock"' in home_html
    assert 'id="myday-selffix-card"' in home_html
    assert 'class="home-low"' not in home_html
    assert 'class="tiles"' not in home_html

    # Unused legacy standalone routes redirect cleanly instead of serving stale duplicates
    assert client.get("/admin/devices", follow_redirects=False).status_code == 307
    assert client.get("/admin/gmail", follow_redirects=False).status_code == 307
    assert client.get("/admin/whatsapp", follow_redirects=False).status_code == 307
    assert client.get("/admin/alerts", follow_redirects=False).status_code == 307

    css_text = client.get("/assets/css/admin.css").text
    assert "width: 4px;" in css_text
    assert "scrollbar-width: thin;" in css_text

    appr_html = client.get("/admin/approval").text
    assert 'id="approval-batch-bar"' in appr_html
    assert 'id="appr-batch-approve-btn"' in appr_html

    rep_html = client.get("/admin/reports").text
    assert 'id="reports-digest-card"' in rep_html
    assert 'id="rep-export-csv-btn"' in rep_html
