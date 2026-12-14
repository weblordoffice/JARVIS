"""Day 7 J-303: Failure Taxonomy, Exception Queue & CRM Timeout Reconciliation."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import HTTPException

from app.connectors.crm_client import CrmApiClient, CrmClientError
from app.core.db import store

_MAX_TEMPORARY_ATTEMPTS = 3


def _utc_iso() -> str:
    return datetime.now(UTC).isoformat()


def _update_case(cid: int, case_id: str, patch: dict[str, Any]) -> None:
    store.business_cases.update_one(
        {"company_id": cid, "case_id": case_id},
        {"$set": {**patch, "updated_at": _utc_iso()}},
    )


def _set_workflow_step_status(
    cid: int,
    run_id: str,
    step_id: str,
    *,
    status: str,
    output_data: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    if not step_id:
        return
    flt: dict[str, Any] = {"company_id": cid, "step_id": step_id}
    if run_id:
        flt["run_id"] = run_id
    patch: dict[str, Any] = {"status": status, "lease_expires_at": None, "updated_at": _utc_iso()}
    if output_data is not None:
        patch["output_data"] = output_data
    if error is not None:
        patch["last_error"] = error
    store.workflow_steps.update_one(flt, {"$set": patch})


def classify_failure(
    *,
    status_code: int | None = None,
    detail: str = "",
    exc: Exception | None = None,
) -> tuple[str, bool, str]:
    """
    Classify failures into `temporary`, `validation`, `permission`, `conflict`, or `unknown_outcome`.
    Returns `(category, retryable, readable_reason)`.
    """
    msg = (detail or (str(exc) if exc else "") or "").strip()
    low = msg.lower()

    if isinstance(exc, httpx.TimeoutException) or status_code == 504 or "timed out" in low or "timeout" in low:
        return (
            "unknown_outcome",
            True,
            msg or "CRM request timed out before confirmation; must reconcile via CRM before retrying.",
        )
    if status_code in {401, 403}:
        return ("permission", False, msg or "Permission or workspace session authorization failed.")
    if status_code in {400, 422}:
        return ("validation", False, msg or "CRM validation rejected one or more fields.")
    if status_code == 409:
        return ("conflict", False, msg or "CRM conflict or stale approval version detected.")
    if (
        status_code in {429, 502, 503}
        or isinstance(exc, httpx.RequestError)
        or (status_code is not None and status_code >= 500)
    ):
        return ("temporary", True, msg or "Temporary CRM or network failure; eligible for bounded retry.")
    return ("validation", False, msg or "Unrecoverable step failure.")


def record_step_exception(
    *,
    company_id: int,
    case_id: str,
    run_id: str,
    step_id: str,
    action: str,
    operation_id: str,
    category: str,
    retryable: bool,
    readable_reason: str,
    confirmed_ids: dict[str, Any] | None = None,
    payload: dict[str, Any] | None = None,
    approval_id: str = "",
) -> dict[str, Any]:
    """Create or update an exception item preserving partial confirmed CRM IDs & operation_id."""
    cid = int(company_id)
    now_iso = _utc_iso()
    existing = None
    if operation_id:
        existing = store.workflow_exceptions.find_one(
            {"company_id": cid, "case_id": case_id, "operation_id": operation_id, "status": "open"}
        )
    if existing:
        attempts = int(existing.get("attempts") or 1) + 1
        backoff = min(60, 2**attempts)
        store.workflow_exceptions.update_one(
            {"company_id": cid, "exception_id": existing["exception_id"]},
            {
                "$set": {
                    "category": category,
                    "retryable": bool(retryable) and attempts < _MAX_TEMPORARY_ATTEMPTS,
                    "attempts": attempts,
                    "backoff_seconds": backoff,
                    "readable_reason": readable_reason,
                    "confirmed_ids": {**(existing.get("confirmed_ids") or {}), **(confirmed_ids or {})},
                    "updated_at": now_iso,
                }
            },
        )
        fresh = (
            store.workflow_exceptions.find_one({"company_id": cid, "exception_id": existing["exception_id"]})
            or existing
        )
        fresh.pop("_id", None)
        return fresh

    exc_id = f"exc_{secrets.token_hex(6)}"
    doc = {
        "exception_id": exc_id,
        "company_id": cid,
        "case_id": case_id,
        "run_id": run_id,
        "step_id": step_id,
        "action": action,
        "approval_id": approval_id,
        "operation_id": operation_id,
        "category": category,
        "retryable": bool(retryable),
        "attempts": 1,
        "max_attempts": _MAX_TEMPORARY_ATTEMPTS,
        "backoff_seconds": 2,
        "readable_reason": readable_reason,
        "confirmed_ids": dict(confirmed_ids or {}),
        "payload": dict(payload or {}),
        "status": "open",
        "reconciled_result": None,
        "created_at": now_iso,
        "updated_at": now_iso,
        "resolved_at": None,
    }
    store.workflow_exceptions.insert_one(doc)
    doc.pop("_id", None)
    return doc


def list_company_exceptions(
    company_id: int,
    *,
    status: str = "",
    category: str = "",
    query: str = "",
) -> list[dict[str, Any]]:
    cid = int(company_id)
    rows = list(store.workflow_exceptions.find({"company_id": cid}))
    q = query.strip().lower()
    st_f = status.strip().lower()
    cat_f = category.strip().lower()
    out: list[dict[str, Any]] = []
    for r in rows:
        r.pop("_id", None)
        if st_f and st_f != "all" and str(r.get("status") or "").lower() != st_f:
            continue
        if cat_f and cat_f != "all" and str(r.get("category") or "").lower() != cat_f:
            continue
        if q:
            hay = f"{r.get('exception_id','')} {r.get('case_id','')} {r.get('action','')} {r.get('readable_reason','')} {r.get('operation_id','')}".lower()
            if q not in hay:
                continue
        out.append(r)
    out.sort(key=lambda r: (0 if r.get("status") == "open" else 1, str(r.get("updated_at") or "")), reverse=False)
    return out


async def reconcile_exception_with_crm(
    *,
    company_id: int,
    exception_id: str,
    client: CrmApiClient,
) -> dict[str, Any]:
    """
    Day 7 §15 Timeout Reconciliation:
    Check `GET /api/v1/operations/{id}` or `GET /api/v1/messages/{id}` before retrying.
    If CRM already committed the write/send, reconcile step & case cleanly with zero duplication.
    """
    cid = int(company_id)
    exc_doc = store.workflow_exceptions.find_one({"company_id": cid, "exception_id": exception_id})
    if not exc_doc:
        raise HTTPException(status_code=404, detail="Exception record not found in this workspace.")

    op_id = str(exc_doc.get("operation_id") or "").strip()
    action = str(exc_doc.get("action") or "")
    case_id = str(exc_doc.get("case_id") or "")
    run_id = str(exc_doc.get("run_id") or "")
    step_id = str(exc_doc.get("step_id") or "")
    now_iso = _utc_iso()

    if not op_id:
        exc_doc.pop("_id", None)
        return {
            "reconciled": False,
            "reason": "No operation_id or message external_ref recorded for reconciliation.",
            "exception": exc_doc,
        }

    if action in {"send_customer_reply", "send_clarification", "inbox_reply"}:
        try:
            msg_res = await client.get_message(op_id)
        except CrmClientError as err:
            if err.status_code == 404:
                exc_doc.pop("_id", None)
                return {
                    "reconciled": False,
                    "reason": "CRM has no sent message matching this reference; safe to retry or edit.",
                    "exception": exc_doc,
                }
            raise HTTPException(status_code=err.status_code, detail=err.detail) from err

        msg_data = msg_res.get("data") or {}
        if str(msg_data.get("delivery_status") or "").lower() in {"sent", "delivered", "queued"}:
            if case_id:
                _update_case(cid, case_id, {"last_message": msg_data, "active_approval_id": ""})
            _set_workflow_step_status(
                cid, run_id, step_id, status="succeeded", output_data={"reconciled": True, "message": msg_data}
            )
            store.workflow_exceptions.update_one(
                {"company_id": cid, "exception_id": exception_id},
                {
                    "$set": {
                        "status": "reconciled",
                        "reconciled_result": msg_data,
                        "resolved_at": now_iso,
                        "updated_at": now_iso,
                    }
                },
            )
            fresh = store.workflow_exceptions.find_one({"company_id": cid, "exception_id": exception_id}) or exc_doc
            fresh.pop("_id", None)
            return {"reconciled": True, "source": "crm_messages", "exception": fresh, "result": msg_data}
        exc_doc.pop("_id", None)
        return {
            "reconciled": False,
            "reason": f"CRM message status is '{msg_data.get('delivery_status')}'.",
            "exception": exc_doc,
        }

    # Write operations (`create_proforma_invoice`, `create_sales_order`, etc.)
    try:
        op_res = await client.get_operation(op_id)
    except CrmClientError as err:
        if err.status_code == 404:
            exc_doc.pop("_id", None)
            return {
                "reconciled": False,
                "reason": "Operation was never committed by CRM; safe to retry once blocker is fixed.",
                "exception": exc_doc,
            }
        raise HTTPException(status_code=err.status_code, detail=err.detail) from err

    op_data = op_res.get("data") or {}
    if str(op_data.get("status") or "").lower() == "succeeded":
        res_obj = op_data.get("result") or {}
        entity_id = int(op_data.get("entity_id") or res_obj.get("id") or 0)
        confirmed = dict(exc_doc.get("confirmed_ids") or {})
        case_patch: dict[str, Any] = {"active_approval_id": ""}
        if action == "create_proforma_invoice" and entity_id > 0:
            pi_no = str(res_obj.get("pi_number") or f"PI-{entity_id}")
            case_patch.update({"pi_id": entity_id, "pi_number": pi_no, "workflow_stage": "waiting_order_approval"})
            confirmed["pi_id"] = entity_id
        elif action == "create_sales_order" and entity_id > 0:
            ord_no = str(res_obj.get("order_number") or f"ORD-{entity_id}")
            case_patch.update({"order_id": entity_id, "order_number": ord_no, "workflow_stage": "waiting_handoff"})
            confirmed["order_id"] = entity_id

        if case_id:
            _update_case(cid, case_id, case_patch)
        _set_workflow_step_status(
            cid, run_id, step_id, status="succeeded", output_data={"reconciled": True, "operation": op_data}
        )
        if run_id and action == "create_sales_order":
            store.workflow_runs.update_one(
                {"company_id": cid, "run_id": run_id},
                {"$set": {"status": "waiting_input", "updated_at": now_iso}},
            )

        store.workflow_exceptions.update_one(
            {"company_id": cid, "exception_id": exception_id},
            {
                "$set": {
                    "status": "reconciled",
                    "confirmed_ids": confirmed,
                    "reconciled_result": op_data,
                    "resolved_at": now_iso,
                    "updated_at": now_iso,
                }
            },
        )
        fresh = store.workflow_exceptions.find_one({"company_id": cid, "exception_id": exception_id}) or exc_doc
        fresh.pop("_id", None)
        return {"reconciled": True, "source": "crm_operations", "exception": fresh, "result": op_data}

    _set_workflow_step_status(
        cid,
        run_id,
        step_id,
        status="failed",
        error=str(op_data.get("error_message") or exc_doc.get("readable_reason") or "Failed"),
    )
    exc_doc.pop("_id", None)
    return {"reconciled": False, "reason": f"CRM operation status is '{op_data.get('status')}'.", "exception": exc_doc}


async def retry_exception_step(
    *,
    company_id: int,
    client: CrmApiClient,
    exception_id: str,
) -> dict[str, Any]:
    """
    Bounded retry strictly on that failed step (after reconciling `unknown_outcome` with CRM first).
    Never retries `validation` or `permission` failures blindly.
    """
    cid = int(company_id)
    exc_doc = store.workflow_exceptions.find_one({"company_id": cid, "exception_id": exception_id})
    if not exc_doc:
        raise HTTPException(status_code=404, detail="Exception record not found in this workspace.")
    if exc_doc.get("status") in {"reconciled", "resolved", "cancelled"}:
        exc_doc.pop("_id", None)
        return {"status": exc_doc["status"], "exception": exc_doc}

    category = str(exc_doc.get("category") or "")
    if category == "unknown_outcome":
        rec = await reconcile_exception_with_crm(company_id=cid, exception_id=exception_id, client=client)
        if rec.get("reconciled"):
            return {"status": "reconciled", **rec}

    attempts = int(exc_doc.get("attempts") or 1)
    max_attempts = int(exc_doc.get("max_attempts") or _MAX_TEMPORARY_ATTEMPTS)
    if not exc_doc.get("retryable") or category in {"validation", "permission", "conflict"}:
        raise HTTPException(
            status_code=422,
            detail=f"Cannot auto-retry '{category}' failure. Fix the underlying data/permission first, or resolve/cancel manually.",
        )
    if attempts >= max_attempts:
        raise HTTPException(
            status_code=429,
            detail=f"Maximum retry attempts ({max_attempts}) reached. Review in Exception Workbench or cancel cleanly.",
        )

    action = str(exc_doc.get("action") or "")
    case_id = str(exc_doc.get("case_id") or "")
    payload = dict(exc_doc.get("payload") or {})
    op_id = str(exc_doc.get("operation_id") or "")
    now_iso = _utc_iso()

    try:
        res_data: dict[str, Any] = {}
        if action == "create_proforma_invoice":
            res = await client.create_proforma_invoice(payload, idempotency_key=op_id)
            res_data = res.get("data") or {}
            pi_id = int(res_data.get("id") or res.get("id") or 0)
            if case_id and pi_id > 0:
                _update_case(
                    cid, case_id, {"pi_id": pi_id, "pi_number": str(res_data.get("pi_number") or f"PI-{pi_id}")}
                )
        elif action == "create_sales_order":
            res = await client.create_order(payload, idempotency_key=op_id)
            res_data = res.get("data") or {}
            ord_id = int(res_data.get("id") or res.get("id") or 0)
            if case_id and ord_id > 0:
                _update_case(
                    cid,
                    case_id,
                    {
                        "order_id": ord_id,
                        "order_number": str(res_data.get("order_number") or f"ORD-{ord_id}"),
                        "workflow_stage": "waiting_handoff",
                    },
                )
        elif action in {"send_customer_reply", "send_clarification"}:
            res = await client.send_message(payload)
            res_data = res.get("data") or {}
            if case_id:
                _update_case(cid, case_id, {"last_message": res_data})
        else:
            raise HTTPException(status_code=422, detail=f"Manual recovery required for action '{action}'.")

        store.workflow_exceptions.update_one(
            {"company_id": cid, "exception_id": exception_id},
            {
                "$set": {
                    "status": "resolved",
                    "attempts": attempts + 1,
                    "reconciled_result": res_data,
                    "resolved_at": now_iso,
                    "updated_at": now_iso,
                }
            },
        )
        fresh = store.workflow_exceptions.find_one({"company_id": cid, "exception_id": exception_id}) or exc_doc
        fresh.pop("_id", None)
        return {"status": "resolved", "exception": fresh, "result": res_data}
    except CrmClientError as exc:
        new_cat, new_retry, new_msg = classify_failure(status_code=exc.status_code, detail=exc.detail, exc=exc)
        next_attempts = attempts + 1
        store.workflow_exceptions.update_one(
            {"company_id": cid, "exception_id": exception_id},
            {
                "$set": {
                    "category": new_cat,
                    "retryable": bool(new_retry) and next_attempts < max_attempts,
                    "attempts": next_attempts,
                    "backoff_seconds": min(60, 2**next_attempts),
                    "readable_reason": new_msg,
                    "updated_at": now_iso,
                }
            },
        )
        raise HTTPException(status_code=exc.status_code, detail=new_msg) from exc


def resolve_or_cancel_exception(
    *,
    company_id: int,
    exception_id: str,
    target_status: str,
    note: str = "",
) -> dict[str, Any]:
    cid = int(company_id)
    if target_status not in {"resolved", "cancelled"}:
        raise HTTPException(status_code=422, detail="Status must be 'resolved' or 'cancelled'.")
    exc_doc = store.workflow_exceptions.find_one({"company_id": cid, "exception_id": exception_id})
    if not exc_doc:
        raise HTTPException(status_code=404, detail="Exception record not found.")
    now_iso = _utc_iso()
    store.workflow_exceptions.update_one(
        {"company_id": cid, "exception_id": exception_id},
        {"$set": {"status": target_status, "resolution_note": note, "resolved_at": now_iso, "updated_at": now_iso}},
    )
    if target_status == "cancelled" and exc_doc.get("case_id"):
        _update_case(cid, str(exc_doc["case_id"]), {"workflow_stage": "cancelled", "active_approval_id": ""})
    fresh = store.workflow_exceptions.find_one({"company_id": cid, "exception_id": exception_id}) or exc_doc
    fresh.pop("_id", None)
    return fresh
