import asyncio
import json
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from app.core.config import get_settings
from app.core.db import store
from app.services import mom_engine, referral_reporting
from app.services.sla_monitor import upsert_sla_policy
from app.services.whatsapp_followup import _parse_iso_dt
from fastapi.testclient import TestClient
from main import app

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"


@pytest.fixture(autouse=True)
def _reset_mem():
    store._mongo_checked = True
    store._db = None
    store.reset_memory()
    yield
    store.reset_memory()


def _admin_headers(cid: int) -> dict[str, str]:
    import httpx

    def fake_sso(_url: str, **_kw) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={
                "success": True,
                "context": {
                    "user_id": 55,
                    "email": f"admin_{cid}@wesal.test",
                    "fullname": "Audit Admin",
                    "role_id": 1,
                    "role_name": "Admin",
                    "company_id": cid,
                    "company_name": f"Org {cid}",
                    "company_slug": f"org_{cid}",
                    "plan_slug": "enterprise",
                    "selected_ai": "both",
                    "wesal_workspace_id": f"ws_{cid}",
                    "monthly_run_limit": 5000,
                    "can_access_wesal": True,
                },
            },
        )

    mock_sync = MagicMock()
    mock_sync.__enter__.return_value.get.side_effect = fake_sso
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_sync):
        res = TestClient(app).post("/api/v1/auth/sso-exchange", json={"sso_token": f"sso_{cid}_{secrets.token_hex(6)}"})
        assert res.status_code == 200
        return {"Authorization": f"Bearer {res.json()['token']}"}


def test_security_account_delete_cid_override_and_standalone_gate(monkeypatch):
    client = TestClient(app)
    cid = int(secrets.randbelow(40000) + 400000)
    hdrs = _admin_headers(cid)

    # 1. /api/contacts ignores ?_cid_override query param cleanly
    r_c = client.post(
        "/api/contacts?_cid_override=999999",
        headers=hdrs,
        json={"name": "Tenant Client", "handle": "919900011122", "channel": "whatsapp", "role": "business"},
    )
    assert r_c.status_code == 200
    assert r_c.json()["company_id"] == cid

    # 2. When allow_standalone_auth is False: /api/account/delete is 403 and unauth inbox endpoints return 401
    fake_settings = get_settings().model_copy(update={"allow_standalone_auth": False})
    with patch("main.get_settings", return_value=fake_settings):
        r_del = client.post("/api/account/delete", data={"confirm": "DELETE"})
        assert r_del.status_code == 403

        r_inb = client.get("/api/inbox/999/context")
        assert r_inb.status_code == 401

        r_dr = client.post("/api/inbox/999/generate-draft", json={"tone": "formal"})
        assert r_dr.status_code == 401


def test_reports_and_videos_sse_error_streams_do_not_crash():
    cid = int(secrets.randbelow(40000) + 450000)
    client = TestClient(app)
    hdrs = _admin_headers(cid)
    store.weekly_reports.insert_one(
        {"company_id": cid, "report_id": "r1", "week_label": "W1", "summary_text": "Weekly summary text"}
    )
    store.daily_video_logs.insert_one(
        {"company_id": cid, "video_id": "v1", "title": "Gita Wisdom", "script_text": "Karma Yoga script"}
    )

    async def _boom(*_args, **_kwargs):
        if False:
            yield {}
        raise RuntimeError("Simulated dispatch crash")

    with (
        patch("app.api.v1.crm_reports.stream_appointment_share_delivery", new=_boom),
        patch("app.api.v1.crm_videos.stream_appointment_share_delivery", new=_boom),
    ):
        r_rep = client.post(
            "/api/v1/crm/reports/sunday-summary/r1/share-stream",
            headers=hdrs,
            json={"channel": "whatsapp", "recipient": "919800011223"},
        )
        assert r_rep.status_code == 200
        assert "unexpected_stream_error" in r_rep.text
        assert "Report Share Failed" in r_rep.text

        r_vid = client.post(
            "/api/v1/crm/videos/v1/share-stream",
            headers=hdrs,
            json={"channel": "whatsapp", "recipient": "919800011223"},
        )
        assert r_vid.status_code == 200
        assert "unexpected_stream_error" in r_vid.text
        assert "Video Share Failed" in r_vid.text


def test_mom_audio_transcribe_referral_sync_timezone_and_sla_validation():
    # 1. MoM audio upload passes exact valid args to transcribe_voice_audio (no content_type TypeError)
    with patch(
        "app.services.mom_engine.transcribe_voice_audio",
        new=AsyncMock(return_value={"text": "Discussed pricing and delivery schedule."}),
    ) as mock_tr:
        res = asyncio.run(
            mom_engine.extract_transcript_from_upload(
                filename="meeting.mp3",
                content_bytes=b"ID3FAKEAUDIO",
                content_type="audio/mpeg",
            )
        )
    assert res["input_source"] == "audio_upload"
    assert "content_type" not in mock_tr.call_args.kwargs

    # 2. Referral sync reads referred_prospects cleanly instead of falling back to referrer sender name
    cid = int(secrets.randbelow(40000) + 500000)
    inserted = referral_reporting.sync_inbox_referrals_to_tracker(
        cid,
        inbox_rows=[
            {
                "id": 10,
                "sender": "Partner Rahul",
                "handle": "919811122233",
                "is_referral": True,
                "referral_meta": {
                    "referrer": {"name": "Partner Rahul", "email": "rahul@partner.in"},
                    "referred_prospects": [{"name": "New Buyer Ltd", "company": "New Buyer Ltd"}],
                },
            }
        ],
    )
    assert inserted == 1
    row = store.referral_entries.find_one({"company_id": cid})
    assert row is not None and row["prospect_name"] == "New Buyer Ltd"

    # 3. WhatsApp follow-up timestamp parser normalizes to timezone-aware UTC (no local timezone skew)
    parsed = _parse_iso_dt("2026-12-19T00:00:00+05:30")
    assert parsed is not None
    assert parsed.tzinfo == UTC
    assert parsed.hour == 18 and parsed.minute == 30 and parsed.day == 18

    # 4. SLA working hours validation rejects end <= start
    with pytest.raises(ValueError, match="later than start"):
        upsert_sla_policy(cid, {"work_start_hhmm": "18:00", "work_end_hhmm": "09:00"})
    now_iso = datetime.now(UTC) - timedelta(hours=1)
    assert _parse_iso_dt(now_iso.isoformat()).tzinfo == UTC


def test_frontend_audit_fixes_present():
    admin_js = (BACKEND_DIR / "static" / "js" / "admin.js").read_text(encoding="utf-8")
    voice_js = (BACKEND_DIR / "static" / "js" / "voice-assistant.js").read_text(encoding="utf-8")
    copilot_js = (BACKEND_DIR / "static" / "js" / "copilot-cards.js").read_text(encoding="utf-8")
    channels_html = (BACKEND_DIR / "pages" / "channels" / "page.html").read_text(encoding="utf-8")
    work_html = (BACKEND_DIR / "pages" / "work" / "page.html").read_text(encoding="utf-8")

    # No NaN (audit ? audit.length) regression on Brain screen
    assert "(audit ? audit.length : 0)" not in admin_js
    assert "Array.isArray(auditAllItems) ? auditAllItems.length : 0" in admin_js
    assert '.replaceAll("\'", "&#39;")' in admin_js
    assert 'if (!res.ok || !res.body)' in admin_js
    assert 'data-screen="inbox"' in channels_html
    assert 'data-screen="cases"' in work_html
    assert "createTextNode" in voice_js
    assert json.dumps("'<i class=\"fas fa-external-link-alt\"></i> ' + lk.label") not in voice_js
    assert '<div class="ent-table-wrap">\n                      <table class="ent-table ent-table-fixed">' in copilot_js
