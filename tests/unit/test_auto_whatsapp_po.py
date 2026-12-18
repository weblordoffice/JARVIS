import asyncio
import hashlib
import hmac
import json
import secrets
import time

from app.core.config import get_settings
from app.core.db import store
from app.services.doc_extractor import build_simple_po_pdf
from app.services.notifications_digest import get_topbar_notifications
from app.services.webhook_receiver import is_auto_po_candidate, process_inbound_po_event
from fastapi.testclient import TestClient
from main import app


def _signed_headers(raw: bytes) -> dict[str, str]:
    settings = get_settings()
    ts = str(int(time.time()))
    secret = (settings.webhook_hmac_secret or settings.internal_service_key).encode()
    sig = hmac.new(secret, f"{ts}.".encode() + raw, hashlib.sha256).hexdigest()
    return {
        "X-Wesal-Timestamp": ts,
        "X-Wesal-Signature": f"sha256={sig}",
        "Content-Type": "application/json",
    }


class _FakeCrmClient:
    def __init__(self, *, quote: dict, pdf_bytes: bytes | None = None, fail_download: bool = False):
        self.quote = quote
        self.pdf_bytes = pdf_bytes
        self.fail_download = fail_download
        self.download_calls: list[str] = []

    async def search_entities(self, query: str, types: list[str] | None = None, limit: int = 20):
        qno = str(self.quote.get("quote_number") or "")
        if qno and qno.lower() in (query or "").lower():
            return {"data": {"results": {"quotations": [self.quote]}}}
        return {"data": {"results": {}}}

    async def list_quotations(self, *, limit: int = 100, status: str = "", query: str = ""):
        return {"data": {"items": [self.quote]}}

    async def list_leads(self, *, limit: int = 100, status: str = "", query: str = "", offset: int = 0):
        return {"data": {"items": []}}

    async def list_orders(self, *, limit: int = 100, status: str = "", query: str = ""):
        return {"data": {"items": []}}

    async def get_quotation(self, quote_id: int):
        return {"data": self.quote}

    async def list_approvals(self, *, decision: str = "pending", limit: int = 20):
        return {"data": {"items": []}}

    async def download_whatsapp_media(self, media_id: str) -> bytes:
        self.download_calls.append(media_id)
        if self.fail_download:
            from app.connectors.crm_client import CrmClientError

            raise CrmClientError(502, "Meta CDN timeout")
        return self.pdf_bytes or b""


def test_auto_po_candidate_detection():
    # Plain chat should NOT trigger PO Checker
    assert (
        is_auto_po_candidate(
            {
                "type": "message.received",
                "payload": {"channel": "whatsapp", "body": "Hi, good morning!"},
            }
        )
        is False
    )

    # Document event ALWAYS qualifies
    assert (
        is_auto_po_candidate(
            {
                "type": "document.received",
                "payload": {"channel": "whatsapp", "has_document": True, "media_id": "1234567890", "filename": "po.pdf"},
            }
        )
        is True
    )

    # PO text with quotation reference qualifies
    assert (
        is_auto_po_candidate(
            {
                "type": "message.received",
                "payload": {"channel": "whatsapp", "body": "Please process PO against QT-2026-44"},
            }
        )
        is True
    )


def test_whatsapp_pdf_auto_download_and_mismatch_detection():
    cid = int(secrets.randbelow(50000) + 10000)
    sample_quote = {
        "id": 701,
        "quote_number": "QT-701",
        "customer_name": "Apex Steel Pvt Ltd",
        "customer_company": "Apex Steel Pvt Ltd",
        "customer_mobile": "919825011223",
        "customer_email": "purchase@apexsteel.in",
        "status": "approved",
        "payment_terms": "Net 30 Days",
        "currency": "INR",
        "total_amount": 10000,
        "items": [
            {
                "product_name": "Industrial Valve",
                "quantity": 10,
                "unit": "Nos",
                "rate": 1000,
                "amount": 10000,
            }
        ],
    }
    po_pdf = build_simple_po_pdf(
        [
            "PURCHASE ORDER",
            "Customer PO No: PO-APEX-99",
            "Quote Reference: QT-701",
            "Customer: Apex Steel Pvt Ltd",
            "Delivery Date: 2026-12-28",
            "Payment Terms: Net 30 Days",
            "Items:",
            "Industrial Valve | 10 Nos | Rs. 850.00",
        ]
    )
    fake = _FakeCrmClient(quote=sample_quote, pdf_bytes=po_pdf)
    event = {
        "event_id": f"evt_wa_po_{cid}",
        "type": "document.received",
        "company_id": cid,
        "entity": {"type": "message", "id": 51, "version": 1},
        "origin": "whatsapp",
        "payload": {
            "message_id": f"msg_wa_51_{cid}",
            "channel": "whatsapp",
            "sender_name": "Apex Purchase",
            "sender_handle": "919825011223",
            "body": "Sending signed PO\n[Document: Apex_PO_99.pdf]",
            "caption": "Please check attached PO",
            "has_document": True,
            "media_id": "998877665544",
            "mime_type": "application/pdf",
            "filename": "Apex_PO_99.pdf",
        },
    }

    async def _run():
        res = await process_inbound_po_event(cid, event, client=fake)
        dup = await process_inbound_po_event(cid, event, client=fake)
        notif = await get_topbar_notifications(account={"company_id": cid}, client=fake)
        return res, dup, notif

    res, dup, notif = asyncio.run(_run())
    assert res["processed"] is True
    assert fake.download_calls == ["998877665544"]
    case_id = res["case_id"]
    stored = store.business_cases.find_one({"company_id": cid, "case_id": case_id})
    assert stored is not None
    assert stored["auto_ingested"] is True
    assert stored["channel"] == "whatsapp"
    assert stored["status"] == "blocked"
    assert stored["quote_id"] == 701

    assert dup["deduplicated"] is True
    assert len(fake.download_calls) == 1

    assert notif["auto_po_alerts"] >= 1
    assert any(it["kind"] == "auto_po" and it["badge"] == "PO Mismatch" for it in notif["items"])


def test_whatsapp_pdf_download_failure_falls_back_safely_to_needs_review():
    cid = int(secrets.randbelow(50000) + 60000)
    sample_quote = {"id": 702, "quote_number": "QT-702", "customer_name": "Beta Corp", "items": []}
    fake = _FakeCrmClient(quote=sample_quote, fail_download=True)
    event = {
        "event_id": f"evt_wa_fail_{cid}",
        "type": "document.received",
        "company_id": cid,
        "entity": {"type": "message", "id": 52, "version": 1},
        "origin": "whatsapp",
        "payload": {
            "message_id": f"msg_wa_52_{cid}",
            "channel": "whatsapp",
            "sender_name": "Beta Buyer",
            "sender_handle": "919911223344",
            "body": "PO attached",
            "has_document": True,
            "media_id": "112233445566",
            "mime_type": "application/pdf",
            "filename": "Beta_PO.pdf",
        },
    }

    res = asyncio.run(process_inbound_po_event(cid, event, client=fake))
    assert res["processed"] is True
    assert res["status"] == "needs_review"
    stored = store.business_cases.find_one({"company_id": cid, "case_id": res["case_id"]})
    assert stored is not None
    assert "auto-download failed" in json.dumps(stored["readiness"]).lower()


def test_webhook_ignores_plain_chat_and_queues_document(monkeypatch):
    cid = int(secrets.randbelow(50000) + 120000)
    captured: list[tuple[int, str | None]] = []

    async def _fake_proc(company_id: int, event: dict, *, client=None, preassigned_case_id=None):
        captured.append((company_id, preassigned_case_id))
        return {"processed": True}

    monkeypatch.setattr("app.api.v1.webhooks.process_inbound_po_event", _fake_proc)

    client = TestClient(app)

    # Plain chat should NOT clutter business_cases
    plain_evt = {
        "event_id": f"evt_plain_chat_{cid}",
        "type": "message.received",
        "company_id": cid,
        "entity": {"type": "message", "id": 601, "version": 1},
        "origin": "whatsapp",
        "payload": {"message_id": f"msg_601_{cid}", "channel": "whatsapp", "body": "Hello sir", "has_document": False},
    }
    raw_plain = json.dumps(plain_evt).encode("utf-8")
    r_plain = client.post("/api/v1/webhooks/crm-events", content=raw_plain, headers=_signed_headers(raw_plain))
    assert r_plain.status_code == 200
    assert len(list(store.business_cases.find({"company_id": cid}))) == 0
    assert len(captured) == 0

    # Document event MUST create case placeholder & run background PO task once
    doc_evt = {
        "event_id": f"evt_doc_chat_{cid}",
        "type": "document.received",
        "company_id": cid,
        "entity": {"type": "message", "id": 602, "version": 1},
        "origin": "whatsapp",
        "payload": {
            "message_id": f"msg_602_{cid}",
            "channel": "whatsapp",
            "body": "[Document: PO_602.pdf]",
            "has_document": True,
            "media_id": "555666777888",
            "mime_type": "application/pdf",
            "filename": "PO_602.pdf",
        },
    }
    raw_doc = json.dumps(doc_evt).encode("utf-8")
    r_doc = client.post("/api/v1/webhooks/crm-events", content=raw_doc, headers=_signed_headers(raw_doc))
    assert r_doc.status_code == 200
    assert len(list(store.business_cases.find({"company_id": cid}))) == 1
    assert captured == [(cid, r_doc.json()["case_id"])]


def test_whatsapp_pdf_ready_match_and_non_pdf_fallback():
    cid = int(secrets.randbelow(50000) + 180000)
    sample_quote = {
        "id": 703,
        "quote_number": "QT-703",
        "customer_name": "Gamma Tools",
        "customer_company": "Gamma Tools Ltd",
        "customer_mobile": "919800011223",
        "status": "approved",
        "payment_terms": "Net 30 Days",
        "currency": "INR",
        "total_amount": 5000,
        "items": [
            {
                "product_name": "CNC Cutter",
                "quantity": 5,
                "unit": "Nos",
                "rate": 1000,
                "amount": 5000,
            }
        ],
    }
    ready_pdf = build_simple_po_pdf(
        [
            "PURCHASE ORDER",
            "Customer PO No: PO-GAMMA-01",
            "Quote Reference: QT-703",
            "Customer: Gamma Tools (Gamma Tools Ltd)",
            "Delivery Date: 2026-12-29",
            "Payment Terms: Net 30 Days",
            "Items:",
            "CNC Cutter | 5 Nos | Rs. 1000.00",
        ]
    )
    fake_ready = _FakeCrmClient(quote=sample_quote, pdf_bytes=ready_pdf)
    ready_evt = {
        "event_id": f"evt_wa_ready_{cid}",
        "type": "document.received",
        "company_id": cid,
        "entity": {"type": "message", "id": 71, "version": 1},
        "origin": "whatsapp",
        "payload": {
            "message_id": f"msg_wa_71_{cid}",
            "channel": "whatsapp",
            "sender_name": "Gamma Buyer",
            "sender_handle": "919800011223",
            "body": "[Document: PO_Gamma.pdf]",
            "has_document": True,
            "media_id": "333444555666",
            "mime_type": "application/pdf",
            "filename": "PO_Gamma.pdf",
        },
    }
    non_pdf_fake = _FakeCrmClient(quote=sample_quote, pdf_bytes=b"\xff\xd8\xff\xe0FAKE_JPEG_DATA")
    non_pdf_evt = {
        "event_id": f"evt_wa_nonpdf_{cid}",
        "type": "document.received",
        "company_id": cid,
        "entity": {"type": "message", "id": 72, "version": 1},
        "origin": "whatsapp",
        "payload": {
            "message_id": f"msg_wa_72_{cid}",
            "channel": "whatsapp",
            "sender_name": "Gamma Buyer",
            "sender_handle": "919800011223",
            "body": "[Document: scan.jpg]",
            "has_document": True,
            "media_id": "777888999000",
            "mime_type": "image/jpeg",
            "filename": "scan.jpg",
        },
    }

    async def _run():
        r_ok = await process_inbound_po_event(cid, ready_evt, client=fake_ready)
        notif = await get_topbar_notifications(account={"company_id": cid}, client=fake_ready)
        r_nonpdf = await process_inbound_po_event(cid, non_pdf_evt, client=non_pdf_fake)
        return r_ok, notif, r_nonpdf

    r_ok, notif, r_nonpdf = asyncio.run(_run())
    assert r_ok["processed"] is True
    assert r_ok["status"] == "ready"
    assert any(it["kind"] == "auto_po" and it["badge"] == "WhatsApp PO Ready" for it in notif["items"])

    assert r_nonpdf["processed"] is True
    assert r_nonpdf["status"] == "needs_review"
