"""Day 13 & Day 14 Endpoints: Notifications Bell, Safe Batch Approve, Morning Digest, CSV Export & Self-Fix."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.connectors.crm_client import CrmApiClient
from app.core.security import is_emergency_stop_active, require_crm_entitled_context, resolve_crm_request_client
from app.core.utils import role_tier
from app.services.autonomy_policy import get_company_policy
from app.services.notifications_digest import (
    batch_approve_safe_replies,
    build_daily_digest,
    build_self_fix_diagnostics,
    export_company_metrics_csv,
    get_topbar_notifications,
    save_daily_digest_snapshot,
)

router = APIRouter(prefix="/api/v1/crm", tags=["CRM Notifications, Digest & Exports"])


class BatchDecisionIn(BaseModel):
    approval_ids: list[str] = Field(..., min_length=1, max_length=25)
    reason: str = Field("", max_length=300)


def _optional_crm_client(account: dict[str, Any], request: Request) -> CrmApiClient | None:
    crm_token = str(getattr(request.state, "crm_token_cache", "") or "")
    if not crm_token:
        return None
    bypass = request.query_params.get("refresh") == "1" or request.headers.get("x-bypass-cache", "").strip() == "1"
    return CrmApiClient(
        crm_token=crm_token,
        company_id=int(account["company_id"]),
        request_id=request.headers.get("x-request-id") or None,
        bypass_cache=bypass,
    )


@router.get("/notifications")
async def get_notifications_endpoint(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    client = _optional_crm_client(account, request)
    feed = await get_topbar_notifications(account=account, client=client)
    return {"status": "ok", **feed}


@router.post("/approvals/batch-decision")
async def batch_approve_replies_endpoint(body: BatchDecisionIn, request: Request) -> dict[str, Any]:
    account, client = resolve_crm_request_client(request, verify_live=False, client_cls=CrmApiClient)
    cid = int(account["company_id"])
    if is_emergency_stop_active(request, cid):
        raise HTTPException(status_code=403, detail="Emergency stop is active. Execution halted.")
    if (get_company_policy(cid).get("permission_guards") or {}).get("require_live_crm_check", True):
        account, client = resolve_crm_request_client(request, verify_live=True, client_cls=CrmApiClient)
    res = await batch_approve_safe_replies(
        account=account,
        client=client,
        approval_ids=body.approval_ids,
        reason=body.reason,
    )
    return {"status": "ok", **res}


@router.get("/digest")
async def get_daily_digest_endpoint(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    client = _optional_crm_client(account, request)
    estop = is_emergency_stop_active(request, int(account["company_id"]))
    digest = await build_daily_digest(account=account, client=client, emergency_stop=estop)
    return {"status": "ok", "digest": digest}


@router.post("/digest")
async def save_daily_digest_endpoint(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    if role_tier(account) == "member":
        raise HTTPException(status_code=403, detail="Only Managers or Admins can dispatch the daily summary.")
    client = _optional_crm_client(account, request)
    estop = is_emergency_stop_active(request, int(account["company_id"]))
    digest = await build_daily_digest(account=account, client=client, emergency_stop=estop)
    actor = str(account.get("name") or account.get("email") or "Manager")
    saved = save_daily_digest_snapshot(int(account["company_id"]), digest, actor)
    return {"status": "ok", "digest": saved}


@router.get("/metrics/export")
def export_metrics_csv_endpoint(request: Request) -> Response:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    csv_bytes = export_company_metrics_csv(cid)
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="wesal-crm-report-{cid}.csv"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/self-fix")
async def get_self_fix_endpoint(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    client = _optional_crm_client(account, request)
    estop = is_emergency_stop_active(request, int(account["company_id"]))
    diag = await build_self_fix_diagnostics(account=account, client=client, emergency_stop=estop)
    return {"status": "ok", **diag}
