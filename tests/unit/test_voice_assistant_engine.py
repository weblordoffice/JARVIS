"""Tests for the Human-Grade Live Voice Assistant Engine (Dialogue, Streaming, Neural TTS, Whisper & Shell UI)."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.connectors.crm_client import CrmClientError  # noqa: E402
from app.core.db import store  # noqa: E402
from app.repositories.connections import connection_repo  # noqa: E402
from app.services.crm_auth import get_session_account  # noqa: E402
from app.services.voice_engine import _VOICE_MEMORY, MAX_AUDIO_BYTES, build_spoken_summary  # noqa: E402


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
    _VOICE_MEMORY.clear()
    connection_repo._mem_connections = {}
    app.state.emergency_stop = False
    with patch("app.core.security.verify_runtime_crm_entitlement", side_effect=lambda tok: get_session_account(tok)):
        yield
    app.state.emergency_stop = False
    _VOICE_MEMORY.clear()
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
    sso_tok = f"sso_{company_id}_{crm_user_id}_tok_voice_123456"
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_sync):
        exch = client.post("/api/v1/auth/sso-exchange", json={"sso_token": sso_tok})
        assert exch.status_code == 200
        return exch.json()["token"]


def test_voice_endpoints_require_authentication():
    client = TestClient(app)
    r_ask = client.post("/api/v1/crm/voice/ask", json={"text": "today leads", "language": "en-IN"})
    assert r_ask.status_code == 401

    r_stream = client.post("/api/v1/crm/voice/stream", json={"text": "today leads", "language": "en-IN"})
    assert r_stream.status_code == 401

    r_tts = client.post("/api/v1/crm/voice/tts", json={"text": "Hello", "voice": "nova"})
    assert r_tts.status_code == 401

    r_tr = client.post(
        "/api/v1/crm/voice/transcribe",
        files={"file": ("clip.webm", b"audio-bytes", "audio/webm")},
    )
    assert r_tr.status_code == 401


def test_voice_ask_hinglish_normalization_and_confirmation_speech():
    client = TestClient(app)
    tok = _create_crm_session()

    fake_copilot = {
        "reply": (
            "**Quotation Ready**\n"
            "| Item | Amount |\n"
            "| --- | --- |\n"
            "| Copper Cable | 45000 |\n"
            "Created draft quotation QT-2026-091 for Acme Corp."
        ),
        "source": "crm_copilot",
        "payload": {
            "confirmation_required": True,
            "confirmation_token": "cnf_voice_123",
            "response_blocks": [{"renderer_type": "confirmation", "title": "Confirm Quote"}],
        },
        "turn": {"id": "turn_v1", "role": "assistant", "text": "Confirmation needed"},
    }
    with (
        patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False),
        patch(
            "app.services.voice_engine.try_answer_crm_copilot_query", new=AsyncMock(return_value=fake_copilot)
        ) as m_cop,
    ):
        resp = client.post(
            "/api/v1/crm/voice/ask",
            json={"text": "pending approval dikhao", "language": "hi-IN"},
            headers={"Authorization": f"Bearer {tok}"},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["rewritten"] is True
    assert data["matched_intent"] == "pending_approvals"
    assert data["style"] == "hinglish"
    assert "ruko" in data["spoken_ack"].lower()
    assert data["needs_confirmation"] is True
    assert "**" not in data["spoken_reply"]
    assert "| --- |" not in data["spoken_reply"]
    assert "confirm" in data["spoken_reply"].lower()
    m_cop.assert_awaited_once()
    called_query = m_cop.call_args[0][0]
    assert called_query == data["normalized_query"]


def test_voice_ask_ui_navigation_and_human_chitchat():
    client = TestClient(app)
    tok = _create_crm_session()
    with patch("app.services.voice_engine.try_answer_crm_copilot_query", new=AsyncMock()) as m_cop:
        resp = client.post(
            "/api/v1/crm/voice/ask",
            json={"text": "cases kholo", "language": "hi-IN"},
            headers={"Authorization": f"Bearer {tok}"},
        )
        resp_en = client.post(
            "/api/v1/crm/voice/ask",
            json={"text": "open inbox", "language": "en-IN"},
            headers={"Authorization": f"Bearer {tok}"},
        )
        resp_hi = client.post(
            "/api/v1/crm/voice/ask",
            json={"text": "kaise ho", "language": "auto"},
            headers={"Authorization": f"Bearer {tok}"},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["source"] == "voice_nav"
    assert data["ui_action"]["type"] == "navigate"
    assert data["ui_action"]["screen"] == "cases"

    assert resp_en.status_code == 200
    assert resp_en.json()["ui_action"]["screen"] == "inbox"

    assert resp_hi.status_code == 200
    hi_data = resp_hi.json()
    assert hi_data["source"] == "voice_chitchat"
    assert "badhiya" in hi_data["spoken_reply"].lower()
    m_cop.assert_not_awaited()


def test_voice_followup_memory_and_reset():
    client = TestClient(app)
    tok = _create_crm_session()
    headers = {"Authorization": f"Bearer {tok}"}

    turn1 = {"reply": "Top hot lead is Acme Corp (#LD-91).", "source": "crm_copilot", "payload": {}, "turn": None}
    turn2 = {"reply": "Acme Corp email is sales@acme.example.", "source": "crm_copilot", "payload": {}, "turn": None}
    with (
        patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False),
        patch(
            "app.services.voice_engine.try_answer_crm_copilot_query", new=AsyncMock(side_effect=[turn1, turn2, turn1])
        ) as m_cop,
    ):
        r1 = client.post(
            "/api/v1/crm/voice/ask", json={"text": "hot leads dikhao", "language": "hi-IN"}, headers=headers
        )
        assert r1.status_code == 200
        assert r1.json()["follow_up_used"] is False

        r2 = client.post(
            "/api/v1/crm/voice/ask", json={"text": "uska email batao", "language": "hi-IN"}, headers=headers
        )
        assert r2.status_code == 200
        assert r2.json()["follow_up_used"] is True
        second_query_sent = m_cop.call_args_list[1][0][0]
        assert "Acme Corp" in second_query_sent

        r_reset = client.post("/api/v1/crm/voice/reset", headers=headers)
        assert r_reset.status_code == 200
        r3 = client.post(
            "/api/v1/crm/voice/ask", json={"text": "uska email batao", "language": "hi-IN"}, headers=headers
        )
        assert r3.status_code == 200
        assert r3.json()["follow_up_used"] is False


def test_voice_stream_sse_and_neural_tts():
    client = TestClient(app)
    tok = _create_crm_session()
    headers = {"Authorization": f"Bearer {tok}"}

    fake_copilot = {
        "reply": "You have 3 pending approvals awaiting review.",
        "source": "crm_copilot",
        "payload": {},
        "turn": None,
    }
    with (
        patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False),
        patch("app.services.voice_engine.try_answer_crm_copilot_query", new=AsyncMock(return_value=fake_copilot)),
    ):
        stream_resp = client.post(
            "/api/v1/crm/voice/stream",
            json={"text": "pending approval dikhao", "language": "hi-IN"},
            headers=headers,
        )
    assert stream_resp.status_code == 200
    body_text = stream_resp.text
    assert "event: ack" in body_text
    assert "event: tool" in body_text
    assert "event: result" in body_text
    assert "pending approvals" in body_text.lower()

    # Neural TTS without OPENAI_API_KEY -> 503
    with patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
        r_no_key = client.post(
            "/api/v1/crm/voice/tts", json={"text": "Haan ek second ruko", "voice": "nova"}, headers=headers
        )
    assert r_no_key.status_code == 503

    # Neural TTS with mocked OpenAI -> 200 audio/mpeg
    fake_speech = MagicMock()
    fake_speech.content = b"ID3-FAKE-MP3-AUDIO"
    fake_openai = MagicMock()
    fake_openai.audio.speech.create = AsyncMock(return_value=fake_speech)
    with (
        patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test-tts"}, clear=False),
        patch("app.services.voice_engine.AsyncOpenAI", return_value=fake_openai),
    ):
        r_mp3 = client.post(
            "/api/v1/crm/voice/tts",
            json={"text": "Namaste! CRM check kar raha hoon.", "voice": "nova"},
            headers=headers,
        )
    assert r_mp3.status_code == 200
    assert r_mp3.headers["content-type"].startswith("audio/mpeg")
    assert r_mp3.content == b"ID3-FAKE-MP3-AUDIO"


def test_voice_ask_handles_crm_offline_503():
    client = TestClient(app)
    tok = _create_crm_session()
    with patch(
        "app.services.voice_engine.try_answer_crm_copilot_query",
        new=AsyncMock(side_effect=CrmClientError(503, "Connection refused")),
    ):
        resp = client.post(
            "/api/v1/crm/voice/ask",
            json={"text": "show today revenue", "language": "en-IN"},
            headers={"Authorization": f"Bearer {tok}"},
        )
    assert resp.status_code == 503
    assert "unavailable" in resp.json()["detail"].lower()


def test_voice_transcribe_validation_and_whisper_mock():
    client = TestClient(app)
    tok = _create_crm_session()
    headers = {"Authorization": f"Bearer {tok}"}

    r_empty = client.post(
        "/api/v1/crm/voice/transcribe",
        data={"language": "en-IN"},
        files={"file": ("empty.webm", b"", "audio/webm")},
        headers=headers,
    )
    assert r_empty.status_code == 422

    oversized = b"x" * (MAX_AUDIO_BYTES + 16)
    r_big = client.post(
        "/api/v1/crm/voice/transcribe",
        data={"language": "en-IN"},
        files={"file": ("big.webm", oversized, "audio/webm")},
        headers=headers,
    )
    assert r_big.status_code == 413

    with patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
        r_unconf = client.post(
            "/api/v1/crm/voice/transcribe",
            data={"language": "en-IN"},
            files={"file": ("clip.webm", b"webm-header-data", "audio/webm")},
            headers=headers,
        )
    assert r_unconf.status_code == 503

    fake_transcript = MagicMock()
    fake_transcript.text = "Show overdue invoices for Acme"
    fake_openai = MagicMock()
    fake_openai.audio.transcriptions.create = AsyncMock(return_value=fake_transcript)
    with (
        patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test-whisper"}, clear=False),
        patch("app.services.voice_engine.AsyncOpenAI", return_value=fake_openai),
    ):
        r_ok = client.post(
            "/api/v1/crm/voice/transcribe",
            data={"language": "en-IN"},
            files={"file": ("clip.webm", b"webm-header-data", "audio/webm")},
            headers=headers,
        )
    assert r_ok.status_code == 200
    assert r_ok.json() == {"status": "ok", "text": "Show overdue invoices for Acme", "source": "whisper"}


def test_build_spoken_summary_strips_html_markdown_and_truncates():
    raw = (
        "<div><h2>Pipeline</h2></div>\n"
        "| Lead | Value |\n"
        "| --- | --- |\n"
        "| ACME | 10000 |\n"
        "You have **5 open deals** worth `Rs 2,50,000`. " + ("Follow up with top accounts today. " * 12)
    )
    spoken = build_spoken_summary(raw, payload={"requires_confirmation": True})
    assert "<div>" not in spoken
    assert "**" not in spoken
    assert "| ACME |" not in spoken
    assert len(spoken) <= 420
    assert "confirm" in spoken.lower()


def test_voice_ask_reads_full_response_and_provides_mirror_summary():
    client = TestClient(app)
    tok = _create_crm_session()
    long_items = " ".join([f"Deal {i} with Client {i} is Rs {i * 10000} pending approval." for i in range(1, 14)])
    fake_copilot = {
        "reply": long_items,
        "source": "crm_copilot",
        "payload": {
            "data": {"pending_count": 13, "total_value": "Rs 9,10,000"},
            "response_blocks": [
                {
                    "type": "callout",
                    "title": "Final Tail Check",
                    "summary": "Last priority item is Deal 99 Final Check.",
                }
            ],
        },
        "turn": None,
    }
    with (
        patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False),
        patch("app.services.voice_engine.try_answer_crm_copilot_query", new=AsyncMock(return_value=fake_copilot)),
    ):
        resp = client.post(
            "/api/v1/crm/voice/ask",
            json={"text": "pending approvals dikhao", "language": "hi-IN"},
            headers={"Authorization": f"Bearer {tok}"},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["spoken_reply"]) > 500
    assert "Deal 99 Final Check" in data["spoken_reply"]
    assert data["mirror_summary"]["has_full_report"] is True
    assert len(data["mirror_summary"]["highlights"]) == 2


def test_voice_realtime_session_mint_and_auth():
    client = TestClient(app)
    r_unauth = client.post("/api/v1/crm/voice/realtime-session", json={"voice": "coral", "language": "auto"})
    assert r_unauth.status_code == 401

    tok = _create_crm_session()
    headers = {"Authorization": f"Bearer {tok}"}

    with patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
        r_nokey = client.post("/api/v1/crm/voice/realtime-session", json={"voice": "coral"}, headers=headers)
    assert r_nokey.status_code == 503

    mock_http_resp = MagicMock()
    mock_http_resp.status_code = 200
    mock_http_resp.json.return_value = {"value": "ek_test_ephemeral_token", "expires_at": 1796801016}
    mock_async_client = MagicMock()
    mock_async_client.__aenter__ = AsyncMock(return_value=mock_async_client)
    mock_async_client.__aexit__ = AsyncMock(return_value=None)
    mock_async_client.post = AsyncMock(return_value=mock_http_resp)

    with (
        patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test-rt"}, clear=False),
        patch("app.services.voice_engine.httpx.AsyncClient", return_value=mock_async_client),
    ):
        r_ok = client.post(
            "/api/v1/crm/voice/realtime-session",
            json={"voice": "sage", "language": "hi-IN"},
            headers=headers,
        )
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["client_secret"] == "ek_test_ephemeral_token"
    assert body["voice"] == "sage"
    assert body["calls_url"] == "https://api.openai.com/v1/realtime/calls"


def test_voice_assistant_ui_assets_present_and_linked():
    layout = (BACKEND_DIR / "static" / "layout.html").read_text(encoding="utf-8")
    desk_page = (BACKEND_DIR / "pages" / "desk" / "page.html").read_text(encoding="utf-8")
    css = (BACKEND_DIR / "static" / "css" / "admin.css").read_text(encoding="utf-8")
    js = (BACKEND_DIR / "static" / "js" / "voice-assistant.js").read_text(encoding="utf-8")
    cards_js = (BACKEND_DIR / "static" / "js" / "copilot-cards.js").read_text(encoding="utf-8")

    # Exact Dark-Studio Real-Time Voice Call UI: dynamic equalizer, user mic pulse, captions/notes/history, 4-button dock
    for dom_id in (
        'id="wesal-voice-hud"',
        'id="wesal-voice-orb"',
        'id="wesal-voice-wave"',
        'id="wesal-user-mic-pulse"',
        'id="wesal-voice-stop-btn"',
        'id="wesal-voice-captions-view"',
        'id="wesal-voice-notes-view"',
        'id="wesal-voice-history-view"',
        'id="wesal-voice-action-card"',
        'id="wesal-voice-mic-select"',
        'id="wesal-voice-lang-select"',
        'id="wesal-voice-type-btn"',
        'id="wesal-voice-audio-btn"',
        'id="wesal-voice-mute-btn"',
        'id="wesal-voice-close"',
        'id="wesal-voice-gallery"',
        'id="wesal-voice-timer"',
        'id="wesal-voice-mini-bar"',
        'id="wesal-voice-remote-audio"',
        'id="wesal-voice-confirm-bar"',
    ):
        assert dom_id in layout

    for forbidden_token in (
        "All 96 CRM Tools",
        "Three deals need attention",
        "3 follow-up drafts",
        'id="wesal-voice-thinking-mirror"',
    ):
        assert forbidden_token not in layout
        assert forbidden_token not in js

    for persona in ("coral", "sage", "verse", "alloy"):
        assert f"/assets/img/voices/{persona}.png" in layout
        assert (BACKEND_DIR / "static" / "img" / "voices" / f"{persona}.png").exists()

    assert 'class="wesal-studio-logo"' in layout
    assert "wesal-studio-w" not in layout
    assert "/assets/img/favicon.png" in layout

    assert "/assets/css/admin.css?v=73" in layout
    assert "/assets/js/copilot-cards.js?v=4" in layout
    assert "/assets/js/admin.js?v=111" in layout
    assert "/assets/js/voice-assistant.js?v=10" in layout
    assert "A Product of Wesal" in layout
    assert "Wesal CRM Process Agent" in layout
    assert 'id="gate-switch"' not in layout
    assert 'id="gate-name"' not in layout
    assert 'id="desk-voice-launch"' in desk_page
    assert 'id="desk-toggle-actions"' in desk_page
    assert 'class="desk-header-strip"' in desk_page
    assert "function scheduleScrollCueCheck" in cards_js

    home_html = (BACKEND_DIR / "pages" / "home" / "page.html").read_text(encoding="utf-8")
    for dash_id in (
        'id="dash-kpi-grid"',
        'id="dash-kpi-pi"',
        'id="dash-funnel-leads"',
        'id="dash-sum-leads-pills"',
        'id="dash-sum-quotes-pills"',
        'id="dash-sum-pi-pills"',
        'id="dash-sum-po-pills"',
        'id="dash-pipeline-bars"',
        'id="dash-recent-crm-list"',
        'id="dash-digest-preview"',
    ):
        assert dash_id in home_html
    for dash_css in (
        ".crm-card",
        ".crm-pill",
        ".page-guide-box",
        ".kpi-card",
        ".dash-split",
        ".dash-quick-grid",
        ".dash-funnel-grid",
        ".dash-summary-grid",
        ".dash-stat-pills",
    ):
        assert dash_css in css

    for token in (
        ".wesal-studio-modal",
        ".wesal-studio-tabs-card",
        ".wesal-studio-action-card",
        ".wesal-studio-dock-wrap",
        ".wesal-voice-mini-bar",
        ".wesal-user-mic-pulse",
        "wesalMicRipple",
    ):
        assert token in css

    for token in (
        "WesalVoiceAssistant",
        "RTCPeerConnection",
        "oai-events",
        "conversation.item.input_audio_transcription.completed",
        "response.output_audio_transcript.delta",
        "response.output_audio.delta",
        "setUserSpeaking",
        "renderCaptionsView",
        "populateMicrophones",
        "startSessionTimer",
        "/api/v1/crm/voice/realtime-session",
        "/api/v1/crm/voice/ask",
        "/api/v1/crm/voice/tts",
    ):
        assert token in js


def test_phase2_to_4_org_crm_pages_markup_css_and_controllers():
    """Verify all 8 upgraded CRM org pages keep legacy IDs, add CRM controls, and match CSS/JS."""
    css = (BACKEND_DIR / "static" / "css" / "admin.css").read_text(encoding="utf-8")
    admin_js = (BACKEND_DIR / "static" / "js" / "admin.js").read_text(encoding="utf-8")

    expected_page_tokens = {
        "leads": (
            'id="leads"',
            'id="lead-count"',
            'id="leads-kpi-total"',
            'id="crm-new-lead-form"',
            'id="crm-lead-type"',
            'id="crm-lead-source"',
            'id="crm-lead-owner"',
            'id="crm-lead-gst"',
            'id="crm-lead-pincode"',
            'id="crm-lead-address"',
            'id="crm-lead-description"',
            'id="leads-stage-pills"',
            'id="leads-view-list"',
            'id="leads-view-board"',
            'id="leads-board"',
            'id="leads-pagination"',
        ),
        "work": (
            'id="work"',
            'id="work-kpi-tasks"',
            'id="crm-task-create-form"',
            'id="crm-task-list"',
            'id="work-all-modal"',
            'id="work-modal-search"',
            'id="work-docs-type-filter"',
            'id="work-docs-status-filter"',
            'id="work-docs-search"',
            'id="work-docs-pagination"',
            'id="crm-work-docs-body"',
            'id="report-lines"',
            'id="project-form"',
            'id="project-list"',
            'id="task-form"',
            'id="task-list"',
            'id="meeting-form"',
            'id="meeting-list"',
            'id="document-form"',
            'id="document-file"',
            'id="document-list"',
            'id="followup-list"',
        ),
        "reports": (
            'id="reports"',
            'id="rep-total"',
            'id="reports-digest-card"',
            'id="metrics-kpi-grid"',
            'id="reports-crm-feed-body"',
        ),
        "channels": (
            'id="channels"',
            'id="ch-kpi-connected"',
            'id="gmail-state"',
            'id="gmail-connect"',
            'id="whatsapp-state"',
            'id="whatsapp-connect"',
            'id="channels-dispatch-body"',
        ),
        "people": (
            'id="people-panel"',
            'id="ppl-kpi-approved"',
            'id="person-form"',
            'id="people"',
            'id="quiet"',
            'id="crm-directory-card"',
            'id="crm-dir-list"',
        ),
        "brain": (
            'id="timeline"',
            'id="brain-kpi-templates"',
            'id="brain-templates-card"',
            'id="brain-tpl-save"',
            'id="alog-toolbar"',
            'id="list"',
            'id="audit"',
        ),
        "security": (
            'id="commands"',
            'id="sec-org-name"',
            'id="sec-role-matrix"',
            'id="reply-mode"',
            'id="save-mode"',
            'id="emergency"',
            'id="session-line"',
        ),
        "health": (
            'id="health"',
            'id="health-backend"',
            'id="health-db"',
            'id="health-ms"',
            'id="health-uptime"',
            'id="health-error"',
            'id="health-services-grid"',
            'id="health-selffix-list"',
        ),
    }

    for folder, tokens in expected_page_tokens.items():
        html = (BACKEND_DIR / "pages" / folder / "page.html").read_text(encoding="utf-8")
        assert "page-guide-box" in html
        for tok in tokens:
            assert tok in html, f"Missing {tok} in {folder}/page.html"

    for cls in (
        ".org-kpi-strip",
        ".crm-inline-form",
        ".crm-inline-grid",
        ".lead-stage-select",
        ".ws-table-wrap",
        ".ws-table",
        ".channel-live-grid",
        ".template-split-grid",
        ".role-matrix-grid",
        ".health-service-grid",
    ):
        assert cls in css, f"Missing CSS selector {cls} in admin.css"

    for js_hook in (
        "function loadCrmLeadsBoard",
        "function loadCrmWorkHub",
        "function loadReportsCrmFeed",
        "function loadCrmChannelsScreen",
        "function loadBrainScreen",
        "function loadSecurityScreen",
        "function loadHealthScreen",
        "function buildSelfFixCardsHtml",
        "/api/v1/crm/channels/status",
        "/api/v1/crm/messages",
        "/api/v1/crm/leads",
        "/api/v1/crm/activities",
        "/api/v1/crm/tasks",
        "/api/v1/crm/templates",
        "/api/v1/crm/self-fix",
        "function runModuleLoaders",
        "email.from_email",
        "wa.display_phone",
    ):
        assert js_hook in admin_js, f"Missing JS hook {js_hook} in admin.js"
    assert admin_js.index("paintAccount(accountData)") < admin_js.index("runModuleLoaders(moduleName)")


def test_work_document_file_upload_and_extraction():
    """Verify PO & Document Reader direct file upload extracts amounts, dates, and rejects invalid file types."""
    client = TestClient(app)

    good = client.post(
        "/api/documents/upload",
        data={"title": "Apex Steel PO 402", "kind": "invoice", "text": ""},
        files={
            "file": (
                "apex_po_402.txt",
                b"Purchase Order PO-402\nDate: 2026-12-09\nTotal Amount: Rs 48,500.00\nDelivery by 2026-12-20",
                "text/plain",
            )
        },
    )
    assert good.status_code == 200
    payload = good.json()
    assert payload["title"] == "Apex Steel PO 402"
    assert payload["filename"] == "apex_po_402.txt"
    assert "48,500" in " ".join(payload["amounts"])
    assert "2026-12-09" in payload["dates"]

    bad = client.post(
        "/api/documents/upload",
        data={"title": "Bad"},
        files={"file": ("script.exe", b"MZ", "application/octet-stream")},
    )
    assert bad.status_code == 422
