"""CRM Workspace Connection status and runtime entitlement endpoints (Day 1)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Header, HTTPException, Query, Request
from pydantic import BaseModel

from app.core.security import (
    is_emergency_stop_active,
    require_authenticated_context,
    require_crm_entitled_context,
    verify_internal_api_key,
)
from app.core.utils import is_admin_or_manager
from app.repositories.connections import VALID_CONNECTION_STATUSES, connection_repo
from app.services.autonomy_policy import (
    check_monthly_quota,
    consume_company_ai_run,
    get_company_policy,
    get_monthly_plan_usage,
)

router = APIRouter(tags=["CRM Connection & Entitlement"])


class ConnectionStatusIn(BaseModel):
    """Status transition request for a linked company workspace."""

    status: str
    reason: str = ""
    company_id: int | None = None


@router.get("/api/v1/connection/status")
def get_connection_status(request: Request) -> dict:
    """Return active session's CRM workspace connection, plan, and AI quota metadata."""
    account = require_authenticated_context(request)
    if account.get("auth_mode") != "crm" or not account.get("company_id"):
        return {
            "connected": False,
            "mode": "standalone",
            "status": "standalone",
            "company_id": None,
            "company_name": "Wesal.ai Standalone",
            "plan_slug": "local",
            "selected_ai": "wesal_ai",
            "monthly_run_limit": 0,
        }

    company_id = int(account["company_id"])
    conn = connection_repo.get_by_company(company_id) or {}
    pol = get_company_policy(company_id)
    quota = check_monthly_quota(company_id, policy=pol)
    plan_usage = get_monthly_plan_usage(company_id)
    return {
        "connected": conn.get("connection_status", "active") == "active",
        "mode": "crm",
        "status": conn.get("connection_status", "active"),
        "subscription_status": conn.get("subscription_status", "active"),
        "subscription_expires_at": conn.get("subscription_expires_at", ""),
        "company_id": company_id,
        "workspace_id": conn.get("workspace_id", account.get("workspace_id", "")),
        "company_name": conn.get("company_name", account.get("company_name", "")),
        "plan_slug": conn.get("plan_slug", account.get("plan_slug", "starter")),
        "selected_ai": conn.get("selected_ai", account.get("selected_ai", "both")),
        "monthly_run_limit": int(conn.get("monthly_run_limit") or 500),
        "runs_used_month": plan_usage["used_month"],
        "runs_remaining_month": plan_usage["remaining_month"],
        "policy_status": pol.get("status", "paused"),
        "policy_version": pol.get("policy_version", 1),
        "emergency_stop": is_emergency_stop_active(request, company_id),
        "quota": quota,
    }


@router.get("/api/v1/connection/entitlement")
def check_runtime_entitlement(request: Request) -> dict:
    """Enforce live CRM subscription and wesal_ai entitlement for execution."""
    account = require_crm_entitled_context(request, verify_live=True)
    return {
        "entitled": True,
        "company_id": account["company_id"],
        "plan_slug": account.get("plan_slug", "starter"),
        "selected_ai": account.get("selected_ai", "both"),
        "role_name": account.get("role_name", "Member"),
    }


@router.post("/api/v1/connection/status")
def update_connection_status(
    body: ConnectionStatusIn,
    request: Request,
    x_internal_api_key: str | None = Header(default=None, alias="X-Internal-API-Key"),
) -> dict:
    """Update workspace connection state (`active`, `paused`, `revoked`) via internal key or workspace session."""
    status = body.status.strip().lower()
    if status not in VALID_CONNECTION_STATUSES:
        raise HTTPException(status_code=422, detail="Invalid connection status.")

    if x_internal_api_key:
        verify_internal_api_key(x_internal_api_key)
        if not body.company_id:
            raise HTTPException(status_code=422, detail="company_id is required for internal updates.")
        company_id = int(body.company_id)
    else:
        account = require_authenticated_context(request)
        if not account.get("company_id"):
            raise HTTPException(status_code=403, detail="CRM workspace connection required.")
        if not is_admin_or_manager(account.get("role_name")):
            raise HTTPException(
                status_code=403,
                detail="Only a Workspace Admin or Manager can pause or resume your CRM workspace link.",
            )
        company_id = int(account["company_id"])

    updated = connection_repo.set_status(company_id, status, reason=body.reason.strip())
    if not updated:
        raise HTTPException(status_code=404, detail="Workspace connection not found.")
    return {"success": True, "company_id": company_id, "status": updated["connection_status"]}


class InternalQuotaConsumeIn(BaseModel):
    """Server-to-server request from CRM to meter and enforce a shared monthly AI run."""

    company_id: int
    action: str = "crm_copilot_ask"
    user_id: str = ""
    monthly_run_limit: int | None = None
    units: int = 1
    company_slug: str = ""
    metadata: dict[str, Any] = {}


@router.get("/api/v1/internal/quota/{company_id}")
def get_internal_company_quota(
    company_id: int,
    monthly_limit: int = Query(default=0, ge=0),
    x_internal_api_key: str | None = Header(default=None, alias="X-Internal-API-Key"),
) -> dict:
    """Return shared monthly AI run consumption for CRM Subscription UI."""
    verify_internal_api_key(x_internal_api_key)
    usage = get_monthly_plan_usage(
        int(company_id),
        monthly_limit_override=monthly_limit if monthly_limit > 0 else None,
    )
    return {"success": True, "company_id": int(company_id), **usage}


@router.post("/api/v1/internal/quota/consume")
def consume_internal_company_quota(
    body: InternalQuotaConsumeIn,
    x_internal_api_key: str | None = Header(default=None, alias="X-Internal-API-Key"),
) -> dict:
    """Enforce and record 1+ AI runs from CRM Management Copilot against shared workspace quota."""
    verify_internal_api_key(x_internal_api_key)
    result = consume_company_ai_run(
        company_id=int(body.company_id),
        action=(body.action or "crm_copilot_ask").strip()[:64],
        units=max(1, int(body.units or 1)),
        user_id=str(body.user_id or ""),
        monthly_limit_override=body.monthly_run_limit,
        metadata=body.metadata,
        company_slug=body.company_slug,
    )
    return {"success": True, "company_id": int(body.company_id), **result}
