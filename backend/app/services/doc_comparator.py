"""J-102 Deterministic Customer PO vs CRM Quotation Comparison Engine."""

from __future__ import annotations

import re
import secrets
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from app.core.db import store
from app.services.doc_extractor import ExtractedPoDocument

# Only true lexical identity synonyms map to the same canonical unit.
# Different packaging sizes like "box" vs "nos" are intentionally NOT equated.
_UNIT_SYNONYMS: dict[str, str] = {
    "no": "nos",
    "nos": "nos",
    "unit": "nos",
    "units": "nos",
    "pc": "nos",
    "pcs": "nos",
    "piece": "nos",
    "pieces": "nos",
    "kg": "kg",
    "kgs": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "ltr": "ltr",
    "ltrs": "ltr",
    "litre": "ltr",
    "litres": "ltr",
    "mtr": "mtr",
    "mtrs": "mtr",
    "meter": "mtr",
    "meters": "mtr",
    "box": "box",
    "boxes": "box",
    "set": "set",
    "sets": "set",
    "pack": "pack",
    "packs": "pack",
}


def _utc_iso() -> str:
    return datetime.now(UTC).isoformat()


def normalize_unit(unit: str | None) -> str:
    raw = re.sub(r"[^a-z]", "", (unit or "").strip().lower())
    return _UNIT_SYNONYMS.get(raw, raw)


def _dec(val: Any) -> Decimal | None:
    if val is None or str(val).strip() == "":
        return None
    cleaned = re.sub(r"^(?:₹|rs\.?|inr)\s*", "", str(val).strip(), flags=re.IGNORECASE)
    cleaned = cleaned.replace(",", "").strip()
    if not cleaned:
        return None
    try:
        return Decimal(cleaned).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def _norm_text(s: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def _match_quote_item(po_item: dict[str, Any], quote_items: list[dict[str, Any]]) -> dict[str, Any] | None:
    po_code = _norm_text(po_item.get("product_code"))
    po_desc = _norm_text(po_item.get("description"))

    if po_code:
        for qi in quote_items:
            if _norm_text(qi.get("product_code")) == po_code:
                return qi

    po_tokens = set(po_desc.split())
    best: dict[str, Any] | None = None
    best_overlap = 0
    for qi in quote_items:
        q_name = _norm_text(f"{qi.get('product_name', '')} {qi.get('description', '')}")
        if not q_name:
            continue
        if po_desc and (po_desc in q_name or q_name in po_desc):
            return qi
        q_tokens = set(q_name.split())
        overlap = len(po_tokens & q_tokens)
        if overlap > best_overlap and overlap >= 1:
            best_overlap = overlap
            best = qi
    return best


def _finding_row(
    *,
    company_id: int,
    case_id: str,
    field: str,
    label: str,
    status: str,
    severity: str,
    expected: str,
    actual: str,
    detail: str,
    evidence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "finding_id": f"fnd_{secrets.token_hex(6)}",
        "company_id": int(company_id),
        "case_id": case_id,
        "field": field,
        "label": label,
        "status": status,  # matched | different | missing | uncertain
        "severity": severity,  # ok | warning | blocker
        "expected": expected,
        "actual": actual,
        "original_actual": actual,
        "detail": detail,
        "evidence": evidence or {},
        "human_override": None,
        "updated_at": _utc_iso(),
    }


def compare_document_with_quotation(
    *,
    company_id: int,
    case_id: str,
    extracted: ExtractedPoDocument,
    quotation: dict[str, Any] | None,
    existing_overrides: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """
    Deterministically compare extracted PO/message fields & items against live CRM Quotation
    using Decimal math and save `case_findings`.
    """
    overrides = existing_overrides or {}
    findings: list[dict[str, Any]] = []

    def val_with_override(field_key: str, raw_val: str) -> tuple[str, dict[str, Any] | None]:
        if field_key in overrides:
            return overrides[field_key], {"corrected_value": overrides[field_key], "original_actual": raw_val}
        return raw_val, None

    if not extracted.readable:
        findings.append(
            _finding_row(
                company_id=company_id,
                case_id=case_id,
                field="document_readability",
                label="Document Readability",
                status="uncertain",
                severity="blocker",
                expected="Readable text or PO PDF",
                actual="Unreadable / Scanned PDF",
                detail=extracted.review_reason or "Document could not be parsed cleanly.",
            )
        )
        store.case_findings.delete_many({"company_id": int(company_id), "case_id": case_id})
        for f in findings:
            store.case_findings.insert_one(f)
        return findings

    # Header checks: PO number, Delivery Date, Payment Terms, Currency
    po_no, po_ov = val_with_override("po_number", extracted.po_number)
    f_po = _finding_row(
        company_id=company_id,
        case_id=case_id,
        field="po_number",
        label="Customer PO Number",
        status="matched" if po_no else "missing",
        severity="ok" if po_no else "warning",
        expected="PO reference required for customer PO processing",
        actual=po_no or "",
        detail=f"Found PO reference {po_no}" if po_no else "Customer PO number not found in document.",
        evidence=(
            extracted.field_evidence.get("po_number").model_dump() if "po_number" in extracted.field_evidence else {}
        ),
    )
    if po_ov:
        f_po["human_override"] = po_ov
        f_po["original_actual"] = extracted.po_number
    findings.append(f_po)

    deliv, deliv_ov = val_with_override("delivery_date", extracted.delivery_date)
    f_deliv = _finding_row(
        company_id=company_id,
        case_id=case_id,
        field="delivery_date",
        label="Requested Delivery Date",
        status="matched" if deliv else "missing",
        severity="ok" if deliv else "warning",
        expected="Delivery date specified",
        actual=deliv or "",
        detail=f"Delivery requested by {deliv}" if deliv else "Delivery date was not mentioned.",
        evidence=(
            extracted.field_evidence.get("delivery_date").model_dump()
            if "delivery_date" in extracted.field_evidence
            else {}
        ),
    )
    if deliv_ov:
        f_deliv["human_override"] = deliv_ov
        f_deliv["original_actual"] = extracted.delivery_date
    findings.append(f_deliv)

    terms, terms_ov = val_with_override("payment_terms", extracted.payment_terms)
    f_terms = _finding_row(
        company_id=company_id,
        case_id=case_id,
        field="payment_terms",
        label="Payment Terms",
        status="matched" if terms else "missing",
        severity="ok" if terms else "warning",
        expected="Payment terms stated cleanly",
        actual=terms or "",
        detail=f"Payment terms: {terms}" if terms else "Payment terms missing from customer PO.",
        evidence=(
            extracted.field_evidence.get("payment_terms").model_dump()
            if "payment_terms" in extracted.field_evidence
            else {}
        ),
    )
    if terms_ov:
        f_terms["human_override"] = terms_ov
        f_terms["original_actual"] = extracted.payment_terms
    findings.append(f_terms)

    if extracted.currency:
        curr, curr_ov = val_with_override("currency", extracted.currency)
        crm_curr = "INR"
        curr_status = "matched" if curr.upper() == crm_curr else "different"
        f_curr = _finding_row(
            company_id=company_id,
            case_id=case_id,
            field="currency",
            label="Currency",
            status=curr_status,
            severity="ok" if curr_status == "matched" else "blocker",
            expected=crm_curr,
            actual=curr.upper(),
            detail=(
                "Currency matches CRM quotation (INR)"
                if curr_status == "matched"
                else f"Currency mismatch: PO {curr} vs CRM {crm_curr}."
            ),
        )
        if curr_ov:
            f_curr["human_override"] = curr_ov
            f_curr["original_actual"] = extracted.currency
        findings.append(f_curr)

    if not quotation:
        findings.append(
            _finding_row(
                company_id=company_id,
                case_id=case_id,
                field="quotation_link",
                label="Linked CRM Quotation",
                status="missing",
                severity="blocker",
                expected="Valid CRM Quotation linked",
                actual="Not linked yet",
                detail="Select or confirm the matching CRM Quotation before verifying prices.",
            )
        )
    else:
        q_items = list(quotation.get("items") or [])
        q_ref = str(quotation.get("quote_number") or f"QT-{quotation.get('id')}")
        q_status = str(quotation.get("status") or "Pending")

        findings.append(
            _finding_row(
                company_id=company_id,
                case_id=case_id,
                field="quotation_status",
                label="CRM Quotation Status",
                status="different" if q_status.lower() in {"cancelled", "cancel", "rejected", "expired"} else "matched",
                severity="blocker" if q_status.lower() in {"cancelled", "cancel", "rejected", "expired"} else "ok",
                expected="Active CRM Quotation",
                actual=f"{q_ref} ({q_status})",
                detail=f"Quotation {q_ref} is {q_status}.",
            )
        )

        if not extracted.items:
            findings.append(
                _finding_row(
                    company_id=company_id,
                    case_id=case_id,
                    field="line_items",
                    label="PO Line Items",
                    status="missing",
                    severity="warning",
                    expected=f"{len(q_items)} line item(s) on {q_ref}",
                    actual="No structured line items parsed",
                    detail="No item quantity/price rows were detected in message text.",
                )
            )

        for po_it in extracted.items:
            po_dict = po_it.model_dump()
            matched_qi = _match_quote_item(po_dict, q_items)
            item_label = po_it.product_code or po_it.description[:40]
            ev_dict = po_it.evidence.model_dump()

            if not matched_qi:
                findings.append(
                    _finding_row(
                        company_id=company_id,
                        case_id=case_id,
                        field=f"item_{po_it.line_index}_match",
                        label=f"Item #{po_it.line_index}: {item_label}",
                        status="uncertain",
                        severity="blocker",
                        expected="Product listed on linked CRM Quotation",
                        actual=f"{po_it.description} ({po_it.quantity} @ {po_it.unit_price})",
                        detail=f"Could not deterministically match '{item_label}' to any item on {q_ref}.",
                        evidence=ev_dict,
                    )
                )
                continue

            # 1. Unit comparison
            po_unit_raw = overrides.get(f"item_{po_it.line_index}_unit", po_it.unit)
            q_unit_raw = str(matched_qi.get("unit") or "")
            if po_unit_raw and q_unit_raw:
                po_u_norm = normalize_unit(po_unit_raw)
                q_u_norm = normalize_unit(q_unit_raw)
                u_status = "matched" if po_u_norm == q_u_norm else "uncertain"
                u_f = _finding_row(
                    company_id=company_id,
                    case_id=case_id,
                    field=f"item_{po_it.line_index}_unit",
                    label=f"Unit ({item_label})",
                    status=u_status,
                    severity="ok" if u_status == "matched" else "blocker",
                    expected=q_unit_raw,
                    actual=po_unit_raw,
                    detail=(
                        f"Unit matches ({q_unit_raw})."
                        if u_status == "matched"
                        else f"Uncertain unit difference: PO '{po_unit_raw}' vs CRM Quote '{q_unit_raw}' (no conversion rule)."
                    ),
                    evidence=ev_dict,
                )
                if f"item_{po_it.line_index}_unit" in overrides:
                    u_f["human_override"] = {"corrected_value": po_unit_raw, "original_actual": po_it.unit}
                    u_f["original_actual"] = po_it.unit
                findings.append(u_f)

            # 2. Quantity comparison (Decimal)
            po_qty_str = overrides.get(f"item_{po_it.line_index}_qty", po_it.quantity)
            po_qty = _dec(po_qty_str)
            q_qty = _dec(matched_qi.get("quantity"))
            if po_qty is not None and q_qty is not None:
                qty_status = "matched" if po_qty == q_qty else "different"
                q_f = _finding_row(
                    company_id=company_id,
                    case_id=case_id,
                    field=f"item_{po_it.line_index}_qty",
                    label=f"Quantity ({item_label})",
                    status=qty_status,
                    severity="ok" if qty_status == "matched" else "blocker",
                    expected=format(q_qty, "f"),
                    actual=format(po_qty, "f"),
                    detail=(
                        f"Quantity matches ({q_qty})."
                        if qty_status == "matched"
                        else f"Quantity mismatch: PO {po_qty} vs CRM Quotation {q_qty}."
                    ),
                    evidence=ev_dict,
                )
                if f"item_{po_it.line_index}_qty" in overrides:
                    q_f["human_override"] = {"corrected_value": po_qty_str, "original_actual": po_it.quantity}
                    q_f["original_actual"] = po_it.quantity
                findings.append(q_f)

            # 3. Unit Price / Rate comparison (Decimal)
            po_price_str = overrides.get(f"item_{po_it.line_index}_unit_price", po_it.unit_price)
            po_price = _dec(po_price_str)
            q_price = _dec(matched_qi.get("rate"))
            if po_price is not None and q_price is not None:
                price_status = "matched" if po_price == q_price else "different"
                p_f = _finding_row(
                    company_id=company_id,
                    case_id=case_id,
                    field=f"item_{po_it.line_index}_unit_price",
                    label=f"Unit Price ({item_label})",
                    status=price_status,
                    severity="ok" if price_status == "matched" else "blocker",
                    expected=f"₹{q_price:,.2f}",
                    actual=f"₹{po_price:,.2f}",
                    detail=(
                        f"Unit price matches CRM Quote (₹{q_price:,.2f})."
                        if price_status == "matched"
                        else f"Price mismatch: PO ₹{po_price:,.2f} vs CRM Quotation ₹{q_price:,.2f}."
                    ),
                    evidence=ev_dict,
                )
                if f"item_{po_it.line_index}_unit_price" in overrides:
                    p_f["human_override"] = {"corrected_value": po_price_str, "original_actual": po_it.unit_price}
                    p_f["original_actual"] = po_it.unit_price
                findings.append(p_f)

    # Persist deterministically per (company_id, case_id)
    store.case_findings.delete_many({"company_id": int(company_id), "case_id": case_id})
    for f in findings:
        store.case_findings.insert_one(f)

    return findings
