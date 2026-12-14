"""Tests for Referral & Training Tracking + Automated Sunday Executive Reports."""

from __future__ import annotations

import io
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.db import store  # noqa: E402
from app.repositories.connections import connection_repo  # noqa: E402
from app.services.crm_auth import get_session_account  # noqa: E402
from app.services.referral_reporting import run_sunday_weekly_reports_tick  # noqa: E402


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


def _create_crm_session(*, company_id: int = 101, crm_user_id: int = 1, role_name: str = "Super Admin") -> str:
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
                    "company_name": f"Webvision Org {company_id}",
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
    sso_tok = f"sso_{company_id}_{crm_user_id}_tok_rep_445566"
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_sync):
        exch = client.post("/api/v1/auth/sso-exchange", json={"sso_token": sso_tok})
        assert exch.status_code == 200
        return exch.json()["token"]


def test_reports_tracking_endpoints_require_auth():
    client = TestClient(app)
    assert client.get("/api/v1/crm/reports/workspace").status_code == 401
    assert client.post("/api/v1/crm/reports/referrals", json={"partner_name": "X"}).status_code == 401
    assert client.post("/api/v1/crm/reports/trainings", json={"title": "MSP"}).status_code == 401
    assert client.post("/api/v1/crm/reports/sunday-summary/generate").status_code == 401
    assert client.get("/api/v1/crm/reports/export-xlsx").status_code == 401


def test_referrals_given_vs_received_training_and_inactivity_scorecard(monkeypatch):
    tok = _create_crm_session(company_id=101, crm_user_id=11)
    client = TestClient(app)
    monkeypatch.setenv("OPENAI_API_KEY", "")

    # Seed an inactive presenter profile + a referral from AI Inbox
    store.pitch_profiles.update_one(
        {"company_id": 101, "member_id": "mbr_idle"},
        {
            "$set": {
                "company_id": 101,
                "member_id": "mbr_idle",
                "member_name": "Idle Member",
                "profession": "Packaging",
            }
        },
        upsert=True,
    )
    fake_inbox = [
        {
            "id": 901,
            "sender": "Partner Suresh",
            "handle": "suresh@partner.com",
            "is_referral": True,
            "referral_meta": {
                "referrer": {"name": "Partner Suresh", "email": "suresh@partner.com", "group_tag": "BNI"},
                "prospects": [{"name": "Vikram Textile", "company": "Vikram Mills", "lead_code": "LD-901"}],
            },
        }
    ]
    app.state.get_company_inbox_rows = lambda cid: fake_inbox if int(cid) == 101 else []

    # Log 1 manual referral GIVEN & 1 missed + 1 attended training
    r_given = client.post(
        "/api/v1/crm/reports/referrals",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "direction": "given",
            "member_id": "default",
            "member_name": "User 11",
            "partner_name": "Amit Solar",
            "group_tag": "BNI Achievers",
            "prospect_name": "=FormulaClient",
            "prospect_company": "Surat Dyeing",
            "deal_value": 150000,
            "stage": "quoted",
        },
    )
    assert r_given.status_code == 200
    ref_id = r_given.json()["referral"]["ref_id"]

    # Upgrade stage to WON and edit deal value
    r_patch = client.patch(
        f"/api/v1/crm/reports/referrals/{ref_id}",
        headers={"Authorization": f"Bearer {tok}"},
        json={"stage": "won", "deal_value": 175000, "notes": "Closed fast"},
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["referral"]["stage"] == "won"
    assert r_patch.json()["referral"]["deal_value"] == 175000.0

    # Trainings: 1 missed, 1 attended
    t1 = client.post(
        "/api/v1/crm/reports/trainings",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "title": "MSP Core Training",
            "member_id": "mbr_idle",
            "member_name": "Idle Member",
            "attendance_status": "missed",
        },
    )
    assert t1.status_code == 200
    t2 = client.post(
        "/api/v1/crm/reports/trainings",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "title": "30s Pitch Workshop",
            "member_id": "default",
            "member_name": "User 11",
            "attendance_status": "attended",
        },
    )
    assert t2.status_code == 200
    trn2_id = t2.json()["training"]["training_id"]

    # Toggle t2 attendance -> missed
    t2_upd = client.patch(
        f"/api/v1/crm/reports/trainings/{trn2_id}",
        headers={"Authorization": f"Bearer {tok}"},
        json={"attendance_status": "missed"},
    )
    assert t2_upd.status_code == 200
    assert t2_upd.json()["training"]["credits_earned"] == 0

    ws = client.get("/api/v1/crm/reports/workspace", headers={"Authorization": f"Bearer {tok}"}).json()
    k = ws["kpis"]
    assert k["referrals_given"] == 1
    assert k["referrals_received"] == 1
    assert k["won_referrals"] == 1
    assert k["referral_revenue"] == 175000.0
    assert k["missed_trainings_count"] == 2
    assert k["inactive_members_count"] >= 1
    assert any(m["member_name"] == "Idle Member" and m["activity_status"] == "Inactive" for m in ws["scorecard"])


def test_sunday_summary_stream_xlsx_export_and_scheduler(monkeypatch):
    tok = _create_crm_session(company_id=101, crm_user_id=12)
    client = TestClient(app)
    monkeypatch.setenv("OPENAI_API_KEY", "")
    app.state.get_company_inbox_rows = lambda _cid: []

    # Seed an appointment + pending follow-up + won referral
    store.appointments.update_one(
        {"company_id": 101, "appointment_id": "apt_1"},
        {"$set": {"company_id": 101, "appointment_id": "apt_1", "status": "completed", "meeting_type": "1-2-1"}},
        upsert=True,
    )
    store.followup_entries.update_one(
        {"company_id": 101, "followup_key": "fu_1"},
        {"$set": {"company_id": 101, "followup_key": "fu_1", "status": "due"}},
        upsert=True,
    )
    client.post(
        "/api/v1/crm/reports/referrals",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "direction": "given",
            "partner_name": "Kiran",
            "prospect_name": "=1+1",
            "deal_value": 50000,
            "stage": "won",
        },
    )

    with client.stream(
        "POST", "/api/v1/crm/reports/sunday-summary/generate-stream", headers={"Authorization": f"Bearer {tok}"}
    ) as resp:
        assert resp.status_code == 200
        events = [
            json.loads(ln[5:].strip()) for ln in resp.iter_lines() if isinstance(ln, str) and ln.startswith("data:")
        ]

    steps = [e.get("step") for e in events if e.get("type") == "progress"]
    assert "collect" in steps
    assert "referrals" in steps
    assert "ai_summarize" in steps
    done_ev = next(e for e in events if e.get("type") == "done")
    rep = done_ev["report"]
    assert "SUNDAY WEEKLY EXECUTIVE SUMMARY" in rep["summary_text"]
    assert rep["snapshot"]["meetings_completed"] == 1
    assert rep["snapshot"]["followups_pending"] == 1
    assert rep["snapshot"]["referrals_given"] == 1

    # Emergency stop share guard
    async def fake_share(**kwargs):
        assert kwargs["emergency_stop"] is True
        yield {"type": "error", "step": "dispatch", "error_code": "emergency_stop", "message": "Stopped."}

    app.state.emergency_stop = True
    with patch("app.api.v1.crm_reports.stream_appointment_share_delivery", side_effect=fake_share):
        with client.stream(
            "POST",
            f"/api/v1/crm/reports/sunday-summary/{rep['report_id']}/share-stream",
            headers={"Authorization": f"Bearer {tok}"},
            json={"channel": "whatsapp", "recipient": "+919825011223"},
        ) as sh:
            sh_ev = [
                json.loads(ln[5:].strip()) for ln in sh.iter_lines() if isinstance(ln, str) and ln.startswith("data:")
            ]
    assert sh_ev and sh_ev[0]["error_code"] == "emergency_stop"

    # Excel workbook download & CSV formula neutralization
    xlsx_res = client.get("/api/v1/crm/reports/export-xlsx", headers={"Authorization": f"Bearer {tok}"})
    assert xlsx_res.status_code == 200
    assert xlsx_res.content[:2] == b"PK"
    wb = load_workbook(io.BytesIO(xlsx_res.content))
    assert wb.sheetnames == [
        "Member Scorecard",
        "Referral Ledger",
        "Training Tracker",
        "Sunday Summaries",
        "Daily Video Tracker",
    ]
    ledger_vals = [cell.value for row in wb["Referral Ledger"].iter_rows(min_row=2) for cell in row]
    assert "'=1+1" in ledger_vals

    # Automated Sunday scheduler tick (Sunday 21:00 IST)
    import asyncio

    fake_sunday = datetime(2026, 12, 13, 21, 15, tzinfo=UTC)  # Dec 13, 2026 is Sunday
    with patch("app.services.referral_reporting.datetime") as dt_mock:
        dt_mock.now.return_value = fake_sunday
        dt_mock.strptime.side_effect = datetime.strptime
        dt_mock.fromisoformat.side_effect = datetime.fromisoformat
        ran = asyncio.run(run_sunday_weekly_reports_tick())
        assert ran >= 1
        ran_again = asyncio.run(run_sunday_weekly_reports_tick())
        assert ran_again == 0  # idempotent same week


def test_reports_cross_tenant_isolation_and_html():
    tok_a = _create_crm_session(company_id=101, crm_user_id=1)
    tok_b = _create_crm_session(company_id=202, crm_user_id=2)
    client = TestClient(app)
    app.state.get_company_inbox_rows = lambda _cid: []

    ref_a = client.post(
        "/api/v1/crm/reports/referrals",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"direction": "given", "partner_name": "Secret A", "prospect_name": "Client A"},
    ).json()["referral"]["ref_id"]
    trn_a = client.post(
        "/api/v1/crm/reports/trainings",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"title": "Org A Training", "member_name": "User A"},
    ).json()["training"]["training_id"]
    rep_a = client.post(
        "/api/v1/crm/reports/sunday-summary/generate",
        headers={"Authorization": f"Bearer {tok_a}"},
    ).json()["report"]["report_id"]

    ws_b = client.get("/api/v1/crm/reports/workspace", headers={"Authorization": f"Bearer {tok_b}"}).json()
    assert all(r["ref_id"] != ref_a for r in ws_b["referrals"])
    assert all(t["training_id"] != trn_a for t in ws_b["trainings"])
    assert all(s["report_id"] != rep_a for s in ws_b["sunday_reports"])

    assert (
        client.patch(
            f"/api/v1/crm/reports/referrals/{ref_a}",
            headers={"Authorization": f"Bearer {tok_b}"},
            json={"stage": "won"},
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/v1/crm/reports/referrals/{ref_a}", headers={"Authorization": f"Bearer {tok_b}"}
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/crm/reports/trainings/{trn_a}",
            headers={"Authorization": f"Bearer {tok_b}"},
            json={"attendance_status": "missed"},
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/v1/crm/reports/trainings/{trn_a}", headers={"Authorization": f"Bearer {tok_b}"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/crm/reports/sunday-summary/{rep_a}/share-stream",
            headers={"Authorization": f"Bearer {tok_b}"},
            json={"channel": "whatsapp", "recipient": "+919825011223"},
        ).status_code
        == 404
    )

    html = client.get("/admin/reports").text
    assert 'id="rep-pane-sunday"' in html
    assert 'id="rep-ref-table"' in html
    assert 'id="rep-scorecard-body"' in html
    assert 'id="rep-trn-tbody"' in html
    assert 'id="rep-sc-filters"' in html
    assert 'id="rep-sunday-pagination"' in html
    assert 'id="rep-sc-pagination"' in html
    assert 'id="rep-trn-pagination"' in html
    assert 'id="rep-feed-pagination"' in html
    assert 'class="crm-ent-table"' in html
    assert 'id="rep-sunday-print-btn"' in html
    assert 'id="rep-member-datalist"' in html
    assert "/assets/css/admin.css?v=64" in html
    assert "/assets/js/admin.js?v=102" in html
    assert (
        client.post(
            "/api/v1/crm/reports/settings",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "auto_send_manager_whatsapp": True,
                "manager_phone": "",
                "auto_send_manager_email": False,
                "manager_email": "",
                "sunday_send_hour_ist": 19,
                "sunday_send_minute_ist": 0,
                "inactive_days_threshold": 14,
            },
        ).status_code
        == 422
    )
    assert (
        client.delete(
            f"/api/v1/crm/reports/sunday-summary/{rep_a}", headers={"Authorization": f"Bearer {tok_b}"}
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/v1/crm/reports/sunday-summary/{rep_a}", headers={"Authorization": f"Bearer {tok_a}"}
        ).status_code
        == 200
    )
