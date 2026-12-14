"""Unit & API integration tests for Daily Bhagavad Gita & Consulting Video Studio."""

from __future__ import annotations

import asyncio
import io
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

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
from app.services.daily_video_engine import (  # noqa: E402
    AI_GITA_CHAPTER_FILTERS,
    GITA_SHLOKA_BANK,
    run_daily_video_morning_tick,
)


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
def _clean_memory_store(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("DISABLE_BG_EMAIL_SYNC", "1")
    monkeypatch.setenv("ENABLE_DAILY_VIDEO_RENDER", "1")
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


def _create_crm_session(*, company_id: int, crm_user_id: int = 1, name: str = "Founder") -> str:
    client = TestClient(app)

    def fake_crm_sso_get(url: str, **_kw) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={
                "success": True,
                "context": {
                    "user_id": crm_user_id,
                    "email": f"founder{crm_user_id}_org{company_id}@example.com",
                    "fullname": name,
                    "role_id": 1,
                    "role_name": "Super Admin",
                    "company_id": company_id,
                    "company_name": f"Org {company_id} Solutions",
                    "company_slug": f"org_{company_id}",
                    "plan_slug": "pro",
                    "selected_ai": "both",
                    "wesal_workspace_id": f"ws_crm_{company_id}",
                    "monthly_run_limit": 500,
                    "can_access_wesal": True,
                },
            },
        )

    mock_sync = MagicMock()
    mock_sync.__enter__.return_value.get.side_effect = fake_crm_sso_get
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_sync):
        exch = client.post(
            "/api/v1/auth/sso-exchange",
            json={"sso_token": f"sso_{company_id}_{crm_user_id}_vid_998877"},
        )
        assert exch.status_code == 200
        return exch.json()["token"]


def test_daily_video_endpoints_require_auth():
    client = TestClient(app)
    assert client.get("/api/v1/crm/videos/workspace").status_code == 401
    assert client.post("/api/v1/crm/videos/generate", json={"video_mode": "gita"}).status_code == 401
    assert client.post("/api/v1/crm/videos/entries", json={"title": "Test"}).status_code == 401
    assert client.get("/api/v1/crm/videos/export-xlsx").status_code == 401


def test_gita_zero_repeat_and_consulting_replacement_flow():
    tok = _create_crm_session(company_id=501, name="Rajesh Patel")
    client = TestClient(app)

    ws = client.get("/api/v1/crm/videos/workspace", headers={"Authorization": f"Bearer {tok}"})
    assert ws.status_code == 200
    data = ws.json()
    assert len(data["shloka_library"]) == len(AI_GITA_CHAPTER_FILTERS) + len(GITA_SHLOKA_BANK)
    assert data["next_fresh_shloka"]["shloka_id"] == "auto"

    # Day 1 Gita generation -> picks first shloka & builds 4-part script + 3 captions
    r1 = client.post(
        "/api/v1/crm/videos/generate",
        headers={"Authorization": f"Bearer {tok}"},
        json={"video_mode": "gita", "shloka_id": "auto", "tone": "warm_hinglish", "target_seconds": 45},
    )
    assert r1.status_code == 200
    v1 = r1.json()["video"]
    assert v1["video_mode"] == "gita"
    assert v1["shloka_id"] == GITA_SHLOKA_BANK[0]["shloka_id"]
    assert v1["verse_text"]
    assert v1["meaning_text"]
    assert v1["business_lesson"]
    assert v1["one_action"]
    assert v1["captions"]["instagram"]
    assert v1["captions"]["youtube"]
    assert v1["captions"]["linkedin"]

    # Day 2 Gita generation -> zero-repeat picks second shloka automatically
    r2 = client.post(
        "/api/v1/crm/videos/generate",
        headers={"Authorization": f"Bearer {tok}"},
        json={"video_mode": "gita", "shloka_id": "auto", "tone": "crisp_english", "target_seconds": 30},
    )
    assert r2.status_code == 200
    v2 = r2.json()["video"]
    assert v2["shloka_id"] != v1["shloka_id"]
    assert v2["word_count"] > 15

    # Replace v2 seamlessly with a Consulting video on the same date
    rep = client.post(
        "/api/v1/crm/videos/generate",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "video_mode": "consulting",
            "custom_topic": "Why slashing prices destroys MSME margins",
            "tone": "hindi",
            "target_seconds": 60,
            "replace_video_id": v2["video_id"],
        },
    )
    assert rep.status_code == 200
    v2_rep = rep.json()["video"]
    assert v2_rep["video_id"] == v2["video_id"]
    assert v2_rep["video_mode"] == "consulting"
    assert v2_rep["shloka_ref"] == "Consulting"
    assert "slashing prices" in v2_rep["title"].lower()


def test_tracker_platforms_streak_url_guard_and_settings_validation():
    tok = _create_crm_session(company_id=502, name="Anita Shah")
    client = TestClient(app)

    today_ist = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    yest_ist = (today_ist - timedelta(days=1)).strftime("%Y-%m-%d")
    today_str = today_ist.strftime("%Y-%m-%d")

    c1 = client.post(
        "/api/v1/crm/videos/entries",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "video_mode": "consulting",
            "date_ist": yest_ist,
            "title": "3 Buying Mistakes in Textile Machinery",
            "status": "posted",
            "platforms": {"instagram": {"posted": True, "url": "https://instagram.com/reel/abc123"}},
        },
    )
    assert c1.status_code == 200
    vid_yest = c1.json()["video"]["video_id"]
    assert c1.json()["stats"]["current_streak_days"] == 1

    c2 = client.post(
        "/api/v1/crm/videos/generate",
        headers={"Authorization": f"Bearer {tok}"},
        json={"video_mode": "gita", "date_ist": today_str},
    )
    vid_today = c2.json()["video"]["video_id"]

    # Reject javascript: scheme URL cleanly (422)
    bad_url = client.patch(
        f"/api/v1/crm/videos/entries/{vid_today}",
        headers={"Authorization": f"Bearer {tok}"},
        json={"platforms": {"linkedin": {"posted": True, "url": "javascript:alert(1)"}}},
    )
    assert bad_url.status_code == 422

    # Valid platform toggle promotes drafted -> posted & extends streak to 2 days
    ok_patch = client.patch(
        f"/api/v1/crm/videos/entries/{vid_today}",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "platforms": {
                "instagram": {"posted": True, "url": "https://instagram.com/reel/today"},
                "youtube": {"posted": True},
                "linkedin": {"posted": True},
            }
        },
    )
    assert ok_patch.status_code == 200
    body = ok_patch.json()
    assert body["video"]["status"] == "posted"
    assert body["stats"]["current_streak_days"] == 2
    assert body["stats"]["instagram_count"] == 2
    assert body["stats"]["youtube_count"] == 1
    assert body["stats"]["linkedin_count"] == 1

    # Morning settings validation (422 when auto_send enabled without phone/email)
    bad_cfg = client.post(
        "/api/v1/crm/videos/settings",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "auto_generate_daily": True,
            "auto_send_whatsapp": True,
            "recipient_phone": "",
            "auto_send_email": False,
            "recipient_email": "",
        },
    )
    assert bad_cfg.status_code == 422

    good_cfg = client.post(
        "/api/v1/crm/videos/settings",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "auto_generate_daily": True,
            "morning_hour_ist": 7,
            "morning_minute_ist": 15,
            "default_tone": "warm_hinglish",
            "default_duration": 45,
            "auto_send_whatsapp": True,
            "recipient_phone": "+919825011223",
            "recipient_name": "Anita Shah",
            "auto_send_email": True,
            "recipient_email": "anita@example.com",
        },
    )
    assert good_cfg.status_code == 200
    assert good_cfg.json()["settings"]["morning_minute_ist"] == 15

    # Export Excel includes Daily Video Tracker sheet & both reports export has 5 sheets
    x_vid = client.get("/api/v1/crm/videos/export-xlsx", headers={"Authorization": f"Bearer {tok}"})
    assert x_vid.status_code == 200
    wb_vid = load_workbook(io.BytesIO(x_vid.content))
    assert "Daily Video Tracker" in wb_vid.sheetnames

    x_rep = client.get("/api/v1/crm/reports/export-xlsx", headers={"Authorization": f"Bearer {tok}"})
    assert x_rep.status_code == 200
    wb_rep = load_workbook(io.BytesIO(x_rep.content))
    assert "Daily Video Tracker" in wb_rep.sheetnames

    assert (
        client.delete(f"/api/v1/crm/videos/entries/{vid_yest}", headers={"Authorization": f"Bearer {tok}"}).status_code
        == 200
    )


def test_morning_scheduler_idempotent_once_per_ist_day():
    _create_crm_session(company_id=503, name="Vikram")
    now_ist = datetime.now(ZoneInfo("Asia/Kolkata"))
    past = now_ist - timedelta(minutes=10)
    if past.date() != now_ist.date():
        hr, mn = 0, 0
    else:
        hr, mn = past.hour, past.minute
    store.video_settings.update_one(
        {"company_id": 503},
        {
            "$set": {
                "company_id": 503,
                "auto_generate_daily": True,
                "morning_hour_ist": hr,
                "morning_minute_ist": mn,
                "default_tone": "warm_hinglish",
                "default_duration": 45,
                "auto_send_whatsapp": False,
                "auto_send_email": False,
            }
        },
        upsert=True,
    )

    first_run = asyncio.run(run_daily_video_morning_tick())
    assert first_run == 1
    second_run = asyncio.run(run_daily_video_morning_tick())
    assert second_run == 0


def test_cross_tenant_isolation_streams_tts_and_html():
    tok_a = _create_crm_session(company_id=601, crm_user_id=1)
    tok_b = _create_crm_session(company_id=602, crm_user_id=2)
    client = TestClient(app)

    # SSE stream generates and saves entry cleanly
    with client.stream(
        "POST",
        "/api/v1/crm/videos/generate-stream",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"video_mode": "gita", "shloka_id": "bg_2_47", "tone": "warm_hinglish"},
    ) as stream_res:
        assert stream_res.status_code == 200
        events = [json.loads(line[5:].strip()) for line in stream_res.iter_lines() if line and line.startswith("data:")]
    assert events[-1]["type"] == "done"
    vid_a = events[-1]["video"]["video_id"]

    # Org B cannot see, edit, share, or delete Org A's video
    ws_b = client.get("/api/v1/crm/videos/workspace", headers={"Authorization": f"Bearer {tok_b}"}).json()
    assert all(row["video_id"] != vid_a for row in ws_b["logs"])
    assert (
        client.patch(
            f"/api/v1/crm/videos/entries/{vid_a}",
            headers={"Authorization": f"Bearer {tok_b}"},
            json={"status": "posted"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/crm/videos/{vid_a}/share-stream",
            headers={"Authorization": f"Bearer {tok_b}"},
            json={"channel": "whatsapp", "recipient": "+919825011223"},
        ).status_code
        == 404
    )
    assert (
        client.delete(f"/api/v1/crm/videos/entries/{vid_a}", headers={"Authorization": f"Bearer {tok_b}"}).status_code
        == 404
    )

    # Empty TTS validation returns 422 cleanly
    assert (
        client.post(
            "/api/v1/crm/videos/speak",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"text": "   ", "voice": "coral"},
        ).status_code
        == 422
    )

    # Admin HTML route & navigation link verification
    html_res = client.get("/admin/videos")
    assert html_res.status_code == 200
    html = html_res.text
    assert 'id="videos"' in html
    assert 'id="vid-gen-form"' in html
    assert 'id="vid-tracker-table"' in html
    assert 'id="vid-tracker-pagination"' in html
    assert 'id="vid-camera-panel"' in html
    assert 'id="vid-mp4-render-btn"' in html
    assert 'id="vid-mp4-player"' in html
    assert 'id="vid-mp4-download-btn"' in html
    assert 'id="vid-mp4-voice-notice"' in html
    assert 'id="vid-mp4-cs-overlay"' in html
    assert 'id="vid-mp4-blurred"' in html
    assert 'id="vid-coming-soon-overlay"' not in html
    assert "COMING SOON" in html
    assert "openai" not in html.lower()
    assert 'href="/admin/videos"' in html
    assert "Script Preview" in html
    assert 'id="vid-trk-pills"' in html
    assert "vid-trk-actions" in html
    breadcrumb_seg = html.split('class="breadcrumb-trail"')[1].split("</div>")[0]
    assert 'id="vid-xlsx-btn"' not in breadcrumb_seg
    assert 'id="vid-settings-btn"' not in breadcrumb_seg
    assert 'id="vid-log-manual-btn"' not in breadcrumb_seg
    assert "/assets/css/admin.css?v=64" in html
    assert "/assets/js/admin.js?v=102" in html


def test_openai_realtime_human_voice_priority_and_quota_notice():
    from app.services.voice_engine import _pcm16_to_wav_bytes, synthesize_realtime_human_audio

    fake_wav = _pcm16_to_wav_bytes(b"\x01\x00" * 600, sample_rate=24000)
    with patch(
        "app.services.voice_engine._synthesize_openai_realtime_ws",
        return_value=(fake_wav, ""),
    ):
        res_rt = asyncio.run(synthesize_realtime_human_audio(text="Namaste business owners", voice="coral"))
    assert res_rt["provider"] == "openai_realtime"
    assert res_rt["ext"] == "wav"
    assert res_rt["bytes"].startswith(b"RIFF")

    # Verify transparent quota notice when OpenAI credits exhausted & Edge fallback runs
    with (
        patch(
            "app.services.voice_engine._synthesize_openai_realtime_ws",
            return_value=(b"", "You have no credits remaining (429)"),
        ),
        patch(
            "app.services.voice_engine._synthesize_edge_neural_tts",
            return_value=b"FAKE_MP3_BYTES",
        ),
    ):
        res_fb = asyncio.run(synthesize_realtime_human_audio(text="Namaste business owners", voice="coral"))
    assert res_fb["provider"] == "edge_neural"
    assert "credits limit reached" in res_fb["notice"].lower()
    assert "openai" not in res_fb["notice"].lower()


def test_real_mp4_rendering_portrait_media_download_and_tenant_isolation():
    from app.services.daily_video_renderer import get_rendered_video_path

    tok_a = _create_crm_session(company_id=701, crm_user_id=1)
    tok_b = _create_crm_session(company_id=702, crm_user_id=2)
    client = TestClient(app)

    gen = client.post(
        "/api/v1/crm/videos/generate",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"video_mode": "gita", "shloka_id": "bg_2_47", "tone": "warm_hinglish", "target_seconds": 30},
    )
    assert gen.status_code == 200
    vid_a = gen.json()["video"]["video_id"]

    # Render real HD MP4 via SSE stream (uses real Pillow + FFmpeg + Edge/local audio fallback)
    with client.stream(
        "POST",
        f"/api/v1/crm/videos/{vid_a}/render-mp4-stream",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"aspect_format": "portrait", "theme": "saffron_royal", "voice": "coral"},
    ) as stream_res:
        assert stream_res.status_code == 200
        evs = [json.loads(line[5:].strip()) for line in stream_res.iter_lines() if line and line.startswith("data:")]
    assert evs[-1]["type"] == "done"
    meta = evs[-1]["rendered_video"]
    assert meta["resolution"] == "1080x1920"
    assert meta["size_bytes"] > 10000
    mp4_path = get_rendered_video_path(701, vid_a)
    assert mp4_path.is_file()

    # Authenticated media playback & download returns valid MP4 container
    dl = client.get(f"/api/v1/crm/videos/{vid_a}/media?download=1", headers={"Authorization": f"Bearer {tok_a}"})
    assert dl.status_code == 200
    assert dl.headers["content-type"] == "video/mp4"
    assert b"ftyp" in dl.content[:64]

    # Org B is blocked (404) from rendering or downloading Org A's video
    assert (
        client.get(f"/api/v1/crm/videos/{vid_a}/media", headers={"Authorization": f"Bearer {tok_b}"}).status_code == 404
    )
    assert (
        client.post(
            f"/api/v1/crm/videos/{vid_a}/render-mp4",
            headers={"Authorization": f"Bearer {tok_b}"},
            json={"aspect_format": "square"},
        ).status_code
        == 404
    )

    # Deleting entry also cleans up rendered .mp4 from disk
    assert (
        client.delete(f"/api/v1/crm/videos/entries/{vid_a}", headers={"Authorization": f"Bearer {tok_a}"}).status_code
        == 200
    )
    assert not mp4_path.exists()


def test_daily_video_coming_soon_lock_default(monkeypatch):
    monkeypatch.delenv("ENABLE_DAILY_VIDEO_RENDER", raising=False)
    tok = _create_crm_session(company_id=801, crm_user_id=1)
    client = TestClient(app)

    ws = client.get("/api/v1/crm/videos/workspace", headers={"Authorization": f"Bearer {tok}"})
    assert ws.status_code == 200
    assert ws.json()["mp4_render_coming_soon"] is True
    assert len(ws.json()["shloka_library"]) > 0

    # Script generation & tracker remain active while HD MP4 video generation is Coming Soon
    gen = client.post(
        "/api/v1/crm/videos/generate",
        headers={"Authorization": f"Bearer {tok}"},
        json={"video_mode": "gita"},
    )
    assert gen.status_code == 200
    vid_id = gen.json()["video"]["video_id"]

    # Heavy HD MP4 rendering & media routes return 403 while Coming Soon is active
    assert (
        client.post(
            f"/api/v1/crm/videos/{vid_id}/render-mp4",
            headers={"Authorization": f"Bearer {tok}"},
            json={"aspect_format": "portrait"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/crm/videos/{vid_id}/render-mp4-stream",
            headers={"Authorization": f"Bearer {tok}"},
            json={"aspect_format": "portrait"},
        ).status_code
        == 403
    )
    assert (
        client.get(f"/api/v1/crm/videos/{vid_id}/media", headers={"Authorization": f"Bearer {tok}"}).status_code == 403
    )


def test_ai_dynamic_700_shloka_selection_outside_fallback(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-dynamic-gita")
    tok = _create_crm_session(company_id=802, crm_user_id=1, name="Meera Iyer")
    client = TestClient(app)

    captured_prompts: list[str] = []

    class _FakeResp:
        class _Choice:
            class _Msg:
                content = json.dumps(
                    {
                        "shloka_ref": "BG 12.13",
                        "theme_title": "Client Empathy Without Ego",
                        "verse_text": "अद्वेष्टा सर्वभूतानां मैत्रः करुण एव च (Adveshta sarva-bhutanam maitrah karuna eva cha)",
                        "meaning_text": "Lead without hostility, stay friendly and deeply compassionate toward everyone.",
                        "business_lesson": "In long-term B2B accounts, zero ego and genuine empathy build referrals competitors cannot steal.",
                        "one_action": "Send 2 thoughtful check-in voice notes to loyal customers today.",
                        "spoken_script": "Namaste founders! BG 12.13 teaches us Maitrah Karuna — zero ego and real care for clients builds lifelong referrals.",
                        "caption_instagram": "BG 12.13 Client Empathy #BhagavadGita",
                        "caption_youtube": "BG 12.13 #Shorts",
                        "caption_linkedin": "BG 12.13 Leadership",
                    }
                )

            message = _Msg()

        choices = [_Choice()]

    async def _fake_create(**kwargs):
        captured_prompts.append(str(kwargs.get("messages", [{}])[0].get("content", "")))
        return _FakeResp()

    fake_oai = MagicMock()
    fake_oai.chat.completions.create = _fake_create

    with patch("app.services.daily_video_engine.AsyncOpenAI", return_value=fake_oai):
        r = client.post(
            "/api/v1/crm/videos/generate",
            headers={"Authorization": f"Bearer {tok}"},
            json={"video_mode": "gita", "shloka_id": "auto", "tone": "warm_hinglish"},
        )
    assert r.status_code == 200
    v = r.json()["video"]
    assert v["ai_mode"] == "ai"
    assert v["shloka_ref"] == "BG 12.13"
    assert v["shloka_id"] == "bg_12_13"
    assert "all 700 verses" in captured_prompts[0]
