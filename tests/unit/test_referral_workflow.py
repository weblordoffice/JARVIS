"""Tests for Partner & BNI Referral Email / WhatsApp Detection, Multi-Lead Creation & Auto Thank-You Workflow."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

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
    app.state.email_automation_prefs = {}
    app.state.referral_settings_by_company = {}
    yield
    app.state.emergency_stop = False
    app.state.company_emergency_stops = {}
    app.state.email_automation_prefs = {}
    app.state.referral_settings_by_company = {}


def _issue_crm_token(
    client: TestClient,
    *,
    company_id: int = 41,
    company_name: str = "Webvision Software Pvt Ltd",
    role_name: str = "Sales Manager",
) -> str:
    sso_token = f"sso_referral_valid_token_{company_id:04d}_{role_name.replace(' ', '_')}"

    def fake_crm_sso_get(_url, **_kwargs):
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={
                "success": True,
                "context": {
                    "user_id": 20 + company_id,
                    "email": "manager@webvision.in",
                    "fullname": "Vishal Patel",
                    "role_id": 2 if role_name != "Sales Executive" else 4,
                    "role_name": role_name,
                    "company_id": company_id,
                    "company_name": company_name,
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
        res = client.post("/api/v1/auth/sso-exchange", json={"sso_token": sso_token})
        assert res.status_code == 200, res.text
        return res.json()["token"]


def test_referral_settings_presets_custom_industry_and_rbac():
    client = TestClient(app)
    mgr_tok = _issue_crm_token(client, company_id=41, role_name="Sales Manager")
    rep_tok = _issue_crm_token(client, company_id=41, role_name="Sales Executive")

    get_res = client.get("/api/inbox/referral-settings", headers={"Authorization": f"Bearer {mgr_tok}"})
    assert get_res.status_code == 200
    body = get_res.json()
    assert "software_it" in body["presets"]
    assert "manufacturing" in body["presets"]
    assert "custom" in body["presets"]

    # Non-manager rep cannot overwrite org referral settings
    rep_post = client.post(
        "/api/inbox/referral-settings",
        headers={"Authorization": f"Bearer {rep_tok}"},
        json={"industry_key": "custom", "industry_label": "Blocked"},
    )
    assert rep_post.status_code == 403

    save_res = client.post(
        "/api/inbox/referral-settings",
        headers={"Authorization": f"Bearer {mgr_tok}"},
        json={
            "enabled": True,
            "scan_all_emails": True,
            "auto_create_referral_leads": True,
            "auto_send_thank_you": True,
            "auto_draft_client_outreach": True,
            "industry_key": "software_it",
            "industry_label": "Software, Web & App Development",
            "target_deal_types": ["Custom Software", "CRM / ERP Implementation", "AI Agents"],
            "work_description": "We build custom web software, CRM portals, and AI tools.",
            "partner_emails": [
                {"email": "amit@apexmfg.in", "name": "Amit Desai", "group_tag": "BNI Titans"},
                {"email": "9876501234", "name": "Priya BNI", "group_tag": "BNI Circle"},
            ],
        },
    )
    assert save_res.status_code == 200
    saved = save_res.json()["settings"]
    assert len(saved["partner_emails"]) == 2
    assert "AI Agents" in saved["target_deal_types"]


def test_email_bni_referral_creates_referred_leads_auto_thanks_and_sends_outreach():
    client = TestClient(app)
    tok = _issue_crm_token(client, company_id=42, company_name="Webvision Software Pvt Ltd")
    hdr = {"Authorization": f"Bearer {tok}"}

    client.post(
        "/api/inbox/referral-settings",
        headers=hdr,
        json={
            "enabled": True,
            "scan_all_emails": True,
            "auto_create_referral_leads": True,
            "auto_send_thank_you": True,
            "auto_draft_client_outreach": True,
            "industry_key": "software_it",
            "industry_label": "Software, Web & App Development",
            "target_deal_types": ["Custom Software", "CRM / ERP", "Web App"],
            "work_description": "We build custom business software, web portals, and CRM automation.",
            "partner_emails": [
                {"email": "amit@apexmfg.in", "name": "Amit Desai", "group_tag": "BNI Titans"},
            ],
        },
    )

    created_leads: list[dict] = []
    sent_messages: list[dict] = []

    async def fake_async_request(method, url, **kwargs):
        json_body = kwargs.get("json") or {}
        if "/api/v1/messages/email-inbox" in url and method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {
                        "connected": True,
                        "auth_type": "gmail_oauth",
                        "account_email": "vishal@webvision.in",
                        "items": [
                            {
                                "external_message_id": "<msg-bni-ref-1@apexmfg.in>",
                                "thread_id": "thr_bni_ref_1",
                                "sender_name": "Amit Desai",
                                "sender_email": "amit@apexmfg.in",
                                "subject": "BNI Referral: Software & CRM clients from our manufacturing network",
                                "body": (
                                    "Hi Vishal, passing 2 BNI referrals from today's chapter meeting:\n"
                                    "1. Rahul Verma at Zenith Foods needs custom software and CRM portal — rahul@zenithfoods.in, 9822011223\n"
                                    "2. Neha Kulkarni at Star Logistics needs web app dashboard — neha@starlogistics.in, 9811044556\n"
                                    "Please reach out to them."
                                ),
                                "folder": "inbox",
                            },
                            {
                                "external_message_id": "<msg-unlisted-ref-2@chamber.org>",
                                "thread_id": "thr_unlisted_ref_2",
                                "sender_name": "Suresh Mehta",
                                "sender_email": "suresh@chamber.org",
                                "subject": "Connecting you with my friend for website and mobile app",
                                "body": (
                                    "Hello, my friend Rohit Singh at Metro Retail needs a custom website and mobile app. "
                                    "Contact him at rohit@metroretail.in or 9898123456."
                                ),
                                "folder": "spam",
                            },
                        ],
                    },
                },
            )
        if "/api/v1/leads" in url and method == "GET":
            return httpx.Response(
                200, headers={"content-type": "application/json"}, json={"ok": True, "data": {"items": []}}
            )
        if url.endswith("/api/v1/leads") and method == "POST":
            created_leads.append(json_body)
            lid = 600 + len(created_leads)
            return httpx.Response(
                201,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {
                        "id": lid,
                        "lead_code": f"LD-0{lid}",
                        "name": json_body["name"],
                        "company": json_body.get("company", ""),
                        "email": json_body.get("email", ""),
                        "mobile": json_body.get("mobile", ""),
                        "source": json_body.get("source", ""),
                        "status": "New Lead",
                    },
                },
            )
        if url.endswith("/api/v1/activities") and method == "POST":
            return httpx.Response(
                201, headers={"content-type": "application/json"}, json={"ok": True, "data": {"id": 55}}
            )
        if "/api/v1/messages/channel-status" in url and method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={"ok": True, "data": {"email": {"connected": True, "email": "vishal@webvision.in"}}},
            )
        if url.endswith("/api/v1/messages") and method == "POST":
            sent_messages.append(json_body)
            return httpx.Response(
                201,
                headers={"content-type": "application/json"},
                json={"ok": True, "data": {"message_id": f"gm_ref_{len(sent_messages)}", "delivery_status": "sent"}},
            )
        return httpx.Response(404, headers={"content-type": "application/json"}, json={"detail": "Not found"})

    mock_async = MagicMock()
    mock_async.__aenter__.return_value.request = fake_async_request

    with (
        patch("app.connectors.crm_client._candidate_crm_urls", return_value=["http://localhost:8000"]),
        patch("app.connectors.crm_client.httpx.AsyncClient", return_value=mock_async),
    ):
        sync_res = client.post("/api/inbox/sync-email", headers=hdr, json={"limit": 15}).json()
        assert sync_res["synced_count"] == 2
        assert sync_res["referrals_count"] == 2
        assert sync_res["thank_you_auto_sent_count"] == 2
        assert sync_res["spam_rescued_count"] == 1
        assert sync_res["leads_created_count"] >= 2

        # Referrer partner email must NEVER be turned into a Lead
        created_emails = {str(ld.get("email") or "").lower() for ld in created_leads}
        assert "amit@apexmfg.in" not in created_emails
        assert "suresh@chamber.org" not in created_emails
        assert "rahul@zenithfoods.in" in created_emails or "rohit@metroretail.in" in created_emails

        # Auto Thank-You replies sent back to BOTH referrers on thread & preserved in sent_history
        ty_recipients = {m["recipient"].lower() for m in sent_messages}
        assert "amit@apexmfg.in" in ty_recipients
        assert "suresh@chamber.org" in ty_recipients

        bni_item = next(it for it in sync_res["items"] if it["handle"] == "amit@apexmfg.in")
        assert bni_item["is_referral"] is True
        assert bni_item["referral_status"] == "thank_you_sent"
        assert bni_item["status"] == "replied"
        assert len(bni_item["sent_history"]) == 1
        assert bni_item["sent_history"][0]["source"] == "referral_auto_thank_you"

        # 1-Tap Send Intro to first referred client
        out_res = client.post(
            f"/api/inbox/{bni_item['id']}/send-referral-outreach",
            headers=hdr,
            json={"prospect_index": 0, "channel": "email"},
        )
        assert out_res.status_code == 200
        updated_item = out_res.json()["item"]
        assert updated_item["referral_meta"]["outreach_drafts"][0]["sent"] is True

        # Partner stats updated accurately
        ref_cfg = client.get("/api/inbox/referral-settings", headers=hdr).json()["settings"]
        amit_row = ref_cfg["partner_emails"][0]
        assert amit_row["referrals_count"] == 1
        assert amit_row["leads_created_count"] >= 1


def test_whatsapp_referral_message_workflow_and_ui_presence():
    client = TestClient(app)
    tok = _issue_crm_token(client, company_id=43, company_name="Webvision Software Pvt Ltd")
    hdr = {"Authorization": f"Bearer {tok}"}

    created_leads: list[dict] = []
    wa_sent: list[dict] = []

    async def fake_async_request(method, url, **kwargs):
        json_body = kwargs.get("json") or {}
        if url.endswith("/api/v1/leads") and method == "POST":
            created_leads.append(json_body)
            return httpx.Response(
                201,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {
                        "id": 701,
                        "lead_code": "LD-0701",
                        "name": json_body["name"],
                        "email": json_body.get("email", ""),
                        "mobile": json_body.get("mobile", ""),
                        "status": "New Lead",
                    },
                },
            )
        if url.endswith("/api/v1/activities") and method == "POST":
            return httpx.Response(
                201, headers={"content-type": "application/json"}, json={"ok": True, "data": {"id": 9}}
            )
        if "/api/v1/messages/channel-status" in url and method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={"ok": True, "data": {"whatsapp": {"connected": True, "display_phone": "+919900011222"}}},
            )
        if url.endswith("/api/v1/messages") and method == "POST":
            wa_sent.append(json_body)
            return httpx.Response(
                201,
                headers={"content-type": "application/json"},
                json={"ok": True, "data": {"message_id": "wa_ty_1", "delivery_status": "sent"}},
            )
        return httpx.Response(404, headers={"content-type": "application/json"}, json={"detail": "Not found"})

    mock_async = MagicMock()
    mock_async.__aenter__.return_value.request = fake_async_request

    with (
        patch("app.connectors.crm_client._candidate_crm_urls", return_value=["http://localhost:8000"]),
        patch("app.connectors.crm_client.httpx.AsyncClient", return_value=mock_async),
    ):
        wa_res = client.post(
            "/api/inbox",
            headers=hdr,
            json={
                "sender": "Rakesh Partner",
                "handle": "+919820099887",
                "channel": "whatsapp",
                "body": "Bhai BNI referral hai: mera dost Kunal Shah needs custom ERP software for his company Alpha Trading, mobile 9876543211",
            },
        )
        assert wa_res.status_code == 200
        item = wa_res.json()
        assert item["is_referral"] is True
        assert item["referral_status"] == "thank_you_sent"
        assert item["status"] == "replied"
        assert len(item["sent_history"]) == 1
        assert len(created_leads) == 1
        assert created_leads[0]["mobile"] == "9876543211"
        assert wa_sent[0]["channel"] == "whatsapp"
        assert wa_sent[0]["recipient"] == "+919820099887"

    inbox_html = (BACKEND_DIR / "pages" / "inbox" / "page.html").read_text(encoding="utf-8")
    admin_js = (BACKEND_DIR / "static" / "js" / "admin.js").read_text(encoding="utf-8")
    admin_css = (BACKEND_DIR / "static" / "css" / "admin.css").read_text(encoding="utf-8")
    assert 'id="inbox-referral-settings-btn"' in inbox_html
    assert 'id="referral-settings-modal"' in inbox_html
    assert 'data-inbox-filter="referral"' in inbox_html
    for hook in (
        "openReferralSettingsModal",
        "js-ref-create-lead-form",
        "js-ref-send-outreach",
        "inbox-referral-pill",
        "ref-autodetect-btn",
        "ref-auto-status-banner",
    ):
        assert hook in admin_js
    assert 'id="ref-autodetect-btn"' in inbox_html
    assert 'id="ref-auto-status-banner"' in inbox_html
    assert ".inbox-referral-pill" in admin_css
    assert ".ref-drawer-box" in admin_css


def test_zero_config_auto_industry_inference_from_org_and_leads():
    client = TestClient(app)
    tok = _issue_crm_token(client, company_id=44, company_name="Apex Industrial Pumps Pvt Ltd")
    hdr = {"Authorization": f"Bearer {tok}"}

    created_leads: list[dict] = []
    sent_messages: list[dict] = []

    async def fake_async_request(method, url, **kwargs):
        json_body = kwargs.get("json") or {}
        if "/api/v1/leads" in url and method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {
                        "items": [
                            {
                                "id": 1,
                                "name": "Bharat Motors",
                                "requirement": "Hydraulic pump & CNC spare parts",
                                "notes": "Industrial machinery valve order",
                            },
                            {"id": 2, "name": "Surya Pipes", "requirement": "Submersible pump casting OEM supply"},
                        ]
                    },
                },
            )
        if "/api/v1/quotations" in url and method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {
                        "items": [
                            {"id": 10, "quote_number": "QT-101", "notes": "Centrifugal pump fabrication assembly"}
                        ]
                    },
                },
            )
        if url.endswith("/api/v1/leads") and method == "POST":
            created_leads.append(json_body)
            return httpx.Response(
                201,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {
                        "id": 801,
                        "lead_code": "LD-0801",
                        "name": json_body["name"],
                        "mobile": json_body.get("mobile", ""),
                        "status": "New Lead",
                    },
                },
            )
        if url.endswith("/api/v1/activities") and method == "POST":
            return httpx.Response(
                201, headers={"content-type": "application/json"}, json={"ok": True, "data": {"id": 19}}
            )
        if "/api/v1/messages/channel-status" in url and method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={"ok": True, "data": {"whatsapp": {"connected": True, "display_phone": "+919900011222"}}},
            )
        if url.endswith("/api/v1/messages") and method == "POST":
            sent_messages.append(json_body)
            return httpx.Response(
                201,
                headers={"content-type": "application/json"},
                json={"ok": True, "data": {"message_id": "wa_mfg_ty_1", "delivery_status": "sent"}},
            )
        return httpx.Response(404, headers={"content-type": "application/json"}, json={"detail": "Not found"})

    mock_async = MagicMock()
    mock_async.__aenter__.return_value.request = fake_async_request

    with (
        patch("app.connectors.crm_client._candidate_crm_urls", return_value=["http://localhost:8000"]),
        patch("app.connectors.crm_client.httpx.AsyncClient", return_value=mock_async),
    ):
        # User NEVER opened settings: incoming Rotary / chamber referral auto-triggers manufacturing profile!
        wa_res = client.post(
            "/api/inbox",
            headers=hdr,
            json={
                "sender": "Mahesh Rotary",
                "handle": "+919820012345",
                "channel": "whatsapp",
                "body": "bhai rotary group se mahesh bol rha hu ek party h rajesh kumar unko industrial pump & cnc parts chahiye budget 4.5L no 98250 11223",
            },
        )
        assert wa_res.status_code == 200
        item = wa_res.json()
        assert item["is_referral"] is True
        assert item["referral_status"] == "thank_you_sent"
        assert len(created_leads) == 1
        assert created_leads[0]["mobile"] == "9825011223"

        # Auto-detected profile persisted in settings
        cfg_res = client.get("/api/inbox/referral-settings", headers=hdr).json()["settings"]
        assert cfg_res["industry_key"] == "manufacturing"
        assert cfg_res["auto_configured"] is True
        assert cfg_res["manual_override"] is False
        assert cfg_res["inferred_source"] in {"ai", "crm_org_leads", "crm_leads", "org_name", "heuristic"}
        assert bool(cfg_res["inferred_summary"])

        # Re-Detect button endpoint works cleanly even after manual override
        client.post(
            "/api/inbox/referral-settings",
            headers=hdr,
            json={"industry_key": "custom", "industry_label": "Manual Test"},
        )
        redetect = client.post("/api/inbox/referral-settings/auto-detect", headers=hdr)
        assert redetect.status_code == 200
        assert redetect.json()["settings"]["industry_key"] == "manufacturing"
        assert redetect.json()["settings"]["manual_override"] is False


def test_messy_unstructured_hinglish_and_forwarded_referrals_all_groups():
    client = TestClient(app)
    tok = _issue_crm_token(client, company_id=45, company_name="Nova Web & Software Studio")
    hdr = {"Authorization": f"Bearer {tok}"}

    created_leads: list[dict] = []
    sent_messages: list[dict] = []

    async def fake_async_request(method, url, **kwargs):
        json_body = kwargs.get("json") or {}
        if "/api/v1/leads" in url and method == "GET":
            return httpx.Response(
                200, headers={"content-type": "application/json"}, json={"ok": True, "data": {"items": []}}
            )
        if "/api/v1/quotations" in url and method == "GET":
            return httpx.Response(
                200, headers={"content-type": "application/json"}, json={"ok": True, "data": {"items": []}}
            )
        if url.endswith("/api/v1/leads") and method == "POST":
            created_leads.append(json_body)
            return httpx.Response(
                201,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {
                        "id": 900 + len(created_leads),
                        "lead_code": f"LD-090{len(created_leads)}",
                        "name": json_body["name"],
                        "mobile": json_body.get("mobile", ""),
                        "status": "New Lead",
                    },
                },
            )
        if url.endswith("/api/v1/activities") and method == "POST":
            return httpx.Response(
                201, headers={"content-type": "application/json"}, json={"ok": True, "data": {"id": 22}}
            )
        if "/api/v1/messages/channel-status" in url and method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {
                        "email": {"connected": True, "email": "sales@novastudio.in"},
                        "whatsapp": {"connected": True, "display_phone": "+919800000111"},
                    },
                },
            )
        if url.endswith("/api/v1/messages") and method == "POST":
            sent_messages.append(json_body)
            return httpx.Response(
                201,
                headers={"content-type": "application/json"},
                json={"ok": True, "data": {"message_id": f"msg_{len(sent_messages)}", "delivery_status": "sent"}},
            )
        return httpx.Response(404, headers={"content-type": "application/json"}, json={"detail": "Not found"})

    mock_async = MagicMock()
    mock_async.__aenter__.return_value.request = fake_async_request

    with (
        patch("app.connectors.crm_client._candidate_crm_urls", return_value=["http://localhost:8000"]),
        patch("app.connectors.crm_client.httpx.AsyncClient", return_value=mock_async),
    ):
        # 1) Messy Hinglish WhatsApp referral with spaced 10-digit mobile & zero punctuation (no group mentioned)
        hinglish_res = client.post(
            "/api/inbox",
            headers=hdr,
            json={
                "sender": "Vikram Dost",
                "handle": "+919712345678",
                "channel": "whatsapp",
                "body": "bhai ek party h surat me unko software bnwani h website bhi chahiye no h 98250 11223 ramesh nam h",
            },
        )
        assert hinglish_res.status_code == 200
        h_item = hinglish_res.json()
        assert h_item["is_referral"] is True
        assert h_item["referral_status"] == "thank_you_sent"
        assert len(created_leads) == 1
        assert created_leads[0]["mobile"] == "9825011223"
        assert "ramesh" in created_leads[0]["name"].lower()

        # 2) Forwarded unstructured email with signature phone that must be stripped cleanly
        fwd_res = client.post(
            "/api/inbox",
            headers=hdr,
            json={
                "sender": "Rohan Chamber",
                "handle": "rohan@chamber.in",
                "channel": "gmail",
                "body": (
                    "Fwd: mr kapoor delhi metal works need crm software and erp app mo 9811223344 budget 3.5L\n"
                    "--\n"
                    "Thanks & Regards\n"
                    "Rohan Gupta\n"
                    "Chamber Member · +91 99999 88888"
                ),
            },
        )
        assert fwd_res.status_code == 200
        f_item = fwd_res.json()
        assert f_item["is_referral"] is True
        assert f_item["referral_status"] == "thank_you_sent"
        assert len(created_leads) == 2
        assert created_leads[1]["mobile"] == "9811223344"
        assert created_leads[1]["mobile"] != "9999988888"
        pr0 = f_item["referral_meta"]["referred_prospects"][0]
        lv_txt = str(pr0.get("lead_value") or created_leads[1].get("lead_value") or "").lower()
        req_txt = str(pr0.get("requirement") or created_leads[1].get("requirement") or "").lower()
        assert any(tok in f"{lv_txt} {req_txt}" for tok in ("3.5", "3,50", "350000", "lakh"))
        assert "rohan@chamber.in" in {m["recipient"].lower() for m in sent_messages}


def test_referral_outreach_stream_progress_and_expand_composer_ui():
    """Verify referral WhatsApp/Email outreach uses the exact CRM streaming delivery progress engine & enhanced expand modal UI."""
    from unittest.mock import AsyncMock

    client = TestClient(app)
    tok = _issue_crm_token(client, company_id=46, company_name="Webvision Software Studio")
    hdr = {"Authorization": f"Bearer {tok}"}

    async def fake_async_request(method, url, **kwargs):
        json_body = kwargs.get("json") or {}
        if "/api/v1/leads" in url and method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {"items": [{"id": 1, "name": "Demo Client", "description": "Custom CRM & Web Portal"}]},
                },
            )
        if "/api/v1/quotations" in url and method == "GET":
            return httpx.Response(
                200, headers={"content-type": "application/json"}, json={"ok": True, "data": {"items": []}}
            )
        if url.endswith("/api/v1/leads") and method == "POST":
            return httpx.Response(
                201,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {
                        "id": 951,
                        "lead_code": "LD-0951",
                        "name": json_body["name"],
                        "mobile": json_body.get("mobile", ""),
                        "status": "New Lead",
                    },
                },
            )
        if url.endswith("/api/v1/activities") and method == "POST":
            return httpx.Response(
                201, headers={"content-type": "application/json"}, json={"ok": True, "data": {"id": 31}}
            )
        if "/api/v1/messages/channel-status" in url and method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={"ok": True, "data": {"whatsapp": {"connected": True, "display_phone": "+919800000111"}}},
            )
        if url.endswith("/api/v1/messages") and method == "POST":
            return httpx.Response(
                201,
                headers={"content-type": "application/json"},
                json={"ok": True, "data": {"message_id": "wa_ref_ty", "delivery_status": "sent"}},
            )
        return httpx.Response(404, headers={"content-type": "application/json"}, json={"detail": "Not found"})

    mock_async = MagicMock()
    mock_async.__aenter__.return_value.request = fake_async_request

    with (
        patch("app.connectors.crm_client._candidate_crm_urls", return_value=["http://localhost:8000"]),
        patch("app.connectors.crm_client.httpx.AsyncClient", return_value=mock_async),
    ):
        wa_res = client.post(
            "/api/inbox",
            headers=hdr,
            json={
                "sender": "Anil Partner",
                "handle": "+919820011122",
                "channel": "whatsapp",
                "body": "Bhai ek party h Kunal Mehta unko crm software chahye no 9825011224",
            },
        )
        assert wa_res.status_code == 200
        item = wa_res.json()
        item_id = int(item["id"])
        out0 = item["referral_meta"]["outreach_drafts"][0]
        assert out0["preferred_channel"] == "whatsapp"

    def _parse_sse(raw_text: str) -> list[dict]:
        return [json.loads(line[6:]) for line in raw_text.splitlines() if line.startswith("data: ")]

    # 1. Disconnected WhatsApp -> structured error event with Connect link & retryable=True
    mock_crm_off = MagicMock()
    mock_crm_off.get_channel_status = AsyncMock(
        return_value={
            "data": {"whatsapp": {"connected": False, "connect_url": "http://localhost:8000/integrations/whatsapp"}}
        }
    )
    with patch("app.services.inbox_delivery.CrmApiClient", return_value=mock_crm_off):
        res_err = client.post(
            f"/api/inbox/{item_id}/send-referral-outreach-stream",
            headers=hdr,
            json={"prospect_index": 0, "channel": "whatsapp", "body": "Hello Kunal ji, connecting via Anil."},
        )
        err_evs = _parse_sse(res_err.text)
        assert [e.get("step") for e in err_evs if e.get("type") == "progress"] == ["validate", "channel_check"]
        assert err_evs[-1]["type"] == "error"
        assert err_evs[-1]["error_code"] == "channel_not_connected"
        assert err_evs[-1]["retryable"] is True
        assert "/integrations/whatsapp" in err_evs[-1]["action_url"]

    # 2. Retry with connected WhatsApp -> full 4-step SSE stream + preserved sent history
    mock_crm_ok = MagicMock()
    mock_crm_ok.get_channel_status = AsyncMock(
        return_value={"data": {"whatsapp": {"connected": True, "display_phone": "+919800000111"}}}
    )
    mock_crm_ok.create_approval = AsyncMock(return_value={"data": {"approval_id": "apr_ref_out_1"}})
    mock_crm_ok.decide_approval = AsyncMock(return_value={"data": {"decision": "approved"}})
    mock_crm_ok.send_message = AsyncMock(
        return_value={
            "data": {
                "message_id": "msg_ref_out_1",
                "provider_message_id": "wamid.ref_1",
                "delivery_status": "sent",
            }
        }
    )
    with patch("app.services.inbox_delivery.CrmApiClient", return_value=mock_crm_ok):
        res_ok = client.post(
            f"/api/inbox/{item_id}/send-referral-outreach-stream",
            headers=hdr,
            json={
                "prospect_index": 0,
                "channel": "whatsapp",
                "body": "Hello Kunal ji, connecting via Anil for your CRM setup.",
            },
        )
        ok_evs = _parse_sse(res_ok.text)
        steps = [e.get("step") for e in ok_evs if e.get("type") == "progress"]
        assert steps == ["validate", "channel_check", "dispatch"]
        done_ev = ok_evs[-1]
        assert done_ev["type"] == "done"
        assert done_ev["progress"] == 100
        assert done_ev["channel"] == "whatsapp"
        assert done_ev["recipient"] == "9825011224"
        assert done_ev["provider_message_id"] == "wamid.ref_1"
        assert done_ev["item"]["referral_meta"]["outreach_drafts"][0]["sent"] is True
        assert done_ev["item"]["referral_meta"]["outreach_drafts"][0]["sent_channel"] == "whatsapp"
        assert any(h.get("source") == "referral_outreach" for h in done_ev["item"]["sent_history"])

    # 3. Verify enhanced Draft Composer & Expand Modal UI hooks
    layout_html = (BACKEND_DIR / "static" / "layout.html").read_text(encoding="utf-8")
    admin_js = (BACKEND_DIR / "static" / "js" / "admin.js").read_text(encoding="utf-8")
    admin_css = (BACKEND_DIR / "static" / "css" / "admin.css").read_text(encoding="utf-8")
    for token in (
        'id="draft-expand-modal"',
        'id="draft-expand-textarea"',
        'id="draft-expand-apply-btn"',
        'id="draft-expand-send-slot"',
    ):
        assert token in layout_html
    for hook in (
        "runCrmDeliveryStream",
        "sendReferralOutreachWithProgress",
        "/send-referral-outreach-stream",
        "openExpandDraftModal",
        "js-draft-expand",
        "crm-draft-composer",
    ):
        assert hook in admin_js
    for cls in (".crm-draft-composer", ".crm-draft-textarea", ".crm-draft-expand-textarea"):
        assert cls in admin_css
