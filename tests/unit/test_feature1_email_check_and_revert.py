"""Feature #1 tests: 24x7 Email Poll, AI Lead Qualification & Auto-Creation, Pre-Draft, and 1-Tap Revert."""

from __future__ import annotations

import asyncio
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
from app.services.email_sync import is_ignorable_automated_email  # noqa: E402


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
    yield
    app.state.emergency_stop = False
    app.state.company_emergency_stops = {}
    app.state.email_automation_prefs = {}


def _issue_crm_token(client: TestClient, *, company_id: int = 7, company_name: str = "Webvision Pvt Ltd") -> str:
    def fake_crm_sso_get(_url, **_kwargs):
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={
                "success": True,
                "context": {
                    "user_id": 11,
                    "email": "rohan@webvision.in",
                    "fullname": "Rohan Manager",
                    "role_id": 2,
                    "role_name": "Sales Manager",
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
        res = client.post("/api/v1/auth/sso-exchange", json={"sso_token": f"sso_feature1_valid_token_{company_id:04d}"})
        assert res.status_code == 200, res.text
        return res.json()["token"]


def test_ignorable_email_filter_rules():
    assert is_ignorable_automated_email("noreply@accounts.google.com", "Security alert", "Login detected") is True
    assert is_ignorable_automated_email("newsletter@vendor.io", "Weekly Digest - Unsubscribe", "Deals inside") is True
    assert (
        is_ignorable_automated_email(
            "orders@acme.in",
            "Purchase Order PO-9921 & Quotation Check",
            "Please confirm pricing for 50 units",
        )
        is False
    )


def test_sync_email_automation_predraft_and_one_tap_thread_revert():
    """Existing CRM Lead email -> spam filtered -> AI pre-drafted -> 1-tap threaded Gmail reply."""
    client = TestClient(app)
    tok = _issue_crm_token(client, company_id=7)
    hdr = {"Authorization": f"Bearer {tok}"}

    captured_send: dict = {}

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
                        "auth_type": "google_oauth",
                        "account_email": "rohan@webvision.in",
                        "reconnect_required": False,
                        "connect_url": "http://localhost:8000/integrations/email",
                        "items": [
                            {
                                "external_message_id": "<msg-spam-1@google.com>",
                                "thread_id": "thr_spam",
                                "sender_name": "Google",
                                "sender_email": "no-reply@accounts.google.com",
                                "subject": "Security alert",
                                "body": "New sign-in detected.",
                            },
                            {
                                "external_message_id": "<msg-cust-901@apex.in>",
                                "thread_id": "thr_apex_901",
                                "sender_name": "Vikram Mehta",
                                "sender_email": "vikram@apex.in",
                                "subject": "Quotation request for 20 CNC valves",
                                "body": "Hi Rohan, please send an updated quotation for 20 CNC valves this week.",
                            },
                        ],
                    },
                },
            )
        if "/api/v1/leads" in url and method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {
                        "items": [
                            {
                                "id": 55,
                                "lead_code": "LD-0055",
                                "name": "Vikram Mehta",
                                "company": "Apex Manufacturing",
                                "email": "vikram@apex.in",
                                "status": "Contacted",
                            }
                        ]
                    },
                },
            )
        if "/api/v1/quotations" in url and method == "GET":
            return httpx.Response(
                200, headers={"content-type": "application/json"}, json={"ok": True, "data": {"items": []}}
            )
        if "/api/v1/messages/channel-status" in url and method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={"ok": True, "data": {"email": {"connected": True, "from_email": "rohan@webvision.in"}}},
            )
        if url.endswith("/api/v1/approvals") and method == "POST":
            return httpx.Response(
                201,
                headers={"content-type": "application/json"},
                json={"ok": True, "data": {"approval_id": "appr_f1_001"}},
            )
        if "/api/v1/approvals/appr_f1_001/decision" in url and method == "POST":
            return httpx.Response(200, headers={"content-type": "application/json"}, json={"ok": True})
        if url.endswith("/api/v1/messages") and method == "POST":
            captured_send.update(json_body)
            return httpx.Response(
                201,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {
                        "message_id": "msg_crm_77",
                        "provider_message_id": "gmail_id_77",
                        "delivery_status": "sent",
                    },
                },
            )
        return httpx.Response(404, headers={"content-type": "application/json"}, json={"detail": "Not found"})

    mock_async = MagicMock()
    mock_async.__aenter__.return_value.request = fake_async_request

    pref_set = client.post(
        "/api/inbox/email-automation",
        headers=hdr,
        json={"enabled": True, "auto_create_leads": True, "interval_seconds": 90},
    )
    assert pref_set.status_code == 200 and pref_set.json()["interval_seconds"] == 90
    pref_get = client.get("/api/inbox/email-automation", headers=hdr)
    assert pref_get.status_code == 200 and pref_get.json()["auto_create_leads"] is True

    with (
        patch("app.connectors.crm_client._candidate_crm_urls", return_value=["http://localhost:8000"]),
        patch("app.connectors.crm_client.httpx.AsyncClient", return_value=mock_async),
    ):
        proxy_res = client.get("/api/v1/crm/messages/email-inbox", headers=hdr)
        assert proxy_res.status_code == 200
        assert len(proxy_res.json()["data"]["items"]) == 2

        sync_res = client.post("/api/inbox/sync-email", headers=hdr, json={"limit": 15})
        assert sync_res.status_code == 200
        sdata = sync_res.json()
        assert sdata["synced_count"] == 1
        assert sdata["skipped_count"] == 1
        assert sdata["drafted_count"] == 1
        synced_item = sdata["items"][0]
        assert synced_item["crm_identity"]["lead_id"] == 55
        assert len(synced_item["draft"]) > 10

        sync_dup = client.post("/api/inbox/sync-email", headers=hdr, json={"limit": 15})
        assert sync_dup.status_code == 200 and sync_dup.json()["synced_count"] == 0

        send_res = client.post(
            f"/api/inbox/{synced_item['id']}/send-stream",
            headers=hdr,
            json={"draft": synced_item["draft"]},
        )
        assert send_res.status_code == 200
        events = [json.loads(line[6:]) for line in send_res.text.splitlines() if line.startswith("data: ")]
        assert any(ev.get("type") == "done" and ev.get("channel") == "email" for ev in events), f"Got events={events}"
        assert captured_send["subject"] == "Re: Quotation request for 20 CNC valves"
        assert captured_send["in_reply_to"] == "<msg-cust-901@apex.in>"
        assert captured_send["thread_id"] == "thr_apex_901"
        assert captured_send["lead_id"] == 55


def test_ai_lead_auto_creation_manual_create_and_24x7_background_poller():
    """Verify AI qualifies genuine buyer emails, auto-creates CRM leads, supports 1-click + Lead, and polls 24x7."""
    from main import run_background_email_poll_cycle

    client = TestClient(app)
    tok = _issue_crm_token(client, company_id=9, company_name="Sunrise Machinery")
    hdr = {"Authorization": f"Bearer {tok}"}

    created_leads: list[dict] = []
    created_acts: list[dict] = []
    next_msg_batch = [
        {
            "external_message_id": "<msg-new-buyer-1@horizonsteel.in>",
            "thread_id": "thr_horizon_1",
            "sender_name": "Neha Kapoor",
            "sender_email": "neha@horizonsteel.in",
            "subject": "Urgent quotation needed for 30 hydraulic pumps",
            "body": "Hello team, we need a quotation and delivery schedule for 30 hydraulic pumps in Pune. Call me at 9876543210.",
        }
    ]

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
                        "auth_type": "smtp",
                        "account_email": "sales@sunrise.in",
                        "items": next_msg_batch,
                    },
                },
            )
        if "/api/v1/leads" in url and method == "GET":
            return httpx.Response(
                200, headers={"content-type": "application/json"}, json={"ok": True, "data": {"items": []}}
            )
        if url.endswith("/api/v1/leads") and method == "POST":
            created_leads.append(json_body)
            lid = 200 + len(created_leads)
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
                        "status": "New Lead",
                    },
                },
            )
        if url.endswith("/api/v1/activities") and method == "POST":
            created_acts.append(json_body)
            return httpx.Response(
                201, headers={"content-type": "application/json"}, json={"ok": True, "data": {"id": 999}}
            )
        return httpx.Response(404, headers={"content-type": "application/json"}, json={"detail": "Not found"})

    mock_async = MagicMock()
    mock_async.__aenter__.return_value.request = fake_async_request

    with (
        patch("app.connectors.crm_client._candidate_crm_urls", return_value=["http://localhost:8000"]),
        patch("app.connectors.crm_client.httpx.AsyncClient", return_value=mock_async),
    ):
        # 1. Background 24x7 worker runs WITHOUT any manual API call or browser open!
        bg_res = asyncio.run(run_background_email_poll_cycle(force=True))
        assert bg_res["checked_companies"] >= 1
        assert bg_res["synced_count"] == 1
        assert bg_res["leads_created_count"] == 1
        assert len(created_leads) == 1
        assert created_leads[0]["email"] == "neha@horizonsteel.in"
        assert created_leads[0]["mobile"] == "9876543210"
        assert created_leads[0]["company"].replace(" ", "").lower() == "horizonsteel"
        assert len(created_acts) == 1

        # 2. Switch auto_create_leads=False -> next enquiry syncs without auto-creating, user clicks + Add CRM Lead
        client.post(
            "/api/inbox/email-automation",
            headers=hdr,
            json={"enabled": True, "auto_create_leads": False, "interval_seconds": 60},
        )
        next_msg_batch[:] = [
            {
                "external_message_id": "<msg-new-buyer-2@zenith.co>",
                "thread_id": "thr_zenith_2",
                "sender_name": "Arjun Verma",
                "sender_email": "arjun@zenith.co",
                "subject": "Inquiry for CNC Spare Parts",
                "body": "Hi, interested in ordering CNC spare parts for our factory. Reach me on 9811122233.",
            }
        ]
        sync2 = client.post("/api/inbox/sync-email", headers=hdr, json={"limit": 15}).json()
        assert sync2["synced_count"] == 1
        assert sync2["leads_created_count"] == 0
        manual_item = sync2["items"][0]
        assert manual_item["crm_identity"]["matched"] is False
        assert manual_item["ai_lead_analysis"]["is_genuine_lead"] is True

        # User clicks 1-click "+ Add CRM Lead"
        create_btn_res = client.post(
            f"/api/inbox/{manual_item['id']}/create-lead",
            headers=hdr,
            json={"company": "Zenith Auto Pvt Ltd"},
        )
        assert create_btn_res.status_code == 200
        linked = create_btn_res.json()["item"]
        assert linked["crm_identity"]["source"] == "crm_lead"
        assert linked["crm_identity"]["lead_code"] == "LD-0202"
        assert created_leads[-1]["company"] == "Zenith Auto Pvt Ltd"
        assert created_leads[-1]["mobile"] == "9811122233"


def test_inbox_page_and_js_have_email_sync_and_one_tap_controls():
    inbox_html = (BACKEND_DIR / "pages" / "inbox" / "page.html").read_text(encoding="utf-8")
    admin_js = (BACKEND_DIR / "static" / "js" / "admin.js").read_text(encoding="utf-8")
    admin_css = (BACKEND_DIR / "static" / "css" / "admin.css").read_text(encoding="utf-8")
    for token in (
        'id="inbox-sync-gmail-btn"',
        'id="inbox-auto-email-toggle"',
        'id="inbox-auto-lead-toggle"',
        'id="inbox-email-sync-banner"',
        'class="email-sync-progress-card"',
        'value="ready_newest"',
    ):
        assert token in inbox_html
    for hook in (
        "syncGmailInbox",
        "renderEmailSyncProgressCard",
        "observeBackgroundEmailSync",
        "mergeSyncedInboxItemsNow",
        'inboxSort = "ready_newest"',
        'fetch("/api/admin/overview", { headers })',
        "is-draft-ready",
        "is-just-arrived",
        "js-inbox-one-tap",
        "data-one-tap-send",
        "js-inbox-create-lead",
        "js-drawer-create-lead-form",
        "/api/inbox/sync-email/stream",
        "/api/inbox/sync-email",
        "/api/inbox/email-automation",
        "/create-lead",
        "email-sync-track",
        "email-sync-fill",
        "email-sync-steps",
    ):
        assert hook in admin_js
    for css_cls in (
        ".email-sync-progress-card",
        ".email-sync-track",
        ".email-sync-fill",
        ".email-sync-steps",
        "tr.is-draft-ready",
        "tr.is-just-arrived",
        ".inbox-ready-preview",
    ):
        assert css_cls in admin_css


def test_sync_email_stream_emits_real_progress_stages():
    """Verify /api/inbox/sync-email/stream emits real stage progress events and updates sync_live."""
    client = TestClient(app)
    tok = _issue_crm_token(client, company_id=12, company_name="Prime Valves")
    hdr = {"Authorization": f"Bearer {tok}"}

    async def fake_async_request(method, url, **kwargs):
        if "/api/v1/messages/email-inbox" in url and method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {
                        "connected": True,
                        "auth_type": "gmail_oauth",
                        "account_email": "ops@primevalves.in",
                        "items": [
                            {
                                "external_message_id": "<msg-stream-1@buyer.co.in>",
                                "thread_id": "thr_stream_1",
                                "sender_name": "Karan Mehta",
                                "sender_email": "karan@buyer.co.in",
                                "subject": "Request for quote: 25 gate valves",
                                "body": "Please send quotation and delivery lead time for 25 gate valves. Phone: 9820011223",
                            }
                        ],
                    },
                },
            )
        if "/api/v1/leads" in url and method == "GET":
            return httpx.Response(
                200, headers={"content-type": "application/json"}, json={"ok": True, "data": {"items": []}}
            )
        if url.endswith("/api/v1/leads") and method == "POST":
            return httpx.Response(
                201,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {"id": 401, "lead_code": "LD-0401", "name": "Karan Mehta", "status": "New Lead"},
                },
            )
        if url.endswith("/api/v1/activities") and method == "POST":
            return httpx.Response(
                201, headers={"content-type": "application/json"}, json={"ok": True, "data": {"id": 88}}
            )
        return httpx.Response(404, headers={"content-type": "application/json"}, json={"detail": "Not found"})

    mock_async = MagicMock()
    mock_async.__aenter__.return_value.request = fake_async_request

    with (
        patch("app.connectors.crm_client._candidate_crm_urls", return_value=["http://localhost:8000"]),
        patch("app.connectors.crm_client.httpx.AsyncClient", return_value=mock_async),
    ):
        with client.stream("POST", "/api/inbox/sync-email/stream", headers=hdr, json={"limit": 10}) as stream_res:
            assert stream_res.status_code == 200
            raw_text = "".join(stream_res.iter_text())

        events = []
        for frame in raw_text.split("\n\n"):
            for line in frame.splitlines():
                if line.startswith("data:"):
                    events.append(json.loads(line[5:].strip()))

        stages = [ev["status"]["stage"] for ev in events if ev.get("type") == "progress"]
        for expected in ("connecting", "fetching", "filtering", "qualifying", "drafting", "complete"):
            assert expected in stages
        done_ev = next(ev for ev in events if ev.get("type") == "done")
        assert done_ev["result"]["synced_count"] == 1
        assert done_ev["result"]["live_status"]["percent"] == 100

        auto_state = client.get("/api/inbox/email-automation", headers=hdr).json()
        assert auto_state["sync_live"]["stage"] == "complete"
        assert auto_state["sync_live"]["account_email"] == "ops@primevalves.in"


def test_spam_folder_rescues_genuine_lead_and_drops_junk():
    """Verify Spam folder scans rescue genuine buyer leads, drop scam/cold spam, and mark from_spam_folder."""
    client = TestClient(app)
    tok = _issue_crm_token(client, company_id=14, company_name="Omega Pumps")
    hdr = {"Authorization": f"Bearer {tok}"}

    created_leads: list[dict] = []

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
                        "account_email": "sales@omegapumps.in",
                        "items": [
                            {
                                "external_message_id": "<spam-scam-1@lottery-win.biz>",
                                "thread_id": "thr_spam_junk",
                                "sender_name": "Prize Desk",
                                "sender_email": "winner@lottery-win.biz",
                                "subject": "Congratulations you won $500,000 jackpot prize!",
                                "body": "Claim your prize via crypto giveaway link immediately.",
                                "folder": "spam",
                            },
                            {
                                "external_message_id": "<spam-cold-2@randomblog.org>",
                                "thread_id": "thr_spam_cold",
                                "sender_name": "Alex",
                                "sender_email": "alex@randomblog.org",
                                "subject": "Hello",
                                "body": "Just saying hi, hope your week is going well!",
                                "folder": "spam",
                            },
                            {
                                "external_message_id": "<spam-real-lead-3@bharatinfra.in>",
                                "thread_id": "thr_spam_real_buyer",
                                "sender_name": "Vikram Joshi",
                                "sender_email": "vikram@bharatinfra.in",
                                "subject": "Urgent quote required for 50 submersible pumps",
                                "body": "Hi team, we need quotation and delivery timeline for 50 submersible pumps at our Surat site. Budget Rs 5,00,000. Call me on 9825012345.",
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
            return httpx.Response(
                201,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {
                        "id": 501,
                        "lead_code": "LD-0501",
                        "name": json_body["name"],
                        "email": json_body.get("email", ""),
                        "mobile": json_body.get("mobile", ""),
                        "status": "New Lead",
                    },
                },
            )
        if url.endswith("/api/v1/activities") and method == "POST":
            return httpx.Response(
                201, headers={"content-type": "application/json"}, json={"ok": True, "data": {"id": 91}}
            )
        return httpx.Response(404, headers={"content-type": "application/json"}, json={"detail": "Not found"})

    mock_async = MagicMock()
    mock_async.__aenter__.return_value.request = fake_async_request

    with (
        patch("app.connectors.crm_client._candidate_crm_urls", return_value=["http://localhost:8000"]),
        patch("app.connectors.crm_client.httpx.AsyncClient", return_value=mock_async),
    ):
        res = client.post("/api/inbox/sync-email", headers=hdr, json={"limit": 15}).json()
        assert res["fetched_count"] == 3
        assert res["synced_count"] == 1
        assert res["skipped_count"] == 2
        assert res["spam_rescued_count"] == 1
        assert res["leads_created_count"] == 1
        rescued = res["items"][0]
        assert rescued["sender"] == "Vikram Joshi"
        assert rescued["from_spam_folder"] is True
        assert rescued["folder"] == "spam"
        assert rescued["crm_identity"]["lead_code"] == "LD-0501"
        assert rescued["decision"] == "reply"
        assert rescued["draft"]


def test_zero_config_hinglish_unstructured_lead_emails_and_vendor_pitch_filtering(monkeypatch):
    """Verify Hinglish & unstructured buyer leads work end-to-end (both Inbox & Spam rescue) and vendor pitches are rejected."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    from app.services.inbox_ai import classify_inbox_message

    hinglish_cls = classify_inbox_message(
        {
            "channel": "gmail",
            "body": "bhai hamari factory ke liye 20 hp pump chahye surat me budget 4.5L rate bhejo",
        }
    )
    assert hinglish_cls["priority_level"] in {"high", "urgent"}
    assert hinglish_cls["topic_category"] in {"enquiry", "quote_order", "pricing_payment"}

    client = TestClient(app)
    tok = _issue_crm_token(client, company_id=19, company_name="Apex Industrial Pumps Pvt Ltd")
    hdr = {"Authorization": f"Bearer {tok}"}

    created_leads: list[dict] = []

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
                        "account_email": "sales@apexpumps.in",
                        "items": [
                            {
                                "external_message_id": "<hinglish-inbox-1@gmail.com>",
                                "thread_id": "thr_h_1",
                                "sender_name": "customer",
                                "sender_email": "ramesh.surat99@gmail.com",
                                "subject": "(No Subject)",
                                "body": "bhai hamari factory ke liye 20 hp hydraulic pump chahye surat me quote bhejo budget 4.5L mera naam ramesh patel h no 98250 11223",
                                "folder": "inbox",
                            },
                            {
                                "external_message_id": "<hinglish-spam-2@yahoo.in>",
                                "thread_id": "thr_h_2",
                                "sender_name": "Suresh Site",
                                "sender_email": "suresh.pune@yahoo.in",
                                "subject": "pump motor rate",
                                "body": "sir submersible motor pump lagwani h pune site pe rate kitna pdega aur delivery kab hogi call 98112 23344",
                                "folder": "spam",
                            },
                            {
                                "external_message_id": "<vendor-spam-3@seoblast.io>",
                                "thread_id": "thr_v_3",
                                "sender_name": "SEO Boosters",
                                "sender_email": "growth@seoblast.io",
                                "subject": "Guaranteed Google #1 ranking for Apex Pumps",
                                "body": "We offer cheap backlinks package and guest post opportunity to increase your traffic.",
                                "folder": "spam",
                            },
                            {
                                "external_message_id": "<vendor-inbox-4@devagency.co>",
                                "thread_id": "thr_v_4",
                                "sender_name": "Cold Sales",
                                "sender_email": "sales@devagency.co",
                                "subject": "Hire our dedicated developers",
                                "body": "Our agency helps businesses scale. Buy B2B email database or hire our dedicated developers at low cost.",
                                "folder": "inbox",
                            },
                        ],
                    },
                },
            )
        if "/api/v1/leads" in url and method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {
                        "items": [
                            {"id": 1, "name": "Bharat Flow", "description": "Industrial submersible & hydraulic pumps"}
                        ]
                    },
                },
            )
        if "/api/v1/quotations" in url and method == "GET":
            return httpx.Response(
                200, headers={"content-type": "application/json"}, json={"ok": True, "data": {"items": []}}
            )
        if url.endswith("/api/v1/leads") and method == "POST":
            created_leads.append(json_body)
            lid = 850 + len(created_leads)
            return httpx.Response(
                201,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {
                        "id": lid,
                        "lead_code": f"LD-0{lid}",
                        "name": json_body["name"],
                        "email": json_body.get("email", ""),
                        "mobile": json_body.get("mobile", ""),
                        "status": "New Lead",
                    },
                },
            )
        if url.endswith("/api/v1/activities") and method == "POST":
            return httpx.Response(
                201, headers={"content-type": "application/json"}, json={"ok": True, "data": {"id": 310}}
            )
        return httpx.Response(404, headers={"content-type": "application/json"}, json={"detail": "Not found"})

    mock_async = MagicMock()
    mock_async.__aenter__.return_value.request = fake_async_request

    with (
        patch("app.connectors.crm_client._candidate_crm_urls", return_value=["http://localhost:8000"]),
        patch("app.connectors.crm_client.httpx.AsyncClient", return_value=mock_async),
    ):
        res = client.post("/api/inbox/sync-email", headers=hdr, json={"limit": 15}).json()
        assert res["fetched_count"] == 4
        assert res["spam_rescued_count"] == 1
        assert res["leads_created_count"] == 2
        assert len(created_leads) == 2

        by_email = {ld["email"]: ld for ld in created_leads}
        assert "ramesh.surat99@gmail.com" in by_email
        assert by_email["ramesh.surat99@gmail.com"]["mobile"] == "9825011223"
        assert by_email["ramesh.surat99@gmail.com"]["lead_value"] == "450000"
        assert by_email["ramesh.surat99@gmail.com"]["city"].lower() == "surat"
        assert "ramesh" in by_email["ramesh.surat99@gmail.com"]["name"].lower()

        assert "suresh.pune@yahoo.in" in by_email
        assert by_email["suresh.pune@yahoo.in"]["mobile"] == "9811223344"
        assert by_email["suresh.pune@yahoo.in"]["city"].lower() == "pune"

        # Cold vendor pitches must NEVER create buyer CRM Leads
        assert "growth@seoblast.io" not in by_email
        assert "sales@devagency.co" not in by_email

        vendor_item = next(it for it in res["items"] if it["handle"] == "sales@devagency.co")
        assert vendor_item["ai_lead_analysis"]["is_genuine_lead"] is False
        assert vendor_item["ai_lead_analysis"]["lead_category"] == "vendor_pitch"

        rescued_hinglish = next(it for it in res["items"] if it["handle"] == "suresh.pune@yahoo.in")
        assert rescued_hinglish["from_spam_folder"] is True
        assert rescued_hinglish["ai_lead_analysis"]["language"] == "hinglish"
        assert rescued_hinglish["ai_lead_analysis"]["industry_match"] is True


def test_wellfound_job_alert_guardrail_and_inbox_meeting_booking(monkeypatch) -> None:
    """Wellfound/job-alert digests are strictly filtered out; meeting requests suggest & book 1-2-1s."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    store.appointments.delete_many({"company_id": 24})
    store.booking_settings.delete_many({"company_id": 24})

    from app.services.sla_monitor import upsert_sla_policy

    upsert_sla_policy(24, {"working_days": [0, 1, 2, 3, 4, 5, 6]})
    client = TestClient(app)
    token = _issue_crm_token(client, company_id=24, company_name="Webvision Pvt Ltd")
    hdr = {"Authorization": f"Bearer {token}"}

    async def fake_async_request(method: str, url: str, **kwargs):
        json_body = kwargs.get("json") or {}
        if "/api/v1/messages/email-inbox" in url:
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {
                        "connected": True,
                        "account_email": "sales@webvision.in",
                        "items": [
                            {
                                "external_message_id": "gmail_wellfound_01",
                                "sender_name": "Wellfound",
                                "sender_email": "team@hi.wellfound.com",
                                "subject": "New job: Software Engineer, AI/ML at ReLearn Labs - Wellfound",
                                "body": (
                                    "Hi Harshad! I found 1 new jobs matching your alert preferences. "
                                    "Ready to interview Open to offers Closed to offers "
                                    "Unsubscribe from this alert Software Engineer, AI/ML ReLearn Labs Actively Hiring "
                                    "View job utm_campaign=daily_subscription_digest"
                                ),
                                "folder": "inbox",
                            },
                            {
                                "external_message_id": "gmail_meeting_req_01",
                                "sender_name": "Kiran Mehta",
                                "sender_email": "kiran@apexcontrols.in",
                                "subject": "Need demo & 1-2-1 call for CRM automation",
                                "body": (
                                    "Hi team, we want to see your product. "
                                    "Can we schedule a 1-2-1 demo call this week? Mobile: 9825099887."
                                ),
                                "folder": "inbox",
                            },
                        ],
                    },
                },
            )
        if "/api/v1/channels/status" in url:
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {
                        "whatsapp": {"connected": True},
                        "email": {"connected": True},
                        "google_calendar": {"connected": True, "email": "cal@webvision.in"},
                    },
                },
            )
        if "/api/v1/calendar/freebusy" in url:
            return httpx.Response(
                200, headers={"content-type": "application/json"}, json={"ok": True, "data": {"busy": []}}
            )
        if "/api/v1/calendar/events" in url and method == "POST":
            return httpx.Response(
                201,
                headers={"content-type": "application/json"},
                json={
                    "ok": True,
                    "data": {
                        "success": True,
                        "event_id": "ev_inbox_24",
                        "meeting_url": "https://meet.google.com/inbox-book-24",
                    },
                },
            )
        if "/api/v1/leads" in url and method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={"ok": True, "data": {"items": []}},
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
                        "id": 912,
                        "lead_code": "LD-0912",
                        "name": json_body["name"],
                        "email": json_body.get("email", ""),
                        "mobile": json_body.get("mobile", ""),
                        "status": "New Lead",
                    },
                },
            )
        if url.endswith("/api/v1/activities") and method == "POST":
            return httpx.Response(
                201, headers={"content-type": "application/json"}, json={"ok": True, "data": {"id": 401}}
            )
        if url.endswith("/api/v1/approvals") and method == "POST":
            return httpx.Response(
                201, headers={"content-type": "application/json"}, json={"ok": True, "data": {"approval_id": "apr_24"}}
            )
        if "/api/v1/approvals/" in url and "/decide" in url:
            return httpx.Response(200, headers={"content-type": "application/json"}, json={"ok": True, "data": {}})
        if url.endswith("/api/v1/messages/send") and method == "POST":
            return httpx.Response(
                200, headers={"content-type": "application/json"}, json={"ok": True, "data": {"id": "m24"}}
            )
        return httpx.Response(404, headers={"content-type": "application/json"}, json={"detail": "Not found"})

    mock_async = MagicMock()
    mock_async.__aenter__.return_value.request = fake_async_request

    with (
        patch("app.connectors.crm_client._candidate_crm_urls", return_value=["http://localhost:8000"]),
        patch("app.connectors.crm_client.httpx.AsyncClient", return_value=mock_async),
    ):
        res = client.post("/api/inbox/sync-email", headers=hdr, json={"limit": 15}).json()
        assert res["fetched_count"] == 2
        assert res["skipped_count"] == 1
        assert len(res["items"]) == 1

        # Wellfound never enters AI Inbox
        handles = {it["handle"] for it in res["items"]}
        assert "team@hi.wellfound.com" not in handles
        assert "kiran@apexcontrols.in" in handles

        # Meeting intent detected + suggested slot + booking link ready
        kiran_item = res["items"][0]
        ms = kiran_item["meeting_suggestion"]
        assert ms["wants_meeting"] is True
        assert ms["meeting_type"] == "demo"
        assert ms["booked"] is False
        assert "/book/" in ms["booking_url"]
        assert ms["booking_url"] in kiran_item["draft"]
        rec_slot = ms["recommended_slot"]
        assert rec_slot and rec_slot["start_utc"]

        # 1-Click Book Appointment directly from AI Inbox item
        book_res = client.post(
            f"/api/inbox/{kiran_item['id']}/book-appointment",
            headers=hdr,
            json={
                "title": ms["suggested_title"],
                "meeting_type": ms["meeting_type"],
                "start_utc": rec_slot["start_utc"],
            },
        )
        assert book_res.status_code == 200
        bk = book_res.json()
        assert bk["appointment"]["meeting_url"] == "https://meet.google.com/inbox-book-24"
        assert bk["appointment"]["lead_code"] == "LD-0912"
        assert bk["item"]["meeting_suggestion"]["booked"] is True
        assert bk["item"]["meeting_suggestion"]["booked_ref"] == bk["appointment"]["booking_ref"]


def test_ai_inbox_guardrails_block_newsletters_broker_notices_and_calendar_bots():
    """Real newsletters, EdTech digests, NSE/Nuvama compliance alerts, and calendar bots must never become CRM Leads."""
    from app.services.email_sync import fetch_and_prepare_synced_emails
    from app.services.inbox_ai import classify_inbox_message
    from app.services.referral_sync import default_referral_settings

    # Regression checks on deterministic classifier & guardrail
    assert is_ignorable_automated_email(
        "zach.m@educative.io",
        "There's a right way and wrong way to use AI",
        "Khayyam breaks down System Design... in the order I'd present it... https://learn.educative.io/e3t/Ctc/...",
    ) is True
    assert is_ignorable_automated_email(
        "nse_alerts@nse.co.in",
        "Funds/Securities Balance",
        "Dear Investor, With reference to NSE circulars NSE/INSP/46704... ignse@nse.co.in... password is your PAN",
    ) is True
    assert is_ignorable_automated_email(
        "whattheai@mail.beehiiv.com",
        "AI research risk is now uncertain",
        "Welcome to WhatTheAI... View image: (https://media.beehiiv.com/...) Sponsored Spotlight",
    ) is True
    assert is_ignorable_automated_email(
        "team@crio.in",
        "Need direction for your next career move? Start here",
        "Planning a job switch? Strengthening your technical skills? Get the Resource -> Team Crio Unsubscribe",
    ) is True
    assert is_ignorable_automated_email(
        "customerservice@nuvama.com",
        "Do's & Don'ts and Important Information for your account!!!",
        "Dear Valued Customer, trading account... refer to our list of regulatory updates... KYC information... Full Disclaimer",
    ) is True
    assert is_ignorable_automated_email(
        "a@calendarhero.com",
        "Information on your upcoming meeting",
        'Vishal, you have an upcoming meeting at 12:50 PM for "1-2-1 Business Meeting". Attendees: Rohan Verma',
    ) is True

    cls_educative = classify_inbox_message(
        {
            "channel": "gmail",
            "subject": "There's a right way and wrong way to use AI",
            "body": "The System Design of Fenzo... in the order I'd present it... educative.io",
        }
    )
    assert cls_educative["priority_level"] == "low"
    assert cls_educative["topic_category"] != "quote_order"

    cls_nuvama = classify_inbox_message(
        {
            "channel": "gmail",
            "subject": "Do's & Don'ts and Important Information for your account!!!",
            "body": "Dear Valued Customer, KYC information... regulatory norms... Full Disclaimer",
        }
    )
    assert cls_nuvama["priority_level"] == "low"

    # Full pipeline check: 6 noise emails skipped + 1 genuine buyer email kept cleanly
    raw_mailbox = [
        {
            "external_message_id": "noise-educative",
            "sender_name": "Zach at Educative",
            "sender_email": "zach.m@educative.io",
            "subject": "There's a right way and wrong way to use AI",
            "body": "Khayyam breaks down System Design... in the order I'd present it.",
            "folder": "inbox",
        },
        {
            "external_message_id": "noise-nse",
            "sender_name": "nse_alerts",
            "sender_email": "nse_alerts@nse.co.in",
            "subject": "Funds/Securities Balance",
            "body": "Dear Investor, With reference to NSE circulars... intimate at ignse@nse.co.in ... PAN number",
            "folder": "inbox",
        },
        {
            "external_message_id": "noise-beehiiv",
            "sender_name": "WhatTheAI",
            "sender_email": "whattheai@mail.beehiiv.com",
            "subject": "AI research risk is now uncertain",
            "body": "Welcome to WhatTheAI... View image: (https://media.beehiiv.com/x.png)",
            "folder": "inbox",
        },
        {
            "external_message_id": "noise-crio",
            "sender_name": "Deepika",
            "sender_email": "team@crio.in",
            "subject": "Need direction for your next career move? Start here",
            "body": "Planning a job switch? Crio Resource Page. Team Crio Unsubscribe",
            "folder": "inbox",
        },
        {
            "external_message_id": "noise-nuvama",
            "sender_name": "Nuvama Wealth",
            "sender_email": "customerservice@nuvama.com",
            "subject": "Do's & Don'ts and Important Information for your account!!!",
            "body": "Dear Valued Customer, trading account... refer to our list of regulatory updates... helpdesk@nuvama.com",
            "folder": "inbox",
        },
        {
            "external_message_id": "noise-calhero",
            "sender_name": "Ava",
            "sender_email": "a@calendarhero.com",
            "subject": "Information on your upcoming meeting",
            "body": "You have an upcoming meeting at 12:50 PM for 1-2-1 Business Meeting. Location: https://meet.google.com/abc-defg-hij",
            "folder": "inbox",
        },
        {
            "external_message_id": "real-buyer-1",
            "sender_name": "Karan Mehta",
            "sender_email": "karan@mehtaexports.in",
            "subject": "Quotation needed for CRM & ERP Software",
            "body": "Hi team, we need a quotation for custom CRM + inventory billing portal for 25 users. Please share pricing.",
            "folder": "inbox",
        },
    ]

    created_leads: list[dict] = []

    async def fake_async_request(method, url, **kwargs):
        json_body = kwargs.get("json") or {}
        if "/api/v1/messages/email-inbox" in url and method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={"ok": True, "data": {"connected": True, "account_email": "sales@webvision.in", "items": raw_mailbox}},
            )
        if "/api/v1/leads" in url and method == "GET":
            return httpx.Response(200, headers={"content-type": "application/json"}, json={"ok": True, "data": {"items": [], "total": 0}})
        if "/api/v1/contacts" in url and method == "GET":
            return httpx.Response(200, headers={"content-type": "application/json"}, json={"ok": True, "data": {"items": []}})
        if "/api/v1/quotations" in url and method == "GET":
            return httpx.Response(200, headers={"content-type": "application/json"}, json={"ok": True, "data": {"items": []}})
        if url.endswith("/api/v1/leads") and method == "POST":
            created_leads.append(json_body)
            return httpx.Response(
                201,
                headers={"content-type": "application/json"},
                json={"ok": True, "data": {"id": 8801, "lead_code": "LD-8801", "name": json_body.get("name"), "email": json_body.get("email")}},
            )
        if url.endswith("/api/v1/activities") and method == "POST":
            return httpx.Response(201, headers={"content-type": "application/json"}, json={"ok": True, "data": {"id": 1}})
        return httpx.Response(200, headers={"content-type": "application/json"}, json={"ok": True, "data": {}})

    mock_async = MagicMock()
    mock_async.__aenter__.return_value.request = fake_async_request

    with (
        patch("app.connectors.crm_client._candidate_crm_urls", return_value=["http://localhost:8000"]),
        patch("app.connectors.crm_client.httpx.AsyncClient", return_value=mock_async),
        patch.dict("os.environ", {"OPENAI_API_KEY": ""}, clear=False),
    ):
        res = asyncio.run(
            fetch_and_prepare_synced_emails(
                company_id=7,
                crm_token="crm_tok_guard",
                sender_user="Rohan",
                organization_name="Webvision",
                existing_keys=set(),
                contacts_by_handle={},
                limit=20,
                auto_create_leads=True,
                emergency_stop=False,
                referral_settings=default_referral_settings(),
            )
        )

    assert res["fetched_count"] == 7
    assert res["skipped_count"] == 6
    assert res["referrals_count"] == 0
    assert len(res["prepared_items"]) == 1
    assert res["prepared_items"][0]["handle"] == "karan@mehtaexports.in"
    assert len(created_leads) == 1
    assert created_leads[0]["email"] == "karan@mehtaexports.in"
