"""Day 4 Phase 1 Orchestrator combining J-101 (Linking), J-102 (Extraction/Comparison), and J-103 (Readiness)."""

from __future__ import annotations

import base64
import binascii
import re
import secrets
from datetime import UTC, datetime
from typing import Any

from app.connectors.crm_client import CrmApiClient, CrmClientError
from app.core.db import store
from app.services.case_linker import classify_request_type, link_event_to_candidates
from app.services.change_impact import build_quotation_snapshot, diff_quotation_relied_fields
from app.services.doc_comparator import compare_document_with_quotation
from app.services.doc_extractor import ExtractedPoDocument, extract_from_pdf_bytes, extract_from_text
from app.services.readiness_engine import assess_case_readiness


def _utc_iso() -> str:
    return datetime.now(UTC).isoformat()


async def _fetch_linked_quotation(client: CrmApiClient, linked: dict[str, Any] | None) -> dict[str, Any] | None:
    if not linked:
        return None
    if linked.get("entity_type") == "quotation" and linked.get("entity_id"):
        try:
            res = await client.get_quotation(int(linked["entity_id"]))
            data = res.get("data")
            return dict(data) if isinstance(data, dict) else None
        except CrmClientError:
            return None
    return None


async def ingest_and_analyze_case(
    *,
    company_id: int,
    crm_user_id: int,
    client: CrmApiClient,
    text: str = "",
    pdf_bytes: bytes | None = None,
    filename: str = "",
    channel: str = "manual",
    sender_name: str = "",
    sender_handle: str = "",
    explicit_quote_id: int | None = None,
    existing_case_id: str | None = None,
    source_message_id: str = "",
    auto_ingested: bool = False,
    ingestion_error: str = "",
) -> dict[str, Any]:
    """
    Create or update a dedicated company-scoped Business Case from an inbound message or PO PDF,
    link CRM candidates cleanly, compare line items with Decimal precision, and compute readiness.
    Makes zero automatic CRM writes.
    """
    cid = int(company_id)
    has_pdf = bool(pdf_bytes)
    extracted = extract_from_pdf_bytes(pdf_bytes) if has_pdf else extract_from_text(text)
    if ingestion_error.strip():
        extracted.readable = False
        extracted.review_reason = ingestion_error.strip()

    combined_text = "\n".join(part for part in [text.strip(), "\n".join(extracted.raw_lines_preview)] if part)
    if has_pdf and extracted.readable:
        # Use parsed text cleanly alongside user note for request classification & ref signals
        parse_text = "\n".join(
            [
                text.strip(),
                extracted.po_number,
                extracted.quote_reference,
                extracted.customer_name,
                extracted.payment_terms,
                " ".join(extracted.raw_lines_preview),
            ]
        )
    else:
        parse_text = combined_text

    request_type, is_supplier_po = classify_request_type(parse_text, has_pdf=(has_pdf or bool(ingestion_error.strip())))
    eff_sender_name = sender_name.strip() or extracted.customer_name
    linking = await link_event_to_candidates(
        client=client,
        text=parse_text,
        sender_name=eff_sender_name,
        sender_handle=sender_handle,
        explicit_quote_id=explicit_quote_id,
    )

    quotation = await _fetch_linked_quotation(client, linking.get("linked"))
    case_id = (existing_case_id or "").strip() or f"case_{secrets.token_hex(6)}"
    now = _utc_iso()

    findings = compare_document_with_quotation(
        company_id=cid,
        case_id=case_id,
        extracted=extracted,
        quotation=quotation,
    )

    readiness_info = assess_case_readiness(
        company_id=cid,
        request_type=request_type,
        is_supplier_po=is_supplier_po,
        readable=extracted.readable,
        review_reason=extracted.review_reason,
        linking=linking,
        findings=findings,
        quotation=quotation,
    )

    linked = linking.get("linked")
    case_title = (
        f"PO {extracted.po_number}" if extracted.po_number else f"{request_type.replace('_', ' ').title()}"
    ) + (f" · {linked['ref_code']}" if linked and linked.get("ref_code") else "")
    if filename:
        case_title = f"{case_title} ({filename})"

    case_doc = {
        "case_id": case_id,
        "company_id": cid,
        "created_by_user_id": int(crm_user_id),
        "channel": (channel or "manual").strip().lower(),
        "sender_name": eff_sender_name,
        "sender_handle": sender_handle.strip(),
        "request_type": request_type,
        "is_supplier_po": is_supplier_po,
        "title": case_title.strip(" ·"),
        "filename": filename,
        "entity_type": linked["entity_type"] if linked else "unlinked",
        "entity_id": int(linked["entity_id"]) if linked else 0,
        "quote_id": int(quotation["id"]) if isinstance(quotation, dict) and quotation.get("id") else 0,
        "quote_number": str(quotation.get("quote_number") or "") if isinstance(quotation, dict) else "",
        "quotation_snapshot": build_quotation_snapshot(quotation),
        "entity_version": int(linked.get("record_version") or 1) if linked else 1,
        "wait_started_at": now,
        "linked_candidate": linked,
        "candidates": linking.get("candidates") or [],
        "ambiguous": bool(linking.get("ambiguous")),
        "needs_review_reason": linking.get("needs_review_reason") or "",
        "extracted_doc": extracted.model_dump(),
        "finding_overrides": {},
        "status": readiness_info["readiness"],
        "readiness": readiness_info,
        "raw_text": text[:6000],
        "source_message_id": str(source_message_id or ""),
        "auto_ingested": bool(auto_ingested),
        "created_at": now,
        "updated_at": now,
    }
    store.business_cases.update_one(
        {"company_id": cid, "case_id": case_id},
        {"$set": case_doc},
        upsert=True,
    )

    if pdf_bytes:
        store.case_documents.update_one(
            {"company_id": cid, "case_id": case_id},
            {
                "$set": {
                    "company_id": cid,
                    "case_id": case_id,
                    "filename": filename or f"{case_id}.pdf",
                    "content_type": "application/pdf",
                    "size_bytes": len(pdf_bytes),
                    "content_b64": base64.b64encode(pdf_bytes).decode("ascii"),
                    "created_at": now,
                }
            },
            upsert=True,
        )

    # Save immutable source evidence rows
    store.case_evidence.insert_one(
        {
            "evidence_id": f"ev_{secrets.token_hex(6)}",
            "company_id": cid,
            "case_id": case_id,
            "source_type": "pdf_upload" if has_pdf else f"{channel}_message",
            "filename": filename or None,
            "extracted": extracted.model_dump(),
            "linking_signals": linking.get("signals") or {},
            "candidates": linking.get("candidates") or [],
            "created_at": now,
        }
    )

    return _hydrate_case_detail(cid, case_id)


def _hydrate_case_detail(company_id: int, case_id: str) -> dict[str, Any]:
    cid = int(company_id)
    case_doc = store.business_cases.find_one({"company_id": cid, "case_id": case_id}) or {}
    findings = list(store.case_findings.find({"company_id": cid, "case_id": case_id}))
    evidence = list(store.case_evidence.find({"company_id": cid, "case_id": case_id}))
    doc_meta = store.case_documents.find_one({"company_id": cid, "case_id": case_id})
    clean_case = {k: v for k, v in case_doc.items() if k != "_id"}
    if clean_case:
        clean_case["has_document"] = bool(doc_meta and doc_meta.get("content_b64"))
        if doc_meta:
            clean_case["document_filename"] = str(doc_meta.get("filename") or f"{case_id}.pdf")
            clean_case["document_size_bytes"] = int(doc_meta.get("size_bytes") or 0)
    return {
        "case": clean_case,
        "findings": [{k: v for k, v in f.items() if k != "_id"} for f in findings],
        "evidence": [{k: v for k, v in e.items() if k != "_id"} for e in evidence],
    }


async def select_case_candidate(
    *,
    company_id: int,
    case_id: str,
    client: CrmApiClient,
    entity_type: str,
    entity_id: int,
) -> dict[str, Any] | None:
    """Resolve an ambiguous link by reviewer selection and recompute comparison + readiness."""
    cid = int(company_id)
    case_doc = store.business_cases.find_one({"company_id": cid, "case_id": case_id})
    if not case_doc:
        return None

    chosen: dict[str, Any] | None = None
    for cand in case_doc.get("candidates") or []:
        if cand.get("entity_type") == entity_type and int(cand.get("entity_id") or 0) == int(entity_id):
            chosen = dict(cand)
            break

    quotation: dict[str, Any] | None = None
    crm_err: CrmClientError | None = None
    if entity_type == "quotation":
        try:
            q = (await client.get_quotation(int(entity_id))).get("data")
            if isinstance(q, dict):
                quotation = q
                chosen = {
                    "entity_type": "quotation",
                    "entity_id": int(q["id"]),
                    "ref_code": q.get("quote_number") or f"QT-{q['id']}",
                    "customer_name": q.get("customer_name") or "",
                    "customer_company": q.get("customer_company") or "",
                    "status": q.get("status") or "",
                    "record_version": int(q.get("record_version") or 1),
                    "match_type": "manual_selection",
                    "score": 100,
                    "reasons": ["Selected manually by reviewer"],
                }
        except CrmClientError as exc:
            crm_err = exc
    elif entity_type == "lead":
        try:
            ld = (await client.get_lead(int(entity_id))).get("data")
            if isinstance(ld, dict):
                chosen = {
                    "entity_type": "lead",
                    "entity_id": int(ld["id"]),
                    "ref_code": ld.get("lead_code") or f"LD-{ld['id']}",
                    "customer_name": ld.get("name") or "",
                    "customer_company": ld.get("company") or "",
                    "status": ld.get("status") or "",
                    "record_version": int(ld.get("record_version") or 1),
                    "match_type": "manual_selection",
                    "score": 100,
                    "reasons": ["Selected manually by reviewer"],
                }
        except CrmClientError as exc:
            crm_err = exc

    if not chosen:
        if crm_err is not None:
            raise crm_err
        return None

    extracted = ExtractedPoDocument.model_validate(case_doc.get("extracted_doc") or {})
    overrides = dict(case_doc.get("finding_overrides") or {})
    findings = compare_document_with_quotation(
        company_id=cid,
        case_id=case_id,
        extracted=extracted,
        quotation=quotation,
        existing_overrides=overrides,
    )
    linking_snapshot = {"linked": chosen, "ambiguous": False, "needs_review_reason": ""}
    readiness_info = assess_case_readiness(
        company_id=cid,
        request_type=str(case_doc.get("request_type") or "enquiry"),
        is_supplier_po=bool(case_doc.get("is_supplier_po")),
        readable=extracted.readable,
        review_reason=extracted.review_reason,
        linking=linking_snapshot,
        findings=findings,
        quotation=quotation,
    )

    store.business_cases.update_one(
        {"company_id": cid, "case_id": case_id},
        {
            "$set": {
                "entity_type": chosen["entity_type"],
                "entity_id": int(chosen["entity_id"]),
                "quote_id": (
                    int(quotation["id"])
                    if isinstance(quotation, dict) and quotation.get("id")
                    else int(case_doc.get("quote_id") or 0)
                ),
                "quote_number": (
                    str(quotation.get("quote_number") or "")
                    if isinstance(quotation, dict)
                    else str(case_doc.get("quote_number") or "")
                ),
                "quotation_snapshot": build_quotation_snapshot(quotation) or case_doc.get("quotation_snapshot"),
                "entity_version": int(chosen.get("record_version") or 1),
                "linked_candidate": chosen,
                "ambiguous": False,
                "needs_review_reason": "",
                "status": readiness_info["readiness"],
                "readiness": readiness_info,
                "updated_at": _utc_iso(),
            }
        },
    )
    return _hydrate_case_detail(cid, case_id)


async def override_case_finding(
    *,
    company_id: int,
    case_id: str,
    finding_id: str,
    corrected_value: str,
    client: CrmApiClient,
) -> dict[str, Any] | None:
    """Apply a human reviewer edit while keeping original evidence intact, then recompute readiness."""
    cid = int(company_id)
    case_doc = store.business_cases.find_one({"company_id": cid, "case_id": case_id})
    if not case_doc:
        return None
    fnd = store.case_findings.find_one({"company_id": cid, "case_id": case_id, "finding_id": finding_id})
    if not fnd:
        return None

    overrides = dict(case_doc.get("finding_overrides") or {})
    overrides[str(fnd["field"])] = corrected_value.strip()

    extracted_raw = dict(case_doc.get("extracted_doc") or {})
    if not extracted_raw.get("readable", True):
        # Reviewer supplied manual fields for an unreadable scanned PDF
        extracted_raw["readable"] = True
        extracted_raw["needs_review"] = False
    extracted = ExtractedPoDocument.model_validate(extracted_raw)

    linked = case_doc.get("linked_candidate")
    quotation = await _fetch_linked_quotation(client, linked)
    findings = compare_document_with_quotation(
        company_id=cid,
        case_id=case_id,
        extracted=extracted,
        quotation=quotation,
        existing_overrides=overrides,
    )
    linking_snapshot = {
        "linked": linked,
        "ambiguous": bool(case_doc.get("ambiguous")),
        "needs_review_reason": str(case_doc.get("needs_review_reason") or ""),
    }
    readiness_info = assess_case_readiness(
        company_id=cid,
        request_type=str(case_doc.get("request_type") or "enquiry"),
        is_supplier_po=bool(case_doc.get("is_supplier_po")),
        readable=extracted.readable,
        review_reason=extracted.review_reason,
        linking=linking_snapshot,
        findings=findings,
        quotation=quotation,
    )

    store.business_cases.update_one(
        {"company_id": cid, "case_id": case_id},
        {
            "$set": {
                "finding_overrides": overrides,
                "extracted_doc": extracted.model_dump(),
                "status": readiness_info["readiness"],
                "readiness": readiness_info,
                "updated_at": _utc_iso(),
            }
        },
    )
    return _hydrate_case_detail(cid, case_id)


async def recheck_case(*, company_id: int, case_id: str, client: CrmApiClient) -> dict[str, Any] | None:
    """Re-fetch latest CRM Quotation and recompute comparison + readiness cleanly."""
    cid = int(company_id)
    case_doc = store.business_cases.find_one({"company_id": cid, "case_id": case_id})
    if not case_doc:
        return None
    extracted = ExtractedPoDocument.model_validate(case_doc.get("extracted_doc") or {})
    overrides = dict(case_doc.get("finding_overrides") or {})
    linked = case_doc.get("linked_candidate")
    quotation = await _fetch_linked_quotation(client, linked)
    findings = compare_document_with_quotation(
        company_id=cid,
        case_id=case_id,
        extracted=extracted,
        quotation=quotation,
        existing_overrides=overrides,
    )
    linking_snapshot = {
        "linked": linked,
        "ambiguous": bool(case_doc.get("ambiguous")),
        "needs_review_reason": str(case_doc.get("needs_review_reason") or ""),
    }
    readiness_info = assess_case_readiness(
        company_id=cid,
        request_type=str(case_doc.get("request_type") or "enquiry"),
        is_supplier_po=bool(case_doc.get("is_supplier_po")),
        readable=extracted.readable,
        review_reason=extracted.review_reason,
        linking=linking_snapshot,
        findings=findings,
        quotation=quotation,
    )
    fresh_snap = build_quotation_snapshot(quotation)
    diff = diff_quotation_relied_fields(case_doc.get("quotation_snapshot"), quotation)
    patch: dict[str, Any] = {
        "status": readiness_info["readiness"],
        "readiness": readiness_info,
        "updated_at": _utc_iso(),
    }
    if fresh_snap:
        patch["quotation_snapshot"] = fresh_snap
        patch["quote_id"] = int(fresh_snap.get("id") or 0)
        patch["quote_number"] = str(fresh_snap.get("quote_number") or "")
        patch["entity_version"] = int(fresh_snap.get("record_version") or case_doc.get("entity_version") or 1)
    if diff.get("material"):
        patch["change_impact"] = {
            "detected_at": _utc_iso(),
            "event_type": "recheck_diff",
            "cancelled": diff["cancelled"],
            "what_changed": diff["what_changed"],
            "what_needs_review": diff["what_needs_review"],
            "issued_records_protected": bool(case_doc.get("pi_id") or case_doc.get("order_id")),
            "resolved": False,
        }
    elif case_doc.get("change_impact"):
        ci = dict(case_doc["change_impact"])
        ci["resolved"] = True
        patch["change_impact"] = ci
        if case_doc.get("workflow_stage") == "paused_change_impact":
            patch["workflow_stage"] = ""
    store.business_cases.update_one({"company_id": cid, "case_id": case_id}, {"$set": patch})
    return _hydrate_case_detail(cid, case_id)


def get_case_document(company_id: int, case_id: str) -> dict[str, Any] | None:
    """Return company-scoped raw PDF document bytes and sanitized metadata for side-by-side preview."""
    cid = int(company_id)
    case_doc = store.business_cases.find_one({"company_id": cid, "case_id": case_id})
    if not case_doc:
        return None
    doc = store.case_documents.find_one({"company_id": cid, "case_id": case_id})
    if not doc or not doc.get("content_b64"):
        return {"case_exists": True, "missing_file": True}
    try:
        raw = base64.b64decode(str(doc["content_b64"]), validate=True)
    except (binascii.Error, ValueError):
        return {"case_exists": True, "missing_file": True}
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", str(doc.get("filename") or f"{case_id}.pdf")) or f"{case_id}.pdf"
    return {
        "case_exists": True,
        "missing_file": False,
        "filename": safe_name,
        "content_type": str(doc.get("content_type") or "application/pdf"),
        "content": raw,
    }


def draft_mismatch_clarification(
    *,
    company_id: int,
    case_id: str,
    language: str = "english",
    actor_name: str = "",
    company_name: str = "",
) -> dict[str, Any] | None:
    """Draft a polite customer reply listing exact PO vs CRM Quotation differences (never alters numbers)."""
    cid = int(company_id)
    case_doc = store.business_cases.find_one({"company_id": cid, "case_id": case_id})
    if not case_doc:
        return None

    findings = list(store.case_findings.find({"company_id": cid, "case_id": case_id}))
    issues: list[dict[str, str]] = []
    for f in findings:
        st = str(f.get("status") or "").lower()
        if st in {"different", "missing", "uncertain"}:
            field_lbl = str(f.get("label") or f.get("field") or "Item detail").strip()
            expected = str(f.get("expected") or "as quoted").strip()
            actual = str(f.get("actual") or "Missing in PO").strip()
            issues.append(
                {
                    "label": field_lbl,
                    "expected": expected,
                    "actual": actual,
                    "status": st,
                }
            )

    ext = case_doc.get("extracted_doc") or {}
    cust_raw = str(case_doc.get("sender_name") or ext.get("customer_name") or "Customer").strip()
    first_name = cust_raw.split()[0] if cust_raw else "Sir/Madam"
    quote_no = str(
        case_doc.get("quote_number")
        or (case_doc.get("linked_candidate") or {}).get("ref_code")
        or ext.get("quote_reference")
        or ""
    ).strip()
    po_no = str(ext.get("po_number") or "").strip()
    ref_phrase = " & ".join(
        p for p in ([f"PO {po_no}" if po_no else "", f"Quotation {quote_no}" if quote_no else ""]) if p
    ) or str(case_doc.get("title") or case_id)

    diff_lines: list[str] = []
    for row in issues[:6]:
        if row["status"] == "missing":
            diff_lines.append(f"- {row['label']}: missing in PO (Quotation shows {row['expected']})")
        else:
            diff_lines.append(f"- {row['label']}: PO shows {row['actual']} vs Quotation {row['expected']}")

    lang = (language or "english").strip().lower()
    sign_org = (company_name or "").strip()
    sign_user = (actor_name or "").strip()
    if lang in {"hinglish", "friendly_hinglish"}:
        signoff = f"Dhanyavaad,\n{sign_user or 'Sales Team'}" + (f"\n{sign_org}" if sign_org else "")
        if diff_lines:
            draft = (
                f"Namaste {first_name} ji,\n\n"
                f"Aapke {ref_phrase} ke liye shukriya. Order process karne se pehle humne quotation se match kiya "
                "aur kuch chhoti details confirm karni hain:\n"
                + "\n".join(diff_lines)
                + "\n\nKripya confirm kar dein ki kya hum Quotation ke hisaab se aage badhein ya revised PO bhejenge.\n\n"
                + signoff
            )
        else:
            draft = (
                f"Namaste {first_name} ji,\n\n"
                f"Aapke {ref_phrase} ke liye dhanyavaad. Order aage process karne ke liye kripya confirmation share karein.\n\n"
                + signoff
            )
    elif lang == "short_whatsapp":
        sign = f"— {sign_user}" + (f" ({sign_org})" if sign_org else "") if (sign_user or sign_org) else ""
        if diff_lines:
            draft = (
                f"Hi {first_name}, thanks for {ref_phrase}. Quick check before processing:\n"
                + "\n".join(diff_lines)
                + f"\nPlease confirm so we can issue the PI. {sign}".strip()
            )
        else:
            draft = f"Hi {first_name}, thanks for {ref_phrase}. Please confirm final details so we can proceed. {sign}".strip()
    else:
        signoff = f"Best regards,\n{sign_user or 'Sales Team'}" + (f"\n{sign_org}" if sign_org else "")
        if diff_lines:
            draft = (
                f"Dear {first_name},\n\n"
                f"Thank you for sharing {ref_phrase}. Before we process your Proforma Invoice and Sales Order, "
                "please confirm the following difference(s) against our CRM quotation:\n"
                + "\n".join(diff_lines)
                + "\n\nKindly confirm how you would like us to proceed.\n\n"
                + signoff
            )
        else:
            draft = (
                f"Dear {first_name},\n\n"
                f"Thank you for {ref_phrase}. Could you please confirm the order details so we can proceed smoothly?\n\n"
                + signoff
            )

    ch = str(case_doc.get("channel") or "").lower()
    default_channel = "email" if ("gmail" in ch or "email" in ch) else "whatsapp"
    return {
        "case_id": case_id,
        "language": lang,
        "channel": default_channel,
        "recipient": str(case_doc.get("sender_handle") or ""),
        "subject": f"Clarification needed on {ref_phrase}",
        "draft": draft.strip(),
        "mismatch_count": len(issues),
        "mismatches": issues,
        "staged": False,
    }
