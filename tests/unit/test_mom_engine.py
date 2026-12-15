"""Unit & Integration Tests: Zero-Cost Minutes of Meeting (MoM) Engine & CRM Sync."""

from __future__ import annotations

import io
import json
import sys
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.db import store  # noqa: E402
from app.services.mom_engine import extract_transcript_from_upload  # noqa: E402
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
    company_id: int = 101,
    company_name: str = "Webvision Precision",
    user_id: int = 5,
) -> str:
    def fake_sso(url: str, **_kw) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={
                "success": True,
                "context": {
                    "user_id": user_id,
                    "email": f"u{user_id}_org{company_id}@webvision.in",
                    "fullname": "Harshad Verma",
                    "role_id": 2,
                    "role_name": "Sales Manager",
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
    sso_tok = f"sso_mom_{company_id}_{user_id}_abcdef"
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_sync):
        res = client.post("/api/v1/auth/sso-exchange", json={"sso_token": sso_tok})
        assert res.status_code == 200
        return res.json()["token"]


def _build_minimal_docx(paragraphs: list[str]) -> bytes:
    buf = io.BytesIO()
    body_xml = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body_xml}</w:body></w:document>"
    )
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", doc_xml)
    return buf.getvalue()


@pytest.mark.isolation
def test_mom_multiformat_transcript_extraction():
    import asyncio

    # 1. Google Meet / Zoom VTT caption parsing
    vtt_bytes = (
        b"WEBVTT\n\n"
        b"00:00:02.000 --> 00:00:06.500\n"
        b"<v Oliver Brown>We need 5 industrial air compressors quoted by next Tuesday.</v>\n\n"
        b"2\n"
        b"00:00:07.000 --> 00:00:12.000\n"
        b"<v Harshad>Sure Oliver, we will send the revised PI and quote tomorrow.</v>\n"
    )
    vtt_res = asyncio.run(extract_transcript_from_upload(filename="meet.vtt", content_bytes=vtt_bytes))
    assert "WEBVTT" not in vtt_res["text"]
    assert "-->" not in vtt_res["text"]
    assert "Oliver Brown: We need 5 industrial air compressors" in vtt_res["text"]

    # 2. SRT subtitle parsing
    srt_bytes = (
        b"1\n00:01:10,100 --> 00:01:14,200\nClient asked for annual maintenance quote.\n\n"
        b"2\n00:01:15,000 --> 00:01:19,000\nNext call 2026-12-22.\n"
    )
    srt_res = asyncio.run(extract_transcript_from_upload(filename="zoom.srt", content_bytes=srt_bytes))
    assert "00:01:10" not in srt_res["text"]
    assert "Client asked for annual maintenance quote." in srt_res["text"]

    # 3. DOCX parsing
    docx_bytes = _build_minimal_docx(["Discussion: Discussed 15HP compressor pricing", "Next Date: 2026-12-20"])
    docx_res = asyncio.run(extract_transcript_from_upload(filename="call_notes.docx", content_bytes=docx_bytes))
    assert "Discussed 15HP compressor pricing" in docx_res["text"]

    # 4. Audio file routes cleanly through Whisper helper
    with patch(
        "app.services.mom_engine.transcribe_voice_audio",
        new=AsyncMock(return_value={"text": "Client wants revised quote before Friday.", "source": "whisper"}),
    ) as mock_whisper:
        aud_res = asyncio.run(
            extract_transcript_from_upload(
                filename="rec.mp3",
                content_bytes=b"FAKE_MP3_BYTES",
                content_type="audio/mpeg",
            )
        )
        assert mock_whisper.await_count == 1
        assert aud_res["input_source"] == "audio_upload"
        assert "revised quote" in aud_res["text"]

    # 5. Reject empty / unsupported files cleanly
    with pytest.raises(ValueError, match="Unsupported file type"):
        asyncio.run(extract_transcript_from_upload(filename="script.exe", content_bytes=b"MZ123"))


@pytest.mark.isolation
def test_mom_upload_linked_lead_crm_sync_tasks_and_dual_send_isolation():
    client = TestClient(app)
    mgr_tok = _issue_crm_token(client, company_id=101, company_name="Webvision Precision", user_id=5)
    other_tok = _issue_crm_token(client, company_id=202, company_name="Other Org", user_id=8)
    mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}
    other_hdr = {"Authorization": f"Bearer {other_tok}"}
    upsert_sla_policy(101, {"timezone": "Asia/Kolkata", "working_days": [0, 1, 2, 3, 4, 5]})

    activities: list[dict] = []
    tasks: list[dict] = []
    messages: list[dict] = []

    async def _cap_act(payload: dict, *, idempotency_key: str):
        assert int(payload["lead_id"]) > 0
        assert payload["title"].strip() != ""
        activities.append(dict(payload))
        return {"data": {"id": len(activities)}}

    async def _cap_task(payload: dict, *, idempotency_key: str):
        tasks.append(dict(payload))
        return {"data": {"id": 500 + len(tasks)}}

    async def _cap_msg(payload: dict):
        messages.append(dict(payload))
        return {"data": {"message_id": f"m_{len(messages)}"}}

    mock_crm = MagicMock()
    mock_crm.get_channel_status = AsyncMock(
        return_value={
            "data": {
                "whatsapp": {"connected": True, "display_phone": "+919825011223"},
                "email": {"connected": True, "account_email": "sales@webvision.in"},
                "google_calendar": {"connected": False},
            }
        }
    )
    mock_crm.list_leads = AsyncMock(
        return_value={
            "data": {
                "items": [
                    {
                        "id": 4401,
                        "lead_code": "LD-4401",
                        "name": "Oliver Brown",
                        "company": "UK Valves",
                        "mobile": "+447911123456",
                        "email": "oliver@ukvalves.co.uk",
                    }
                ]
            }
        }
    )
    mock_crm.create_activity = AsyncMock(side_effect=_cap_act)
    mock_crm.create_task = AsyncMock(side_effect=_cap_task)
    mock_crm.create_approval = AsyncMock(return_value={"data": {"approval_id": "appr_mom_1"}})
    mock_crm.decide_approval = AsyncMock(return_value={"data": {"status": "approved"}})
    mock_crm.send_message = AsyncMock(side_effect=_cap_msg)
    mock_crm.create_lead = AsyncMock(return_value={"data": {"lead": {"id": 4499, "lead_code": "LD-4499"}}})

    with (
        patch("app.api.v1.crm_appointments.CrmApiClient", return_value=mock_crm),
        patch("app.services.appointments.CrmApiClient", return_value=mock_crm),
        patch("app.services.inbox_delivery.CrmApiClient", return_value=mock_crm),
    ):
        # 1. Create international appointment linked to LD-4401
        cr = client.post(
            "/api/v1/crm/appointments",
            headers=mgr_hdr,
            json={
                "title": "1-2-1 Compressor Quote Review",
                "attendee_name": "Oliver Brown",
                "attendee_company": "UK Valves",
                "attendee_phone": "+447911123456",
                "attendee_email": "oliver@ukvalves.co.uk",
                "attendee_timezone": "Europe/London",
                "start_utc": (datetime.now(UTC) + timedelta(hours=4)).isoformat(),
            },
        )
        assert cr.status_code == 200
        appt_id = cr.json()["appointment"]["appointment_id"]

        # 2. Upload VTT transcript & generate 5-part MoM + push CRM tasks
        vtt_content = (
            b"WEBVTT\n\n"
            b"00:00:01.000 --> 00:00:08.000\n"
            b"Discussion: Reviewed pricing for 5 rotary compressors.\n"
            b"Give: We offered 7% volume discount and 2-year warranty.\n"
            b"Ask: Client asked for UK shipping timeline and final PI.\n"
            b"Action Items: Prepare revised PI with freight charges | Harshad | 2026-12-16\n"
            b"Next Date: 2026-12-20\n"
        )

        gen = client.post(
            "/api/v1/crm/appointments/mom/generate",
            headers=mgr_hdr,
            data={
                "appointment_id": appt_id,
                "push_tasks": "true",
                "mark_completed": "true",
            },
            files={"file": ("uk_valves_call.vtt", vtt_content, "text/vtt")},
        )
        assert gen.status_code == 200
        mom = gen.json()["mom"]
        mom_id = mom["mom_id"]
        assert mom["lead_id"] == 4401
        assert mom["lead_code"] == "LD-4401"
        assert "rotary compressors" in mom["discussion"].lower()
        assert "7% volume discount" in mom["give"].lower()
        assert "shipping timeline" in mom["ask"].lower()
        assert mom["next_date"] == "2026-12-20"
        assert len(mom["action_items"]) >= 1
        assert mom["crm_activity_logged"] is True
        assert any("Minutes of Meeting" in a["title"] for a in activities)
        assert len(tasks) >= 1
        assert tasks[0]["entity_type"] == "lead" and tasks[0]["entity_id"] == 4401

        # Re-pushing tasks is strictly idempotent (0 new duplicates)
        repush = client.post(f"/api/v1/crm/appointments/mom/{mom_id}/push-tasks", headers=mgr_hdr)
        assert repush.status_code == 200
        assert repush.json()["created_count"] == 0

        # Tracker marks appointment Completed + MoM Ready + Intl time preserved in MoM message
        tr = client.get("/api/v1/crm/appointments/tracker", headers=mgr_hdr).json()
        appt_row = next(r for r in tr["rows"] if r["appointment_id"] == appt_id)
        assert appt_row["status"] == "completed"
        assert appt_row["mom_id"] == mom_id
        assert appt_row["mom_status"] == "ready"
        assert "Europe/London" in mom["whatsapp_message"]
        assert "Asia/Kolkata" in mom["whatsapp_message"]

        # 3. Edit MoM fields with regenerate_messages=True -> syncs WA/Email AND preserves existing crm_task_id
        ed = client.patch(
            f"/api/v1/crm/appointments/mom/{mom_id}",
            headers=mgr_hdr,
            json={
                "next_date": "2026-12-24",
                "give": "We offered 8% discount and express shipping.",
                "action_items": [
                    {"task": "Prepare revised PI with freight charges", "owner": "Harshad", "due_date": "2026-12-16"},
                    {"task": "Share UK shipping certificate", "owner": "Logistics", "due_date": "2026-12-17"},
                ],
                "whatsapp_message": "stale message",
                "email_body": "stale email",
                "regenerate_messages": True,
            },
        )
        assert ed.status_code == 200
        ed_mom = ed.json()["mom"]
        assert ed_mom["next_date"] == "2026-12-24"
        assert "8% discount" in ed_mom["email_body"]
        assert "8% discount" in ed_mom["whatsapp_message"]
        # First action kept crm_task_id, second new action pushes only 1 task
        assert ed_mom["action_items"][0].get("crm_task_id") is not None
        assert ed_mom["action_items"][1].get("crm_task_id") is None
        push_new = client.post(f"/api/v1/crm/appointments/mom/{mom_id}/push-tasks", headers=mgr_hdr)
        assert push_new.status_code == 200
        assert push_new.json()["created_count"] == 1

        # 4. Tenant Isolation: Other Org cannot read/edit/send Org 101's MoM
        assert client.get(f"/api/v1/crm/appointments/{appt_id}/mom", headers=other_hdr).json()["mom"] is None
        assert (
            client.patch(
                f"/api/v1/crm/appointments/mom/{mom_id}",
                headers=other_hdr,
                json={"discussion": "Hijack"},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/api/v1/crm/appointments/mom/{mom_id}/send-stream",
                headers=other_hdr,
                json={"channel": "both"},
            ).status_code
            == 404
        )

        # 5. Send MoM via BOTH WhatsApp + Email -> updates mom_status='sent' & sent_channels
        sse = client.post(
            f"/api/v1/crm/appointments/mom/{mom_id}/send-stream",
            headers=mgr_hdr,
            json={"channel": "both"},
        )
        assert sse.status_code == 200
        events = [json.loads(line[6:]) for line in sse.text.splitlines() if line.startswith("data: ")]
        assert any(ev.get("type") == "done" for ev in events)
        assert {m["channel"] for m in messages} == {"whatsapp", "email"}
        fetched = client.get(f"/api/v1/crm/appointments/{appt_id}/mom", headers=mgr_hdr).json()["mom"]
        assert fetched["status"] == "sent"
        assert set(fetched["sent_channels"]) == {"whatsapp", "email"}

        # 6. Non-Lead Customer Booking -> Auto-Converts to CRM Lead on commercial MoM intent
        non_lead_cr = client.post(
            "/api/v1/crm/appointments",
            headers=mgr_hdr,
            json={
                "title": "New Prospect Discovery Call",
                "attendee_name": "Neha Joshi",
                "attendee_company": "Joshi Foods",
                "attendee_phone": "+91 98111 22334",
                "attendee_email": "neha@joshifoods.in",
                "start_utc": (datetime.now(UTC) + timedelta(hours=6)).isoformat(),
            },
        )
        nl_appt_id = non_lead_cr.json()["appointment"]["appointment_id"]
        # Simulate list_leads returning no match before conversion
        mock_crm.list_leads = AsyncMock(return_value={"data": {"items": []}})
        nl_gen = client.post(
            "/api/v1/crm/appointments/mom/generate-stream",
            headers=mgr_hdr,
            data={
                "appointment_id": nl_appt_id,
                "raw_notes": "Customer requested urgent quotation for 2 machines. Follow up on 2026-12-19.",
                "auto_convert_lead": "true",
            },
        )
        assert nl_gen.status_code == 200
        stream_evs = [json.loads(ln[6:]) for ln in nl_gen.text.splitlines() if ln.startswith("data: ")]
        steps_seen = [ev.get("step") for ev in stream_evs if ev.get("type") == "progress"]
        assert "extract" in steps_seen and "format" in steps_seen and "lead_crm" in steps_seen
        done_ev = next(ev for ev in stream_evs if ev.get("type") == "done")
        nl_mom = done_ev["mom"]
        assert nl_mom["lead_id"] == 4499
        assert nl_mom["lead_code"] == "LD-4499"
        assert nl_mom["auto_created_lead"] is True
        assert mock_crm.create_lead.await_count >= 1

        # 7. Hinglish section parsing + Next follow-up date does NOT leak into action_items
        hinglish_notes = (
            "Hamne kya offer/commit kiya:\n"
            "- 7% volume discount + extended warranty\n"
            "Client ki demand / ask:\n"
            "- Installation charges clarification chahiye\n"
            "Action Items:\n"
            "- Revised PI bhejna hai\n"
            "Next follow-up date: 2026-12-18 (Final Closure)\n"
        )
        hg = client.post(
            "/api/v1/crm/appointments/mom/generate",
            headers=mgr_hdr,
            data={"raw_notes": hinglish_notes, "attendee_name": "Rohan Verma"},
        )
        assert hg.status_code == 200
        hg_mom = hg.json()["mom"]
        assert "7% volume discount" in hg_mom["give"].lower()
        assert "installation charges" in hg_mom["ask"].lower()
        assert hg_mom["next_date"] == "2026-12-18"
        assert all("follow-up date" not in (it.get("task") or "").lower() for it in hg_mom["action_items"])
