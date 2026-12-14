"""Day 5 & Day 6 Workflow Orchestrator (`J-201` Enquiry, `J-202` PO-to-Order, `J-203` Approval & Handoff, Unified Channels)."""

from __future__ import annotations

import hashlib
import json
from typing import Any

import httpx
from fastapi import HTTPException

from app.connectors.crm_client import CrmApiClient, CrmClientError
from app.core.db import store
from app.core.utils import is_admin_or_manager, is_admin_role, utc_iso
from app.repositories.connections import connection_repo
from app.services.autonomy_policy import check_monthly_quota, get_company_policy
from app.services.exception_recovery import classify_failure, record_step_exception
from app.services.workflow_engine import create_workflow_run, record_usage


def _utc_iso() -> str:
    return utc_iso()


async def _create_approval_safe(client: CrmApiClient, payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return await client.create_approval(payload)
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


def _canonical_hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _get_case_or_404(company_id: int, case_id: str) -> dict[str, Any]:
    doc = store.business_cases.find_one({"company_id": int(company_id), "case_id": case_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Case not found in this workspace.")
    return dict(doc)


def _update_case(company_id: int, case_id: str, fields: dict[str, Any]) -> None:
    now_iso = _utc_iso()
    fields["updated_at"] = now_iso
    wf = str(fields.get("workflow_stage") or "").lower()
    if (
        wf
        and (wf.startswith("waiting_") or wf.startswith("paused_") or wf == "order_failed_resumable")
        and "wait_started_at" not in fields
    ):
        fields["wait_started_at"] = now_iso
    store.business_cases.update_one(
        {"company_id": int(company_id), "case_id": case_id},
        {"$set": fields},
    )


def _update_run(
    company_id: int, run_id: str, *, status: str | None = None, result_patch: dict[str, Any] | None = None
) -> None:
    run = store.workflow_runs.find_one({"company_id": int(company_id), "run_id": run_id})
    if not run:
        return
    merged = dict(run.get("result_data") or {})
    if result_patch:
        merged.update(result_patch)
    upd: dict[str, Any] = {"result_data": merged, "updated_at": _utc_iso()}
    if status:
        upd["status"] = status
    store.workflow_runs.update_one({"company_id": int(company_id), "run_id": run_id}, {"$set": upd})


async def _stage_pi_approval(
    *,
    cid: int,
    client: CrmApiClient,
    case_doc: dict[str, Any],
    run_id: str,
) -> dict[str, Any]:
    case_id = case_doc["case_id"]
    quote_id = int(case_doc.get("quote_id") or case_doc.get("entity_id") or 0)
    if quote_id <= 0:
        raise HTTPException(
            status_code=422, detail="Link a CRM Quotation to this case before preparing a Proforma Invoice."
        )

    try:
        prev = await client.preview_proforma_invoice({"quote_id": quote_id, "case_id": case_id})
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    plan = prev.get("data") or {}
    payload = {
        "quote_id": quote_id,
        "case_id": case_id,
        "billing_address": plan.get("billing_address") or "",
        "shipping_address": plan.get("shipping_address") or "",
        "reuse_existing": True,
    }
    appr_res = await _create_approval_safe(
        client,
        {
            "case_id": case_id,
            "run_id": run_id,
            "step_id": "create_pi",
            "action": "create_proforma_invoice",
            "title": (
                f"Approve Proforma Invoice for {plan.get('quote_number') or quote_id} "
                f"(Total ₹{plan.get('totals', {}).get('grand_total', 0)})"
            ),
            "payload": payload,
            "payload_hash": plan.get("payload_hash") or _canonical_hash(payload),
            "record_versions": plan.get("record_versions") or {},
            "eligible_role": "Admin",
            "diff": {
                "existing_pi": plan.get("existing_pi"),
                "proposed_totals": plan.get("totals"),
                "quote_number": plan.get("quote_number"),
            },
            "evidence": {
                "po_number": (case_doc.get("extracted_doc") or {}).get("po_number", ""),
                "customer": plan.get("customer_name") or case_doc.get("sender_name") or "",
            },
        },
    )
    appr = appr_res.get("data") or {}
    _update_case(
        cid,
        case_id,
        {
            "quote_id": quote_id,
            "quote_number": plan.get("quote_number") or "",
            "workflow_run_id": run_id,
            "workflow_stage": "waiting_pi_approval",
            "active_approval_id": appr.get("approval_id", ""),
        },
    )
    _update_run(
        cid,
        run_id,
        status="waiting_approval",
        result_patch={"quote_id": quote_id, "pending_approval_id": appr.get("approval_id", "")},
    )
    return appr


async def _stage_order_approval(
    *,
    cid: int,
    client: CrmApiClient,
    case_doc: dict[str, Any],
    run_id: str,
    pi_id: int,
    pi_number: str = "",
) -> dict[str, Any]:
    case_id = case_doc["case_id"]
    ext = case_doc.get("extracted_doc") or {}
    po_ref = str(ext.get("po_number") or case_doc.get("customer_po_ref") or "").strip()

    try:
        prev = await client.preview_order({"piid": pi_id, "pono": po_ref, "case_id": case_id})
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    plan = prev.get("data") or {}
    # Safeguard: never set payment_status Completed or committed delivery_date from customer PO text automatically
    payload = {
        "piid": pi_id,
        "pono": po_ref,
        "case_id": case_id,
        "committed_delivery_date": "",
    }
    pol = get_company_policy(cid)
    admin_only_order = bool((pol.get("permission_guards") or {}).get("admin_only_order_approval", True))
    appr_res = await _create_approval_safe(
        client,
        {
            "case_id": case_id,
            "run_id": run_id,
            "step_id": "create_order",
            "action": "create_sales_order",
            "title": f"Approve Sales Order against PI #{pi_number or plan.get('pi_number') or pi_id}"
            + (f" (PO: {po_ref})" if po_ref else ""),
            "payload": payload,
            "payload_hash": plan.get("payload_hash") or _canonical_hash(payload),
            "record_versions": plan.get("record_versions") or {},
            "eligible_role": "Admin" if admin_only_order else "Manager",
            "diff": {
                "pi_id": pi_id,
                "pi_number": pi_number or plan.get("pi_number") or "",
                "customer_po_ref": po_ref,
                "payment_status": "Pending",
                "existing_order": plan.get("existing_order"),
            },
            "evidence": {
                "requested_delivery_date_in_po": ext.get("delivery_date") or "",
                "note": "Payment remains Pending until verified; delivery date remains uncommitted until confirmed.",
            },
        },
    )
    appr = appr_res.get("data") or {}
    _update_case(
        cid,
        case_id,
        {
            "pi_id": pi_id,
            "pi_number": pi_number or plan.get("pi_number") or "",
            "customer_po_ref": po_ref,
            "workflow_run_id": run_id,
            "workflow_stage": "waiting_order_approval",
            "active_approval_id": appr.get("approval_id", ""),
        },
    )
    _update_run(
        cid,
        run_id,
        status="waiting_approval",
        result_patch={
            "pi_id": pi_id,
            "pi_number": pi_number or plan.get("pi_number") or "",
            "pending_approval_id": appr.get("approval_id", ""),
        },
    )
    return appr


async def start_case_workflow(
    *,
    company_id: int,
    crm_user_id: int,
    client: CrmApiClient,
    case_id: str,
) -> dict[str, Any]:
    """Start `J-201` (Enquiry) or `J-202` (Customer PO-to-Order) workflow safely behind CRM approvals."""
    _ = crm_user_id
    cid = int(company_id)
    case_doc = _get_case_or_404(cid, case_id)

    if case_doc.get("is_supplier_po"):
        raise HTTPException(
            status_code=422,
            detail="Supplier Purchase Orders cannot start a customer sales workflow.",
        )

    conn = connection_repo.get_by_company(cid) or {}
    if conn and conn.get("connection_status") in {"paused", "revoked"}:
        raise HTTPException(
            status_code=403,
            detail=f"Workspace CRM link is {conn['connection_status']}. Reconnect or reactivate before starting workflows.",
        )
    quota = check_monthly_quota(cid)
    if not quota["allowed"]:
        raise HTTPException(status_code=429, detail=quota["reason"])

    req_type = str(case_doc.get("request_type") or "enquiry")
    findings = list(store.case_findings.find({"company_id": cid, "case_id": case_id}))

    if req_type == "customer_po":
        if case_doc.get("entity_type") != "quotation" or int(case_doc.get("entity_id") or 0) <= 0:
            raise HTTPException(
                status_code=422,
                detail="Please confirm/link a matching CRM Quotation before starting PO-to-Order processing.",
            )

        run = create_workflow_run(
            company_id=cid,
            case_id=case_id,
            template_key="j202_customer_po_to_order",
            template_version=1,
            steps_spec=[
                {"step_key": "validate_po"},
                {"step_key": "create_pi", "depends_on": ["validate_po"]},
                {"step_key": "create_order", "depends_on": ["create_pi"]},
                {"step_key": "team_handoff", "depends_on": ["create_order"]},
            ],
            initial_state="running",
            input_data={"quote_id": int(case_doc["entity_id"]), "case_id": case_id},
        )
        run_id = run["run_id"]
        record_usage(company_id=cid, action="workflow.j202.start", run_id=run_id)

        unresolved = [f for f in findings if f.get("status") in {"different", "uncertain"}]
        if unresolved:
            # Route PO discrepancies cleanly to Manager approval before any PI/Order preview
            diffs = [
                {
                    "field": f.get("field"),
                    "label": f.get("label"),
                    "crm_expected": f.get("expected"),
                    "po_actual": f.get("actual"),
                    "status": f.get("status"),
                }
                for f in unresolved
            ]
            q_id = int(case_doc["entity_id"])
            q_ver = int(case_doc.get("entity_version") or 1)
            appr_res = await _create_approval_safe(
                client,
                {
                    "case_id": case_id,
                    "run_id": run_id,
                    "step_id": "validate_po",
                    "action": "approve_po_mismatch_override",
                    "title": f"PO Discrepancy Approval Needed ({len(unresolved)} mismatch/uncertain item(s))",
                    "payload": {"case_id": case_id, "quote_id": q_id, "discrepancies": diffs},
                    "record_versions": {"quotation": {q_id: q_ver}},
                    "eligible_role": "Manager",
                    "diff": {"discrepancies": diffs},
                    "evidence": {"findings_count": len(findings)},
                },
            )
            appr = appr_res.get("data") or {}
            _update_case(
                cid,
                case_id,
                {
                    "quote_id": q_id,
                    "workflow_run_id": run_id,
                    "workflow_stage": "waiting_mismatch_approval",
                    "active_approval_id": appr.get("approval_id", ""),
                },
            )
            _update_run(
                cid,
                run_id,
                status="waiting_approval",
                result_patch={"pending_approval_id": appr.get("approval_id", "")},
            )
            return {
                "run_id": run_id,
                "workflow": "j202_customer_po_to_order",
                "status": "waiting_approval",
                "approval": appr,
            }

        # Clean PO: if PI was already created (e.g. crash retry), jump straight to Order approval!
        existing_pi_id = int(case_doc.get("pi_id") or 0)
        if existing_pi_id > 0:
            appr = await _stage_order_approval(
                cid=cid,
                client=client,
                case_doc=case_doc,
                run_id=run_id,
                pi_id=existing_pi_id,
                pi_number=str(case_doc.get("pi_number") or ""),
            )
            return {
                "run_id": run_id,
                "workflow": "j202_customer_po_to_order",
                "status": "waiting_approval",
                "approval": appr,
            }

        appr = await _stage_pi_approval(cid=cid, client=client, case_doc=case_doc, run_id=run_id)
        return {
            "run_id": run_id,
            "workflow": "j202_customer_po_to_order",
            "status": "waiting_approval",
            "approval": appr,
        }

    # J-201 Enquiry-to-Sales-Ready Workflow (deduplicate leads; pause for clarification if missing details)
    run = create_workflow_run(
        company_id=cid,
        case_id=case_id,
        template_key="j201_enquiry_to_sales_ready",
        template_version=1,
        steps_spec=[
            {"step_key": "qualify_enquiry"},
            {"step_key": "lead_upsert", "depends_on": ["qualify_enquiry"]},
            {"step_key": "sales_handoff", "depends_on": ["lead_upsert"]},
        ],
        initial_state="running",
        input_data={"case_id": case_id},
    )
    run_id = run["run_id"]
    record_usage(company_id=cid, action="workflow.j201.start", run_id=run_id)

    sender_name = str(case_doc.get("sender_name") or "").strip()
    sender_handle = str(case_doc.get("sender_handle") or "").strip()
    raw_text = str(case_doc.get("raw_text") or "").strip()

    # Deduplicate customer lead before proposing create vs update
    matched_lead_id = 0
    matched_lead_ver = 1
    linked = case_doc.get("linked_candidate") or {}
    if linked.get("entity_type") == "lead" and linked.get("entity_id"):
        matched_lead_id = int(linked["entity_id"])
        matched_lead_ver = int(linked.get("record_version") or 1)
    elif linked.get("lead_id"):
        matched_lead_id = int(linked["lead_id"])
    elif sender_handle:
        try:
            search = await client.search_entities(sender_handle, types=["leads"], limit=5)
            leads = ((search.get("data") or {}).get("results") or {}).get("leads") or []
            if len(leads) == 1:
                matched_lead_id = int(leads[0]["id"])
                matched_lead_ver = int(leads[0].get("record_version") or 1)
        except CrmClientError:
            pass

    # If enquiry lacks contact or clear requirement -> pause for approved clarification message
    missing_req = not raw_text or len(raw_text) < 10 or (not sender_handle and matched_lead_id <= 0)
    if missing_req:
        channel = "whatsapp" if "whatsapp" in str(case_doc.get("channel") or "whatsapp") else "email"
        clar_msg = (
            f"Hi {sender_name or 'there'}, thanks for reaching out! Could you please share the product details, "
            "quantity, and best phone/email so our team can prepare an accurate quotation?"
        )
        appr_res = await _create_approval_safe(
            client,
            {
                "case_id": case_id,
                "run_id": run_id,
                "step_id": "qualify_enquiry",
                "action": "send_clarification",
                "title": "Approve Clarification Message to Customer (Missing Enquiry Info)",
                "payload": {
                    "case_id": case_id,
                    "channel": channel,
                    "recipient": sender_handle or "pending-contact",
                    "recipient_name": sender_name,
                    "body": clar_msg,
                    "lead_id": matched_lead_id or None,
                },
                "eligible_role": "Any_Member",
                "diff": {"missing_contact_or_requirement": True, "proposed_message": clar_msg},
            },
        )
        appr = appr_res.get("data") or {}
        _update_case(
            cid,
            case_id,
            {
                "workflow_run_id": run_id,
                "workflow_stage": "waiting_clarification_approval",
                "active_approval_id": appr.get("approval_id", ""),
            },
        )
        _update_run(
            cid,
            run_id,
            status="waiting_approval",
            result_patch={"matched_lead_id": matched_lead_id, "pending_approval_id": appr.get("approval_id", "")},
        )
        return {
            "run_id": run_id,
            "workflow": "j201_enquiry_to_sales_ready",
            "status": "waiting_approval",
            "approval": appr,
        }

    # Ready Enquiry -> stage Lead Create or Update (no duplicates!) + Handoff Task approval
    action_mode = "update_lead" if matched_lead_id > 0 else "create_lead"
    lead_payload: dict[str, Any] = {
        "case_id": case_id,
        "mode": action_mode,
        "lead_id": matched_lead_id,
        "expected_version": matched_lead_ver,
        "name": sender_name or "Customer Enquiry",
        "mobile": sender_handle if "@" not in sender_handle else "",
        "email": sender_handle if "@" in sender_handle else "",
        "status": "Interested",
        "summary": raw_text[:500],
    }
    rec_vers = {"lead": {matched_lead_id: matched_lead_ver}} if matched_lead_id > 0 else {}
    appr_res = await _create_approval_safe(
        client,
        {
            "case_id": case_id,
            "run_id": run_id,
            "step_id": "lead_upsert",
            "action": "enquiry_sales_ready",
            "title": (
                f"Approve Updating Existing Lead #{matched_lead_id} & Creating Sales Handoff"
                if matched_lead_id > 0
                else f"Approve New CRM Lead ({sender_name or 'Enquiry'}) & Sales Handoff"
            ),
            "payload": lead_payload,
            "record_versions": rec_vers,
            "eligible_role": "Any_Member",
            "diff": {"action": action_mode, "matched_lead_id": matched_lead_id, "summary": raw_text[:240]},
        },
    )
    appr = appr_res.get("data") or {}
    _update_case(
        cid,
        case_id,
        {
            "workflow_run_id": run_id,
            "workflow_stage": "waiting_enquiry_approval",
            "active_approval_id": appr.get("approval_id", ""),
        },
    )
    _update_run(
        cid,
        run_id,
        status="waiting_approval",
        result_patch={"matched_lead_id": matched_lead_id, "pending_approval_id": appr.get("approval_id", "")},
    )
    return {"run_id": run_id, "workflow": "j201_enquiry_to_sales_ready", "status": "waiting_approval", "approval": appr}


async def decide_and_execute_approval(
    *,
    company_id: int,
    crm_user_id: int,
    client: CrmApiClient,
    approval_id: str,
    decision: str,
    reason: str = "",
    role_name: str = "",
) -> dict[str, Any]:
    """Record CRM approval decision (enforcing 403/409/422) and execute approved step idempotently."""
    cid = int(company_id)

    # Day 8 Stronger Permissions: Two-Person Check & Admin-Only Sales Order Guard
    if decision == "approved":
        pol = get_company_policy(cid)
        guards = pol.get("permission_guards") or {}
        linked_case = store.business_cases.find_one({"company_id": cid, "active_approval_id": approval_id})
        if (
            guards.get("two_person_check")
            and linked_case
            and int(linked_case.get("created_by_user_id") or 0) == int(crm_user_id or 0)
        ):
            raise HTTPException(
                status_code=403,
                detail="Two-Person Safety Guard: The user who submitted this case cannot approve it themselves.",
            )
        clean_role = role_name.strip().lower()
        if not is_admin_or_manager(clean_role):
            raise HTTPException(status_code=403, detail="Only Admin or Manager can approve commercial actions.")
        if (
            guards.get("admin_only_order_approval", True)
            and linked_case
            and str(linked_case.get("workflow_stage") or "") == "waiting_order_approval"
            and not is_admin_role(clean_role)
        ):
            raise HTTPException(
                status_code=403,
                detail="Admin-Only Order Guard: Only Workspace Admins can give final Sales Order approval.",
            )

    try:
        dec_res = await client.decide_approval(approval_id, decision=decision, reason=reason)
    except CrmClientError as exc:
        if exc.status_code in {409, 422}:
            stale_cases = list(store.business_cases.find({"company_id": cid, "active_approval_id": approval_id}))
            err_low = str(exc.detail or "").lower()
            for sc in stale_cases:
                sc_id = str(sc.get("case_id") or "")
                if not sc_id:
                    continue
                patch: dict[str, Any] = {"active_approval_id": ""}
                if any(tok in err_low for tok in ("invalidated", "expired", "finalized", "no longer exists")):
                    patch["workflow_stage"] = ""
                    if "proforma_invoice" in err_low and "no longer exists" in err_low:
                        patch["pi_id"] = 0
                        patch["pi_number"] = ""
                _update_case(cid, sc_id, patch)
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    appr = dec_res.get("data") or {}
    case_id = str(appr.get("case_id") or "")
    run_id = str(appr.get("run_id") or "")
    action = str(appr.get("action") or "")
    payload = dict(appr.get("payload") or {})

    if appr.get("decision") == "rejected":
        if case_id:
            _update_case(cid, case_id, {"workflow_stage": "rejected", "active_approval_id": ""})
        if run_id:
            _update_run(
                cid,
                run_id,
                status="paused",
                result_patch={"last_rejected_approval": approval_id, "rejection_reason": reason},
            )
        return {"approval": appr, "executed": False, "next_approval": None}

    case_doc = store.business_cases.find_one({"company_id": cid, "case_id": case_id}) or {}
    next_approval: dict[str, Any] | None = None
    exec_result: dict[str, Any] = {}

    if action == "approve_po_mismatch_override":
        if case_doc:
            next_approval = await _stage_pi_approval(cid=cid, client=client, case_doc=case_doc, run_id=run_id)

    elif action == "create_proforma_invoice":
        # Crash / Partial Resume Guarantee (§15): reuse stored pi_id if already created
        existing_pi_id = int(case_doc.get("pi_id") or 0)
        if existing_pi_id > 0:
            pi_id = existing_pi_id
            pi_no = str(case_doc.get("pi_number") or f"PI-{pi_id}")
            exec_result = {"id": pi_id, "pi_number": pi_no, "reused": True}
        else:
            idem_key = f"j202_pi_{case_id}_{run_id}"
            try:
                pi_res = await client.create_proforma_invoice(payload, idempotency_key=idem_key)
            except (CrmClientError, httpx.HTTPError) as exc:
                sc = exc.status_code if isinstance(exc, CrmClientError) else 504
                det = exc.detail if isinstance(exc, CrmClientError) else str(exc)
                cat, retryable, msg = classify_failure(status_code=sc, detail=det, exc=exc)
                record_step_exception(
                    company_id=cid,
                    case_id=case_id,
                    run_id=run_id,
                    step_id="create_pi",
                    action="create_proforma_invoice",
                    approval_id=approval_id,
                    operation_id=idem_key,
                    category=cat,
                    retryable=retryable,
                    readable_reason=msg,
                    payload=payload,
                )
                if run_id:
                    _update_run(
                        cid,
                        run_id,
                        status="failed",
                        result_patch={"error": msg, "failed_step": "create_pi", "operation_id": idem_key},
                    )
                raise HTTPException(status_code=sc, detail=msg) from exc
            pi_data = pi_res.get("data") or {}
            pi_id = int(pi_data.get("id") or pi_res.get("id") or 0)
            pi_no = str(pi_data.get("pi_number") or f"PI-{pi_id}")
            exec_result = pi_data

        _update_case(cid, case_id, {"pi_id": pi_id, "pi_number": pi_no})
        if run_id:
            _update_run(cid, run_id, result_patch={"pi_id": pi_id, "pi_number": pi_no})

        if case_doc:
            refreshed_case = store.business_cases.find_one({"company_id": cid, "case_id": case_id}) or case_doc
            next_approval = await _stage_order_approval(
                cid=cid,
                client=client,
                case_doc=refreshed_case,
                run_id=run_id,
                pi_id=pi_id,
                pi_number=pi_no,
            )

    elif action == "create_sales_order":
        pi_id = int(payload.get("piid") or case_doc.get("pi_id") or 0)
        if pi_id <= 0:
            raise HTTPException(status_code=422, detail="Canonical PI ID missing before Sales Order creation.")
        idem_key = f"j202_ord_{case_id}_{run_id}"
        try:
            ord_res = await client.create_order(
                {**payload, "piid": pi_id},
                idempotency_key=idem_key,
            )
        except (CrmClientError, httpx.HTTPError) as exc:
            sc = exc.status_code if isinstance(exc, CrmClientError) else 504
            det = exc.detail if isinstance(exc, CrmClientError) else str(exc)
            cat, retryable, msg = classify_failure(status_code=sc, detail=det, exc=exc)
            record_step_exception(
                company_id=cid,
                case_id=case_id,
                run_id=run_id,
                step_id="create_order",
                action="create_sales_order",
                approval_id=approval_id,
                operation_id=idem_key,
                category=cat,
                retryable=retryable,
                readable_reason=msg,
                confirmed_ids={"pi_id": pi_id, "pi_number": case_doc.get("pi_number")},
                payload={**payload, "piid": pi_id},
            )
            if run_id:
                _update_run(
                    cid,
                    run_id,
                    status="failed",
                    result_patch={
                        "pi_id": pi_id,
                        "failed_step": "create_order",
                        "error": msg,
                        "operation_id": idem_key,
                    },
                )
            _update_case(cid, case_id, {"workflow_stage": "order_failed_resumable", "pi_id": pi_id})
            raise HTTPException(status_code=sc, detail=msg) from exc

        ord_data = ord_res.get("data") or {}
        ord_id = int(ord_data.get("id") or ord_res.get("id") or 0)
        ord_no = str(ord_data.get("order_number") or f"ORD-{ord_id}")
        exec_result = ord_data

        # Persist canonical order_id immediately BEFORE creating handoff task so retries stay idempotent
        _update_case(
            cid,
            case_id,
            {
                "order_id": ord_id,
                "order_number": ord_no,
                "active_approval_id": "",
            },
        )

        # J-203 Handoff task created against lead/order — stays waiting_handoff until completed
        lead_id = int(ord_data.get("lead_id") or 0)
        try:
            task_res = await client.create_task(
                {
                    "title": f"Dispatch & Fulfill Order #{ord_no} (PO: {payload.get('pono') or 'N/A'})",
                    "description": f"Generated cleanly from Case {case_id}, Quote {case_doc.get('quote_number', '')}, PI #{case_doc.get('pi_number', pi_id)}.",
                    "entity_type": "lead" if lead_id > 0 else "order",
                    "entity_id": lead_id if lead_id > 0 else ord_id,
                    "priority": "high",
                    "external_ref": f"handoff_{case_id}_{ord_id}",
                },
                idempotency_key=f"handoff_task_{case_id}_{ord_id}",
            )
        except CrmClientError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        task_data = task_res.get("data") or {}
        _update_case(
            cid,
            case_id,
            {
                "handoff_task_id": int(task_data.get("id") or 0),
                "handoff_task_status": str(task_data.get("status") or "pending"),
                "handoff_task_version": int(task_data.get("record_version") or 1),
                "workflow_stage": "waiting_handoff",
            },
        )
        if run_id:
            _update_run(
                cid,
                run_id,
                status="waiting_input",
                result_patch={
                    "order_id": ord_id,
                    "order_number": ord_no,
                    "handoff_task_id": int(task_data.get("id") or 0),
                    "handoff_task_status": "pending",
                },
            )

    elif action == "enquiry_sales_ready":
        lead_id = int(payload.get("lead_id") or 0)
        try:
            if lead_id > 0:
                upd_res = await client.update_lead(
                    lead_id,
                    {
                        "expected_version": int(payload.get("expected_version") or 1),
                        "status": "Interested",
                        "notes": f"Enquiry verified from {case_id}: {payload.get('summary', '')}",
                    },
                    idempotency_key=f"j201_upd_{case_id}_{run_id}",
                )
                lead_id = int((upd_res.get("data") or {}).get("id") or lead_id)
            else:
                cr_res = await client.create_lead(
                    {
                        "name": payload.get("name") or "Customer Enquiry",
                        "mobile": payload.get("mobile") or "",
                        "email": payload.get("email") or "",
                        "status": "Interested",
                        "source": "Wesal.ai Enquiry",
                        "notes": payload.get("summary") or "",
                    },
                    idempotency_key=f"j201_cr_{case_id}_{run_id}",
                )
                lead_id = int((cr_res.get("data") or {}).get("id") or cr_res.get("id") or 0)

            await client.create_activity(
                {
                    "lead_id": lead_id,
                    "activity_type": "note",
                    "title": f"Enquiry Qualified ({case_id})",
                    "description": str(payload.get("summary") or "Verified enquiry requirement"),
                    "external_ref": f"act_{case_id}_{run_id}",
                },
                idempotency_key=f"j201_act_{case_id}_{run_id}",
            )
            task_res = await client.create_task(
                {
                    "title": f"Prepare Quotation for Qualified Enquiry ({payload.get('name') or lead_id})",
                    "entity_type": "lead",
                    "entity_id": lead_id,
                    "priority": "high",
                    "external_ref": f"j201_handoff_{case_id}",
                },
                idempotency_key=f"j201_task_{case_id}_{run_id}",
            )
        except CrmClientError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        task_data = task_res.get("data") or {}
        exec_result = {"lead_id": lead_id, "task": task_data}
        _update_case(
            cid,
            case_id,
            {
                "entity_type": "lead",
                "entity_id": lead_id,
                "handoff_task_id": int(task_data.get("id") or 0),
                "handoff_task_status": str(task_data.get("status") or "pending"),
                "handoff_task_version": int(task_data.get("record_version") or 1),
                "workflow_stage": "waiting_handoff",
                "active_approval_id": "",
            },
        )
        if run_id:
            _update_run(
                cid,
                run_id,
                status="waiting_input",
                result_patch={"lead_id": lead_id, "handoff_task_id": int(task_data.get("id") or 0)},
            )

    elif action in {"send_clarification", "send_customer_reply"}:
        ext_ref = f"msg_{approval_id}"
        msg_payload = {
            "approval_id": approval_id,
            "channel": payload.get("channel") or "whatsapp",
            "recipient": payload.get("recipient") or "",
            "recipient_name": payload.get("recipient_name") or "",
            "subject": payload.get("subject") or "Update regarding your enquiry",
            "body": payload.get("body") or "",
            "lead_id": payload.get("lead_id"),
            "quote_id": payload.get("quote_id"),
            "case_id": case_id,
            "external_ref": ext_ref,
        }
        try:
            msg_res = await client.send_message(msg_payload)
            exec_result = msg_res.get("data") or {}
        except (CrmClientError, httpx.HTTPError) as exc:
            sc = exc.status_code if isinstance(exc, CrmClientError) else 504
            det = exc.detail if isinstance(exc, CrmClientError) else str(exc)
            cat, retryable, msg = classify_failure(status_code=sc, detail=det, exc=exc)
            record_step_exception(
                company_id=cid,
                case_id=case_id,
                run_id=run_id,
                step_id=action,
                action=action,
                approval_id=approval_id,
                operation_id=ext_ref,
                category=cat,
                retryable=retryable,
                readable_reason=msg,
                payload=msg_payload,
            )
            raise HTTPException(status_code=sc, detail=msg) from exc

        if case_id:
            # Rule: Sending an acknowledgement/clarification NEVER marks enquiry workflow complete!
            _update_case(
                cid,
                case_id,
                {
                    "workflow_stage": (
                        "waiting_clarification_reply"
                        if action == "send_clarification"
                        else str(case_doc.get("workflow_stage") or "replied")
                    ),
                    "last_message": exec_result,
                    "active_approval_id": "",
                },
            )
            if run_id and action == "send_clarification":
                _update_run(cid, run_id, status="waiting_input", result_patch={"clarification_message": exec_result})

    return {"approval": appr, "executed": True, "result": exec_result, "next_approval": next_approval}


async def resume_case_workflow(
    *,
    company_id: int,
    crm_user_id: int,
    client: CrmApiClient,
    case_id: str,
) -> dict[str, Any]:
    """Resume paused/failed workflow cleanly from stored canonical PI/Handoff IDs without duplicating work."""
    _ = crm_user_id
    cid = int(company_id)
    case_doc = _get_case_or_404(cid, case_id)
    run_id = str(case_doc.get("workflow_run_id") or "")

    # Sync handoff task if one exists
    handoff_id = int(case_doc.get("handoff_task_id") or 0)
    if handoff_id > 0:
        try:
            t_res = await client.get_task(handoff_id)
        except CrmClientError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        t = t_res.get("data") or {}
        t_status = str(t.get("status") or "pending")
        _update_case(
            cid,
            case_id,
            {
                "handoff_task_status": t_status,
                "handoff_task_version": int(t.get("record_version") or 1),
            },
        )
        if t_status == "completed":
            _update_case(cid, case_id, {"workflow_stage": "completed"})
            if run_id:
                _update_run(cid, run_id, status="completed", result_patch={"handoff_task_status": "completed"})
            return {"status": "completed", "handoff_task": t}
        return {"status": "waiting_handoff", "handoff_task": t}

    # Crash Recovery (§15): If PI already exists and Order failed/missing, NEVER create duplicate PI
    pi_id = int(case_doc.get("pi_id") or 0)
    ord_id = int(case_doc.get("order_id") or 0)
    if pi_id > 0 and ord_id <= 0:
        appr = await _stage_order_approval(
            cid=cid,
            client=client,
            case_doc=case_doc,
            run_id=run_id or f"run_resume_{case_id}",
            pi_id=pi_id,
            pi_number=str(case_doc.get("pi_number") or ""),
        )
        return {"status": "waiting_approval", "resumed_from_pi_id": pi_id, "next_approval": appr}

    return {"status": str(case_doc.get("workflow_stage") or "idle")}


async def advance_handoff_task_status(
    *,
    company_id: int,
    client: CrmApiClient,
    case_id: str,
    task_id: int,
    new_status: str,
) -> dict[str, Any]:
    """Advance CRM handoff task cleanly (`pending -> accepted -> completed`) and close workflow ONLY on completed."""
    cid = int(company_id)
    case_doc = _get_case_or_404(cid, case_id)
    expected_tid = int(case_doc.get("handoff_task_id") or 0)
    if expected_tid <= 0 or int(task_id) != expected_tid:
        raise HTTPException(status_code=403, detail="Task ID does not match the handoff task assigned to this case.")
    try:
        cur = await client.get_task(task_id)
        cur_ver = int((cur.get("data") or {}).get("record_version") or 1)
        upd = await client.update_task(
            task_id,
            {"expected_version": cur_ver, "status": new_status},
            idempotency_key=f"handoff_{task_id}_{new_status}_v{cur_ver}",
        )
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    t = upd.get("data") or {}
    t_status = str(t.get("status") or new_status)
    run_id = str(case_doc.get("workflow_run_id") or "")
    updates: dict[str, Any] = {
        "handoff_task_status": t_status,
        "handoff_task_version": int(t.get("record_version") or cur_ver + 1),
    }
    if t_status == "completed":
        updates["workflow_stage"] = "completed"
        if run_id:
            _update_run(cid, run_id, status="completed", result_patch={"handoff_task_status": "completed"})
    else:
        updates["workflow_stage"] = "waiting_handoff"
    _update_case(cid, case_id, updates)
    return {"task": t, "workflow_stage": updates["workflow_stage"]}


async def submit_clarification_reply(
    *,
    company_id: int,
    crm_user_id: int,
    client: CrmApiClient,
    case_id: str,
    clarification_text: str,
    sender_handle: str = "",
) -> dict[str, Any]:
    """Resume a waiting `J-201` enquiry workflow once the customer replies with missing requirements."""
    cid = int(company_id)
    case_doc = _get_case_or_404(cid, case_id)
    combined = "\n".join(p for p in [str(case_doc.get("raw_text") or "").strip(), clarification_text.strip()] if p)
    upd: dict[str, Any] = {"raw_text": combined[:6000]}
    if sender_handle.strip():
        upd["sender_handle"] = sender_handle.strip()
    _update_case(cid, case_id, upd)
    return await start_case_workflow(
        company_id=cid,
        crm_user_id=crm_user_id,
        client=client,
        case_id=case_id,
    )


async def stage_case_customer_reply(
    *,
    company_id: int,
    client: CrmApiClient,
    case_id: str,
    channel: str,
    recipient: str,
    body_text: str,
    subject: str = "",
) -> dict[str, Any]:
    """Create a CRM Approval to dispatch an outbound WhatsApp or Email reply (never sends unapproved)."""
    cid = int(company_id)
    case_doc = _get_case_or_404(cid, case_id)
    ch = channel.strip().lower()
    if ch not in {"whatsapp", "email"}:
        raise HTTPException(status_code=422, detail="Channel must be 'whatsapp' or 'email'.")
    to_val = recipient.strip() or str(case_doc.get("sender_handle") or "").strip()
    if not to_val or not body_text.strip():
        raise HTTPException(status_code=422, detail="Recipient phone/email and message body are required.")

    linked = case_doc.get("linked_candidate") or {}
    payload = {
        "case_id": case_id,
        "channel": ch,
        "recipient": to_val,
        "recipient_name": str(case_doc.get("sender_name") or ""),
        "subject": subject.strip() or f"Update regarding {case_doc.get('title') or case_id}",
        "body": body_text.strip(),
        "lead_id": linked.get("lead_id"),
        "quote_id": case_doc.get("quote_id")
        or (linked.get("entity_id") if linked.get("entity_type") == "quotation" else None),
    }
    try:
        res = await client.create_approval(
            {
                "case_id": case_id,
                "run_id": str(case_doc.get("workflow_run_id") or ""),
                "step_id": "customer_reply",
                "action": "send_customer_reply",
                "title": f"Approve {ch.title()} Reply to {payload['recipient_name'] or to_val}",
                "payload": payload,
                "eligible_role": "Any_Member",
                "diff": {"channel": ch, "to": to_val, "message": body_text.strip()},
            }
        )
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return res.get("data") or {}
