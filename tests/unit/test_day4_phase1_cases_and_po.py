"""Day 4 Phase 1 tests: J-101 Linking, J-102 Extraction/Comparison, J-103 Readiness, APIs, Isolation, and UI."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.db import store  # noqa: E402
from app.services.doc_comparator import normalize_unit  # noqa: E402
from app.services.doc_extractor import extract_from_pdf_bytes  # noqa: E402
from app.services.readiness_engine import assess_case_readiness  # noqa: E402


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
    sso_tok = crm_token if len(crm_token) >= 16 else f"sso_token_{crm_token}_{company_id}_{crm_user_id}_123456"
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_sync):
        exch = client.post("/api/v1/auth/sso-exchange", json={"sso_token": sso_tok})
        assert exch.status_code == 200
        return exch.json()["token"]


def _build_minimal_pdf(lines: list[str] | None = None) -> bytes:
    """Build a valid minimal single-page PDF containing optional text lines."""
    text_cmds = ["BT", "/F1 11 Tf", "50 750 Td"]
    for idx, line in enumerate(lines or []):
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if idx > 0:
            text_cmds.append("0 -16 Td")
        text_cmds.append(f"({escaped}) Tj")
    text_cmds.append("ET")
    stream_bytes = "\n".join(text_cmds).encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        (
            f"5 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        ),
    ]

    buf = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    buf.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1"))
    return bytes(buf)


def _sample_quotation(*, qid: int = 2176, quote_number: str = "QT-0001", rate: float = 5000.0) -> dict:
    return {
        "id": qid,
        "quote_number": quote_number,
        "record_version": 3,
        "customer_name": "Acme Buyer",
        "customer_company": "Acme Manufacturing",
        "customer_mobile": "+919876543210",
        "customer_email": "buyer@acme.example",
        "status": "sent",
        "totals": {"grand_total": rate * 2},
        "items": [
            {
                "product_id": 11,
                "product_name": "Steel Valve",
                "product_code": "PRD-01",
                "quantity": 2,
                "unit": "Nos",
                "rate": rate,
                "discount": 0,
                "tax_amount": 0,
                "grand_total": rate * 2,
            }
        ],
    }


def test_day4_customer_po_price_mismatch_blocks_readiness_and_human_fix_clears():
    """Day 4 Exit Criteria 1 & 3: Price mismatch blocks even at high AI confidence; inline fix recomputes readiness."""
    client = TestClient(app)
    tok = _create_crm_session(company_id=8, crm_user_id=19, role_name="Admin", crm_token="crm_tok")

    async def fake_search(self, query: str, *, types=None, limit=10):
        return {
            "ok": True,
            "data": {
                "results": {
                    "quotations": [
                        {
                            "id": 2176,
                            "quote_number": "QT-0001",
                            "record_version": 3,
                            "customer_name": "Acme Buyer",
                            "customer_company": "Acme Manufacturing",
                            "customer_email": "buyer@acme.example",
                            "customer_mobile": "+919876543210",
                        }
                    ]
                }
            },
        }

    async def fake_get_quote(self, quote_id: int):
        assert quote_id == 2176
        return {"data": _sample_quotation(qid=2176, quote_number="QT-0001", rate=5000.0)}

    pdf_bytes = _build_minimal_pdf(
        [
            "Customer PO No: PO-2026-001",
            "Quote Reference: QT-0001",
            "Customer: Acme Buyer",
            "Delivery Date: 2026-12-20",
            "Payment Terms: Net 30 Days",
            "PRD-01 | Steel Valve | 2 pcs | Rs. 4500",
        ]
    )

    with (
        patch("app.connectors.crm_client.CrmApiClient.search_entities", new=fake_search),
        patch("app.connectors.crm_client.CrmApiClient.get_quotation", new=fake_get_quote),
    ):
        res = client.post(
            "/api/v1/crm/cases/intake",
            headers={"Authorization": f"Bearer {tok}"},
            data={
                "channel": "whatsapp",
                "sender_name": "Acme Buyer",
                "sender_handle": "buyer@acme.example",
                "text": "Please process PO against QT-0001",
            },
            files={"file": ("po_acme.pdf", pdf_bytes, "application/pdf")},
        )

    assert res.status_code == 200
    body = res.json()
    case = body["case"]
    findings = body["findings"]

    assert case["request_type"] == "customer_po"
    assert case["linked_candidate"]["entity_id"] == 2176
    assert case["status"] == "blocked"
    assert body["evidence"][0]["extracted"]["readable"] is True

    # Confirm Decimal unit comparison matched pcs -> nos cleanly while price mismatch triggered blocker
    rate_finding = next(f for f in findings if f["field"].endswith("_unit_price"))
    assert rate_finding["status"] == "different"
    assert rate_finding["severity"] == "blocker"
    assert "5,000.00" in rate_finding["expected"]
    assert "4,500.00" in rate_finding["actual"]
    assert rate_finding["evidence"]["page"] == 1
    assert rate_finding["evidence"]["line"] >= 1

    # High AI confidence must NEVER override an unresolved deterministic blocker
    forced = assess_case_readiness(
        company_id=8,
        request_type="customer_po",
        is_supplier_po=False,
        readable=True,
        review_reason="",
        linking={"linked": case["linked_candidate"], "candidates": case["candidates"], "ambiguous": False},
        findings=findings,
        quotation=_sample_quotation(),
        ai_confidence=0.999,
    )
    assert forced["readiness"] == "blocked"

    # Human reviewer corrects the rate finding inline -> preserves original_actual and flips readiness to ready
    with patch("app.connectors.crm_client.CrmApiClient.get_quotation", new=fake_get_quote):
        patch_res = client.patch(
            f"/api/v1/crm/cases/{case['case_id']}/findings/{rate_finding['finding_id']}",
            headers={"Authorization": f"Bearer {tok}"},
            json={"corrected_value": "5000.00"},
        )
    assert patch_res.status_code == 200
    updated = patch_res.json()
    assert updated["case"]["status"] == "ready"
    updated_rate = next(f for f in updated["findings"] if f["field"].endswith("_unit_price"))
    assert updated_rate["status"] == "matched"
    assert updated_rate["original_actual"] == "4500.00"
    assert updated_rate["human_override"]["corrected_value"] == "5000.00"


def test_day4_unit_box_vs_nos_is_uncertain_and_separates_pos():
    """Unit packaging mismatch ('box' vs 'Nos') is uncertain, not silent match; separate POs stay distinct cases."""
    assert normalize_unit("pcs") == normalize_unit("Nos") == "nos"
    assert normalize_unit("box") != normalize_unit("Nos")

    client = TestClient(app)
    tok = _create_crm_session(company_id=8, crm_user_id=19, role_name="Admin", crm_token="crm_tok")

    async def fake_search(self, query: str, *, types=None, limit=10):
        return {
            "ok": True,
            "data": {
                "results": {
                    "quotations": [
                        {
                            "id": 2176,
                            "quote_number": "QT-0001",
                            "customer_name": "Acme Buyer",
                            "customer_email": "buyer@acme.example",
                        }
                    ]
                }
            },
        }

    async def fake_get_quote(self, quote_id: int):
        return {"data": _sample_quotation(qid=2176, quote_number="QT-0001", rate=5000.0)}

    with (
        patch("app.connectors.crm_client.CrmApiClient.search_entities", new=fake_search),
        patch("app.connectors.crm_client.CrmApiClient.get_quotation", new=fake_get_quote),
    ):
        r1 = client.post(
            "/api/v1/crm/cases/intake",
            headers={"Authorization": f"Bearer {tok}"},
            json={
                "channel": "email",
                "sender_name": "Acme Buyer",
                "sender_handle": "buyer@acme.example",
                "text": (
                    "Customer PO No: PO-BOX-01\nQuote Reference: QT-0001\n"
                    "Delivery Date: 2026-12-25\nPayment Terms: Immediate\n"
                    "PRD-01 | Steel Valve | 2 box | Rs. 5000"
                ),
            },
        )
        r2 = client.post(
            "/api/v1/crm/cases/intake",
            headers={"Authorization": f"Bearer {tok}"},
            json={
                "channel": "email",
                "sender_name": "Acme Buyer",
                "sender_handle": "buyer@acme.example",
                "text": "Customer PO No: PO-SECOND-02\nQuote Reference: QT-0001\nDelivery Date: 2026-12-28",
            },
        )

    assert r1.status_code == 200 and r2.status_code == 200
    c1, c2 = r1.json()["case"], r2.json()["case"]
    assert c1["case_id"] != c2["case_id"]
    unit_finding = next(f for f in r1.json()["findings"] if f["field"].endswith("_unit"))
    assert unit_finding["status"] == "uncertain"
    assert c1["status"] == "needs_review"


def test_day4_ambiguous_name_never_autolinks_and_scanned_pdf_routes_to_needs_review():
    """Name-only/ambiguous match requires selection; unreadable PDF routes to needs_review without hallucination."""
    client = TestClient(app)
    tok = _create_crm_session(company_id=8, crm_user_id=19, role_name="Sales", crm_token="crm_sales")

    async def fake_search_ambiguous(self, query: str, *, types=None, limit=10):
        return {
            "ok": True,
            "data": {
                "results": {
                    "quotations": [
                        {"id": 3001, "quote_number": "QT-3001", "customer_name": "Global Traders"},
                        {"id": 3002, "quote_number": "QT-3002", "customer_name": "Global Traders"},
                    ]
                }
            },
        }

    async def fake_get_quote(self, quote_id: int):
        return {"data": _sample_quotation(qid=quote_id, quote_number=f"QT-{quote_id}", rate=5000.0)}

    with patch("app.connectors.crm_client.CrmApiClient.search_entities", new=fake_search_ambiguous):
        amb_res = client.post(
            "/api/v1/crm/cases/intake",
            headers={"Authorization": f"Bearer {tok}"},
            json={
                "channel": "whatsapp",
                "sender_name": "Global Traders",
                "text": "Need quote update for Global Traders",
            },
        )
    assert amb_res.status_code == 200
    amb_case = amb_res.json()["case"]
    assert amb_case["ambiguous"] is True
    assert amb_case["linked_candidate"] is None
    assert len(amb_case["candidates"]) == 2
    assert amb_case["status"] == "needs_review"

    # Candidate selection resolves the link cleanly
    with patch("app.connectors.crm_client.CrmApiClient.get_quotation", new=fake_get_quote):
        sel_res = client.post(
            f"/api/v1/crm/cases/{amb_case['case_id']}/select-candidate",
            headers={"Authorization": f"Bearer {tok}"},
            json={"entity_type": "quotation", "entity_id": 3001},
        )
    assert sel_res.status_code == 200
    assert sel_res.json()["case"]["linked_candidate"]["entity_id"] == 3001

    # Scanned / empty PDF check -> readable=False, zero fabricated PO fields, needs_review / blocked
    scanned_pdf = _build_minimal_pdf([])
    extracted_scan = extract_from_pdf_bytes(scanned_pdf)
    assert extracted_scan.readable is False
    assert extracted_scan.needs_review is True
    assert extracted_scan.po_number == ""
    assert extracted_scan.items == []

    with patch("app.connectors.crm_client.CrmApiClient.search_entities", new=fake_search_ambiguous):
        scan_res = client.post(
            "/api/v1/crm/cases/intake",
            headers={"Authorization": f"Bearer {tok}"},
            data={"channel": "manual_upload"},
            files={"file": ("scan_po.pdf", scanned_pdf, "application/pdf")},
        )
    assert scan_res.status_code == 200
    scan_case = scan_res.json()["case"]
    assert scan_case["status"] in {"needs_review", "blocked"}
    assert scan_case["extracted_doc"]["readable"] is False
    assert scan_case["extracted_doc"]["po_number"] == ""


def test_day4_supplier_po_and_sender_quote_conflict_route_to_review():
    """Supplier POs separate cleanly from customer POs, and conflicting sender email vs quote triggers needs_review."""
    client = TestClient(app)
    tok = _create_crm_session(company_id=8, crm_user_id=19, role_name="Admin", crm_token="crm_tok")

    async def fake_search(self, query: str, *, types=None, limit=10):
        return {
            "ok": True,
            "data": {
                "results": {
                    "quotations": [
                        {
                            "id": 2176,
                            "quote_number": "QT-0001",
                            "customer_name": "Acme Buyer",
                            "customer_email": "buyer@acme.example",
                        }
                    ]
                }
            },
        }

    with patch("app.connectors.crm_client.CrmApiClient.search_entities", new=fake_search):
        res = client.post(
            "/api/v1/crm/cases/intake",
            headers={"Authorization": f"Bearer {tok}"},
            json={
                "channel": "gmail",
                "sender_name": "Other Person",
                "sender_handle": "stranger@othercorp.test",
                "text": "Supplier PO SP-99 against QT-0001",
            },
        )
    assert res.status_code == 200
    case = res.json()["case"]
    assert case["is_supplier_po"] is True
    assert case["linked_candidate"] is None
    assert case["status"] == "needs_review"


@pytest.mark.isolation
def test_day4_cross_company_cases_isolated_and_ui_route_clean():
    """Org 101 cases/findings are never visible to Org 202, and /admin/cases UI renders cleanly."""
    client = TestClient(app)
    tok_101 = _create_crm_session(company_id=101, crm_user_id=1, role_name="Admin", crm_token="crm_101")
    tok_202 = _create_crm_session(company_id=202, crm_user_id=2, role_name="Admin", crm_token="crm_202")

    async def empty_search(self, query: str, *, types=None, limit=10):
        return {"ok": True, "data": {"results": {"leads": [], "quotations": [], "proformainvoice": [], "orders": []}}}

    with patch("app.connectors.crm_client.CrmApiClient.search_entities", new=empty_search):
        r_create = client.post(
            "/api/v1/crm/cases/intake",
            headers={"Authorization": f"Bearer {tok_101}"},
            json={"channel": "whatsapp", "sender_name": "Org101 VIP", "text": "Need quote for 50 units"},
        )
    assert r_create.status_code == 200
    c101_id = r_create.json()["case"]["case_id"]

    list_202 = client.get("/api/v1/crm/cases", headers={"Authorization": f"Bearer {tok_202}"})
    assert list_202.status_code == 200
    assert list_202.json()["cases"] == []

    detail_202 = client.get(f"/api/v1/crm/cases/{c101_id}", headers={"Authorization": f"Bearer {tok_202}"})
    assert detail_202.status_code == 404

    ui = client.get("/admin/cases")
    assert ui.status_code == 200
    assert 'id="case-intake-form"' in ui.text
    assert 'id="case-quote-select"' in ui.text
    assert 'id="cases-kpi-total"' in ui.text
    assert 'id="cases-list"' in ui.text
    assert "Plain English" not in ui.text
    assert "FastAPI" not in ui.text


def test_day4_sample_po_endpoint_and_numeric_quote_reference():
    """Company-scoped sample PO generator creates a valid readable PDF and numeric Quote Reference parses cleanly."""
    client = TestClient(app)
    tok = _create_crm_session(company_id=1, crm_user_id=3, role_name="Admin", crm_token="crm_co1")

    async def fake_get_quote(self, quote_id: int):
        assert quote_id == 1767
        return {"data": _sample_quotation(qid=1767, quote_number="1767", rate=2500.0)}

    async def fake_search_numeric(self, query: str, *, types=None, limit=10):
        return {
            "ok": True,
            "data": {
                "results": {
                    "quotations": [
                        {
                            "id": 1767,
                            "quote_number": "1767",
                            "customer_name": "Acme Buyer",
                            "customer_email": "buyer@acme.example",
                        }
                    ]
                }
            },
        }

    with patch("app.connectors.crm_client.CrmApiClient.get_quotation", new=fake_get_quote):
        pdf_res = client.get(
            "/api/v1/crm/cases/sample-po/1767?mode=mismatch",
            headers={"Authorization": f"Bearer {tok}"},
        )
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"].startswith("application/pdf")

    parsed = extract_from_pdf_bytes(pdf_res.content)
    assert parsed.readable is True
    assert parsed.quote_reference == "1767"

    with (
        patch("app.connectors.crm_client.CrmApiClient.search_entities", new=fake_search_numeric),
        patch("app.connectors.crm_client.CrmApiClient.get_quotation", new=fake_get_quote),
    ):
        intake = client.post(
            "/api/v1/crm/cases/intake",
            headers={"Authorization": f"Bearer {tok}"},
            data={"channel": "whatsapp", "sender_handle": "buyer@acme.example"},
            files={"file": ("PO-Mismatch-1767.pdf", pdf_res.content, "application/pdf")},
        )
    assert intake.status_code == 200
    body = intake.json()
    assert body["case"]["linked_candidate"]["entity_id"] == 1767
    assert body["case"]["status"] == "blocked"


def test_day4_currency_symbol_stripping_in_decimal_parser():
    """Currency symbols/prefixes (₹, Rs., INR) in price overrides never break numeric Decimal comparison."""
    from decimal import Decimal

    from app.services.doc_comparator import _dec

    assert _dec("5000") == Decimal("5000.00")
    assert _dec("₹5,000.00") == Decimal("5000.00")
    assert _dec("Rs. 10,000.50") == Decimal("10000.50")
    assert _dec("INR 29500") == Decimal("29500.00")
    assert _dec("not-a-number") is None
