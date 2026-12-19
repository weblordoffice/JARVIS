import asyncio
import hashlib
import hmac
import json
import secrets
import time
from unittest.mock import MagicMock, patch

import httpx
import pytest
from app.connectors.crm_client import CrmClientError
from app.core.config import get_settings
from app.core.db import store
from app.services.doc_extractor import extract_from_pdf_bytes
from app.services.po_checker_settings import get_po_checker_settings
from app.services.webhook_receiver import process_inbound_po_event
from fastapi.testclient import TestClient
from main import app


@pytest.fixture(autouse=True)
def _isolated_mem_store():
    store._mongo_checked = True
    store._db = None
    store.reset_memory()
    yield
    store.reset_memory()


def _auth_headers(*, company_id: int, role_name: str = "Admin") -> dict[str, str]:
    client = TestClient(app)

    def fake_crm_sso_get(url: str, **_kw) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={
                "success": True,
                "context": {
                    "user_id": 101,
                    "email": f"qa_{role_name.lower().replace(' ', '_')}_{company_id}@wesal.test",
                    "fullname": "QA User",
                    "role_id": 1 if role_name == "Admin" else 3,
                    "role_name": role_name,
                    "company_id": company_id,
                    "company_name": f"Org {company_id}",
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
    mock_sync.__enter__.return_value.get.side_effect = fake_crm_sso_get
    sso_tok = f"sso_tok_{company_id}_{role_name[:3]}_{secrets.token_hex(6)}"
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_sync):
        exch = client.post("/api/v1/auth/sso-exchange", json={"sso_token": sso_tok})
        assert exch.status_code == 200
        return {"Authorization": f"Bearer {exch.json()['token']}"}


def _signed_webhook_headers(raw: bytes) -> dict[str, str]:
    settings = get_settings()
    ts = str(int(time.time()))
    secret = (settings.webhook_hmac_secret or settings.internal_service_key).encode()
    sig = hmac.new(secret, f"{ts}.".encode() + raw, hashlib.sha256).hexdigest()
    return {
        "X-Wesal-Timestamp": ts,
        "X-Wesal-Signature": f"sha256={sig}",
        "Content-Type": "application/json",
    }


def test_po_checker_settings_mode_toggle_rbac_and_webhook_gating():
    cid = int(secrets.randbelow(50000) + 250000)
    client = TestClient(app)
    admin_hdrs = _auth_headers(company_id=cid, role_name="Admin")
    member_hdrs = _auth_headers(company_id=cid, role_name="Sales Executive")

    # Default is automated
    res_get = client.get("/api/v1/crm/cases/settings", headers=admin_hdrs)
    assert res_get.status_code == 200
    body = res_get.json()
    assert body["settings"]["setup_mode"] == "automated"
    assert body["can_edit"] is True

    # Member cannot modify workspace default mode
    res_mem = client.put(
        "/api/v1/crm/cases/settings",
        headers=member_hdrs,
        json={"setup_mode": "manual", "auto_ingest_whatsapp": False},
    )
    assert res_mem.status_code == 403

    # Admin switches to Manual Setup
    res_put = client.put(
        "/api/v1/crm/cases/settings",
        headers=admin_hdrs,
        json={
            "setup_mode": "manual",
            "auto_ingest_whatsapp": False,
            "auto_ingest_text_po": False,
            "strict_pdf_only": True,
            "notify_on_ready": True,
            "notify_on_mismatch": True,
        },
    )
    assert res_put.status_code == 200
    assert res_put.json()["settings"]["setup_mode"] == "manual"
    assert get_po_checker_settings(cid)["setup_mode"] == "manual"

    # Webhook in Manual Mode must NOT auto-create business_cases clutter or run auto PO ingest
    wa_evt = {
        "event_id": f"evt_manual_skip_{cid}",
        "type": "document.received",
        "company_id": cid,
        "entity": {"type": "message", "id": 801, "version": 1},
        "origin": "whatsapp",
        "payload": {
            "message_id": f"msg_801_{cid}",
            "channel": "whatsapp",
            "body": "[Document: PO_801.pdf]",
            "has_document": True,
            "media_id": "999888777666",
            "mime_type": "application/pdf",
            "filename": "PO_801.pdf",
        },
    }
    raw = json.dumps(wa_evt).encode("utf-8")
    r_wh = client.post("/api/v1/webhooks/crm-events", content=raw, headers=_signed_webhook_headers(raw))
    assert r_wh.status_code == 200
    assert len(list(store.business_cases.find({"company_id": cid}))) == 0

    proc_res = asyncio.run(process_inbound_po_event(cid, wa_evt))
    assert proc_res["processed"] is False
    assert proc_res["reason"] == "manual_mode_enabled"

    # Switch back to Automated with strict_pdf_only=True -> non-PDF JPEG attachment skipped cleanly
    res_auto = client.put(
        "/api/v1/crm/cases/settings",
        headers=admin_hdrs,
        json={
            "setup_mode": "automated",
            "auto_ingest_whatsapp": True,
            "auto_ingest_text_po": True,
            "strict_pdf_only": True,
            "notify_on_ready": True,
            "notify_on_mismatch": True,
        },
    )
    assert res_auto.status_code == 200
    img_evt = {
        **wa_evt,
        "event_id": f"evt_strict_img_{cid}",
        "payload": {
            **wa_evt["payload"],
            "message_id": f"msg_802_{cid}",
            "mime_type": "image/jpeg",
            "filename": "photo.jpg",
        },
    }
    strict_res = asyncio.run(process_inbound_po_event(cid, img_evt))
    assert strict_res["processed"] is False
    assert strict_res["reason"] == "strict_pdf_only_skipped"


def test_po_intake_validation_and_crm_error_handling():
    cid = int(secrets.randbelow(50000) + 320000)
    client = TestClient(app)
    hdrs = _auth_headers(company_id=cid, role_name="Admin")

    # 1. Empty upload (0 bytes) returns clear 422
    r_empty = client.post(
        "/api/v1/crm/cases/intake",
        headers=hdrs,
        data={"channel": "manual_upload"},
        files={"file": ("empty_po.pdf", b"", "application/pdf")},
    )
    assert r_empty.status_code == 422
    assert "empty" in r_empty.json()["detail"].lower()

    # 2. Non-PDF upload returns clear 422 instead of silently failing
    r_non_pdf = client.post(
        "/api/v1/crm/cases/intake",
        headers=hdrs,
        data={"channel": "manual_upload"},
        files={"file": ("malware.txt", b"hello world text", "text/plain")},
    )
    assert r_non_pdf.status_code == 422
    assert "only pdf files" in r_non_pdf.json()["detail"].lower()

    # 3. Missing both text and file returns clear 422
    r_blank = client.post("/api/v1/crm/cases/intake", headers=hdrs, data={"channel": "manual_upload", "text": ""})
    assert r_blank.status_code == 422

    # 4. Non-%PDF bytes fed directly to extractor safely trigger needs_review (never crash)
    bad_ext = extract_from_pdf_bytes(b"NOT_A_PDF_HEADER")
    assert bad_ext.readable is False
    assert bad_ext.needs_review is True
    assert "%PDF" in bad_ext.review_reason

    # 5. CRM downstream outage during intake returns clean upstream status instead of unhandled 500
    async def _crm_down(*_args, **_kwargs):
        raise CrmClientError(502, "CRM temporarily unreachable")

    with patch("app.api.v1.crm_cases.ingest_and_analyze_case", side_effect=_crm_down):
        r_down = client.post(
            "/api/v1/crm/cases/intake",
            headers=hdrs,
            data={"channel": "manual_upload", "text": "PO against QT-101"},
        )
    assert r_down.status_code == 502
    assert "unreachable" in r_down.json()["detail"].lower()

    # 6. Cases page renders automated/manual switcher & responsive dropzone hooks cleanly
    ui = client.get("/admin/cases")
    assert ui.status_code == 200
    for token in (
        'id="po-mode-switcher"',
        'id="po-tab-automated"',
        'id="po-tab-manual"',
        'id="po-panel-automated"',
        'id="po-manual-check-shell"',
        'id="po-dropzone"',
        'id="case-form-feedback"',
        'id="case-intake-form"',
        'id="cases-list"',
    ):
        assert token in ui.text
