"""Unit & integration tests for real-time AI Inbox classification, CRM identity, and streaming draft endpoint."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.inbox_ai import classify_inbox_message  # noqa: E402


def _get_app():
    mock_client = MagicMock()
    mock_client.admin.command.return_value = {"ok": 1}
    mock_col = MagicMock()
    mock_col.find_one.return_value = None
    mock_client.__getitem__.return_value.__getitem__.return_value = mock_col
    with patch("pymongo.MongoClient", return_value=mock_client):
        from main import app as fastapi_app

        return fastapi_app


def test_classify_inbox_message_buckets() -> None:
    urgent_price = classify_inbox_message(
        {"channel": "whatsapp", "body": "Please share best discount price for PO urgently", "priority": "sensitive"}
    )
    assert urgent_price["priority_level"] == "urgent"
    assert urgent_price["topic_category"] == "pricing_payment"

    enquiry = classify_inbox_message(
        {"channel": "gmail", "body": "We are interested in your software product demo", "priority": "personal"}
    )
    assert enquiry["priority_level"] == "high"
    assert enquiry["topic_category"] == "enquiry"

    alert = classify_inbox_message({"channel": "notification", "body": "Sync completed", "priority": "personal"})
    assert alert["topic_category"] == "alert"


def test_inbox_context_thread_and_realtime_stream_draft(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    app = _get_app()
    client = TestClient(app)

    # Seed business contact + two messages in the same thread
    client.post(
        "/api/contacts",
        json={
            "name": "Priya Nair",
            "handle": "+919820012345",
            "channel": "whatsapp",
            "role": "business",
            "auto_reply": False,
        },
    )
    msg1 = client.post(
        "/api/inbox",
        json={
            "sender": "Priya Nair",
            "handle": "+919820012345",
            "channel": "whatsapp",
            "body": "Namaste, quotation QT-501 ka rate kya hai?",
        },
    ).json()
    item_id = int(msg1["id"])

    # Overview should enrich priority/topic/crm_identity cleanly without locking issues
    ov = client.get("/api/admin/overview")
    assert ov.status_code == 200
    items = ov.json()["inbox"]
    matched = [i for i in items if i["id"] == item_id][0]
    assert matched["priority_level"] == "urgent"
    assert matched["topic_category"] == "pricing_payment"
    assert matched["crm_identity"]["source"] == "approved_contact"

    # Mock CRM identity lookup so context resolves CRM Lead without hitting PHP server
    mock_identity = {
        "matched": True,
        "source": "crm_lead",
        "badge": "CRM LD-0055 · Acme Infra",
        "lead_id": 55,
        "lead_code": "LD-0055",
        "name": "Priya Nair",
        "company": "Acme Infra",
        "lead_status": "Proposal",
        "assigned_to": "Rahul",
        "latest_quote": {"id": 501, "quote_number": "QT-501", "status": "Sent"},
    }
    with patch("main.resolve_crm_identity", new=AsyncMock(return_value=mock_identity)):
        ctx = client.get(f"/api/inbox/{item_id}/context")
        assert ctx.status_code == 200
        ctx_json = ctx.json()
        assert ctx_json["identity"]["lead_code"] == "LD-0055"
        assert len(ctx_json["thread"]) >= 1

        # Stream real-time AI draft with tone option
        stream_res = client.post(
            f"/api/inbox/{item_id}/generate-draft",
            json={"tone": "friendly_hinglish", "instruction": "Be polite"},
        )
        assert stream_res.status_code == 200
        events = []
        for line in stream_res.text.splitlines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))

        types = [e["type"] for e in events]
        assert "identity" in types
        assert "delta" in types
        assert types[-1] == "done"

        done_ev = events[-1]
        assert "QT-501" in done_ev["draft"]
        # Remains approval-gated (never auto-sent!)
        assert done_ev["item"]["status"] == "pending"


def test_inbox_ai_draft_uses_user_and_organization_signature(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    app = _get_app()
    client = TestClient(app)

    client.post(
        "/api/contacts",
        json={
            "name": "Meera Kulkarni",
            "handle": "+919811122233",
            "channel": "whatsapp",
            "role": "business",
            "auto_reply": False,
        },
    )
    msg = client.post(
        "/api/inbox",
        json={
            "sender": "Meera Kulkarni",
            "handle": "+919811122233",
            "channel": "whatsapp",
            "body": "Please send updated quotation details",
        },
    ).json()
    item_id = int(msg["id"])

    with (
        patch("main._session_user_ctx", return_value=(1, "tok_1", "Rajesh Sharma", "Webvision Pvt Ltd")),
        patch("main._session_crm_ctx", return_value=(1, "tok_1")),
        patch(
            "main.resolve_crm_identity",
            new=AsyncMock(return_value={"matched": False, "source": "approved_contact"}),
        ),
    ):
        res = client.post(
            f"/api/inbox/{item_id}/generate-draft",
            json={"tone": "professional"},
        )
        assert res.status_code == 200
        evs = [json.loads(line[6:]) for line in res.text.splitlines() if line.startswith("data: ")]
        done_ev = evs[-1]
        assert done_ev["type"] == "done"
        draft = done_ev["draft"]
        assert "Rajesh Sharma" in draft
        assert "Webvision Pvt Ltd" in draft
        assert "wesal.ai" not in draft.lower()
