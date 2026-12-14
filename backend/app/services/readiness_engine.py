"""J-103 Deterministic Case Readiness & Next-Step Proposal Engine."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.core.db import store

DEFAULT_CHECKLISTS: dict[str, dict[str, Any]] = {
    "customer_po": {
        "policy_key": "checklist_customer_po",
        "version": 1,
        "required_fields": ["po_number", "delivery_date", "payment_terms", "quotation_link"],
        "require_line_items": True,
    },
    "enquiry": {
        "policy_key": "checklist_enquiry",
        "version": 1,
        "required_fields": [],
        "require_line_items": False,
    },
    "order_change": {
        "policy_key": "checklist_order_change",
        "version": 1,
        "required_fields": ["quotation_link"],
        "require_line_items": False,
    },
    "document_clarification": {
        "policy_key": "checklist_document_clarification",
        "version": 1,
        "required_fields": [],
        "require_line_items": False,
    },
}


def get_company_checklist(company_id: int, request_type: str) -> dict[str, Any]:
    """Load or provision versioned company checklist per request_type."""
    cid = int(company_id)
    base = DEFAULT_CHECKLISTS.get(request_type, DEFAULT_CHECKLISTS["enquiry"])
    existing = store.automation_policies.find_one({"company_id": cid, "policy_key": base["policy_key"]})
    if existing:
        return dict(existing)
    doc = {
        "company_id": cid,
        **base,
        "updated_at": datetime.now(UTC).isoformat(),
    }
    store.automation_policies.insert_one(doc)
    return dict(doc)


def assess_case_readiness(
    *,
    company_id: int,
    request_type: str,
    is_supplier_po: bool,
    readable: bool,
    review_reason: str,
    linking: dict[str, Any],
    findings: list[dict[str, Any]],
    quotation: dict[str, Any] | None = None,
    ai_confidence: float = 0.99,
) -> dict[str, Any]:
    """
    Compute deterministic readiness state (`needs_review` | `blocked` | `missing_information` | `ready`)
    and actionable blockers/next steps.
    Rule: High `ai_confidence` never overrides an unresolved business blocker.
    """
    _ = ai_confidence  # Explicitly ignored whenever deterministic rules find blockers
    checklist = get_company_checklist(company_id, request_type)
    required_fields = set(checklist.get("required_fields") or [])

    blockers: list[dict[str, str]] = []
    review_items: list[dict[str, str]] = []
    missing_items: list[dict[str, str]] = []

    if is_supplier_po:
        review_items.append(
            {
                "code": "supplier_po_separated",
                "title": "Supplier Purchase Order detected",
                "owner": "Sales / Procurement Coordinator",
                "resolution_step": "Confirm whether this is a vendor/supplier PO; Supplier POs are never linked to Customer Sales Orders.",
            }
        )

    if not readable:
        review_items.append(
            {
                "code": "unreadable_pdf",
                "title": "Document requires manual reading",
                "owner": "Sales Coordinator",
                "resolution_step": review_reason
                or "PDF has no readable text layer. Enter line items manually after visual check.",
            }
        )

    if linking.get("ambiguous"):
        review_items.append(
            {
                "code": "ambiguous_customer_or_ref",
                "title": "Manual customer or quotation confirmation needed",
                "owner": "Sales Executive",
                "resolution_step": str(
                    linking.get("needs_review_reason") or "Pick the exact CRM customer/quotation candidate."
                ),
            }
        )

    if not linking.get("linked") and not linking.get("ambiguous"):
        missing_items.append(
            {
                "code": "no_crm_match",
                "title": "No matching CRM record found yet",
                "owner": "Sales Executive",
                "resolution_step": "Link this request to an existing CRM Lead or Quotation, or create a new Lead first.",
            }
        )

    if quotation:
        q_status = str(quotation.get("status") or "").lower()
        if q_status in {"cancelled", "cancel", "rejected", "expired"}:
            blockers.append(
                {
                    "code": "quotation_inactive",
                    "title": f"Linked Quotation {quotation.get('quote_number')} is {quotation.get('status')}",
                    "owner": "Sales Manager",
                    "resolution_step": "Ask customer to confirm a newly issued active Quotation before proceeding.",
                }
            )

    for f in findings:
        f_status = str(f.get("status") or "")
        field_name = str(f.get("field") or "")
        if f_status == "different":
            blockers.append(
                {
                    "code": f"mismatch_{field_name}",
                    "title": f.get("label") or field_name,
                    "owner": "Sales Manager",
                    "resolution_step": str(
                        f.get("detail") or "Resolve mismatch with customer or revise CRM Quotation."
                    ),
                }
            )
        elif f_status == "uncertain":
            review_items.append(
                {
                    "code": f"uncertain_{field_name}",
                    "title": f.get("label") or field_name,
                    "owner": "Sales Executive",
                    "resolution_step": str(f.get("detail") or "Verify uncertain extracted item or unit against CRM."),
                }
            )
        elif f_status == "missing" and (field_name in required_fields or field_name == "line_items"):
            missing_items.append(
                {
                    "code": f"missing_{field_name}",
                    "title": f.get("label") or field_name,
                    "owner": "Sales Executive",
                    "resolution_step": str(f.get("detail") or f"Confirm {field_name} with the customer."),
                }
            )

    # Determine final deterministic state (strict precedence: blocker/review before ready)
    if blockers:
        readiness = "blocked"
    elif review_items:
        readiness = "needs_review"
    elif missing_items:
        readiness = "missing_information"
    else:
        readiness = "ready"

    next_steps: list[str] = []
    for item in blockers + review_items + missing_items:
        step_txt = item.get("resolution_step")
        if step_txt and step_txt not in next_steps:
            next_steps.append(step_txt)

    if readiness == "ready":
        if request_type == "customer_po":
            next_steps = [
                "All PO fields and prices match your CRM Quotation. Proceed to review/approve Proforma Invoice or Sales Order creation."
            ]
        else:
            next_steps = [
                "Customer request and CRM record are verified and complete. Proceed to quotation drafting or follow-up scheduling."
            ]

    return {
        "readiness": readiness,
        "checklist_version": checklist.get("version", 1),
        "blockers": blockers,
        "review_items": review_items,
        "missing_items": missing_items,
        "next_steps": next_steps,
    }
