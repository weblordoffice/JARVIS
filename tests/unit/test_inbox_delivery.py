"""Unit & SSE delivery tests for channel-aware AI Inbox sending & error-handling engine."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.connectors.crm_client import CrmClientError  # noqa: E402


def _get_app():
    mock_client = MagicMock()
    mock_client.admin.command.return_value = {"ok": 1}
    mock_col = MagicMock()
    mock_col.find_one.return_value = None
    mock_client.__getitem__.return_value.__getitem__.return_value = mock_col
    with patch("pymongo.MongoClient", return_value=mock_client):
        from main import app as fastapi_app

        return fastapi_app


def _parse_sse(raw_text: str) -> list[dict]:
    events = []
    for line in raw_text.splitlines():
        if line.startswith("data: "):
            events.append(json.loads(line[6:]))
    return events


def test_send_stream_requires_connected_channel_for_gmail_and_whatsapp() -> None:
    app = _get_app()
    client = TestClient(app)

    # Seed approved contacts & messages for both Gmail and WhatsApp
    client.post(
        "/api/contacts",
        json={"name": "Meera Shah", "handle": "meera@acme.in", "channel": "gmail", "role": "business"},
    )
    msg_mail = client.post(
        "/api/inbox",
        json={"sender": "Meera Shah", "handle": "meera@acme.in", "channel": "gmail", "body": "Please share quote"},
    ).json()
    mail_id = int(msg_mail["id"])

    client.post(
        "/api/contacts",
        json={"name": "Rohan Das", "handle": "+919820099887", "channel": "whatsapp", "role": "business"},
    )
    msg_wa = client.post(
        "/api/inbox",
        json={"sender": "Rohan Das", "handle": "+919820099887", "channel": "whatsapp", "body": "Send update on PO"},
    ).json()
    wa_id = int(msg_wa["id"])

    # 1. Missing CRM session -> structured error crm_session_required
    with patch("main._session_crm_ctx", return_value=(0, None)):
        res = client.post(f"/api/inbox/{mail_id}/send-stream", json={"draft": "Hello Meera"})
        evs = _parse_sse(res.text)
        assert evs[-1]["type"] == "error"
        assert evs[-1]["error_code"] == "crm_session_required"

    # 2. CRM Gmail disconnected -> alerts user with Connect Gmail link & keeps pending
    mock_crm = MagicMock()
    mock_crm.get_channel_status = AsyncMock(
        return_value={
            "data": {
                "email": {"connected": False, "connect_url": "http://localhost:8000/integrations/email"},
                "whatsapp": {"connected": False, "connect_url": "http://localhost:8000/integrations/whatsapp"},
            }
        }
    )
    with (
        patch("main._session_crm_ctx", return_value=(1, "crm_tok_1")),
        patch("app.services.inbox_delivery.CrmApiClient", return_value=mock_crm),
    ):
        res_mail = client.post(f"/api/inbox/{mail_id}/send-stream", json={"draft": "Updated draft"})
        mail_evs = _parse_sse(res_mail.text)
        assert mail_evs[-1]["type"] == "error"
        assert mail_evs[-1]["error_code"] == "channel_not_connected"
        assert "/integrations/email" in mail_evs[-1]["action_url"]
        assert "Connect" in mail_evs[-1]["action_label"]

        res_wa = client.post(f"/api/inbox/{wa_id}/send-stream", json={"draft": "Updated WA reply"})
        wa_evs = _parse_sse(res_wa.text)
        assert wa_evs[-1]["type"] == "error"
        assert wa_evs[-1]["error_code"] == "channel_not_connected"
        assert "/integrations/whatsapp" in wa_evs[-1]["action_url"]

    # Neither item was falsely marked replied!
    ov = client.get("/api/admin/overview").json()["inbox"]
    mail_row = [r for r in ov if r["id"] == mail_id][0]
    wa_row = [r for r in ov if r["id"] == wa_id][0]
    assert mail_row["status"] == "pending"
    assert mail_row["draft"] == "Updated draft"
    assert wa_row["status"] == "pending"


def test_send_stream_provider_error_and_successful_crm_delivery() -> None:
    app = _get_app()
    client = TestClient(app)

    client.post(
        "/api/contacts",
        json={"name": "Karan Mehta", "handle": "+919820055443", "channel": "whatsapp", "role": "business"},
    )
    msg = client.post(
        "/api/inbox",
        json={"sender": "Karan Mehta", "handle": "+919820055443", "channel": "whatsapp", "body": "Order ready?"},
    ).json()
    item_id = int(msg["id"])

    # 1. Connected channel, but provider fails with CrmClientError 502
    mock_fail = MagicMock()
    mock_fail.get_channel_status = AsyncMock(
        return_value={"data": {"whatsapp": {"connected": True, "display_phone": "+919999900001"}}}
    )
    mock_fail.create_approval = AsyncMock(return_value={"data": {"approval_id": "apr_test_1"}})
    mock_fail.decide_approval = AsyncMock(return_value={"data": {"decision": "approved"}})
    mock_fail.send_message = AsyncMock(side_effect=CrmClientError(502, "Meta Cloud token expired", retryable=True))

    with (
        patch("main._session_crm_ctx", return_value=(1, "crm_tok_1")),
        patch("app.services.inbox_delivery.CrmApiClient", return_value=mock_fail),
    ):
        err_res = client.post(f"/api/inbox/{item_id}/send-stream", json={"draft": "Dispatching today!"})
        err_evs = _parse_sse(err_res.text)
        assert err_evs[-1]["type"] == "error"
        assert err_evs[-1]["error_code"] == "provider_send_failed"
        assert "Meta Cloud token expired" in err_evs[-1]["detail"]
        assert err_evs[-1]["retryable"] is True

    # 2. Retry succeeds via connected WhatsApp
    mock_ok = MagicMock()
    mock_ok.get_channel_status = AsyncMock(
        return_value={"data": {"whatsapp": {"connected": True, "display_phone": "+919999900001"}}}
    )
    mock_ok.create_approval = AsyncMock(return_value={"data": {"approval_id": "apr_test_2"}})
    mock_ok.decide_approval = AsyncMock(return_value={"data": {"decision": "approved"}})
    mock_ok.send_message = AsyncMock(
        return_value={
            "data": {
                "message_id": "msg_ok_1",
                "provider_message_id": "wamid.HBgLMTIz",
                "delivery_status": "sent",
            }
        }
    )

    with (
        patch("main._session_crm_ctx", return_value=(1, "crm_tok_1")),
        patch("main._session_user_ctx", return_value=(1, "crm_tok_1", "Rajesh Sharma", "Webvision Pvt Ltd")),
        patch(
            "main.resolve_crm_identity", new=AsyncMock(return_value={"matched": False, "source": "approved_contact"})
        ),
        patch("app.services.inbox_delivery.CrmApiClient", return_value=mock_ok),
    ):
        ok_res = client.post(f"/api/inbox/{item_id}/send-stream", json={"draft": "Dispatching today!"})
        ok_evs = _parse_sse(ok_res.text)
        assert [e.get("step") for e in ok_evs if e["type"] == "progress"] == ["validate", "channel_check", "dispatch"]
        done_ev = ok_evs[-1]
        assert done_ev["type"] == "done"
        assert done_ev["progress"] == 100
        assert done_ev["channel"] == "whatsapp"
        assert done_ev["provider_message_id"] == "wamid.HBgLMTIz"
        assert done_ev["item"]["status"] == "replied"
        assert len(done_ev["item"]["sent_history"]) >= 1
        last_sent = done_ev["item"]["sent_history"][-1]
        assert last_sent["body"] == "Dispatching today!"
        assert last_sent["sent_by"] == "Rajesh Sharma"
        assert last_sent["organization"] == "Webvision Pvt Ltd"

        # Send a follow-up reply and verify full two-way timeline in /context
        followup_res = client.post(f"/api/inbox/{item_id}/send-stream", json={"draft": "Tracking shared on WhatsApp."})
        followup_evs = _parse_sse(followup_res.text)
        assert followup_evs[-1]["type"] == "done"
        assert len(followup_evs[-1]["item"]["sent_history"]) >= 2

        with patch("main.CrmApiClient") as crm_ctx_cls:
            crm_inst = crm_ctx_cls.return_value
            crm_inst.list_messages = AsyncMock(return_value={"data": {"items": []}})
            ctx_res = client.get(f"/api/inbox/{item_id}/context")
        assert ctx_res.status_code == 200
        timeline = ctx_res.json()["timeline"]
        outbound = [row for row in timeline if row.get("direction") == "outbound"]
        inbound = [row for row in timeline if row.get("direction") == "inbound"]
        assert len(inbound) >= 1
        assert [o["body"] for o in outbound[-2:]] == ["Dispatching today!", "Tracking shared on WhatsApp."]
        assert outbound[-1]["sender"] == "Rajesh Sharma"
        assert outbound[-1]["organization"] == "Webvision Pvt Ltd"
