"""J-101 Event-to-Case Linking Engine with strict anti-auto-link & tenant guardrails."""

from __future__ import annotations

import re
from typing import Any

from app.connectors.crm_client import CrmApiClient, CrmClientError

QUOTE_REF_RE = re.compile(r"\b(QT-\d{2,}(?:-\d+)?)\b", re.IGNORECASE)
QUOTE_LABEL_RE = re.compile(
    r"(?:quote(?:\s*reference|\s*ref|\s*no\.?|\s*#)?|quotation(?:\s*no\.?|\s*ref|\s*#)?)\s*[:#-]\s*([A-Z0-9][A-Z0-9\-/]{1,28})",
    re.IGNORECASE,
)
PI_REF_RE = re.compile(r"\b(PI-\d{2,}(?:-\d+)?)\b", re.IGNORECASE)
ORDER_REF_RE = re.compile(r"\b(ORD-\d{2,}(?:-\d+)?)\b", re.IGNORECASE)
LEAD_REF_RE = re.compile(r"\b(LD-\d{2,}(?:-\d+)?)\b", re.IGNORECASE)
PHONE_DIGITS_RE = re.compile(r"(?<!\d)(?:\+?\d[\d\s\-()]{8,16}\d)(?!\d)")
EMAIL_RE = re.compile(r"\b([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})\b")


def classify_request_type(text: str, *, has_pdf: bool = False) -> tuple[str, bool]:
    """
    Classify inbound business text cleanly into Day 4 request types.
    Also detects Supplier/Vendor Purchase Orders so they are never confused with sales-side Customer POs.
    Returns (request_type, is_supplier_po_flag).
    """
    low = (text or "").lower()
    is_supplier = any(
        kw in low
        for kw in (
            "supplier po",
            "vendor po",
            "purchase order to vendor",
            "purchase order to supplier",
            "supplier purchase order",
        )
    )
    if any(
        kw in low for kw in ("cancel order", "change order", "amend po", "revise po", "modify quantity", "order change")
    ):
        return "order_change", is_supplier
    if any(kw in low for kw in ("clarify", "clarification", "gst mismatch", "wrong price", "resend quote")):
        return "document_clarification", is_supplier
    if has_pdf or any(
        kw in low for kw in ("purchase order", "customer po", "po no", "p.o.", "po-", "process po", "attached po")
    ):
        return "customer_po", is_supplier
    return "enquiry", is_supplier


def extract_reference_signals(text: str, sender_handle: str = "") -> dict[str, Any]:
    """Deterministically pull quote/PI/order/lead refs and normalized phone/email signals."""
    combined = f"{text or ''} {sender_handle or ''}"
    found_quotes = {m.upper() for m in QUOTE_REF_RE.findall(text or "")}
    for m in QUOTE_LABEL_RE.findall(text or ""):
        cleaned = m.strip().upper()
        if cleaned and cleaned not in {"NONE", "NA", "N/A"}:
            found_quotes.add(cleaned)
    quotes = sorted(found_quotes)
    pis = sorted({m.upper() for m in PI_REF_RE.findall(text or "")})
    orders = sorted({m.upper() for m in ORDER_REF_RE.findall(text or "")})
    leads = sorted({m.upper() for m in LEAD_REF_RE.findall(text or "")})
    emails = sorted({m.lower() for m in EMAIL_RE.findall(combined)})

    phones: list[str] = []
    handle_tail = _normalize_phone_tail(sender_handle)
    if handle_tail:
        phones.append(handle_tail)
    for raw_span in PHONE_DIGITS_RE.findall(combined):
        tail = _normalize_phone_tail(raw_span)
        if tail and tail not in phones:
            phones.append(tail)

    return {
        "quote_refs": quotes,
        "pi_refs": pis,
        "order_refs": orders,
        "lead_refs": leads,
        "emails": emails,
        "phones": phones,
    }


def _normalize_handle(value: str) -> str:
    return re.sub(r"[^a-z0-9@.]", "", (value or "").strip().lower())


def _normalize_phone_tail(value: str) -> str:
    digits = re.sub(r"\D", "", value or "")
    return digits[-10:] if len(digits) >= 10 else digits


def _sender_matches_record(sender_email: str, sender_phone: str, rec_email: str, rec_phone: str) -> bool:
    if sender_email and rec_email and _normalize_handle(sender_email) == _normalize_handle(rec_email):
        return True
    if sender_phone and rec_phone:
        sp = _normalize_phone_tail(sender_phone)
        rp = _normalize_phone_tail(rec_phone)
        if sp and rp and sp == rp:
            return True
    return False


async def link_event_to_candidates(
    *,
    client: CrmApiClient,
    text: str,
    sender_name: str = "",
    sender_handle: str = "",
    explicit_quote_id: int | None = None,
) -> dict[str, Any]:
    """
    Search same-company CRM records across leads, quotations, PIs, and orders.
    Enforces strict linking rules:
      - Never auto-links on customer name alone.
      - Conflicting quote ref vs sender identity triggers manual review.
      - Multiple plausible candidates surface ranked choices for human selection.
    """
    signals = extract_reference_signals(text, sender_handle)
    sender_email = (
        sender_handle.strip().lower()
        if "@" in (sender_handle or "")
        else (signals["emails"][0] if signals["emails"] else "")
    )
    sender_phone = _normalize_phone_tail(sender_handle) or (
        signals["phones"][0] if signals["phones"] else ""
    )

    candidates: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, int]] = set()
    conflict_reasons: list[str] = []

    def add_candidate(item: dict[str, Any]) -> None:
        key = (str(item["entity_type"]), int(item["entity_id"]))
        if key in seen_keys:
            return
        seen_keys.add(key)
        candidates.append(item)

    # Direct explicit quotation override (still verified cleanly via company-scoped CRM endpoint)
    if explicit_quote_id and int(explicit_quote_id) > 0:
        try:
            q_res = await client.get_quotation(int(explicit_quote_id))
            q = q_res.get("data") or {}
            if q.get("id"):
                add_candidate(
                    {
                        "entity_type": "quotation",
                        "entity_id": int(q["id"]),
                        "ref_code": q.get("quote_number") or f"QT-{q['id']}",
                        "customer_name": q.get("customer_name") or "",
                        "customer_company": q.get("customer_company") or "",
                        "customer_email": q.get("customer_email") or "",
                        "customer_mobile": q.get("customer_mobile") or "",
                        "lead_id": q.get("lead_id"),
                        "status": q.get("status") or "Pending",
                        "record_version": int(q.get("record_version") or 1),
                        "match_type": "explicit_selection",
                        "score": 100,
                        "reasons": ["Selected directly by reviewer"],
                    }
                )
        except CrmClientError:
            pass

    # Signal 1: Exact commercial references (Quote -> PI -> Order -> Lead)
    for ref in signals["quote_refs"]:
        try:
            res = await client.search_entities(ref, types=["quotations"], limit=8)
            for q in ((res.get("data") or {}).get("results") or {}).get("quotations") or []:
                reasons = [f"Exact quotation reference match ({ref})"]
                full_q = q
                if not q.get("customer_email") and not q.get("customer_mobile"):
                    try:
                        full_q = (await client.get_quotation(int(q["id"]))).get("data") or q
                    except CrmClientError:
                        full_q = q
                has_sender_handle = bool(sender_email or sender_phone)
                rec_has_handle = bool(full_q.get("customer_email") or full_q.get("customer_mobile"))
                sender_match = _sender_matches_record(
                    sender_email,
                    sender_phone,
                    str(full_q.get("customer_email") or ""),
                    str(full_q.get("customer_mobile") or ""),
                )
                match_type = "exact_ref"
                score = 95
                if has_sender_handle and rec_has_handle and not sender_match:
                    match_type = "sender_ref_conflict"
                    score = 55
                    reason_txt = (
                        f"Sender ({sender_email or sender_phone}) does not match CRM customer on "
                        f"{full_q.get('quote_number') or ref}"
                    )
                    conflict_reasons.append(reason_txt)
                    reasons.append(reason_txt)
                elif sender_match:
                    reasons.append("Sender email/phone matches CRM customer on quotation")
                    score = 100
                add_candidate(
                    {
                        "entity_type": "quotation",
                        "entity_id": int(full_q["id"]),
                        "ref_code": full_q.get("quote_number") or ref,
                        "customer_name": full_q.get("customer_name") or "",
                        "customer_company": full_q.get("customer_company") or "",
                        "customer_email": full_q.get("customer_email") or "",
                        "customer_mobile": full_q.get("customer_mobile") or "",
                        "lead_id": full_q.get("lead_id"),
                        "status": full_q.get("status") or "Pending",
                        "record_version": int(full_q.get("record_version") or 1),
                        "match_type": match_type,
                        "score": score,
                        "reasons": reasons,
                    }
                )
        except CrmClientError:
            pass

    for ref in signals["pi_refs"]:
        try:
            res = await client.search_entities(ref, types=["proformainvoice"], limit=5)
            for pi in ((res.get("data") or {}).get("results") or {}).get("proformainvoice") or []:
                add_candidate(
                    {
                        "entity_type": "proformainvoice",
                        "entity_id": int(pi["id"]),
                        "ref_code": pi.get("pi_number") or ref,
                        "customer_name": pi.get("customer_name") or "",
                        "customer_company": pi.get("customer_company") or "",
                        "lead_id": pi.get("lead_id"),
                        "status": pi.get("status") or "",
                        "record_version": int(pi.get("record_version") or 1),
                        "match_type": "exact_ref",
                        "score": 90,
                        "reasons": [f"Exact PI reference match ({ref})"],
                    }
                )
        except CrmClientError:
            pass

    for ref in signals["order_refs"]:
        try:
            res = await client.search_entities(ref, types=["orders"], limit=5)
            for ord_row in ((res.get("data") or {}).get("results") or {}).get("orders") or []:
                add_candidate(
                    {
                        "entity_type": "order",
                        "entity_id": int(ord_row["id"]),
                        "ref_code": ord_row.get("order_number") or ref,
                        "customer_name": ord_row.get("customer_name") or "",
                        "customer_company": ord_row.get("customer_company") or "",
                        "status": ord_row.get("delivery_status") or "",
                        "record_version": int(ord_row.get("record_version") or 1),
                        "match_type": "exact_ref",
                        "score": 88,
                        "reasons": [f"Exact Order reference match ({ref})"],
                    }
                )
        except CrmClientError:
            pass

    # Signal 2: Phone or email handle match when no unambiguous exact ref resolved
    for handle_q in [h for h in (sender_email, sender_phone) if h]:
        try:
            res = await client.search_entities(handle_q, types=["leads", "quotations"], limit=8)
            grouped = (res.get("data") or {}).get("results") or {}
            for ld in grouped.get("leads") or []:
                if _sender_matches_record(
                    sender_email, sender_phone, str(ld.get("email") or ""), str(ld.get("mobile") or "")
                ):
                    add_candidate(
                        {
                            "entity_type": "lead",
                            "entity_id": int(ld["id"]),
                            "ref_code": ld.get("lead_code") or f"LD-{ld['id']}",
                            "customer_name": ld.get("name") or "",
                            "customer_company": ld.get("company") or "",
                            "customer_email": ld.get("email") or "",
                            "customer_mobile": ld.get("mobile") or "",
                            "lead_id": int(ld["id"]),
                            "status": ld.get("status") or "",
                            "record_version": int(ld.get("record_version") or 1),
                            "match_type": "contact_handle",
                            "score": 78,
                            "reasons": [f"Sender handle ({handle_q}) matches CRM lead contact"],
                        }
                    )
        except CrmClientError:
            pass

    # Signal 3: Name-only search (NEVER auto-linked; surfaces ranked candidates cleanly)
    cleaned_name = (sender_name or "").strip()
    if cleaned_name and not candidates:
        try:
            res = await client.search_entities(cleaned_name, types=["leads", "quotations"], limit=8)
            grouped = (res.get("data") or {}).get("results") or {}
            for q in grouped.get("quotations") or []:
                add_candidate(
                    {
                        "entity_type": "quotation",
                        "entity_id": int(q["id"]),
                        "ref_code": q.get("quote_number") or f"QT-{q['id']}",
                        "customer_name": q.get("customer_name") or "",
                        "customer_company": q.get("customer_company") or "",
                        "lead_id": q.get("lead_id"),
                        "status": q.get("status") or "",
                        "record_version": int(q.get("record_version") or 1),
                        "match_type": "name_only",
                        "score": 45,
                        "reasons": ["Matched by customer name only (manual confirmation required)"],
                    }
                )
            for ld in grouped.get("leads") or []:
                add_candidate(
                    {
                        "entity_type": "lead",
                        "entity_id": int(ld["id"]),
                        "ref_code": ld.get("lead_code") or f"LD-{ld['id']}",
                        "customer_name": ld.get("name") or "",
                        "customer_company": ld.get("company") or "",
                        "lead_id": int(ld["id"]),
                        "status": ld.get("status") or "",
                        "record_version": int(ld.get("record_version") or 1),
                        "match_type": "name_only",
                        "score": 40,
                        "reasons": ["Matched by customer name only (manual confirmation required)"],
                    }
                )
        except CrmClientError:
            pass

    candidates.sort(key=lambda c: c["score"], reverse=True)

    # Decide auto-link eligibility deterministically
    linked: dict[str, Any] | None = None
    ambiguous = False
    needs_review_reason = ""

    if conflict_reasons:
        ambiguous = True
        needs_review_reason = "; ".join(conflict_reasons)
    elif len(candidates) == 1 and candidates[0]["match_type"] in {"exact_ref", "explicit_selection", "contact_handle"}:
        linked = candidates[0]
    elif len(candidates) > 1:
        top = candidates[0]
        second = candidates[1]
        # Auto-link ONLY when top is explicit_selection or exact_ref with no rival exact_ref
        if top["match_type"] == "explicit_selection":
            linked = top
        elif top["match_type"] == "exact_ref" and second["match_type"] != "exact_ref":
            linked = top
        else:
            ambiguous = True
            needs_review_reason = (
                f"Multiple matching CRM records found ({len(candidates)} candidates). Select the right record manually."
            )
    elif len(candidates) == 1 and candidates[0]["match_type"] == "name_only":
        ambiguous = True
        needs_review_reason = (
            "Customer matched by name only. Auto-linking by name alone is blocked — please confirm the customer."
        )

    return {
        "signals": signals,
        "candidates": candidates,
        "linked": linked,
        "ambiguous": ambiguous,
        "conflict_reasons": conflict_reasons,
        "needs_review_reason": needs_review_reason,
    }
