"""Feature #2 Tests: WhatsApp Business Follow-Ups Today Sheet, Meta Approved Templates, Progress Delivery & Reply Auto-Sync."""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.connectors.crm_client import CrmApiClient  # noqa: E402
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
def reset_state():
    store._mongo_checked = True
    store._db = None
    store.reset_memory()
    app.state.emergency_stop = False
    app.state.company_emergency_stops = {}
    yield
    app.state.emergency_stop = False
    app.state.company_emergency_stops = {}


def _issue_crm_token(client: TestClient, *, company_id: int = 31, role_name: str = "Sales Manager") -> str:
    def fake_crm_sso_get(_url, **_kwargs):
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={
                "success": True,
                "context": {
                    "user_id": 21,
                    "email": "priya@webvision.in",
                    "fullname": "Priya Sharma",
                    "role_id": 2 if role_name != "Sales Rep" else 4,
                    "role_name": role_name,
                    "company_id": company_id,
                    "company_name": "Webvision Software Pvt Ltd",
                    "company_slug": "webvision",
                    "plan_slug": "enterprise",
                    "selected_ai": "both",
                    "wesal_workspace_id": f"wesal_co_{company_id}",
                    "monthly_run_limit": 1000,
                    "can_access_wesal": True,
                },
            },
        )

    mock_sync = MagicMock()
    mock_sync.__enter__.return_value.get.side_effect = fake_crm_sso_get
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_sync):
        res = client.post(
            "/api/v1/auth/sso-exchange",
            json={"sso_token": f"sso_fu_tok_{company_id}_{role_name.replace(' ', '_')}"},
        )
        assert res.status_code == 200, res.text
        return res.json()["token"]


def test_followup_today_sheet_meta_templates_send_stream_and_auto_reply(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    client = TestClient(app)
    tok = _issue_crm_token(client, company_id=31, role_name="Sales Manager")
    hdr = {"Authorization": f"Bearer {tok}"}

    today_dt = date.today()
    three_days_ago = (today_dt - timedelta(days=3)).isoformat()
    yesterday = (today_dt - timedelta(days=1)).isoformat()

    mock_crm = MagicMock(spec=CrmApiClient)
    mock_crm.list_leads = AsyncMock(
        return_value={
            "ok": True,
            "data": {
                "items": [
                    {
                        "id": 101,
                        "lead_code": "LD-0101",
                        "name": "Vikram Desai",
                        "company": "Desai Precision Tools",
                        "mobile": "9825011223",
                        "email": "vikram@desaitools.in",
                        "status": "Quotation Sent",
                        "lead_value": "250000",
                        "created_at": three_days_ago,
                    },
                    {
                        "id": 102,
                        "lead_code": "LD-0102",
                        "name": "Ananya Verma",
                        "company": "Metro Retail",
                        "mobile": "+91 98112 23344",
                        "status": "Follow-up",
                        "created_at": yesterday,
                    },
                    {
                        "id": 103,
                        "lead_code": "LD-0103",
                        "name": "Closed Deal",
                        "company": "Done Infra",
                        "mobile": "9999988888",
                        "status": "Won",
                        "created_at": three_days_ago,
                    },
                ]
            },
        }
    )
    mock_crm.list_tasks = AsyncMock(
        return_value={
            "ok": True,
            "data": {
                "items": [
                    {
                        "id": 501,
                        "lead_id": 102,
                        "title": "Confirm final delivery slot",
                        "status": "pending",
                        "due_date": yesterday,
                    }
                ]
            },
        }
    )
    mock_crm.list_quotations = AsyncMock(
        return_value={
            "ok": True,
            "data": {
                "items": [
                    {
                        "id": 301,
                        "lead_id": 101,
                        "quote_number": "QT-0301",
                        "customer_name": "Vikram Desai",
                        "status": "Sent",
                        "created_at": three_days_ago,
                    }
                ]
            },
        }
    )
    mock_crm.get_channel_status = AsyncMock(
        return_value={
            "ok": True,
            "data": {
                "whatsapp": {
                    "connected": True,
                    "display_phone": "+919900011222",
                    "verified_name": "Webvision CRM",
                }
            },
        }
    )
    mock_crm.list_whatsapp_templates = AsyncMock(
        return_value={
            "ok": True,
            "data": {
                "connected": True,
                "templates": [
                    {
                        "name": "quotation_followup_utility",
                        "language": "en_US",
                        "category": "UTILITY",
                        "status": "APPROVED",
                        "body_text": "Hi {{1}}, checking in on {{2}} shared by {{3}}. Reply here to proceed.",
                        "param_count": 3,
                        "meta_approved": True,
                    }
                ],
            },
        }
    )

    with patch("app.api.v1.crm_followups.CrmApiClient", return_value=mock_crm):
        sheet_res = client.get("/api/v1/crm/followups/sheet", headers=hdr)
        assert sheet_res.status_code == 200
        sheet = sheet_res.json()
        assert sheet["counts"]["due_today"] == 2
        assert sheet["counts"]["urgent"] == 1
        assert sheet["counts"]["meta_templates"] == 1

        # Closed 'Won' lead excluded automatically
        keys = [r["followup_key"] for r in sheet["rows"]]
        assert keys == ["lead_102", "lead_101"]

        ananya_row = sheet["rows"][0]
        assert ananya_row["urgency"] == "urgent"
        assert "overdue task" in ananya_row["reason_today"].lower()

        vikram_row = sheet["rows"][1]
        assert vikram_row["quote_number"] == "QT-0301"
        assert vikram_row["window_status"] == "template_recommended"
        assert vikram_row["selected_template"] == "quotation_followup_utility"
        assert vikram_row["template_meta_approved"] is True
        assert "Vikram" in vikram_row["draft_body"]
        assert "QT-0301" in vikram_row["draft_body"]

        # Test Enterprise-styled multi-tab Excel (.xlsx) export
        xlsx_res = client.get("/api/v1/crm/followups/export", headers=hdr)
        assert xlsx_res.status_code == 200
        assert "spreadsheetml.sheet" in xlsx_res.headers.get("content-type", "")
        import io

        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(xlsx_res.content))
        assert wb.sheetnames == ["Leads Follow-up", "Today's Follow-ups", "Urgent Leads", "Sent & Replied"]
        ws_main = wb["Leads Follow-up"]
        assert ws_main["A2"].value == "CRM Leads Follow-up"
        assert ws_main["A5"].value == "#"
        assert ws_main["B5"].value == "Lead Code"
        assert ws_main["B5"].fill.fgColor.rgb.endswith("1B365D")
        assert ws_main.freeze_panes == "D6"
        exported_codes = [ws_main.cell(row=r, column=2).value for r in (6, 7)]
        assert "LD-0102" in exported_codes
        assert "LD-0101" in exported_codes

        # Also preserve formula-safe CSV fallback (?format=csv)
        csv_res = client.get("/api/v1/crm/followups/export?format=csv", headers=hdr)
        assert csv_res.status_code == 200
        assert "Lead Code,Customer Name" in csv_res.text
        assert "LD-0101" in csv_res.text
        assert "LD-0102" in csv_res.text

    # Test AI Draft Rewrite (Friendly Hinglish)
    draft_res = client.post(
        "/api/v1/crm/followups/lead_101/draft",
        headers=hdr,
        json={
            "tone": "friendly_hinglish",
            "lead_name": "Vikram Desai",
            "company": "Desai Precision Tools",
            "reason_today": "Quotation QT-0301 open (3d)",
            "quote_number": "QT-0301",
            "stage": "Quotation Sent",
        },
    )
    assert draft_res.status_code == 200
    assert "QT-0301" in draft_res.json()["draft"]
    assert "Vikram" in draft_res.json()["draft"]

    # Test Disconnected WhatsApp -> structured SSE error + Connect CTA + Retry
    mock_deliv_off = MagicMock()
    mock_deliv_off.get_channel_status = AsyncMock(
        return_value={
            "data": {"whatsapp": {"connected": False, "connect_url": "http://localhost:8000/integrations/whatsapp"}}
        }
    )
    with patch("app.services.inbox_delivery.CrmApiClient", return_value=mock_deliv_off):
        err_stream = client.post(
            "/api/v1/crm/followups/lead_101/send-stream",
            headers=hdr,
            json={
                "recipient": "9825011223",
                "recipient_name": "Vikram Desai",
                "lead_id": 101,
                "quote_id": 301,
                "body": draft_res.json()["draft"],
                "template_name": "quotation_followup_utility",
                "template_language": "en_US",
                "template_params": ["Vikram", "Quotation QT-0301", "Webvision Software"],
            },
        )
        err_evs = [json.loads(ln[6:]) for ln in err_stream.text.splitlines() if ln.startswith("data: ")]
        assert err_evs[-1]["type"] == "error"
        assert err_evs[-1]["error_code"] == "channel_not_connected"
        assert err_evs[-1]["retryable"] is True
        assert "/integrations/whatsapp" in err_evs[-1]["action_url"]

    # Test Connected Meta Template Dispatch -> full 4-step progress SSE + Approval + sent_history
    mock_deliv_ok = MagicMock()
    mock_deliv_ok.get_channel_status = AsyncMock(
        return_value={"data": {"whatsapp": {"connected": True, "display_phone": "+919900011222"}}}
    )
    mock_deliv_ok.create_approval = AsyncMock(return_value={"data": {"approval_id": "apr_wa_fu_1"}})
    mock_deliv_ok.decide_approval = AsyncMock(return_value={"data": {"decision": "approved"}})
    mock_deliv_ok.send_message = AsyncMock(
        return_value={
            "data": {"message_id": "msg_fu_1", "provider_message_id": "wamid.fu_101", "delivery_status": "sent"}
        }
    )
    with patch("app.services.inbox_delivery.CrmApiClient", return_value=mock_deliv_ok):
        ok_stream = client.post(
            "/api/v1/crm/followups/lead_101/send-stream",
            headers=hdr,
            json={
                "recipient": "9825011223",
                "recipient_name": "Vikram Desai",
                "lead_id": 101,
                "quote_id": 301,
                "body": "Hi Vikram, checking in on Quotation QT-0301.",
                "template_name": "quotation_followup_utility",
                "template_language": "en_US",
                "template_params": ["Vikram", "Quotation QT-0301", "Webvision Software"],
            },
        )
        ok_evs = [json.loads(ln[6:]) for ln in ok_stream.text.splitlines() if ln.startswith("data: ")]
        assert [e.get("step") for e in ok_evs if e.get("type") == "progress"] == [
            "validate",
            "channel_check",
            "dispatch",
        ]
        assert ok_evs[-1]["type"] == "done"
        assert ok_evs[-1]["progress"] == 100
        assert ok_evs[-1]["provider_message_id"] == "wamid.fu_101"

        sent_payload = mock_deliv_ok.send_message.await_args.args[0]
        assert sent_payload["template_name"] == "quotation_followup_utility"
        assert sent_payload["template_params"] == ["Vikram", "Quotation QT-0301", "Webvision Software"]

    # Sheet now marks lead_101 as 'sent'
    with patch("app.api.v1.crm_followups.CrmApiClient", return_value=mock_crm):
        after_send = client.get("/api/v1/crm/followups/sheet", headers=hdr).json()
        row_101 = next(r for r in after_send["rows"] if r["followup_key"] == "lead_101")
        assert row_101["status"] == "sent"
        assert row_101["sent_count"] == 1

    # Inbound WhatsApp message from Vikram auto-updates sheet row status to 'replied'
    client.post(
        "/api/inbox",
        headers=hdr,
        json={
            "sender": "Vikram Desai",
            "handle": "+91 98250 11223",
            "channel": "whatsapp",
            "body": "Haan ji please share final PDF tomorrow morning",
        },
    )
    with patch("app.api.v1.crm_followups.CrmApiClient", return_value=mock_crm):
        after_reply = client.get("/api/v1/crm/followups/sheet", headers=hdr).json()
        row_101_rep = next(r for r in after_reply["rows"] if r["followup_key"] == "lead_101")
        assert row_101_rep["status"] == "replied"
        assert "final pdf" in row_101_rep["last_reply_preview"].lower()


def test_followup_snooze_permissions_and_ui_presence():
    client = TestClient(app)
    rep_tok = _issue_crm_token(client, company_id=32, role_name="Sales Rep")
    mgr_tok = _issue_crm_token(client, company_id=32, role_name="Sales Manager")

    # Member cannot modify company-wide Follow-Up settings
    denied = client.put(
        "/api/v1/crm/followups/settings",
        headers={"Authorization": f"Bearer {rep_tok}"},
        json={"stale_quote_days": 5},
    )
    assert denied.status_code == 403

    # Manager can save Follow-Up settings
    saved = client.put(
        "/api/v1/crm/followups/settings",
        headers={"Authorization": f"Bearer {mgr_tok}"},
        json={"stale_quote_days": 4, "daily_limit": 40, "preferred_language": "hinglish"},
    )
    assert saved.status_code == 200
    assert saved.json()["settings"]["stale_quote_days"] == 4
    assert saved.json()["settings"]["preferred_language"] == "hinglish"

    # Sales Rep can snooze a row on the sheet cleanly
    tmr = (date.today() + timedelta(days=2)).isoformat()
    snz = client.patch(
        "/api/v1/crm/followups/lead_901",
        headers={"Authorization": f"Bearer {rep_tok}"},
        json={"snooze_until": tmr, "note": "Client travelling until Friday"},
    )
    assert snz.status_code == 200
    assert snz.json()["entry"]["snooze_until"] == tmr

    # Verify /admin/followups page loads with clean CRM Sheet View, right-aligned controls, & Send Preview Modal
    page_resp = client.get("/admin/followups")
    assert page_resp.status_code == 200
    for marker in (
        'id="followups"',
        'id="fu-view-switcher"',
        'data-fu-view="sheet"',
        'data-fu-view="focus"',
        'data-fu-view="board"',
        'id="fu-view-sheet"',
        'id="fu-view-focus"',
        'id="fu-view-board"',
        'id="fu-sheet-table"',
        'id="fu-page-size"',
        'id="fu-export-btn"',
        'id="fu-settings-modal"',
        'id="fu-send-preview-modal"',
        'id="fu-prev-bubble-text"',
        'id="fu-prev-confirm-send"',
        'href="/admin/followups"',
        "fu-toolbar-right-controls",
        "fu-sheet-shell",
        "Today's Follow-Up Sheet",
        "Sheet View",
        "Focus Reader",
        "Status Board",
        "AI Ready Message",
        "Ready Templates",
        "Download Excel (.xlsx)",
    ):
        assert marker in page_resp.text

    followups_fragment = (BACKEND_DIR / "pages" / "followups" / "page.html").read_text(encoding="utf-8")
    for jargon in ("Meta Templates", "Starter Preset", "24h Window Open", "fu-excel-workbook", "fu-formula-bar"):
        assert jargon not in followups_fragment

    admin_js = (BACKEND_DIR / "static" / "js" / "admin.js").read_text(encoding="utf-8")
    admin_css = (BACKEND_DIR / "static" / "css" / "admin.css").read_text(encoding="utf-8")
    for hook in (
        "loadFollowupSheet",
        "renderFollowupFocusView",
        "renderFollowupBoardView",
        "wesal_fu_view_mode",
        "sendFollowupWithProgress",
        "fuOpenSendPreview",
        "/api/v1/crm/followups/sheet",
        "js-fu-expand",
        "fu-wa-send-btn",
        "fu-ai-cell",
    ):
        assert hook in admin_js
    for css_rule in (
        '.board[data-screen="followups"] #followups',
        ".fu-sheet-shell",
        ".fu-grid-table",
        ".fu-ai-cell",
        ".fu-wa-send-btn",
        ".fu-wa-chat-canvas",
        ".fu-focus-shell",
        ".fu-board-grid",
        "@media (max-width: 920px)",
        "@media (max-width: 640px)",
    ):
        assert css_rule in admin_css
