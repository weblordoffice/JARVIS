"""Tests for 30-Second Weekly Presentation Studio (Auto-Profiles, Anti-Repeat Angles, SSE, TTS, Share & Multi-Tenant Security)."""

from __future__ import annotations

import json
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
from app.services.pitch_engine import compute_pitch_metrics  # noqa: E402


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
    sso_tok = f"sso_{company_id}_{crm_user_id}_tok_pitch_987654"
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_sync):
        exch = client.post("/api/v1/auth/sso-exchange", json={"sso_token": sso_tok})
        assert exch.status_code == 200
        return exch.json()["token"]


def test_pitch_endpoints_require_authentication():
    client = TestClient(app)
    assert client.get("/api/v1/crm/pitch/workspace").status_code == 401
    assert client.post("/api/v1/crm/pitch/generate", json={"weekly_ask": "Textile mills"}).status_code == 401
    assert (
        client.post("/api/v1/crm/pitch/profiles", json={"member_name": "A", "profession": "Solar"}).status_code == 401
    )
    assert client.patch("/api/v1/crm/pitch/pit_missing", json={"is_favorite": True}).status_code == 401
    assert client.delete("/api/v1/crm/pitch/pit_missing").status_code == 401


def test_compute_pitch_metrics_calibration():
    seventy_five = " ".join(["word"] * 75)
    m_ok = compute_pitch_metrics(seventy_five, target_seconds=30)
    assert m_ok["word_count"] == 75
    assert m_ok["estimated_seconds"] == 30
    assert m_ok["pacing_color"] == "success"

    too_long = " ".join(["word"] * 120)
    m_long = compute_pitch_metrics(too_long, target_seconds=30)
    assert m_long["pacing_color"] == "warning"
    assert "Slightly Long" in m_long["pacing_status"]


def test_workspace_autoseeds_profile_and_supports_member_crud():
    tok = _create_crm_session(company_id=101, crm_user_id=11)
    client = TestClient(app)
    fake_profile = {
        "industry_label": "Industrial Air Compressors & AMC",
        "target_deals_summary": "Factory & Textile Plant Heads",
        "sample_asks": ["Surat textile weaving plant heads needing screw compressors"],
    }

    with patch("app.services.pitch_engine.infer_company_referral_profile", AsyncMock(return_value=fake_profile)):
        res = client.get("/api/v1/crm/pitch/workspace", headers={"Authorization": f"Bearer {tok}"})

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert len(body["profiles"]) == 1
    assert body["profiles"][0]["member_id"] == "default"
    assert body["profiles"][0]["profession"] == "Industrial Air Compressors & AMC"

    # Cannot delete auto-seeded default member profile
    del_def = client.delete("/api/v1/crm/pitch/profiles/default", headers={"Authorization": f"Bearer {tok}"})
    assert del_def.status_code == 422

    # Add custom member profile and then delete it
    add_res = client.post(
        "/api/v1/crm/pitch/profiles",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "member_name": "Rohan Verma",
            "profession": "Commercial Solar EPC",
            "specialty": "Zero-upfront industrial rooftop PPA",
            "ideal_referral": "Cold storage owners with high daytime tariff",
            "city_region": "Ahmedabad",
        },
    )
    assert add_res.status_code == 200
    created_prof = add_res.json()["profile"]
    assert created_prof["member_id"].startswith("mbr_")
    assert created_prof["member_name"] == "Rohan Verma"

    del_ok = client.delete(
        f"/api/v1/crm/pitch/profiles/{created_prof['member_id']}",
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert del_ok.status_code == 200
    assert del_ok.json()["deleted"] is True


def test_generate_rotates_angles_without_repeat_and_updates_metrics():
    tok = _create_crm_session(company_id=101, crm_user_id=12)
    client = TestClient(app)
    chosen_angles: list[str] = []

    with patch.dict("os.environ", {"OPENAI_API_KEY": ""}, clear=False):
        for idx in range(3):
            gen = client.post(
                "/api/v1/crm/pitch/generate",
                headers={"Authorization": f"Bearer {tok}"},
                json={
                    "profession": "Industrial Air Compressors",
                    "weekly_ask": f"Factory owners in Surat cycle {idx}",
                    "angle": "auto",
                    "tone": "warm_hinglish" if idx == 1 else "crisp_english",
                    "target_seconds": 30,
                },
            )
            assert gen.status_code == 200
            p = gen.json()["pitch"]
            assert p["script_text"]
            assert p["word_count"] > 10
            assert p["estimated_seconds"] > 0
            chosen_angles.append(p["angle"])

    # Auto rotation should select 3 distinct creative angles in consecutive runs
    assert len(set(chosen_angles)) == 3

    # Update script & toggle favorite
    pitch_id = gen.json()["pitch"]["pitch_id"]
    upd = client.patch(
        f"/api/v1/crm/pitch/{pitch_id}",
        headers={"Authorization": f"Bearer {tok}"},
        json={"script_text": "One two three four five six seven eight nine ten.", "is_favorite": True},
    )
    assert upd.status_code == 200
    upd_pitch = upd.json()["pitch"]
    assert upd_pitch["word_count"] == 10
    assert upd_pitch["estimated_seconds"] == 4
    assert upd_pitch["is_favorite"] is True


def test_generate_stream_speak_and_share_dispatch(monkeypatch):
    tok = _create_crm_session(company_id=101, crm_user_id=13)
    client = TestClient(app)
    monkeypatch.setenv("OPENAI_API_KEY", "")

    with client.stream(
        "POST",
        "/api/v1/crm/pitch/generate-stream",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "member_name": "Kiran Mehta",
            "profession": "B2B SaaS Automation",
            "weekly_ask": "Manufacturing COOs with 50+ staff",
            "angle": "auto",
            "tone": "crisp_english",
            "target_seconds": 30,
        },
    ) as resp:
        assert resp.status_code == 200
        events = [
            json.loads(line[5:].strip())
            for line in resp.iter_lines()
            if isinstance(line, str) and line.startswith("data:")
        ]

    steps = [ev.get("step") for ev in events if ev.get("type") == "progress"]
    assert "context" in steps
    assert "freshness" in steps
    assert "ai_write" in steps
    assert "timing" in steps
    done_ev = next(ev for ev in events if ev.get("type") == "done")
    pitch_id = done_ev["pitch"]["pitch_id"]

    # Neural TTS Speak endpoint (primary + zero-credit Edge Neural fallback)
    with patch("app.api.v1.crm_pitch.synthesize_voice_tts", AsyncMock(return_value=b"ID3_FAKE_MP3_BYTES")) as tts_mock:
        tts_res = client.post(
            f"/api/v1/crm/pitch/{pitch_id}/speak",
            headers={"Authorization": f"Bearer {tok}"},
            json={"voice": "coral"},
        )
    assert tts_res.status_code == 200
    assert tts_res.headers["content-type"].startswith("audio/mpeg")
    assert tts_res.content == b"ID3_FAKE_MP3_BYTES"
    assert tts_mock.await_count == 1

    with patch(
        "app.services.voice_engine._synthesize_edge_neural_tts",
        AsyncMock(return_value=b"ID3_EDGE_NEURAL_HUMAN_BYTES"),
    ) as edge_mock:
        fallback_res = client.post(
            f"/api/v1/crm/pitch/{pitch_id}/speak",
            headers={"Authorization": f"Bearer {tok}"},
            json={"voice": "coral"},
        )
    assert fallback_res.status_code == 200
    assert fallback_res.content == b"ID3_EDGE_NEURAL_HUMAN_BYTES"
    assert edge_mock.await_count == 1

    # CRM WhatsApp / Email Share SSE Stream + Emergency Stop propagation
    async def fake_share_stream(**kwargs):
        assert kwargs["channel"] == "whatsapp"
        assert kwargs["emergency_stop"] is True
        yield {"type": "error", "step": "dispatch", "error_code": "emergency_stop", "message": "Stopped safely."}

    app.state.emergency_stop = True
    with patch("app.api.v1.crm_pitch.stream_appointment_share_delivery", side_effect=fake_share_stream):
        with client.stream(
            "POST",
            f"/api/v1/crm/pitch/{pitch_id}/share-stream",
            headers={"Authorization": f"Bearer {tok}"},
            json={"channel": "whatsapp", "recipient": "+919825011223", "recipient_name": "Chapter Mentor"},
        ) as sh_res:
            assert sh_res.status_code == 200
            sh_events = [
                json.loads(ln[5:].strip())
                for ln in sh_res.iter_lines()
                if isinstance(ln, str) and ln.startswith("data:")
            ]
    assert sh_events and sh_events[0]["error_code"] == "emergency_stop"


def test_multi_tenant_isolation_blocks_cross_company_access(monkeypatch):
    tok_a = _create_crm_session(company_id=101, crm_user_id=1)
    tok_b = _create_crm_session(company_id=202, crm_user_id=2)
    client = TestClient(app)
    monkeypatch.setenv("OPENAI_API_KEY", "")

    prof_a = client.post(
        "/api/v1/crm/pitch/profiles",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"member_name": "Tenant A Member", "profession": "Precision CNC Tooling"},
    )
    assert prof_a.status_code == 200
    mem_a = prof_a.json()["profile"]["member_id"]

    gen_a = client.post(
        "/api/v1/crm/pitch/generate",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"member_id": mem_a, "profession": "Precision CNC Tooling", "weekly_ask": "EV motor OEMs"},
    )
    assert gen_a.status_code == 200
    pitch_a = gen_a.json()["pitch"]["pitch_id"]

    # Tenant B workspace must not contain Tenant A's member or pitch
    ws_b = client.get("/api/v1/crm/pitch/workspace", headers={"Authorization": f"Bearer {tok_b}"}).json()
    assert all(p["member_id"] != mem_a for p in ws_b["profiles"])
    assert all(h["pitch_id"] != pitch_a for h in ws_b["history"])

    # Tenant B cannot read, mutate, speak, share, or delete Tenant A's resources
    assert (
        client.patch(
            f"/api/v1/crm/pitch/{pitch_a}",
            headers={"Authorization": f"Bearer {tok_b}"},
            json={"is_favorite": True},
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/v1/crm/pitch/{pitch_a}",
            headers={"Authorization": f"Bearer {tok_b}"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/crm/pitch/{pitch_a}/speak",
            headers={"Authorization": f"Bearer {tok_b}"},
            json={"voice": "coral"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/crm/pitch/{pitch_a}/share-stream",
            headers={"Authorization": f"Bearer {tok_b}"},
            json={"channel": "whatsapp", "recipient": "+919825011223"},
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/v1/crm/pitch/profiles/{mem_a}",
            headers={"Authorization": f"Bearer {tok_b}"},
        ).status_code
        == 404
    )


def test_admin_pitch_page_renders_controls_and_nav():
    client = TestClient(app)
    res = client.get("/admin/pitch")
    assert res.status_code == 200
    html = res.text
    assert 'id="pitch"' in html
    assert "30-Second Presentation Studio" in html
    assert 'id="pitch-generate-btn"' in html
    assert 'id="pitch-timer-btn"' in html
    assert 'href="/admin/pitch"' in html
    assert "/assets/css/admin.css?v=64" in html
    assert "/assets/js/admin.js?v=102" in html
    assert "pitch-hero-banner" in html
    assert "page-guide-box" in html
    assert 'id="pitch-voice-avatar"' in html
    assert 'id="pitch-my-profile-btn"' in html
    assert 'id="pitch-view-switcher"' in html
    assert 'id="pitch-archive-table"' in html
    assert 'id="pitch-archive-pagination"' in html
