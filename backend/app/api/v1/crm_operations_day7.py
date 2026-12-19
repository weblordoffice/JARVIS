"""Day 7 Phase 3 Endpoints: J-301 SLA Monitoring, Calendar Policies & J-303 Exception Recovery Workbench."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.connectors.crm_client import CrmApiClient
from app.core.security import is_emergency_stop_active, require_crm_entitled_context, resolve_crm_request_client
from app.core.utils import is_admin_or_manager
from app.services.exception_recovery import (
    list_company_exceptions,
    reconcile_exception_with_crm,
    resolve_or_cancel_exception,
    retry_exception_step,
)
from app.services.sla_monitor import (
    acknowledge_sla_alert,
    evaluate_company_slas,
    upsert_sla_policy,
)

router = APIRouter(prefix="/api/v1/crm", tags=["CRM SLA Monitoring & Exceptions"])


class SlaPolicyIn(BaseModel):
    timezone: str = Field("Asia/Kolkata", min_length=2, max_length=80)
    working_days: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4, 5])
    work_start_hhmm: str = Field("09:30", min_length=4, max_length=10)
    work_end_hhmm: str = Field("18:30", min_length=4, max_length=10)
    holidays: list[str] = Field(default_factory=list)
    holiday_labels: dict[str, str] = Field(default_factory=dict)
    internal_warn_minutes: int = Field(120, ge=1, le=43200)
    internal_breach_minutes: int = Field(240, ge=1, le=43200)
    customer_warn_minutes: int = Field(480, ge=1, le=43200)
    customer_breach_minutes: int = Field(960, ge=1, le=43200)
    escalation_owner: str = Field("Manager", max_length=120)


class ExceptionNoteIn(BaseModel):
    note: str = Field("", max_length=500)


def _client_ctx(request: Request) -> tuple[dict[str, Any], CrmApiClient]:
    return resolve_crm_request_client(request, verify_live=False, client_cls=CrmApiClient)


def _require_ops_manager(account: dict[str, Any], action_label: str) -> None:
    if not is_admin_or_manager(account.get("role_name")):
        raise HTTPException(
            status_code=403,
            detail=f"Only Workspace Admin or Manager can {action_label}.",
        )


@router.get("/monitoring/sla")
def get_company_sla_monitoring(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    res = evaluate_company_slas(cid)
    return {"status": "ok", **res}


@router.put("/monitoring/sla-policy")
def update_company_sla_policy(body: SlaPolicyIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    if not is_admin_or_manager(account.get("role_name")):
        raise HTTPException(status_code=403, detail="Only Admin or Manager can modify company working-hours policy.")
    cid = int(account["company_id"])
    try:
        policy = upsert_sla_policy(cid, body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", "policy": policy}


@router.post("/monitoring/sla/alerts/{alert_id}/acknowledge")
def ack_company_sla_alert(alert_id: str, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    _require_ops_manager(account, "acknowledge company SLA alerts")
    cid = int(account["company_id"])
    actor = str(account.get("name") or account.get("email") or "Reviewer")
    alert = acknowledge_sla_alert(cid, alert_id, actor)
    if not alert:
        raise HTTPException(status_code=404, detail="SLA alert not found in this workspace.")
    return {"status": "ok", "alert": alert}


@router.get("/exceptions")
def list_workflow_exceptions(
    request: Request,
    status: str = "",
    category: str = "",
    q: str = "",
) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    all_rows = list_company_exceptions(cid)
    q_low = q.strip().lower()
    st_f = status.strip().lower()
    cat_f = category.strip().lower()
    items = [
        r
        for r in all_rows
        if (not st_f or st_f == "all" or str(r.get("status") or "").lower() == st_f)
        and (not cat_f or cat_f == "all" or str(r.get("category") or "").lower() == cat_f)
        and (
            not q_low
            or q_low
            in f"{r.get('exception_id','')} {r.get('case_id','')} {r.get('action','')} {r.get('readable_reason','')} {r.get('operation_id','')}".lower()
        )
    ]
    counts = {
        "open": sum(1 for r in all_rows if r.get("status") == "open"),
        "unknown_outcome": sum(
            1 for r in all_rows if r.get("status") == "open" and r.get("category") == "unknown_outcome"
        ),
        "validation": sum(
            1
            for r in all_rows
            if r.get("status") == "open" and r.get("category") in {"validation", "permission", "conflict"}
        ),
        "reconciled": sum(1 for r in all_rows if r.get("status") in {"reconciled", "resolved"}),
    }
    return {"status": "ok", "items": items, "counts": counts}


@router.post("/exceptions/{exception_id}/reconcile")
async def reconcile_workflow_exception(exception_id: str, request: Request) -> dict[str, Any]:
    account, client = _client_ctx(request)
    _require_ops_manager(account, "reconcile workflow exceptions")
    cid = int(account["company_id"])
    res = await reconcile_exception_with_crm(company_id=cid, exception_id=exception_id, client=client)
    return {"status": "ok", **res}


@router.post("/exceptions/{exception_id}/retry")
async def retry_workflow_exception(exception_id: str, request: Request) -> dict[str, Any]:
    account, client = _client_ctx(request)
    _require_ops_manager(account, "retry workflow exceptions")
    cid = int(account["company_id"])
    if is_emergency_stop_active(request, cid):
        raise HTTPException(status_code=403, detail="Emergency Stop is turned on. Retrying paused actions is blocked.")
    res = await retry_exception_step(company_id=cid, client=client, exception_id=exception_id)
    return {"status": "ok", **res}


@router.post("/exceptions/{exception_id}/resolve")
def resolve_workflow_exception(exception_id: str, body: ExceptionNoteIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    _require_ops_manager(account, "resolve workflow exceptions")
    cid = int(account["company_id"])
    exc = resolve_or_cancel_exception(
        company_id=cid, exception_id=exception_id, target_status="resolved", note=body.note
    )
    return {"status": "ok", "exception": exc}


@router.post("/exceptions/{exception_id}/cancel")
def cancel_workflow_exception(exception_id: str, body: ExceptionNoteIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    _require_ops_manager(account, "cancel workflow exceptions")
    cid = int(account["company_id"])
    exc = resolve_or_cancel_exception(
        company_id=cid, exception_id=exception_id, target_status="cancelled", note=body.note
    )
    return {"status": "ok", "exception": exc}
