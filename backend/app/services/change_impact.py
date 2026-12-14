"""Day 7 J-302: CRM Change Impact, Relied-Upon Field Diffing & Stale Approval Detection."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from app.core.db import store
from app.services.doc_comparator import compare_document_with_quotation
from app.services.doc_extractor import ExtractedPoDocument
from app.services.exception_recovery import record_step_exception
from app.services.readiness_engine import assess_case_readiness

_UNRELATED_ONLY_FIELDS = {
    "notes",
    "terms_conditions",
    "followup_date",
    "followup_time",
    "followup_notes",
    "expected_close_date",
    "rep_confidence_pct",
    "close_date_slip_count",
}


def _utc_iso() -> str:
    return datetime.now(UTC).isoformat()


def _num_str(val: Any) -> str:
    try:
        return f"{Decimal(str(val or 0).replace(',', '').strip()):.2f}"
    except (InvalidOperation, ValueError):
        return str(val or "")


def build_quotation_snapshot(quotation: dict[str, Any] | None) -> dict[str, Any]:
    """Capture only commercial relied-upon fields of a CRM quotation for drift comparison."""
    if not isinstance(quotation, dict) or not quotation.get("id"):
        return {}
    totals = quotation.get("totals") or {}
    items_snap: list[dict[str, str]] = []
    for it in list(quotation.get("items") or []):
        if not isinstance(it, dict):
            continue
        items_snap.append(
            {
                "product_code": str(it.get("product_code") or "").strip(),
                "description": str(it.get("product_name") or it.get("description") or "").strip(),
                "quantity": _num_str(it.get("quantity") or 0),
                "unit": str(it.get("unit") or "").strip().lower(),
                "rate": _num_str(it.get("rate") or 0),
            }
        )
    return {
        "id": int(quotation.get("id") or 0),
        "quote_number": str(quotation.get("quote_number") or ""),
        "record_version": int(quotation.get("record_version") or 1),
        "status": str(quotation.get("status") or "Pending").strip(),
        "valid_until": str(quotation.get("valid_until") or "").strip(),
        "subtotal": _num_str(totals.get("subtotal") if totals else quotation.get("subtotal")),
        "tax_amount": _num_str(totals.get("tax_amount") if totals else quotation.get("tax_amount")),
        "grand_total": _num_str(totals.get("grand_total") if totals else quotation.get("grand_total")),
        "items": items_snap,
    }


def diff_quotation_relied_fields(
    prior: dict[str, Any] | None,
    fresh: dict[str, Any] | None,
    *,
    event_type: str = "",
    changed_fields: list[str] | None = None,
    event_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Compare prior relied-upon quote snapshot against updated CRM quote or event payload.
    Unrelated metadata edits (e.g. notes, followup_date) never trigger false workflow pauses.
    """
    prior = prior if isinstance(prior, dict) else {}
    fresh_snap = build_quotation_snapshot(fresh) if isinstance(fresh, dict) and fresh.get("id") else {}
    ev_p = event_payload if isinstance(event_payload, dict) else {}
    ev_type = str(event_type or "").lower()
    cf = {str(f).strip().lower() for f in (changed_fields or []) if str(f).strip()}

    what_changed: list[str] = []
    what_needs_review: list[str] = []

    if ev_type == "quotation.cancelled" or str(fresh_snap.get("status") or ev_p.get("status") or "").lower() in {
        "cancel",
        "cancelled",
    }:
        q_no = fresh_snap.get("quote_number") or ev_p.get("quote_number") or prior.get("quote_number") or "Quotation"
        what_changed.append(f"{q_no} was marked Cancelled in CRM.")
        what_needs_review.append("Pause pending execution and confirm with buyer before issuing PI or Sales Order.")
        return {
            "material": True,
            "cancelled": True,
            "what_changed": what_changed,
            "what_needs_review": what_needs_review,
        }

    # If event reports only unrelated non-commercial fields and we don't have conflicting commercial snapshot
    if cf and cf.issubset(_UNRELATED_ONLY_FIELDS) and not fresh_snap:
        return {"material": False, "cancelled": False, "what_changed": [], "what_needs_review": []}

    # Compare full snapshot when fresh CRM quote is available
    if fresh_snap and prior:
        if str(prior.get("status") or "").lower() != str(fresh_snap.get("status") or "").lower():
            what_changed.append(
                f"Quotation status changed: {prior.get('status') or 'Pending'} -> {fresh_snap.get('status') or 'Pending'}"
            )
        if prior.get("grand_total") != fresh_snap.get("grand_total"):
            what_changed.append(f"Grand Total changed: ₹{prior.get('grand_total')} -> ₹{fresh_snap.get('grand_total')}")
        elif prior.get("subtotal") != fresh_snap.get("subtotal"):
            what_changed.append(f"Subtotal changed: ₹{prior.get('subtotal')} -> ₹{fresh_snap.get('subtotal')}")
        if prior.get("tax_amount") != fresh_snap.get("tax_amount"):
            what_changed.append(f"Tax amount changed: ₹{prior.get('tax_amount')} -> ₹{fresh_snap.get('tax_amount')}")
        if (prior.get("valid_until") or "") != (fresh_snap.get("valid_until") or ""):
            what_changed.append(
                f"Validity date changed: {prior.get('valid_until') or '—'} -> {fresh_snap.get('valid_until') or '—'}"
            )
        if (prior.get("items") or []) != (fresh_snap.get("items") or []):
            p_items = prior.get("items") or []
            f_items = fresh_snap.get("items") or []
            if len(p_items) != len(f_items):
                what_changed.append(f"Quotation line item count changed: {len(p_items)} -> {len(f_items)}")
            else:
                for p_it, f_it in zip(p_items, f_items, strict=False):
                    if p_it != f_it:
                        label = f_it.get("description") or p_it.get("description") or "Line Item"
                        what_changed.append(
                            f"{label} updated ({p_it.get('quantity')} @ ₹{p_it.get('rate')} -> {f_it.get('quantity')} @ ₹{f_it.get('rate')})"
                        )
    elif ev_p and prior:
        # Compare using webhook payload summary when full quote fetch hasn't run yet
        for key, label in (("grand_total", "Grand Total"), ("subtotal", "Subtotal"), ("tax_amount", "Tax amount")):
            if key in ev_p and _num_str(ev_p[key]) != str(prior.get(key) or ""):
                what_changed.append(f"{label} changed: ₹{prior.get(key)} -> ₹{_num_str(ev_p[key])}")
        if "valid_until" in ev_p and str(ev_p["valid_until"] or "") != str(prior.get("valid_until") or ""):
            what_changed.append(f"Validity date changed: {prior.get('valid_until') or '—'} -> {ev_p['valid_until']}")
        if not what_changed and cf and (cf - _UNRELATED_ONLY_FIELDS):
            what_changed.append(
                f"Quotation commercial fields updated in CRM ({', '.join(sorted(cf - _UNRELATED_ONLY_FIELDS))})."
            )
    elif cf and (cf - _UNRELATED_ONLY_FIELDS):
        what_changed.append(f"Quotation updated in CRM ({', '.join(sorted(cf - _UNRELATED_ONLY_FIELDS))}).")

    if not what_changed:
        return {"material": False, "cancelled": False, "what_changed": [], "what_needs_review": []}

    what_needs_review.append("Re-verify Customer PO prices, quantities, and totals against updated CRM Quotation.")
    what_needs_review.append("Re-approve pending workflow step before creating or updating CRM documents.")
    return {
        "material": True,
        "cancelled": False,
        "what_changed": what_changed,
        "what_needs_review": what_needs_review,
    }


def apply_change_impact_for_quote(
    *,
    company_id: int,
    quote_id: int,
    fresh_quotation: dict[str, Any] | None = None,
    event_type: str = "quotation.updated",
    changed_fields: list[str] | None = None,
    event_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Identify all company cases tied to `quote_id`. Pause dependent pending steps & flag
    changed fields without destroying already-issued PIs or Sales Orders.
    """
    cid = int(company_id)
    qid = int(quote_id)
    if qid <= 0:
        return {"affected_cases": [], "paused_cases": []}

    cases = list(
        store.business_cases.find(
            {
                "company_id": cid,
                "$or": [
                    {"quote_id": qid},
                    {"entity_type": "quotation", "entity_id": qid},
                ],
            }
        )
    )
    affected_ids: list[str] = []
    paused_ids: list[str] = []
    now_iso = _utc_iso()

    for c in cases:
        case_id = str(c.get("case_id") or "")
        if not case_id:
            continue
        affected_ids.append(case_id)

        prior_snap = c.get("quotation_snapshot")
        diff = diff_quotation_relied_fields(
            prior_snap,
            fresh_quotation,
            event_type=event_type,
            changed_fields=changed_fields,
            event_payload=event_payload,
        )

        new_snap = build_quotation_snapshot(fresh_quotation) if fresh_quotation else prior_snap
        if not diff["material"]:
            if new_snap:
                store.business_cases.update_one(
                    {"company_id": cid, "case_id": case_id},
                    {"$set": {"quotation_snapshot": new_snap, "updated_at": now_iso}},
                )
            continue

        paused_ids.append(case_id)
        review_notes = list(diff["what_needs_review"])
        has_issued = bool(c.get("pi_id") or c.get("order_id"))
        if has_issued:
            pi_label = c.get("pi_number") or (f"#{c['pi_id']}" if c.get("pi_id") else "")
            ord_label = c.get("order_number") or (f"#{c['order_id']}" if c.get("order_id") else "")
            issued_desc = ", ".join(
                x for x in (f"PI {pi_label}" if pi_label else "", f"Order {ord_label}" if ord_label else "") if x
            )
            review_notes.append(
                f"Existing {issued_desc} stays untouched in CRM — review whether a correction note or amendment is needed."
            )

        patch: dict[str, Any] = {
            "quotation_snapshot": new_snap or prior_snap,
            "active_approval_id": "",
            "change_impact": {
                "detected_at": now_iso,
                "event_type": event_type,
                "cancelled": diff["cancelled"],
                "what_changed": diff["what_changed"],
                "what_needs_review": review_notes,
                "issued_records_protected": has_issued,
                "resolved": False,
            },
            "updated_at": now_iso,
        }

        # Recompute deterministic J-102 comparison + J-103 readiness immediately if fresh quote passed
        if fresh_quotation and c.get("extracted_doc"):
            extracted = ExtractedPoDocument.model_validate(c["extracted_doc"])
            overrides = dict(c.get("finding_overrides") or {})
            findings = compare_document_with_quotation(
                company_id=cid,
                case_id=case_id,
                extracted=extracted,
                quotation=fresh_quotation,
                existing_overrides=overrides,
            )
            readiness_info = assess_case_readiness(
                company_id=cid,
                request_type=str(c.get("request_type") or "customer_po"),
                is_supplier_po=bool(c.get("is_supplier_po")),
                readable=extracted.readable,
                review_reason=extracted.review_reason,
                linking={"linked": c.get("linked_candidate"), "ambiguous": bool(c.get("ambiguous"))},
                findings=findings,
                quotation=fresh_quotation,
            )
            patch["status"] = readiness_info["readiness"]
            patch["readiness"] = readiness_info
            patch["entity_version"] = int(fresh_quotation.get("record_version") or c.get("entity_version") or 1)

        cur_stage = str(c.get("workflow_stage") or "")
        if cur_stage and cur_stage != "completed":
            patch["workflow_stage"] = "paused_change_impact"
            patch["wait_started_at"] = now_iso

        store.business_cases.update_one({"company_id": cid, "case_id": case_id}, {"$set": patch})

        run_id = str(c.get("workflow_run_id") or "")
        if run_id:
            store.workflow_runs.update_one(
                {"company_id": cid, "run_id": run_id},
                {
                    "$set": {
                        "status": "paused",
                        "pause_reason": "quotation_change_impact",
                        "updated_at": now_iso,
                    }
                },
            )

        if has_issued:
            record_step_exception(
                company_id=cid,
                case_id=case_id,
                run_id=run_id,
                step_id="change_impact_correction",
                action="quotation_change_correction",
                operation_id="",
                category="conflict",
                retryable=False,
                readable_reason="; ".join(diff["what_changed"]),
                confirmed_ids={"pi_id": c.get("pi_id"), "order_id": c.get("order_id")},
            )

    return {"affected_cases": affected_ids, "paused_cases": paused_ids}
