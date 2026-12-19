"""Reliable CRM event ingestion, HMAC verification, deduplication, and loop protection."""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import time
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

from app.connectors.crm_client import CrmApiClient, CrmClientError, mint_service_crm_token
from app.core.config import get_settings
from app.core.db import store
from app.services.appointments import _bridge_client
from app.services.case_linker import QUOTE_REF_RE, classify_request_type
from app.services.change_impact import apply_change_impact_for_quote
from app.services.crm_auth import _utc_now
from app.services.po_checker_settings import get_po_checker_settings

logger = logging.getLogger(__name__)


def is_auto_po_candidate(event: dict[str, Any]) -> bool:
    """Return True when an inbound channel event is a PO PDF/document or PO order message."""
    event_type = str(event.get("type") or "").strip().lower()
    if event_type == "document.received":
        return True
    if event_type != "message.received":
        return False
    payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
    if payload.get("has_document") or payload.get("media_id"):
        return True
    body = str(payload.get("body") or payload.get("caption") or "").strip()
    if not body:
        return False
    req_type, _ = classify_request_type(body, has_pdf=False)
    if req_type == "customer_po":
        return True
    if QUOTE_REF_RE.search(body) and any(
        kw in body.lower() for kw in ("po", "purchase", "order", "confirm", "qty", "@")
    ):
        return True
    return False


def should_auto_ingest_po_event(company_id: int, event: dict[str, Any]) -> tuple[bool, str]:
    """Enforce company PO Checker mode (Automated vs Manual) and strict PDF preferences."""
    if not is_auto_po_candidate(event):
        return False, "not_po_candidate"

    settings = get_po_checker_settings(int(company_id))
    if settings.get("setup_mode") == "manual":
        return False, "manual_mode_enabled"

    event_type = str(event.get("type") or "").strip().lower()
    payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
    has_doc = bool(event_type == "document.received" or payload.get("has_document") or payload.get("media_id"))
    if has_doc:
        if not settings.get("auto_ingest_whatsapp", True):
            return False, "auto_whatsapp_disabled"
        if settings.get("strict_pdf_only"):
            mime_type = str(payload.get("mime_type") or "").strip().lower()
            filename = str(payload.get("filename") or "").strip().lower()
            if "pdf" not in mime_type and not filename.endswith(".pdf"):
                return False, "strict_pdf_only_skipped"
    else:
        if not settings.get("auto_ingest_text_po", True):
            return False, "auto_text_po_disabled"

    return True, ""


def _utc_iso() -> str:
    return datetime.now(UTC).isoformat()


def verify_webhook_signature(
    raw_body: bytes,
    timestamp_header: str | None,
    signature_header: str | None,
    *,
    max_age_seconds: int = 300,
) -> int:
    """Validate HMAC-SHA256 webhook signature and replay-window timestamp."""
    if not timestamp_header or not signature_header:
        raise HTTPException(status_code=401, detail="Missing webhook signature or timestamp header.")

    try:
        ts = int(str(timestamp_header).strip())
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid webhook timestamp header.") from exc

    now_ts = int(time.time())
    if ts < now_ts - max_age_seconds or ts > now_ts + 60:
        raise HTTPException(status_code=401, detail="Stale or future webhook timestamp rejected.")

    settings = get_settings()
    secret = (settings.webhook_hmac_secret or settings.internal_service_key).encode()
    signed_payload = f"{ts}.".encode() + raw_body
    expected_hex = hmac.new(secret, signed_payload, hashlib.sha256).hexdigest()
    expected_sig = f"sha256={expected_hex}"
    provided = str(signature_header).strip()

    if not secrets.compare_digest(provided, expected_sig):
        raise HTTPException(status_code=401, detail="Invalid webhook HMAC signature.")
    return ts


def _safe_int(val: Any, default: int = 0) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _handle_control_event(event: dict[str, Any], company_id: int) -> None:
    event_type = str(event.get("type") or "")
    entity = event.get("entity") if isinstance(event.get("entity"), dict) else {}
    if event_type == "access.revoked":
        uid = _safe_int(entity.get("id"), 0)
        filt: dict[str, Any] = {"company_id": company_id}
        if uid > 0:
            filt["crm_user_id"] = uid
        store.workspace_sessions.update_many(filt, {"$set": {"revoked_at": _utc_now()}})


def _upsert_case_for_event(event: dict[str, Any], company_id: int) -> str:
    entity = event.get("entity") if isinstance(event.get("entity"), dict) else {}
    entity_type = str(entity.get("type") or "lead")
    entity_id = _safe_int(entity.get("id"), 0)
    entity_version = _safe_int(entity.get("version"), 1)
    event_id = str(event.get("event_id") or "")
    event_type = str(event.get("type") or "entity.updated")
    now = _utc_iso()

    # Do not clutter Cases & PO Checker with plain chats or when company is in Manual mode
    if entity_type.lower() == "message" and event_type.lower() in {"message.received", "document.received"}:
        if not should_auto_ingest_po_event(company_id, event)[0]:
            case_id = f"msg_{entity_id}" if entity_id else f"msg_{event_id}"
            store.case_evidence.insert_one(
                {
                    "evidence_id": f"ev_{secrets.token_hex(6)}",
                    "company_id": company_id,
                    "case_id": case_id,
                    "source_type": "crm_event",
                    "source_ref": event_id,
                    "event_type": event_type,
                    "payload": event,
                    "created_at": now,
                }
            )
            return case_id

    existing_case = None
    if entity_id > 0:
        existing_case = store.business_cases.find_one(
            {"company_id": company_id, "entity_type": entity_type, "entity_id": entity_id}
        )

    if existing_case:
        case_id = str(existing_case["case_id"])
        store.business_cases.update_one(
            {"company_id": company_id, "case_id": case_id},
            {
                "$set": {
                    "last_event_id": event_id,
                    "last_event_type": event_type,
                    "entity_version": entity_version,
                    "updated_at": now,
                }
            },
        )
    else:
        case_id = f"case_{secrets.token_hex(6)}"
        store.business_cases.insert_one(
            {
                "case_id": case_id,
                "company_id": company_id,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "entity_version": entity_version,
                "status": "received",
                "title": f"{entity_type.title()} #{entity_id}" if entity_id else event_type,
                "last_event_id": event_id,
                "last_event_type": event_type,
                "created_at": now,
                "updated_at": now,
            }
        )

    store.case_evidence.insert_one(
        {
            "evidence_id": f"ev_{secrets.token_hex(6)}",
            "company_id": company_id,
            "case_id": case_id,
            "source_type": "crm_event",
            "source_ref": event_id,
            "event_type": event_type,
            "payload": event,
            "created_at": now,
        }
    )
    return case_id


def ingest_crm_event(event: dict[str, Any]) -> dict[str, Any]:
    """
    Durably process a CRM domain event once per (company_id, event_id).
    ACKs `event_receipts` ONLY after case + evidence storage succeeds.
    """
    try:
        company_id = int(event.get("company_id") or 0)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="Event requires numeric company_id.") from exc
    event_id = str(event.get("event_id") or "").strip()
    if company_id <= 0 or not event_id:
        raise HTTPException(status_code=422, detail="Event requires valid company_id and event_id.")

    origin = str(event.get("origin") or "crm").strip().lower()
    causation_id = str(event.get("causation_id") or "").strip()

    existing = store.event_receipts.find_one({"company_id": company_id, "event_id": event_id})
    if existing and existing.get("status") in {"processed", "ignored_loop"}:
        return {
            "accepted": True,
            "deduplicated": True,
            "ignored_loop": existing.get("status") == "ignored_loop",
            "event_id": event_id,
            "case_id": existing.get("case_id"),
        }

    # Loop protection: ignore Wesal-originated echoes or already-handled causation IDs
    if origin == "wesal" or (
        causation_id and store.event_receipts.find_one({"company_id": company_id, "event_id": causation_id})
    ):
        try:
            store.event_receipts.insert_one(
                {
                    "company_id": company_id,
                    "event_id": event_id,
                    "event_type": str(event.get("type") or ""),
                    "origin": origin,
                    "causation_id": causation_id or None,
                    "status": "ignored_loop",
                    "case_id": None,
                    "received_at": _utc_iso(),
                    "acked_at": _utc_iso(),
                }
            )
        except DuplicateKeyError:
            pass
        return {
            "accepted": True,
            "deduplicated": False,
            "ignored_loop": True,
            "event_id": event_id,
            "case_id": None,
        }

    if not existing:
        try:
            store.event_receipts.insert_one(
                {
                    "company_id": company_id,
                    "event_id": event_id,
                    "event_type": str(event.get("type") or ""),
                    "origin": origin,
                    "causation_id": causation_id or None,
                    "status": "processing",
                    "case_id": None,
                    "received_at": _utc_iso(),
                    "acked_at": None,
                }
            )
        except DuplicateKeyError:
            dup = store.event_receipts.find_one({"company_id": company_id, "event_id": event_id})
            return {
                "accepted": True,
                "deduplicated": True,
                "ignored_loop": bool(dup and dup.get("status") == "ignored_loop"),
                "event_id": event_id,
                "case_id": dup.get("case_id") if dup else None,
            }

    # Execute durable state updates BEFORE acknowledging receipt
    _handle_control_event(event, company_id)
    event_type = str(event.get("type") or "").lower()
    entity = event.get("entity") if isinstance(event.get("entity"), dict) else {}
    entity_type = str(entity.get("type") or "").lower()
    entity_id = int(entity.get("id") or 0)
    if event_type in {"quotation.updated", "quotation.cancelled"} and entity_type == "quotation" and entity_id > 0:
        impact = apply_change_impact_for_quote(
            company_id=company_id,
            quote_id=entity_id,
            event_type=event_type,
            changed_fields=list(event.get("changed_fields") or []),
            event_payload=dict(event.get("payload") or {}),
        )
        affected = impact.get("affected_cases") or []
        case_id = str(affected[0]) if affected else _upsert_case_for_event(event, company_id)
    else:
        case_id = _upsert_case_for_event(event, company_id)

    store.event_receipts.update_one(
        {"company_id": company_id, "event_id": event_id},
        {"$set": {"status": "processed", "case_id": case_id, "acked_at": _utc_iso()}},
    )

    return {
        "accepted": True,
        "deduplicated": False,
        "ignored_loop": False,
        "event_id": event_id,
        "case_id": case_id,
    }


async def process_inbound_po_event(
    company_id: int,
    event: dict[str, Any],
    *,
    client: CrmApiClient | None = None,
    preassigned_case_id: str | None = None,
) -> dict[str, Any]:
    """
    Automatically download an inbound WhatsApp PO PDF (when attached) and compare the
    PO/message against live CRM quotations in Cases & PO Checker.
    """
    from app.services.case_orchestrator import ingest_and_analyze_case

    cid = int(company_id or 0)
    if cid <= 0:
        return {"processed": False, "skipped": True, "reason": "invalid_company"}
    allow_auto, skip_reason = should_auto_ingest_po_event(cid, event)
    if not allow_auto:
        return {"processed": False, "skipped": True, "reason": skip_reason}

    payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
    channel = str(payload.get("channel") or event.get("origin") or "whatsapp").strip().lower()
    if channel not in {"whatsapp", "gmail", "email"}:
        channel = "whatsapp"
    if channel == "email":
        channel = "gmail"

    msg_id = str(payload.get("message_id") or event.get("event_id") or "").strip()
    if msg_id:
        existing = store.business_cases.find_one({"company_id": cid, "source_message_id": msg_id})
        if existing and existing.get("status") not in {"received", "processing", ""}:
            return {"processed": False, "deduplicated": True, "case_id": existing.get("case_id")}

    eff_client = client
    if eff_client is None:
        tok = await mint_service_crm_token(cid)
        if tok:
            eff_client = CrmApiClient(crm_token=tok, company_id=cid)
        else:
            eff_client = _bridge_client(cid)

    if eff_client is None:
        logger.warning("Auto PO skipped for company %s: could not obtain CRM API token.", cid)
        return {"processed": False, "error": "missing_crm_token"}

    sender_name = str(payload.get("sender_name") or "").strip()
    sender_handle = str(payload.get("sender_handle") or "").strip()
    body = str(payload.get("body") or "").strip()
    caption = str(payload.get("caption") or "").strip()
    filename = str(payload.get("filename") or "").strip()
    mime_type = str(payload.get("mime_type") or "").strip().lower()
    media_id = str(payload.get("media_id") or "").strip()
    has_doc = bool(payload.get("has_document") or media_id or str(event.get("type") or "").lower() == "document.received")

    eff_text = caption or body
    pdf_bytes: bytes | None = None
    ingestion_error = ""

    is_pdf = ("pdf" in mime_type) or filename.lower().endswith(".pdf")
    if has_doc and media_id:
        if is_pdf:
            try:
                pdf_bytes = await eff_client.download_whatsapp_media(media_id)
                if not pdf_bytes.lstrip().startswith(b"%PDF"):
                    pdf_bytes = None
                    ingestion_error = (
                        f"Customer sent '{filename or 'attachment'}' on WhatsApp, but it is not a valid PDF document. "
                        "Please inspect the file and re-upload a valid Customer PO PDF."
                    )
            except CrmClientError as exc:
                ingestion_error = (
                    f"Customer sent PO PDF '{filename or 'document.pdf'}' on WhatsApp, but auto-download failed ({exc.detail}). "
                    "Please upload the PDF manually in Cases & PO Checker."
                )
            except Exception as exc:
                logger.warning("Unexpected error downloading WhatsApp PO PDF (%s): %s", media_id, exc)
                ingestion_error = (
                    f"Customer sent PO PDF '{filename or 'document.pdf'}' on WhatsApp, could not auto-download right now. "
                    "Please upload manually."
                )
        else:
            ingestion_error = (
                f"Customer sent a non-PDF file '{filename or 'attachment'}' ({mime_type or 'unknown type'}) on WhatsApp. "
                "Please convert or upload it as a PDF to auto-compare with CRM Quotations."
            )
    elif has_doc and not media_id:
        ingestion_error = (
            f"Customer sent document '{filename or 'attachment'}' on WhatsApp without downloadable media ID. "
            "Please upload the PO PDF manually to verify."
        )

    detail = await ingest_and_analyze_case(
        company_id=cid,
        crm_user_id=0,
        client=eff_client,
        text=eff_text,
        pdf_bytes=pdf_bytes,
        filename=filename or ("whatsapp_po.pdf" if pdf_bytes else ""),
        channel=channel,
        sender_name=sender_name,
        sender_handle=sender_handle,
        existing_case_id=preassigned_case_id,
        source_message_id=msg_id,
        auto_ingested=True,
        ingestion_error=ingestion_error,
    )
    case_obj = detail.get("case") if isinstance(detail, dict) else {}
    return {
        "processed": True,
        "case_id": case_obj.get("case_id") if isinstance(case_obj, dict) else preassigned_case_id,
        "status": case_obj.get("status") if isinstance(case_obj, dict) else "",
    }
