"""Day 11 & Day 12 tests: Split-screen PO PDF Proof, 1-Click Mismatch Reply, Hinglish Tones, Templates & Voice Intents."""

from __future__ import annotations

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
from app.services.doc_extractor import build_simple_po_pdf  # noqa: E402
from app.services.inbox_ai import _fallback_contextual_draft  # noqa: E402
from app.services.voice_intents import normalize_hinglish_voice_command  # noqa: E402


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


def _create_crm_session(*, company_id: int, crm_user_id: int, role_name: str, crm_token: str) -> str:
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
    sso_tok = f"sso_{company_id}_{crm_user_id}_{crm_token}_123456"
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_sync):
        exch = client.post("/api/v1/auth/sso-exchange", json={"sso_token": sso_tok})
        assert exch.status_code == 200
        return exch.json()["token"]


def test_day11_po_pdf_preview_enforces_strict_tenant_isolation():
    client = TestClient(app)
    tok_101 = _create_crm_session(company_id=101, crm_user_id=1, role_name="Super Admin", crm_token="tok_101")
    tok_202 = _create_crm_session(company_id=202, crm_user_id=2, role_name="Super Admin", crm_token="tok_202")

    pdf_bytes = build_simple_po_pdf(
        [
            "PURCHASE ORDER",
            "Customer PO No: PO-9981",
            "Quote Reference: QT-101",
            "Customer: Acme Pvt Ltd",
            "Delivery Date: 2026-12-28",
            "Payment Terms: Net 30 Days",
            "Items:",
            "SKU-1 | Industrial Valve | 5 Nos | Rs. 850.00",
        ]
    )

    mock_q = {
        "id": 101,
        "quote_number": "QT-101",
        "customer_name": "Acme Buyer",
        "customer_company": "Acme Pvt Ltd",
        "status": "sent",
        "record_version": 1,
        "payment_terms": "Net 30 Days",
        "delivery_date": "2026-12-28",
        "totals": {"grand_total": 5000.0},
        "items": [
            {
                "product_code": "SKU-1",
                "product_name": "Industrial Valve",
                "quantity": 5,
                "unit": "Nos",
                "rate": 1000.0,
            }
        ],
    }

    with (
        patch(
            "app.connectors.crm_client.CrmApiClient.search_entities",
            new=AsyncMock(return_value={"data": {"items": []}}),
        ),
        patch("app.connectors.crm_client.CrmApiClient.get_quotation", new=AsyncMock(return_value={"data": mock_q})),
        patch(
            "app.connectors.crm_client.CrmApiClient.list_approvals", new=AsyncMock(return_value={"data": {"items": []}})
        ),
        patch(
            "app.connectors.crm_client.CrmApiClient.list_messages", new=AsyncMock(return_value={"data": {"items": []}})
        ),
    ):
        intake = client.post(
            "/api/v1/crm/cases/intake",
            headers={"Authorization": f"Bearer {tok_101}"},
            data={
                "channel": "whatsapp",
                "sender_name": "Acme Buyer",
                "sender_handle": "+919999999999",
                "quote_id": "101",
            },
            files={"file": ("po-9981.pdf", pdf_bytes, "application/pdf")},
        )
        assert intake.status_code == 200
        case_id = intake.json()["case"]["case_id"]
        assert intake.json()["case"]["has_document"] is True

        # Detail endpoint reflects document availability cleanly
        det = client.get(f"/api/v1/crm/cases/{case_id}", headers={"Authorization": f"Bearer {tok_101}"})
        assert det.status_code == 200
        assert det.json()["case"]["has_document"] is True

    # Company 101 receives its exact uploaded PDF
    doc_ok = client.get(f"/api/v1/crm/cases/{case_id}/document", headers={"Authorization": f"Bearer {tok_101}"})
    assert doc_ok.status_code == 200
    assert doc_ok.headers["content-type"] == "application/pdf"
    assert doc_ok.headers.get("x-content-type-options") == "nosniff"
    assert doc_ok.content == pdf_bytes

    # Cross-tenant company 202 gets 404; spoofed X-Company-Id returns 403
    assert (
        client.get(f"/api/v1/crm/cases/{case_id}/document", headers={"Authorization": f"Bearer {tok_202}"}).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/crm/cases/{case_id}/document",
            headers={"Authorization": f"Bearer {tok_202}", "X-Company-Id": "101"},
        ).status_code
        == 403
    )


def test_day11_one_click_mismatch_draft_preserves_numbers_and_never_auto_sends():
    client = TestClient(app)
    tok = _create_crm_session(company_id=105, crm_user_id=4, role_name="Manager", crm_token="tok_105")

    store.business_cases.insert_one(
        {
            "case_id": "case_diff_1",
            "company_id": 105,
            "title": "PO PO-77 · QT-77",
            "channel": "whatsapp",
            "sender_name": "Ramesh Sharma",
            "sender_handle": "+919876543210",
            "quote_id": 77,
            "quote_number": "QT-77",
            "extracted_doc": {"po_number": "PO-77", "customer_name": "Ramesh Sharma"},
            "status": "blocked",
        }
    )
    store.case_findings.insert_one(
        {
            "finding_id": "fnd_rate",
            "company_id": 105,
            "case_id": "case_diff_1",
            "field": "item_1_rate",
            "label": "Item 1 Rate (Industrial Valve)",
            "expected": "₹ 1,000.00",
            "actual": "₹ 850.00",
            "status": "different",
        }
    )

    send_spy = AsyncMock()
    create_appr_spy = AsyncMock(return_value={"data": {"approval_id": "apr_msg_1", "action": "send_customer_reply"}})
    with (
        patch("app.connectors.crm_client.CrmApiClient.send_message", new=send_spy),
        patch("app.connectors.crm_client.CrmApiClient.create_approval", new=create_appr_spy),
    ):
        # 1. Draft only (opens reply drawer, never touches CRM)
        r_en = client.post(
            "/api/v1/crm/cases/case_diff_1/draft-mismatch-reply",
            headers={"Authorization": f"Bearer {tok}"},
            json={"language": "english", "stage_approval": False},
        )
        assert r_en.status_code == 200
        b_en = r_en.json()
        assert b_en["staged"] is False
        assert b_en["mismatch_count"] == 1
        assert "1,000.00" in b_en["draft"]
        assert "850.00" in b_en["draft"]
        assert "PO-77" in b_en["draft"]
        assert "QT-77" in b_en["draft"]
        assert send_spy.call_count == 0
        assert create_appr_spy.call_count == 0

        # 2. Hinglish draft + stage behind approval -> stages approval, NEVER sends directly
        r_hi = client.post(
            "/api/v1/crm/cases/case_diff_1/draft-mismatch-reply",
            headers={"Authorization": f"Bearer {tok}"},
            json={"language": "hinglish", "stage_approval": True},
        )
        assert r_hi.status_code == 200
        assert r_hi.json()["staged"] is True
        assert "Namaste Ramesh ji" in r_hi.json()["draft"]
        assert "850.00" in r_hi.json()["draft"]
        assert create_appr_spy.call_count == 1
        assert send_spy.call_count == 0


def test_day12_company_templates_crud_apply_and_tenant_role_isolation():
    client = TestClient(app)
    tok_mgr = _create_crm_session(company_id=201, crm_user_id=10, role_name="Manager", crm_token="tok_mgr")
    tok_rep = _create_crm_session(company_id=201, crm_user_id=11, role_name="Sales Executive", crm_token="tok_rep")
    tok_other = _create_crm_session(company_id=202, crm_user_id=12, role_name="Super Admin", crm_token="tok_202")

    # Member can list & apply, cannot modify shared company templates
    r_list = client.get("/api/v1/crm/templates", headers={"Authorization": f"Bearer {tok_rep}"})
    assert r_list.status_code == 200
    assert r_list.json()["can_edit"] is False
    assert len(r_list.json()["templates"]) >= 4

    r_denied = client.put(
        "/api/v1/crm/templates/quote_followup",
        headers={"Authorization": f"Bearer {tok_rep}"},
        json={"body": "Unauthorized edit"},
    )
    assert r_denied.status_code == 403

    # Manager saves a custom reusable template for company 201
    r_save = client.put(
        "/api/v1/crm/templates/quote_followup",
        headers={"Authorization": f"Bearer {tok_mgr}"},
        json={"body": "Namaste {{customer_name}} ji, please check {{quote_number}} total {{amount}}."},
    )
    assert r_save.status_code == 200

    # Apply substitutes placeholders cleanly without changing ₹ figures
    r_apply = client.post(
        "/api/v1/crm/templates/quote_followup/apply",
        headers={"Authorization": f"Bearer {tok_rep}"},
        json={"customer_name": "Vikram", "quote_number": "QT-501", "amount": "₹24,500.00"},
    )
    assert r_apply.status_code == 200
    assert r_apply.json()["rendered_body"] == "Namaste Vikram ji, please check QT-501 total ₹24,500.00."

    # Company 202 remains completely untouched with default body
    r_other = client.get("/api/v1/crm/templates", headers={"Authorization": f"Bearer {tok_other}"}).json()
    other_qf = next(t for t in r_other["templates"] if t["template_key"] == "quote_followup")
    assert other_qf["is_custom"] is False


def test_day12_ai_tones_and_hinglish_voice_normalization():
    ident = {"name": "Kiran Mehta", "latest_quote": {"quote_number": "QT-880"}}
    cls = {"topic_category": "quote_order"}

    formal = _fallback_contextual_draft(
        sender="Kiran",
        body="bhai quote kab bhejoge",
        tone="formal_english",
        identity=ident,
        classification=cls,
        sender_user="Ananya",
        organization_name="Wesal Steel",
    )
    hinglish = _fallback_contextual_draft(
        sender="Kiran",
        body="Hello, please update quotation",
        tone="friendly_hinglish",
        identity=ident,
        classification=cls,
        sender_user="Ananya",
        organization_name="Wesal Steel",
    )
    short_wa = _fallback_contextual_draft(
        sender="Kiran",
        body="bhai update?",
        tone="short_whatsapp",
        identity=ident,
        classification=cls,
        sender_user="Ananya",
        organization_name="Wesal Steel",
    )
    pay_po = _fallback_contextual_draft(
        sender="Kiran",
        body="Payment done",
        tone="payment_po_followup",
        identity=ident,
        classification=cls,
        sender_user="Ananya",
        organization_name="Wesal Steel",
    )

    assert "Hello Kiran" in formal and "QT-880" in formal
    assert "Namaste Kiran ji" in hinglish and "QT-880" in hinglish
    assert "Hi Kiran" in short_wa and "QT-880" in short_wa
    assert "PO / payment update" in pay_po and "QT-880" in pay_po

    # Voice normalizer maps Hinglish queries accurately & preserves quote codes
    n1 = normalize_hinglish_voice_command("pending approval dikhao")
    n2 = normalize_hinglish_voice_command("aaj ke blocked POs")
    n3 = normalize_hinglish_voice_command("PI banao")
    n4 = normalize_hinglish_voice_command("QT-104 ka status batao")
    assert n1["rewritten"] is True and "pending approvals" in n1["normalized_query"].lower()
    assert n2["rewritten"] is True and "blocked purchase orders" in n2["normalized_query"].lower()
    assert n3["rewritten"] is True and "proforma invoice" in n3["normalized_query"].lower()
    assert n4["rewritten"] is True and "QT-104" in n4["normalized_query"]

    client = TestClient(app)
    tok = _create_crm_session(company_id=601, crm_user_id=7, role_name="Manager", crm_token="tok_601")
    with patch(
        "app.connectors.crm_client.CrmApiClient.copilot_ask",
        new=AsyncMock(return_value={"data": {"answer": "You have 2 pending approvals."}}),
    ) as copilot_mock:
        msg_res = client.post(
            "/message",
            headers={"Authorization": f"Bearer {tok}"},
            json={"text": "pending approval dikhao"},
        )
    assert msg_res.status_code == 200
    assert msg_res.json()["normalized_query"] == "Show all pending approvals waiting for review"
    assert copilot_mock.call_args.args[0] == "Show all pending approvals waiting for review"
    assert 'id="desk-tab-chat"' in client.get("/admin/desk").text
