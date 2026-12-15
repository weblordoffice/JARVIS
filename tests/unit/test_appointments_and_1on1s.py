"""Feature #3 Tests: Appointments & 1-2-1s Tracker, Booking Link Slots, Calendly Webhook & Google ICS Sync."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import io
import json
import sys
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.db import store  # noqa: E402
from app.services.appointments import parse_ics_events  # noqa: E402
from app.services.email_sync import fetch_and_prepare_synced_emails  # noqa: E402
from app.services.sla_monitor import upsert_sla_policy  # noqa: E402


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


def _issue_crm_token(
    client: TestClient,
    *,
    company_id: int = 31,
    company_name: str = "Apex Industrial Systems",
    role_name: str = "Sales Manager",
    user_id: int = 9,
) -> str:
    def fake_sso(url: str, **_kw) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={
                "success": True,
                "context": {
                    "user_id": user_id,
                    "email": f"u{user_id}_org{company_id}@apex.in",
                    "fullname": "Rohan Kulkarni" if role_name != "Sales Rep" else "Meera Sales",
                    "role_id": 2 if role_name != "Sales Rep" else 4,
                    "role_name": role_name,
                    "company_id": company_id,
                    "company_name": company_name,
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
    mock_sync.__enter__.return_value.get.side_effect = fake_sso
    sso_tok = f"sso_ap_tok_{company_id}_{user_id}_{role_name.replace(' ', '_')}_12345"
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_sync):
        res = client.post("/api/v1/auth/sso-exchange", json={"sso_token": sso_tok})
        assert res.status_code == 200
        return res.json()["token"]


def _next_work_day() -> date:
    d = date.today() + timedelta(days=2)
    while d.weekday() == 6:  # skip Sunday default weekly off
        d += timedelta(days=1)
    return d


@pytest.mark.isolation
def test_public_booking_slots_respect_sla_holidays_and_double_book_guard():
    client = TestClient(app)
    mgr_tok = _issue_crm_token(client, company_id=41, company_name="Sunrise Robotics", role_name="Admin")
    hdr = {"Authorization": f"Bearer {mgr_tok}"}

    open_day = _next_work_day()
    holiday_day = open_day + timedelta(days=1)
    if holiday_day.weekday() == 6:
        holiday_day += timedelta(days=1)

    upsert_sla_policy(
        41,
        {
            "timezone": "Asia/Kolkata",
            "working_days": [0, 1, 2, 3, 4, 5],
            "work_start_hhmm": "10:00",
            "work_end_hhmm": "12:00",
            "holidays": [holiday_day.isoformat()],
            "holiday_labels": {holiday_day.isoformat(): "Founder's Day Holiday"},
        },
    )

    tracker_res = client.get("/api/v1/crm/appointments/tracker", headers=hdr)
    assert tracker_res.status_code == 200
    slug = tracker_res.json()["settings"]["booking_slug"]
    assert slug

    # Public page & config load cleanly with zero auth
    pub_html = client.get(f"/book/{slug}")
    assert pub_html.status_code == 200
    assert "Select Available Time" in pub_html.text

    cfg_res = client.get(f"/api/public/book/{slug}/config")
    assert cfg_res.status_code == 200
    assert cfg_res.json()["organization_name"] == "Sunrise Robotics"

    # Holiday returns 0 slots with holiday reason
    hol_slots = client.get(f"/api/public/book/{slug}/slots?date_iso={holiday_day.isoformat()}")
    assert hol_slots.status_code == 200
    assert hol_slots.json()["slots"] == []
    assert "Founder's Day" in hol_slots.json()["closed_reason"]

    # Open working day returns available slots
    open_slots = client.get(f"/api/public/book/{slug}/slots?date_iso={open_day.isoformat()}")
    assert open_slots.status_code == 200
    slots = open_slots.json()["slots"]
    assert len(slots) >= 2
    chosen_slot = slots[0]["start_utc"]

    # Guest books slot via Public Link -> lands directly in Tracker
    booked = client.post(
        f"/api/public/book/{slug}",
        json={
            "attendee_name": "Karan Mehta",
            "attendee_company": "Mehta Exports",
            "attendee_email": "karan@mehtaexports.in",
            "attendee_phone": "+91 98250 55443",
            "attendee_timezone": "Asia/Kolkata",
            "meeting_type": "1-2-1",
            "start_utc": chosen_slot,
            "note": "Need pricing discussion",
        },
    )
    assert booked.status_code == 200
    assert booked.json()["booking_ref"].startswith("APT-")

    # Double-booking the exact same slot is blocked with 409 Conflict and removed from open slots
    dup = client.post(
        f"/api/public/book/{slug}",
        json={
            "attendee_name": "Second Person",
            "attendee_phone": "9811122233",
            "start_utc": chosen_slot,
        },
    )
    assert dup.status_code == 409

    after_slots = client.get(f"/api/public/book/{slug}/slots?date_iso={open_day.isoformat()}").json()["slots"]
    assert all(s["start_utc"] != chosen_slot for s in after_slots)

    # Tenant isolation check: Org 42 cannot see Org 41's booking
    other_tok = _issue_crm_token(client, company_id=42, company_name="Other Org", role_name="Admin")
    other_tracker = client.get("/api/v1/crm/appointments/tracker", headers={"Authorization": f"Bearer {other_tok}"})
    assert other_tracker.status_code == 200
    assert other_tracker.json()["counts"]["total"] == 0


def test_calendly_webhook_google_ics_crm_sync_and_xlsx_export():
    client = TestClient(app)
    rep_tok = _issue_crm_token(client, company_id=51, role_name="Sales Rep", user_id=2)
    mgr_tok = _issue_crm_token(client, company_id=51, role_name="Sales Manager", user_id=1)
    mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}

    # RBAC: Sales Rep cannot modify company booking settings
    denied = client.put(
        "/api/v1/crm/appointments/settings",
        headers={"Authorization": f"Bearer {rep_tok}"},
        json={"default_provider": "calendly"},
    )
    assert denied.status_code == 403

    # Manager configures Calendly & Google Calendar ICS with secrets masked in response
    set_res = client.put(
        "/api/v1/crm/appointments/settings",
        headers=mgr_hdr,
        json={
            "default_provider": "calendly",
            "calendly_url": "https://calendly.com/apex-team/1-2-1",
            "calendly_pat": "cal_secret_token_987654321",
            "calendly_signing_key": "wh_hmac_secret_12345",
            "google_schedule_url": "https://calendar.app.google/apexDemo",
            "google_ics_url": "https://calendar.google.com/calendar/ical/test/basic.ics",
            "default_duration_mins": 30,
            "auto_log_crm_meeting": True,
        },
    )
    assert set_res.status_code == 200
    safe_cfg = set_res.json()["settings"]
    assert safe_cfg["active_booking_url"] == "https://calendly.com/apex-team/1-2-1"
    assert safe_cfg["calendly_pat_configured"] is True
    assert "987654321" not in json.dumps(safe_cfg)
    assert "wh_hmac_secret_12345" not in json.dumps(safe_cfg)
    wh_token = safe_cfg["calendly_webhook_url"].split("/")[-1]

    # Calendly webhook rejects forged HMAC signature
    wh_payload = json.dumps(
        {
            "event": "invitee.created",
            "payload": {
                "uri": "https://api.calendly.com/scheduled_events/evt_1/invitees/inv_1",
                "name": "Vikram Desai",
                "email": "vikram@desaitools.in",
                "text_reminder_number": "+91 98250 11223",
                "timezone": "Asia/Kolkata",
                "scheduled_event": {
                    "uri": "https://api.calendly.com/scheduled_events/evt_1",
                    "name": "Apex 1-2-1 Intro Call",
                    "start_time": (datetime.now(UTC) + timedelta(hours=6)).isoformat(),
                    "location": {"join_url": "https://meet.google.com/aaa-bbbb-ccc"},
                },
            },
        }
    ).encode("utf-8")
    bad_wh = client.post(
        f"/api/v1/crm/appointments/webhook/calendly/{wh_token}",
        content=wh_payload,
        headers={"Calendly-Webhook-Signature": "t=1700000,v1=deadbeef"},
    )
    assert bad_wh.status_code == 401

    # Valid Calendly webhook adds booking into tracker cleanly
    ts = str(int(time.time()))
    sig = hmac.new(b"wh_hmac_secret_12345", f"{ts}.".encode() + wh_payload, hashlib.sha256).hexdigest()
    ok_wh = client.post(
        f"/api/v1/crm/appointments/webhook/calendly/{wh_token}",
        content=wh_payload,
        headers={"Calendly-Webhook-Signature": f"t={ts},v1={sig}"},
    )
    assert ok_wh.status_code == 200
    appt_id = ok_wh.json()["appointment_id"]

    # Google Calendar ICS parser extracts VEVENT & Google Meet link cleanly
    sample_ics = "\r\n".join(
        [
            "BEGIN:VCALENDAR",
            "BEGIN:VEVENT",
            "UID:gcal-ev-101@google.com",
            "SUMMARY:1-2-1 Demo with Zenith Steel",
            "DTSTART:20261212T103000Z",
            "DTEND:20261212T110000Z",
            "DESCRIPTION:Join video call https://meet.google.com/xyz-mnop-qrs",
            "ATTENDEE;CN=Sneha Rao:mailto:sneha@zenithsteel.com",
            "STATUS:CONFIRMED",
            "END:VEVENT",
            "END:VCALENDAR",
        ]
    )
    parsed_evs = parse_ics_events(sample_ics)
    assert len(parsed_evs) == 1
    assert parsed_evs[0]["meeting_url"] == "https://meet.google.com/xyz-mnop-qrs"
    assert parsed_evs[0]["attendees"][0]["email"] == "sneha@zenithsteel.com"

    # Manual booking auto-matches CRM Lead & logs 'meeting' activity
    mock_crm = MagicMock()
    mock_crm.list_leads = AsyncMock(
        return_value={
            "data": {
                "leads": [
                    {
                        "id": 701,
                        "lead_code": "LD-0701",
                        "name": "Anita Sharma",
                        "company": "Sharma Packaging",
                        "mobile": "9876501234",
                        "email": "anita@sharmapack.in",
                    }
                ]
            }
        }
    )
    mock_crm.create_activity = AsyncMock(return_value={"data": {"activity_id": 99}})
    mock_crm.create_lead = AsyncMock(return_value={"data": {"lead": {"id": 702, "lead_code": "LD-0702"}}})
    mock_crm.get_channel_status = AsyncMock(return_value={"data": {"whatsapp": {"connected": True}}})

    with patch("app.api.v1.crm_appointments.CrmApiClient", return_value=mock_crm):
        manual_res = client.post(
            "/api/v1/crm/appointments",
            headers=mgr_hdr,
            json={
                "title": "Quotation Closure 1-2-1",
                "attendee_name": "Anita Sharma",
                "attendee_phone": "+91 98765 01234",
                "meeting_type": "quotation_review",
                "start_utc": (datetime.now(UTC) + timedelta(hours=3)).isoformat(),
            },
        )
        assert manual_res.status_code == 200
        assert manual_res.json()["appointment"]["lead_code"] == "LD-0701"
        assert mock_crm.create_activity.await_count == 1
        assert mock_crm.create_activity.await_args.args[0]["activity_type"] == "meeting"

        # 1-Click + Create CRM Lead on Calendly row
        lead_btn = client.post(f"/api/v1/crm/appointments/{appt_id}/create-lead", headers=mgr_hdr)
        assert lead_btn.status_code == 200
        assert lead_btn.json()["lead_code"] == "LD-0702"

    # Styled multi-tab Excel (.xlsx) export
    xlsx_res = client.get("/api/v1/crm/appointments/export", headers=mgr_hdr)
    assert xlsx_res.status_code == 200
    assert "spreadsheetml.sheet" in xlsx_res.headers.get("content-type", "")
    wb = load_workbook(io.BytesIO(xlsx_res.content))
    assert wb.sheetnames == ["All Appointments", "Today's 1-2-1s", "Completed", "No-Show & Cancelled"]
    ws_all = wb["All Appointments"]
    assert ws_all["A2"].value == "Appointments & 1-2-1s"
    assert ws_all["B5"].value == "Booking Ref"
    assert ws_all["B5"].fill.fgColor.rgb.endswith("1B365D")
    assert ws_all.freeze_panes == "D6"

    # Also verify Share Booking Invite SSE stream respects Emergency Stop & delivers cleanly when active
    app.state.emergency_stop = True
    stop_res = client.post(
        "/api/v1/crm/appointments/share-link-stream",
        headers=mgr_hdr,
        json={"channel": "whatsapp", "recipient": "9825011223", "recipient_name": "Vikram"},
    )
    stop_evs = [json.loads(ln[6:]) for ln in stop_res.text.splitlines() if ln.startswith("data: ")]
    assert stop_evs[-1]["type"] == "error"
    assert stop_evs[-1]["error_code"] == "emergency_stop_active"

    # UI page smoke check
    page = client.get("/admin/appointments")
    assert page.status_code == 200
    for marker in (
        'id="appointments"',
        'id="ap-active-link-input"',
        'id="ap-share-preview-modal"',
        'id="ap-share-lead-pick"',
        'id="ap-share-lead-search"',
        'id="ap-share-lead-filters"',
        'id="ap-share-lead-list"',
        'id="ap-share-lead-pager"',
        'id="ap-share-ch-pills"',
        'id="ap-share-preview-canvas"',
        'id="ap-share-confirm-btn"',
        'id="ap-f-status"',
        'id="ap-settings-modal"',
        'id="ap-set-box-calendly"',
        'id="ap-set-box-gcal"',
        'id="ap-gcal-status-btn"',
        'href="/admin/appointments"',
        "Download Excel (.xlsx)",
    ):
        assert marker in page.text


def test_google_calendar_freebusy_auto_meet_and_sync():
    client = TestClient(app)
    mgr_tok = _issue_crm_token(client, company_id=41, role_name="Sales Manager", user_id=21)
    mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}
    upsert_sla_policy(41, {"working_days": [0, 1, 2, 3, 4, 5, 6]})

    open_day = _next_work_day()
    # Suppose 10:00-11:00 IST (04:30-05:30 UTC) is busy on Google Calendar
    busy_start_utc = f"{open_day.isoformat()}T04:30:00+00:00"
    busy_end_utc = f"{open_day.isoformat()}T05:30:00+00:00"

    mock_crm = MagicMock()
    mock_crm.get_channel_status = AsyncMock(
        return_value={
            "data": {
                "whatsapp": {"connected": True, "display_phone": "+91 98250 11223"},
                "email": {"connected": True, "email": "sales@apex.in"},
                "google_calendar": {
                    "connected": True,
                    "email": "calendar@apex.in",
                    "booking_url": "",
                    "connect_url": "http://localhost/sales-management/integrations/calendar",
                },
            }
        }
    )
    mock_crm.get_calendar_freebusy = AsyncMock(
        return_value={
            "data": {
                "connected": True,
                "busy": [{"start": busy_start_utc, "end": busy_end_utc}],
            }
        }
    )
    mock_crm.create_calendar_event = AsyncMock(
        return_value={
            "data": {
                "event": {
                    "id": "gcal_created_555",
                    "meet_link": "https://meet.google.com/auto-meet-555",
                    "html_link": "https://calendar.google.com/event?eid=555",
                }
            }
        }
    )
    mock_crm.list_leads = AsyncMock(return_value={"data": {"leads": []}})
    mock_crm.create_approval = AsyncMock(return_value={"data": {"approval_id": "apr_auto_bk_1"}})
    mock_crm.decide_approval = AsyncMock(return_value={"status": "ok"})
    mock_crm.send_message = AsyncMock(return_value={"status": "ok"})
    mock_crm.get_calendar_events = AsyncMock(
        return_value={
            "data": {
                "connected": True,
                "email": "calendar@apex.in",
                "events": [
                    {
                        "id": "gcal_pulled_777",
                        "summary": "Enterprise Architecture 1-2-1",
                        "start": f"{(open_day + timedelta(days=1)).isoformat()}T09:00:00Z",
                        "end": f"{(open_day + timedelta(days=1)).isoformat()}T09:30:00Z",
                        "meet_link": "https://meet.google.com/pulled-777",
                        "attendees": ["cto@buyer.io", "calendar@apex.in"],
                        "status": "confirmed",
                    }
                ],
            }
        }
    )

    with (
        patch("app.api.v1.crm_appointments.CrmApiClient", return_value=mock_crm),
        patch("app.services.appointments.CrmApiClient", return_value=mock_crm),
    ):
        # Manager loads tracker -> saves server bridge token + surfaces Google Calendar status
        tr_res = client.get("/api/v1/crm/appointments/tracker", headers=mgr_hdr)
        assert tr_res.status_code == 200
        tr_data = tr_res.json()
        assert tr_data["google_calendar_status"]["connected"] is True
        assert tr_data["google_calendar_status"]["email"] == "calendar@apex.in"
        assert tr_data["settings"]["gcal_connected"] is True
        slug = tr_data["settings"]["booking_slug"]

        # Public booking config exposes live office hours & Google Calendar connected status
        pub_cfg = client.get(f"/api/public/book/{slug}/config")
        assert pub_cfg.status_code == 200
        assert pub_cfg.json()["google_calendar_connected"] is True
        assert "working_hours_label" in pub_cfg.json()

        # Public slots endpoint subtracts Google Calendar busy interval without leaking internal busy count
        slots_res = client.get(
            f"/api/public/book/{slug}/slots?date_iso={open_day.isoformat()}&customer_tz=Europe/London"
        )
        assert slots_res.status_code == 200
        sdata = slots_res.json()
        assert sdata["google_calendar_synced"] is True
        assert "busy_blocked_count" not in sdata
        assert "day_busy_count" not in sdata
        auth_slots = client.get(
            f"/api/v1/crm/appointments/slots?date_iso={open_day.isoformat()}&customer_tz=Europe/London",
            headers=mgr_hdr,
        )
        assert auth_slots.status_code == 200
        assert auth_slots.json()["busy_blocked_count"] == 1
        assert all(s["start_utc"] != busy_start_utc for s in sdata["slots"])
        assert len(sdata["slots"]) >= 1
        assert sdata["ai_best_slot"] is not None
        assert sum(1 for s in sdata["slots"] if s.get("ai_recommended")) == 1
        assert sdata["day_insight"]
        assert all("customer_label" in s and "period" in s and "ai_reason" in s for s in sdata["slots"])

        # Multi-day AI best-pick recommender analyzes Google Calendar across upcoming days
        picks_res = client.get(f"/api/public/book/{slug}/ai-picks?customer_tz=Europe/London")
        assert picks_res.status_code == 200
        pdata = picks_res.json()
        assert pdata["google_calendar_synced"] is True
        assert 1 <= len(pdata["picks"]) <= 3
        assert pdata["picks"][0]["ai_tag"] == "AI Top Pick"
        assert pdata["picks"][0]["ai_recommended"] is True

        # Public booking page HTML includes AI concierge & right-side CRM branding + prefill markers cleanly
        pub_page = client.get(f"/book/{slug}")
        assert pub_page.status_code == 200
        for mk in (
            'id="book-ai-picks-card"',
            'id="book-ai-picks-grid"',
            'id="book-cust-tz"',
            'id="book-day-insight"',
            'id="book-org-brand-right"',
            'id="book-org-logo"',
            'id="book-right-host-card"',
            'id="bk-prefill-note"',
        ):
            assert mk in pub_page.text

        # Public booking submission auto-creates Google Meet invite & sends WhatsApp + Email confirmation
        chosen = sdata["slots"][0]
        book_res = client.post(
            f"/api/public/book/{slug}",
            json={
                "attendee_name": "Karan Mehta",
                "attendee_phone": "+91 98250 99887",
                "attendee_email": "karan@mehtatech.in",
                "attendee_company": "Mehta Tech",
                "start_utc": chosen["start_utc"],
            },
        )
        assert book_res.status_code == 200
        bk = book_res.json()
        assert bk["appointment"]["meeting_url"] == "https://meet.google.com/auto-meet-555"
        assert set(bk["appointment"]["confirmation_sent_via"]) == {"whatsapp", "email"}
        assert mock_crm.create_calendar_event.await_count == 1
        assert mock_crm.send_message.await_count == 2

        # Sync button pulls external CRM Google Calendar events into tracker
        sync_res = client.post("/api/v1/crm/appointments/sync", headers=mgr_hdr)
        assert sync_res.status_code == 200
        assert sync_res.json()["imported"] >= 1
        tr_after = client.get("/api/v1/crm/appointments/tracker", headers=mgr_hdr).json()
        titles = {r["title"] for r in tr_after["rows"]}
        assert "Enterprise Architecture 1-2-1" in titles

        # Emergency stop blocks outbound auto-confirmation on next public booking
        if len(sdata["slots"]) >= 2:
            app.state.emergency_stop = True
            mock_crm.send_message.reset_mock()
            bk2 = client.post(
                f"/api/public/book/{slug}",
                json={
                    "attendee_name": "Priya Nair",
                    "attendee_phone": "+91 98250 55443",
                    "attendee_email": "priya@nair.in",
                    "start_utc": sdata["slots"][1]["start_utc"],
                },
            )
            assert bk2.status_code == 200
            assert bk2.json()["appointment"]["confirmation_sent_via"] == []
            assert mock_crm.send_message.await_count == 0


def test_email_sync_auto_detects_booking_and_updates_tracker():
    # Pre-seed an existing customer booking so customer confirmation / reschedule matches by booking_ref
    store.appointments.update_one(
        {"company_id": 51, "appointment_id": "apt_seed_1"},
        {
            "$set": {
                "company_id": 51,
                "appointment_id": "apt_seed_1",
                "booking_ref": "APT-9911",
                "source": "wesal_link",
                "meeting_type": "1-2-1",
                "title": "Demo with Verma Logistics",
                "attendee_name": "Neha Verma",
                "attendee_email": "neha@vermalogistics.in",
                "start_utc": "2026-12-14T05:30:00+00:00",
                "end_utc": "2026-12-14T06:00:00+00:00",
                "status": "confirmed",
            }
        },
        upsert=True,
    )

    mock_crm = MagicMock()
    mock_crm.fetch_email_inbox = AsyncMock(
        return_value={
            "data": {
                "connected": True,
                "account_email": "sales@org51.in",
                "items": [
                    {
                        "external_message_id": "msg_gcal_invite_1",
                        "sender_email": "calendar-notification@google.com",
                        "sender_name": "Google Calendar",
                        "subject": "Invitation: AI Product Demo @ Mon 14 Dec 2026 3:30pm IST",
                        "body": "Attendee: buyer@zenithcorp.in\nJoin Google Meet: https://meet.google.com/zen-demo-101\nWhen: 14 Dec 2026 3:30 PM IST",
                        "folder": "inbox",
                    },
                    {
                        "external_message_id": "msg_cust_resched_1",
                        "sender_email": "neha@vermalogistics.in",
                        "sender_name": "Neha Verma",
                        "subject": "Re: Slot confirmed APT-9911 rescheduled",
                        "body": "Hi team, please reschedule APT-9911 to 15 Dec 2026 4:00 PM IST.",
                        "folder": "inbox",
                    },
                ],
            }
        }
    )
    mock_crm.list_leads = AsyncMock(return_value={"data": {"leads": []}})
    mock_crm.list_customers = AsyncMock(return_value={"data": {"customers": []}})

    with (
        patch("app.services.email_sync.CrmApiClient", return_value=mock_crm),
        patch("app.services.inbox_ai.CrmApiClient", return_value=mock_crm),
    ):
        res = asyncio.run(
            fetch_and_prepare_synced_emails(
                company_id=51,
                crm_token="tok_51",
                sender_user="Manager",
                organization_name="Org 51",
                existing_keys=set(),
                contacts_by_handle={},
            )
        )

    assert res["ok"] is True
    assert res["bookings_synced_count"] == 2
    assert len(res["prepared_items"]) == 2
    assert all(it.get("booking_sync", {}).get("detected") for it in res["prepared_items"])

    # Google Calendar invite created a tracker entry despite calendar-notification@ sender
    gcal_row = store.appointments.find_one({"company_id": 51, "attendee_email": "buyer@zenithcorp.in"})
    assert gcal_row is not None
    assert gcal_row["meeting_url"] == "https://meet.google.com/zen-demo-101"

    # Existing booking APT-9911 updated to new date/time & rescheduled status
    updated_seed = store.appointments.find_one({"company_id": 51, "booking_ref": "APT-9911"})
    assert updated_seed is not None
    assert updated_seed["status"] == "rescheduled"
    assert updated_seed["start_utc"].startswith("2026-12-15T10:30:00")


def test_ai_lead_recommendation_search_filter_pagination():
    client = TestClient(app)
    mgr_tok = _issue_crm_token(client, company_id=61, role_name="Sales Manager", user_id=31)
    mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}

    sample_leads = [
        {
            "id": 101,
            "lead_code": "LD-0101",
            "name": "Cold Prospect",
            "company": "Cold Co",
            "email": "cold@coldco.in",
            "mobile": "9811111111",
            "status": "New Lead",
            "ai_score": 20,
            "ai_tier": "Cold",
            "lead_value": "10000",
        },
        {
            "id": 102,
            "lead_code": "LD-0102",
            "name": "Rohan Verma",
            "company": "SoftwarePython Tech",
            "email": "softwarepython123@gmail.com",
            "mobile": "9825012345",
            "status": "Interested",
            "ai_score": 92,
            "ai_tier": "Hot",
            "lead_value": "185000",
        },
        {
            "id": 103,
            "lead_code": "LD-0103",
            "name": "Meera Kapoor",
            "company": "Kapoor Industries",
            "email": "meera@kapoor.in",
            "mobile": "",
            "status": "Quotation Sent",
            "ai_score": 84,
            "ai_tier": "Hot",
            "lead_value": "240000",
        },
        {
            "id": 104,
            "lead_code": "LD-0104",
            "name": "Closed Deal",
            "company": "Won Ltd",
            "email": "won@wonltd.in",
            "mobile": "9822222222",
            "status": "Converted",
            "ai_score": 95,
            "ai_tier": "Hot",
            "lead_value": "90000",
        },
    ]

    mock_crm = MagicMock()
    mock_crm.list_leads = AsyncMock(return_value={"data": {"items": sample_leads}})
    mock_crm.list_quotations = AsyncMock(
        return_value={"data": {"items": [{"id": 9, "lead_id": 103, "status": "sent"}]}}
    )
    mock_crm.list_tasks = AsyncMock(
        return_value={"data": {"items": [{"id": 5, "entity_type": "lead", "entity_id": 102, "status": "open"}]}}
    )

    with patch("app.api.v1.crm_appointments.CrmApiClient", return_value=mock_crm):
        res_all = client.get("/api/v1/crm/appointments/recommended-leads?page=1&page_size=4", headers=mgr_hdr)
        assert res_all.status_code == 200
        data = res_all.json()
        assert data["important_count"] == 2
        # Important leads (102 & 103) appear first before cold (101) and closed (104)
        top_ids = [r["id"] for r in data["items"][:2]]
        assert set(top_ids) == {102, 103}
        assert all(r["recommendation_tier"] == "important" for r in data["items"][:2])
        assert data["items"][-1]["id"] == 104

        # Filter important only + pagination works
        res_imp = client.get(
            "/api/v1/crm/appointments/recommended-leads?filter_by=important&page=1&page_size=4", headers=mgr_hdr
        )
        assert res_imp.status_code == 200
        assert res_imp.json()["total"] == 2

        # Search by customer email matches test lead cleanly
        res_q = client.get("/api/v1/crm/appointments/recommended-leads?q=softwarepython123@gmail.com", headers=mgr_hdr)
        assert res_q.status_code == 200
        assert len(res_q.json()["items"]) == 1
        assert res_q.json()["items"][0]["email"] == "softwarepython123@gmail.com"


def test_gcal_schedule_url_auto_activates_when_saved_in_crm():
    client = TestClient(app)
    mgr_tok = _issue_crm_token(client, company_id=71, role_name="Sales Manager", user_id=41)
    mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}
    mock_crm = MagicMock()
    mock_crm.get_channel_status = AsyncMock(
        return_value={
            "data": {
                "whatsapp": {"connected": False},
                "google_calendar": {
                    "connected": True,
                    "email": "boss@org71.in",
                    "booking_url": "https://calendar.app.google/org71-demo",
                    "connect_url": "http://localhost/sales-management/integrations/calendar",
                },
            }
        }
    )
    mock_crm.get_calendar_events = AsyncMock(return_value={"data": {"connected": True, "events": []}})
    with (
        patch("app.api.v1.crm_appointments.CrmApiClient", return_value=mock_crm),
        patch("app.services.appointments.CrmApiClient", return_value=mock_crm),
    ):
        tr = client.get("/api/v1/crm/appointments/tracker", headers=mgr_hdr)
        assert tr.status_code == 200
        s = tr.json()["settings"]
        assert s["default_provider"] == "google_calendar"
        assert s["active_booking_url"] == "https://calendar.app.google/org71-demo"


def test_personalized_invite_autofill_and_crm_logo_branding():
    client = TestClient(app)
    mgr_tok = _issue_crm_token(client, company_id=81, company_name="Webvision", role_name="Sales Manager", user_id=51)
    mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}
    upsert_sla_policy(81, {"working_days": [0, 1, 2, 3, 4, 5, 6]})

    mock_crm = MagicMock()
    mock_crm.get_channel_status = AsyncMock(
        return_value={
            "data": {
                "whatsapp": {"connected": True},
                "google_calendar": {"connected": True, "email": "cal@webvision.in"},
                "organization": {
                    "company_name": "Webvision",
                    "tagline": "Complete Air Compressor Solutions",
                    "logo_url": "http://localhost:8000/assets/images/logos/logo.png",
                },
            }
        }
    )
    mock_crm.get_calendar_events = AsyncMock(return_value={"data": {"connected": True, "events": []}})
    mock_crm.get_calendar_freebusy = AsyncMock(return_value={"data": {"connected": True, "busy": []}})
    mock_crm.create_calendar_event = AsyncMock(return_value={"data": {"event": {"id": "ev_81"}}})
    mock_crm.list_leads = AsyncMock(return_value={"data": {"items": []}})
    mock_crm.create_activity = AsyncMock(return_value={"data": {"activity_id": 12}})
    mock_crm.create_approval = AsyncMock(return_value={"data": {"approval_id": "apr_81"}})
    mock_crm.decide_approval = AsyncMock(return_value={"status": "ok"})
    mock_crm.send_message = AsyncMock(return_value={"status": "ok"})

    with (
        patch("app.api.v1.crm_appointments.CrmApiClient", return_value=mock_crm),
        patch("app.services.appointments.CrmApiClient", return_value=mock_crm),
    ):
        tr = client.get("/api/v1/crm/appointments/tracker", headers=mgr_hdr)
        assert tr.status_code == 200
        slug = tr.json()["settings"]["booking_slug"]

        # Mint personalized invite token for CRM Lead LD-1721
        inv_res = client.post(
            "/api/v1/crm/appointments/invite-token",
            headers=mgr_hdr,
            json={
                "lead_id": 2599,
                "attendee_name": "Rohan Verma",
                "attendee_phone": "9825012345",
                "attendee_email": "softwarepython123@gmail.com",
                "attendee_company": "SoftwarePython Tech",
            },
        )
        assert inv_res.status_code == 200
        tok = inv_res.json()["invite_token"]
        assert f"?inv={tok}" in inv_res.json()["booking_url"]

        # Public config resolves CRM organization logo + tagline + customer prefill
        cfg_res = client.get(f"/api/public/book/{slug}/config?inv={tok}")
        assert cfg_res.status_code == 200
        cfg = cfg_res.json()
        assert cfg["organization_name"] == "Webvision"
        assert cfg["organization_tagline"] == "Complete Air Compressor Solutions"
        assert cfg["organization_logo_url"] == "http://localhost:8000/assets/images/logos/logo.png"
        assert cfg["prefill"]["personalized"] is True
        assert cfg["prefill"]["attendee_name"] == "Rohan Verma"
        assert cfg["prefill"]["attendee_phone"] == "9825012345"
        assert cfg["prefill"]["attendee_email"] == "softwarepython123@gmail.com"
        assert cfg["prefill"]["attendee_company"] == "SoftwarePython Tech"

        # Submitting with invite_token links CRM lead_id cleanly even if email is edited
        slots = client.get(f"/api/public/book/{slug}/slots?date_iso={_next_work_day().isoformat()}").json()["slots"]
        bk_res = client.post(
            f"/api/public/book/{slug}",
            json={
                "attendee_name": "Rohan Verma",
                "attendee_phone": "9825012345",
                "attendee_email": "edited_rohan@other.com",
                "attendee_company": "SoftwarePython Tech",
                "start_utc": slots[0]["start_utc"],
                "invite_token": tok,
            },
        )
        assert bk_res.status_code == 200
        saved = store.appointments.find_one({"company_id": 81, "booking_ref": bk_res.json()["booking_ref"]})
        assert saved is not None
        assert saved["lead_id"] == 2599


def test_crm_gcal_schema_normalization_and_lead_code_backfill() -> None:
    """CRM createEvent flat schema + listEvents items schema + empty lead_code backfill work together."""
    store.appointments.delete_many({"company_id": 82})
    store.booking_settings.delete_many({"company_id": 82})

    client = TestClient(app)
    mgr_tok = _issue_crm_token(client, company_id=82, company_name="Webvision", role_name="Manager", user_id=52)
    mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}
    upsert_sla_policy(82, {"working_days": [0, 1, 2, 3, 4, 5, 6]})

    # Insert historical row having lead_id=2599 but blank lead_code='' (like APT-543C20)
    slot_dt = (_next_work_day() + timedelta(days=1)).isoformat()
    store.appointments.update_one(
        {"company_id": 82, "appointment_id": "apt_legacy_2599"},
        {
            "$set": {
                "company_id": 82,
                "appointment_id": "apt_legacy_2599",
                "booking_ref": "APT-LEGACY21",
                "source": "wesal_link",
                "meeting_type": "1-2-1",
                "title": "1-2-1 with Rohan Verma",
                "attendee_name": "Rohan Verma",
                "attendee_company": "SoftwarePython Tech",
                "attendee_email": "softwarepython123@gmail.com",
                "attendee_phone": "9825012345",
                "attendee_timezone": "Asia/Kolkata",
                "host_timezone": "Asia/Kolkata",
                "start_utc": f"{slot_dt}T07:20:00+00:00",
                "end_utc": f"{slot_dt}T07:50:00+00:00",
                "duration_minutes": 30,
                "status": "confirmed",
                "lead_id": 2599,
                "lead_code": "",
                "external_event_id": "",
                "meeting_url": "",
            }
        },
        upsert=True,
    )

    mock_crm = MagicMock()
    mock_crm.get_channel_status = AsyncMock(
        return_value={
            "data": {
                "whatsapp": {"connected": True},
                "google_calendar": {"connected": True, "email": "cal@webvision.in"},
            }
        }
    )
    # Simulate CRM Calendar.php real schema: listEvents -> items/account_email + createEvent -> event_id/meeting_url
    mock_crm.get_calendar_events = AsyncMock(
        return_value={
            "data": {
                "success": True,
                "connected": True,
                "account_email": "cal@webvision.in",
                "items": [
                    {
                        "id": "gcal_item_99",
                        "summary": "Demo via GCal Items Schema",
                        "status": "confirmed",
                        "start": f"{slot_dt}T10:00:00+00:00",
                        "end": f"{slot_dt}T10:30:00+00:00",
                        "meeting_url": "https://meet.google.com/gcal-item-99",
                        "attendees": [{"email": "anita.k@horizon.in", "name": "Anita Kulkarni"}],
                    }
                ],
            }
        }
    )
    mock_crm.get_calendar_freebusy = AsyncMock(return_value={"data": {"connected": True, "busy": []}})
    mock_crm.create_calendar_event = AsyncMock(
        return_value={
            "data": {
                "success": True,
                "event_id": "flat_ev_82",
                "meeting_url": "https://meet.google.com/flat-ev-82",
                "html_link": "https://calendar.google.com/event?eid=flat82",
            }
        }
    )
    mock_crm.list_leads = AsyncMock(
        return_value={
            "data": {
                "items": [
                    {
                        "id": 2599,
                        "lead_code": "LD-1721",
                        "name": "Rohan Verma",
                        "company": "SoftwarePython Tech",
                        "email": "softwarepython123@gmail.com",
                        "mobile": "9825012345",
                    }
                ]
            }
        }
    )
    mock_crm.create_activity = AsyncMock(return_value={"data": {"activity_id": 55}})
    mock_crm.create_approval = AsyncMock(return_value={"data": {"approval_id": "apr_82"}})
    mock_crm.decide_approval = AsyncMock(return_value={"status": "ok"})
    mock_crm.send_message = AsyncMock(return_value={"status": "ok"})

    with (
        patch("app.api.v1.crm_appointments.CrmApiClient", return_value=mock_crm),
        patch("app.services.appointments.CrmApiClient", return_value=mock_crm),
    ):
        tr = client.get("/api/v1/crm/appointments/tracker", headers=mgr_hdr)
        assert tr.status_code == 200
        rows_by_ref = {r["booking_ref"]: r for r in tr.json()["rows"]}
        assert "APT-LEGACY21" in rows_by_ref
        assert rows_by_ref["APT-LEGACY21"]["lead_code"] == "LD-1721"

        synced_rows = [r for r in tr.json()["rows"] if r.get("external_event_id") == "gcal_item_99"]
        assert len(synced_rows) == 1
        assert synced_rows[0]["attendee_name"] == "Anita Kulkarni"
        assert synced_rows[0]["meeting_url"] == "https://meet.google.com/gcal-item-99"

        # New booking using flat createEvent response schema captures external_event_id + Meet URL + lead_code
        slots = client.get(f"/api/v1/crm/appointments/slots?date_iso={slot_dt}", headers=mgr_hdr).json()["slots"]
        picked = next(s for s in slots if "10:00" not in s["start_utc"] and "07:20" not in s["start_utc"])
        created = client.post(
            "/api/v1/crm/appointments",
            headers=mgr_hdr,
            json={
                "title": "1-2-1 Compressor Review",
                "attendee_name": "Rohan Verma",
                "attendee_email": "softwarepython123@gmail.com",
                "attendee_phone": "9825012345",
                "start_utc": picked["start_utc"],
                "lead_id": 2599,
            },
        )
        assert created.status_code == 200
        ap = created.json()["appointment"]
        assert ap["external_event_id"] == "flat_ev_82"
        assert ap["meeting_url"] == "https://meet.google.com/flat-ev-82"
        assert ap["lead_code"] == "LD-1721"

        # AI Reminder generation for already-booked appointment (WhatsApp + Email)
        wa_rem = client.post(
            f"/api/v1/crm/appointments/{ap['appointment_id']}/ai-reminder",
            headers=mgr_hdr,
            json={"channel": "whatsapp"},
        )
        assert wa_rem.status_code == 200
        wa_json = wa_rem.json()
        assert wa_json["channel"] == "whatsapp"
        assert wa_json["recipient"] == "9825012345"
        assert "https://meet.google.com/flat-ev-82" in wa_json["body"]
        assert ap["booking_ref"] in wa_json["body"]

        em_rem = client.post(
            f"/api/v1/crm/appointments/{ap['appointment_id']}/ai-reminder",
            headers=mgr_hdr,
            json={"channel": "email"},
        )
        assert em_rem.status_code == 200
        em_json = em_rem.json()
        assert em_json["channel"] == "email"
        assert em_json["recipient"] == "softwarepython123@gmail.com"
        assert em_json["subject"].startswith("Reminder:")
        assert "https://meet.google.com/flat-ev-82" in em_json["body"]

    # Sending AI Reminder via share-link-stream increments reminder_count & persists last_reminder_channel
    mock_crm_deliv = MagicMock()
    mock_crm_deliv.get_channel_status = AsyncMock(
        return_value={"data": {"whatsapp": {"connected": True}, "email": {"connected": True}}}
    )
    mock_crm_deliv.create_approval = AsyncMock(return_value={"data": {"approval_id": "apr_rem_82"}})
    mock_crm_deliv.decide_approval = AsyncMock(return_value={"status": "ok"})
    mock_crm_deliv.send_message = AsyncMock(return_value={"data": {"id": "msg_rem_82", "message_id": "msg_rem_82"}})

    with patch("app.services.inbox_delivery.CrmApiClient", return_value=mock_crm_deliv):
        rem_stream = client.post(
            "/api/v1/crm/appointments/share-link-stream",
            headers=mgr_hdr,
            json={
                "channel": "email",
                "recipient": "softwarepython123@gmail.com",
                "recipient_name": "Rohan Verma",
                "subject": em_json["subject"],
                "body": em_json["body"],
                "lead_id": 2599,
                "appointment_id": ap["appointment_id"],
                "mode": "reminder",
            },
        )
        assert rem_stream.status_code == 200
        rem_evs = [json.loads(ln[6:]) for ln in rem_stream.text.splitlines() if ln.startswith("data: ")]
        assert rem_evs[-1]["type"] == "done"
        assert rem_evs[-1]["item"]["reminded"] is True
        assert rem_evs[-1]["item"]["reminder_count"] == 1

    saved_rem = store.appointments.find_one({"company_id": 82, "appointment_id": ap["appointment_id"]})
    assert saved_rem["reminder_count"] == 1
    assert saved_rem["last_reminder_channel"] == "email"
    assert saved_rem["last_reminder_sent_at"]

    # UI markers verify manual Remind buttons are removed, top Reminders modal & expandable Reminders Sent column exist
    admin_js = (BACKEND_DIR / "static" / "js" / "admin.js").read_text(encoding="utf-8")
    ap_html = (BACKEND_DIR / "pages" / "appointments" / "page.html").read_text(encoding="utf-8")
    assert 'class="fu-wa-send-btn is-remind' not in admin_js
    assert "apRenderRemindersCell" in admin_js
    assert "js-ap-rem-expand" in admin_js
    assert 'id="ap-reminders-btn"' in ap_html
    assert 'id="ap-reminders-modal"' in ap_html
    assert "Reminders Sent" in ap_html


def test_24x7_automated_online_meet_reminders_engine(monkeypatch) -> None:
    """24x7 engine sends 24h & 1h AI WhatsApp+Email reminders with international timezone conversion & history."""
    import asyncio
    from datetime import UTC, datetime

    from app.services.appointments import run_appointment_reminder_sweep_for_company

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    store.appointments.delete_many({"company_id": 83})
    store.booking_settings.delete_many({"company_id": 83})

    client = TestClient(app)
    mgr_tok = _issue_crm_token(client, company_id=83, company_name="Webvision", role_name="Manager", user_id=53)
    mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}
    upsert_sla_policy(83, {"working_days": [0, 1, 2, 3, 4, 5, 6], "timezone": "Asia/Kolkata"})

    sent_payloads: list[dict] = []
    mock_crm = MagicMock()
    mock_crm.get_channel_status = AsyncMock(
        return_value={"data": {"whatsapp": {"connected": True}, "email": {"connected": True}}}
    )
    mock_crm.get_calendar_events = AsyncMock(return_value={"data": {"connected": False, "events": []}})
    mock_crm.get_calendar_freebusy = AsyncMock(return_value={"data": {"connected": False, "busy": []}})
    mock_crm.create_calendar_event = AsyncMock(return_value={"data": {}})
    mock_crm.list_leads = AsyncMock(return_value={"data": {"items": []}})
    mock_crm.create_approval = AsyncMock(return_value={"data": {"approval_id": "apr_auto_83"}})
    mock_crm.decide_approval = AsyncMock(return_value={"status": "ok"})

    async def fake_send_msg(payload):
        sent_payloads.append(dict(payload))
        return {"data": {"id": f"m_{len(sent_payloads)}"}}

    mock_crm.send_message = AsyncMock(side_effect=fake_send_msg)

    with (
        patch("app.api.v1.crm_appointments.CrmApiClient", return_value=mock_crm),
        patch("app.services.appointments.CrmApiClient", return_value=mock_crm),
    ):
        # Default reminder settings are ON out-of-the-box (24h + 1h, WhatsApp + Email, AI enabled)
        tr0 = client.get("/api/v1/crm/appointments/tracker", headers=mgr_hdr).json()
        assert tr0["reminder_settings"]["reminders_enabled"] is True
        assert tr0["reminder_settings"]["reminder_offsets_mins"] == [1440, 60]
        assert tr0["reminder_settings"]["reminder_channels"] == ["whatsapp", "email"]
        assert tr0["reminder_settings"]["reminder_ai_enabled"] is True

        # Save settings (keep 24h & 1h, friendly_hinglish tone, dual timezone ON)
        put_res = client.put(
            "/api/v1/crm/appointments/reminders/settings",
            headers=mgr_hdr,
            json={
                "reminders_enabled": True,
                "reminder_offsets_mins": [1440, 60],
                "reminder_channels": ["whatsapp", "email"],
                "reminder_ai_enabled": True,
                "reminder_tone": "warm_professional",
                "reminder_include_meet_link": True,
                "reminder_dual_timezone": True,
            },
        )
        assert put_res.status_code == 200

        # Schedule international appointment (Europe/London client) 36 hours in the future
        start_dt = datetime(2027, 2, 10, 12, 30, tzinfo=UTC)
        created_at_dt = datetime(2027, 2, 8, 12, 0, tzinfo=UTC)
        store.appointments.update_one(
            {"company_id": 83, "appointment_id": "apt_uk_83"},
            {
                "$set": {
                    "company_id": 83,
                    "appointment_id": "apt_uk_83",
                    "booking_ref": "APT-UK83",
                    "source": "wesal_link",
                    "meeting_type": "1-2-1",
                    "title": "UK Enterprise Demo",
                    "attendee_name": "Oliver Grant",
                    "attendee_company": "Thames Flow Ltd",
                    "attendee_email": "oliver@thamesflow.co.uk",
                    "attendee_phone": "+447700900123",
                    "attendee_timezone": "Europe/London",
                    "host_timezone": "Asia/Kolkata",
                    "start_utc": start_dt.isoformat(),
                    "end_utc": (start_dt + timedelta(minutes=30)).isoformat(),
                    "duration_minutes": 30,
                    "meeting_url": "https://meet.google.com/uk-demo-83",
                    "status": "confirmed",
                    "created_at": created_at_dt.isoformat(),
                    "updated_at": created_at_dt.isoformat(),
                    "reminder_history": [],
                    "reminder_sent_offsets": [],
                    "reminder_count": 0,
                }
            },
            upsert=True,
        )

        # 1) Too early (30h before): 0 reminders sent
        sw_early = asyncio.run(
            run_appointment_reminder_sweep_for_company(
                company_id=83,
                client=mock_crm,
                organization_name="Webvision",
                now_override=start_dt - timedelta(hours=30),
            )
        )
        assert sw_early["sent"] == 0

        # 2) 24h before window: sends WhatsApp + Email with dual international timezone strings
        sw_24 = asyncio.run(
            run_appointment_reminder_sweep_for_company(
                company_id=83,
                client=mock_crm,
                organization_name="Webvision",
                now_override=start_dt - timedelta(hours=23, minutes=59),
            )
        )
        assert sw_24["sent"] == 1
        assert len(sent_payloads) == 2
        assert {p["channel"] for p in sent_payloads} == {"whatsapp", "email"}
        for p in sent_payloads:
            assert "https://meet.google.com/uk-demo-83" in p["body"]
            assert "Your time:" in p["body"] and "Europe/London" in p["body"]
            assert "Our time:" in p["body"] and "Asia/Kolkata" in p["body"]

        # Duplicate sweep in same window is idempotent (0 new sends)
        sw_dup = asyncio.run(
            run_appointment_reminder_sweep_for_company(
                company_id=83,
                client=mock_crm,
                organization_name="Webvision",
                now_override=start_dt - timedelta(hours=23, minutes=55),
            )
        )
        assert sw_dup["sent"] == 0

        # 3) 1h before window: sends WhatsApp + Email again, updating reminder_count == 2 & reminder_history len == 2
        sw_1h = asyncio.run(
            run_appointment_reminder_sweep_for_company(
                company_id=83,
                client=mock_crm,
                organization_name="Webvision",
                now_override=start_dt - timedelta(minutes=59),
            )
        )
        assert sw_1h["sent"] == 1
        assert len(sent_payloads) == 4

        tr_final = client.get("/api/v1/crm/appointments/tracker", headers=mgr_hdr).json()
        uk_row = next(r for r in tr_final["rows"] if r["booking_ref"] == "APT-UK83")
        assert uk_row["reminder_count"] == 2
        assert uk_row["reminder_24h_sent"] is True
        assert uk_row["reminder_1h_sent"] is True
        assert len(uk_row["reminder_history"]) == 2
        assert {h["offset_label"] for h in uk_row["reminder_history"]} == {"24h before", "1h before"}
        assert tr_final["counts"]["reminders_sent"] == 2


def test_edit_booking_syncs_gcal_resets_reminders_and_notifies_selected_channel() -> None:
    """Editing/cancelling a booking patches/deletes Google Calendar event, resets reminder offsets, and notifies via chosen channel."""
    import asyncio
    from datetime import UTC, datetime

    from app.connectors.crm_client import CrmApiClient, CrmClientError

    store.appointments.delete_many({"company_id": 84})
    store.booking_settings.delete_many({"company_id": 84})

    # Path-injection guard on calendar event_id
    raw_cli = CrmApiClient(crm_token="tok_84", company_id=84)
    with pytest.raises(CrmClientError):
        asyncio.run(raw_cli.update_calendar_event("../etc/passwd", {"summary": "bad"}))
    with pytest.raises(CrmClientError):
        asyncio.run(raw_cli.delete_calendar_event("bad id with spaces"))

    client = TestClient(app)
    mgr_tok = _issue_crm_token(client, company_id=84, company_name="Webvision", role_name="Manager", user_id=54)
    mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}
    upsert_sla_policy(84, {"working_days": [0, 1, 2, 3, 4, 5, 6], "timezone": "Asia/Kolkata"})

    old_start = datetime(2027, 3, 10, 10, 0, tzinfo=UTC)
    store.appointments.update_one(
        {"company_id": 84, "appointment_id": "apt_edit_84"},
        {
            "$set": {
                "company_id": 84,
                "appointment_id": "apt_edit_84",
                "booking_ref": "APT-ED84",
                "external_event_id": "gcal_ev_84",
                "source": "wesal_link",
                "meeting_type": "1-2-1",
                "title": "Architecture Review",
                "attendee_name": "Meera Nair",
                "attendee_company": "Nair Systems",
                "attendee_email": "meera@nairsys.in",
                "attendee_phone": "+919820055443",
                "attendee_timezone": "Asia/Kolkata",
                "host_timezone": "Asia/Kolkata",
                "start_utc": old_start.isoformat(),
                "end_utc": (old_start + timedelta(minutes=30)).isoformat(),
                "duration_minutes": 30,
                "meeting_url": "https://meet.google.com/ed-84-meet",
                "status": "confirmed",
                "lead_id": 784,
                "lead_code": "LD-0784",
                "reminder_24h_sent": True,
                "reminder_1h_sent": False,
                "reminder_sent_offsets": ["1440m"],
                "reminder_history": [{"offset_label": "24h before", "sent_at": "2027-03-09T10:00:00+00:00"}],
                "reminder_count": 1,
            }
        },
        upsert=True,
    )

    sent_msgs: list[dict] = []
    mock_crm = MagicMock()
    mock_crm.get_channel_status = AsyncMock(
        return_value={"data": {"whatsapp": {"connected": True}, "email": {"connected": True}}}
    )
    mock_crm.update_calendar_event = AsyncMock(
        return_value={
            "data": {
                "success": True,
                "event_id": "gcal_ev_84",
                "meeting_url": "https://meet.google.com/ed-84-meet",
            }
        }
    )
    mock_crm.delete_calendar_event = AsyncMock(return_value={"data": {"success": True, "deleted": True}})
    mock_crm.create_approval = AsyncMock(return_value={"data": {"approval_id": "apr_upd_84"}})
    mock_crm.decide_approval = AsyncMock(return_value={"status": "ok"})
    mock_crm.create_activity = AsyncMock(return_value={"data": {"activity_id": 841}})

    async def fake_send(payload):
        sent_msgs.append(dict(payload))
        return {"data": {"id": f"m_{len(sent_msgs)}"}}

    mock_crm.send_message = AsyncMock(side_effect=fake_send)

    new_start = datetime(2027, 3, 12, 14, 0, tzinfo=UTC)
    with (
        patch("app.api.v1.crm_appointments.CrmApiClient", return_value=mock_crm),
        patch("app.services.appointments.CrmApiClient", return_value=mock_crm),
    ):
        # 1) Reschedule via PATCH with notify_channel='whatsapp'
        r1 = client.patch(
            "/api/v1/crm/appointments/apt_edit_84",
            headers=mgr_hdr,
            json={
                "start_utc": new_start.isoformat(),
                "status": "rescheduled",
                "notify_channel": "whatsapp",
            },
        )
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["gcal_synced"] is True
        assert d1["notification_sent_via"] == ["whatsapp"]
        assert mock_crm.update_calendar_event.await_count == 1
        assert mock_crm.update_calendar_event.await_args.args[0] == "gcal_ev_84"
        assert len(sent_msgs) == 1
        assert sent_msgs[0]["channel"] == "whatsapp"
        assert "APT-ED84" in sent_msgs[0]["body"]
        assert "https://meet.google.com/ed-84-meet" in sent_msgs[0]["body"]

        # Reminder offsets reset for the new slot
        after_r1 = store.appointments.find_one({"company_id": 84, "appointment_id": "apt_edit_84"})
        assert after_r1["reminder_sent_offsets"] == []
        assert after_r1["reminder_24h_sent"] is False
        assert after_r1["rescheduled_at"]

        # 2) Cancel via PATCH with notify_channel='email' -> deletes Google Calendar event & emails customer
        r2 = client.patch(
            "/api/v1/crm/appointments/apt_edit_84",
            headers=mgr_hdr,
            json={"status": "cancelled", "notify_channel": "email"},
        )
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["gcal_synced"] is True
        assert d2["notification_sent_via"] == ["email"]
        assert mock_crm.delete_calendar_event.await_count == 1
        assert mock_crm.delete_calendar_event.await_args.args[0] == "gcal_ev_84"
        assert len(sent_msgs) == 2
        assert sent_msgs[1]["channel"] == "email"
        assert "cancelled" in sent_msgs[1]["body"].lower()


def test_auto_select_connected_calendar_and_env_production_urls(monkeypatch) -> None:
    """Connected Google Calendar/Calendly auto-selects provider; .env URLs override localhost cleanly."""
    from app.core.config import get_settings

    store.appointments.delete_many({"company_id": 85})
    store.booking_settings.delete_many({"company_id": 85})

    monkeypatch.setenv("CRM_BASE_URL", "https://crm.prod-wesal.com")
    monkeypatch.setenv("WESAL_PUBLIC_URL", "https://ai.prod-wesal.com")
    get_settings.cache_clear()
    try:
        client = TestClient(app)
        mgr_tok = _issue_crm_token(client, company_id=85, company_name="Webvision", role_name="Manager", user_id=55)
        mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}

        mock_crm = MagicMock()
        mock_crm.get_channel_status = AsyncMock(
            return_value={
                "data": {
                    "whatsapp": {"connected": False},
                    "google_calendar": {"connected": True, "email": "owner@prod-wesal.com"},
                }
            }
        )
        mock_crm.get_calendar_events = AsyncMock(return_value={"data": {"connected": True, "events": []}})
        mock_crm.get_calendar_freebusy = AsyncMock(return_value={"data": {"connected": True, "busy": []}})
        mock_crm.list_leads = AsyncMock(return_value={"data": {"items": []}})

        with (
            patch("app.api.v1.crm_appointments.CrmApiClient", return_value=mock_crm),
            patch("app.services.appointments.CrmApiClient", return_value=mock_crm),
        ):
            tr = client.get("/api/v1/crm/appointments/tracker", headers=mgr_hdr)
            assert tr.status_code == 200
            data = tr.json()
            # Connected Google Calendar auto-selects google_calendar provider while active_booking_url uses .env prod URL
            assert data["settings"]["default_provider"] == "google_calendar"
            assert data["settings"]["active_booking_url"].startswith("https://ai.prod-wesal.com/book/")
            assert "localhost" not in data["settings"]["active_booking_url"]
            assert data["whatsapp_status"]["connect_url"] == "https://crm.prod-wesal.com/integrations/whatsapp"
            assert data["google_calendar_status"]["connect_url"] == "https://crm.prod-wesal.com/integrations/calendar"

        # HTML page injects WESAL_ENV from .env and JS has no hardcoded localhost:8000
        ap_page = client.get("/admin/appointments").text
        assert "https://crm.prod-wesal.com" in ap_page
        assert "https://ai.prod-wesal.com" in ap_page
        assert 'id="ap-link-guide"' in ap_page
        admin_js = (BACKEND_DIR / "static" / "js" / "admin.js").read_text(encoding="utf-8")
        cards_js = (BACKEND_DIR / "static" / "js" / "copilot-cards.js").read_text(encoding="utf-8")
        assert "http://localhost:8000" not in admin_js
        assert "http://localhost:8000" not in cards_js
    finally:
        monkeypatch.delenv("CRM_BASE_URL", raising=False)
        monkeypatch.delenv("WESAL_PUBLIC_URL", raising=False)
        get_settings.cache_clear()


@pytest.mark.isolation
def test_international_dual_timezone_confirmation_tracker_and_exports():
    from app.services.appointments import (
        _canonical_tz_name,
        _tz_differs,
        build_booking_invite_draft,
    )

    assert _canonical_tz_name("Asia/Calcutta") == "Asia/Kolkata"
    assert _tz_differs("Asia/Calcutta", "Asia/Kolkata") is False
    assert _tz_differs("Europe/London", "Asia/Kolkata") is True
    draft = build_booking_invite_draft(
        recipient_name="Oliver Brown",
        booking_url="https://ai.example.com/book/org-91",
        organization_name="Webvision",
    )
    assert "local timezone" in draft.lower()

    client = TestClient(app)
    mgr_tok = _issue_crm_token(client, company_id=91, company_name="Global Valves")
    mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}
    upsert_sla_policy(
        91,
        {
            "timezone": "Asia/Kolkata",
            "working_days": [0, 1, 2, 3, 4, 5],
            "work_start_hhmm": "10:00",
            "work_end_hhmm": "22:00",
        },
    )

    sent_confirm_bodies: list[dict] = []
    mock_crm = MagicMock()
    mock_crm.get_channel_status = AsyncMock(
        return_value={
            "data": {
                "whatsapp": {"connected": True, "display_phone": "+919825011223"},
                "email": {"connected": True, "account_email": "sales@globalvalves.in"},
                "google_calendar": {"connected": False},
            }
        }
    )
    mock_crm.list_leads = AsyncMock(return_value={"data": {"items": []}})
    mock_crm.create_approval = AsyncMock(return_value={"data": {"approval_id": "appr_intl_1"}})
    mock_crm.decide_approval = AsyncMock(return_value={"data": {"status": "approved"}})

    async def _cap_send(payload: dict):
        sent_confirm_bodies.append(dict(payload))
        return {"data": {"ok": True}}

    mock_crm.send_message = AsyncMock(side_effect=_cap_send)

    with (
        patch("app.api.v1.crm_appointments.CrmApiClient", return_value=mock_crm),
        patch("app.services.appointments.CrmApiClient", return_value=mock_crm),
    ):
        tr0 = client.get("/api/v1/crm/appointments/tracker", headers=mgr_hdr)
        assert tr0.status_code == 200
        slug = tr0.json()["settings"]["booking_slug"]

        work_day = _next_work_day().isoformat()
        slots_res = client.get(f"/api/public/book/{slug}/slots?date_iso={work_day}&customer_tz=Europe/London")
        assert slots_res.status_code == 200
        slots = slots_res.json().get("slots") or []
        assert len(slots) >= 2
        assert slots[0].get("customer_label")
        chosen_slot = slots[-1]["start_utc"]

        book_res = client.post(
            f"/api/public/book/{slug}",
            json={
                "attendee_name": "Oliver Brown",
                "attendee_phone": "+447911123456",
                "attendee_email": "oliver@ukvalves.co.uk",
                "attendee_company": "UK Valves Ltd",
                "attendee_timezone": "Europe/London",
                "meeting_type": "1-2-1",
                "start_utc": chosen_slot,
            },
        )
        assert book_res.status_code == 200
        bk_appt = book_res.json()["appointment"]
        assert bk_appt["is_international"] is True
        assert bk_appt["attendee_timezone"] == "Europe/London"
        assert bk_appt["host_timezone"] == "Asia/Kolkata"
        assert "Europe/London" in bk_appt["dual_display_time"]
        assert "Asia/Kolkata" in bk_appt["dual_display_time"]
        assert len(sent_confirm_bodies) == 2
        for msg in sent_confirm_bodies:
            assert "Your time:" in msg["body"]
            assert "Our time:" in msg["body"]
            assert "(Europe/London)" in msg["body"]
            assert "(Asia/Kolkata)" in msg["body"]

        # Same-region alias Asia/Calcutta should normalize to Asia/Kolkata and NOT mark international
        tr1 = client.get("/api/v1/crm/appointments/tracker", headers=mgr_hdr)
        rows = tr1.json()["rows"]
        uk_row = next(r for r in rows if r["attendee_email"] == "oliver@ukvalves.co.uk")
        assert uk_row["is_international"] is True
        assert uk_row["attendee_display_time"]

        alias_res = client.post(
            "/api/v1/crm/appointments",
            headers=mgr_hdr,
            json={
                "title": "Domestic Sync",
                "attendee_name": "Ramesh Shah",
                "attendee_email": "ramesh@domestic.in",
                "attendee_timezone": "Asia/Calcutta",
                "start_utc": slots[0]["start_utc"],
            },
        )
        assert alias_res.status_code == 200
        dom_row = alias_res.json()["appointment"]
        assert dom_row["attendee_timezone"] == "Asia/Kolkata"
        assert dom_row["is_international"] is False

        csv_res = client.get("/api/v1/crm/appointments/export?format=csv", headers=mgr_hdr)
        assert csv_res.status_code == 200
        assert "Client Local Time" in csv_res.text
        assert "Europe/London" in csv_res.text

        xlsx_res = client.get("/api/v1/crm/appointments/export?format=xlsx", headers=mgr_hdr)
        assert xlsx_res.status_code == 200
        wb = load_workbook(io.BytesIO(xlsx_res.content))
        ws = wb.active
        sheet_vals = [str(ws.cell(row=r, column=c).value or "") for r in range(1, ws.max_row + 1) for c in range(1, 14)]
        assert any("Client: " in v and "Our: " in v for v in sheet_vals)


@pytest.mark.isolation
def test_full_crm_lead_activity_sync_across_booking_lifecycle():
    from app.services.appointments import run_appointment_reminder_sweep_for_company

    client = TestClient(app)
    mgr_tok = _issue_crm_token(client, company_id=95, company_name="Sync Industrial Co")
    mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}
    upsert_sla_policy(
        95,
        {
            "timezone": "Asia/Kolkata",
            "working_days": [0, 1, 2, 3, 4, 5],
            "work_start_hhmm": "09:00",
            "work_end_hhmm": "22:00",
        },
    )

    captured_activities: list[dict] = []
    captured_messages: list[dict] = []

    async def _cap_activity(payload: dict, *, idempotency_key: str):
        # Strictly mirror CRM PHP ActivityService.php validation: lead_id > 0 and non-empty title required
        assert int(payload.get("lead_id") or 0) > 0
        assert str(payload.get("title") or "").strip() != ""
        assert payload.get("activity_type") in {
            "note",
            "call",
            "meeting",
            "status_change",
            "quotation",
            "email",
            "task",
            "created",
        }
        assert str(payload.get("external_ref") or "").strip() != ""
        assert idempotency_key
        captured_activities.append(dict(payload))
        return {"data": {"id": len(captured_activities)}}

    async def _cap_msg(payload: dict):
        assert str(payload.get("external_ref") or "").strip() != ""
        captured_messages.append(dict(payload))
        return {"data": {"ok": True}}

    mock_crm = MagicMock()
    mock_crm.get_channel_status = AsyncMock(
        return_value={
            "data": {
                "whatsapp": {"connected": True, "display_phone": "+919825011223"},
                "email": {"connected": True, "account_email": "ops@syncindustrial.in"},
                "google_calendar": {"connected": False},
            }
        }
    )
    mock_crm.list_leads = AsyncMock(
        return_value={
            "data": {
                "items": [
                    {
                        "id": 8801,
                        "lead_code": "LD-8801",
                        "name": "Kunal Patel",
                        "company": "Patel Automations",
                        "mobile": "+919825099881",
                        "email": "kunal@patelauto.in",
                    }
                ]
            }
        }
    )
    mock_crm.create_activity = AsyncMock(side_effect=_cap_activity)
    mock_crm.create_approval = AsyncMock(return_value={"data": {"approval_id": "appr_sync_1"}})
    mock_crm.decide_approval = AsyncMock(return_value={"data": {"status": "approved"}})
    mock_crm.send_message = AsyncMock(side_effect=_cap_msg)

    with (
        patch("app.api.v1.crm_appointments.CrmApiClient", return_value=mock_crm),
        patch("app.services.appointments.CrmApiClient", return_value=mock_crm),
    ):
        now_dt = datetime.now(UTC)
        # 1. Create booking matched to LD-8801 -> logs Scheduled meeting activity
        cr = client.post(
            "/api/v1/crm/appointments",
            headers=mgr_hdr,
            json={
                "title": "Demo & Proposal Walkthrough",
                "attendee_name": "Kunal Patel",
                "attendee_phone": "+91 98250 99881",
                "attendee_email": "kunal@patelauto.in",
                "start_utc": (now_dt + timedelta(minutes=55)).isoformat(),
            },
        )
        assert cr.status_code == 200
        appt_id = cr.json()["appointment"]["appointment_id"]
        assert any(a["title"].startswith("1-2-1 Scheduled") for a in captured_activities)

        # 2. Run 24x7 reminder sweep -> sends WA+Email with external_ref AND logs reminder activity
        sweep = asyncio.run(
            run_appointment_reminder_sweep_for_company(
                company_id=95,
                client=mock_crm,
                organization_name="Sync Industrial Co",
                now_override=now_dt,
            )
        )
        assert sweep["sent"] == 1
        assert len(captured_messages) == 2
        assert any("Reminder Sent" in a["title"] for a in captured_activities)

        # 3. Reschedule with customer alert -> sends update message + logs Rescheduled activity
        new_start = (now_dt + timedelta(days=2)).isoformat()
        upd = client.patch(
            f"/api/v1/crm/appointments/{appt_id}",
            headers=mgr_hdr,
            json={"start_utc": new_start, "status": "rescheduled", "notify_channel": "auto"},
        )
        assert upd.status_code == 200
        assert any("Appointment Rescheduled" in a["title"] for a in captured_activities)

        # 4. Mark Completed without customer message -> still logs Meeting Completed activity
        comp = client.patch(
            f"/api/v1/crm/appointments/{appt_id}",
            headers=mgr_hdr,
            json={"status": "completed", "notify_channel": "none"},
        )
        assert comp.status_code == 200
        assert any("Meeting Completed" in a["title"] for a in captured_activities)


def test_booking_and_webhook_security_hardening() -> None:
    """Verify Calendly fail-closed signature & replay, non-existent team-id lock, SSRF guard, slot grid & single-use invites."""
    from app.services.appointments import (
        create_booking_invite_token,
        resolve_booking_invite,
        upsert_booking_settings,
        verify_calendly_signature,
    )

    body = b'{"event":"invitee.created"}'
    now_ts = str(int(time.time()))
    assert verify_calendly_signature("", f"t={now_ts},v1=deadbeef", body) is False

    stale_ts = str(int(time.time()) - 1000)
    stale_sig = hmac.new(b"k123", f"{stale_ts}.".encode() + body, hashlib.sha256).hexdigest()
    assert verify_calendly_signature("k123", f"t={stale_ts},v1={stale_sig}", body) is False

    fresh_sig = hmac.new(b"k123", f"{now_ts}.".encode() + body, hashlib.sha256).hexdigest()
    assert verify_calendly_signature("k123", f"t={now_ts},v1={fresh_sig}", body) is True

    store.booking_settings.delete_many({"company_id": 999999})
    client = TestClient(app)
    res_404 = client.get("/api/public/book/team-999999/config")
    assert res_404.status_code == 404
    assert store.booking_settings.find_one({"company_id": 999999}) is None

    with pytest.raises(ValueError):
        upsert_booking_settings(96, {"google_ics_url": "http://127.0.0.1:8080/internal.ics"})
    with pytest.raises(ValueError):
        upsert_booking_settings(96, {"calendly_url": "http://169.254.169.254/latest/meta-data"})

    upsert_sla_policy(96, {"working_days": [0, 1, 2, 3, 4, 5, 6]})
    s96 = upsert_booking_settings(96, {"booking_slug": "sec-hardening-96"})
    tok = create_booking_invite_token(company_id=96, lead_id=101, attendee_name="Sec Guest")
    assert len(tok) >= 20
    assert resolve_booking_invite(96, tok)["personalized"] is True

    # Off-hours arbitrary 03:17 AM UTC timestamp should be rejected with 422
    open_day = _next_work_day()
    bad_slot = f"{open_day.isoformat()}T03:17:00+00:00"
    off_hours = client.post(
        f"/api/public/book/{s96['booking_slug']}",
        json={
            "attendee_name": "Attacker",
            "attendee_phone": "9811111111",
            "start_utc": bad_slot,
            "invite_token": tok,
        },
    )
    assert off_hours.status_code == 422

    # Valid slot consumes single-use invite token
    slots = client.get(f"/api/public/book/{s96['booking_slug']}/slots?date_iso={open_day.isoformat()}").json()["slots"]
    ok_book = client.post(
        f"/api/public/book/{s96['booking_slug']}",
        json={
            "attendee_name": "Sec Guest",
            "attendee_phone": "9811111111",
            "start_utc": slots[0]["start_utc"],
            "invite_token": tok,
        },
    )
    assert ok_book.status_code == 200
    assert resolve_booking_invite(96, tok)["personalized"] is False
