"""Day 8 Endpoints: J-401 Controlled Automation Rules & Preview, J-402 Bounded Execution, J-403 Metrics."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.connectors.crm_client import CrmApiClient
from app.core.security import is_emergency_stop_active, require_crm_entitled_context
from app.core.utils import role_tier
from app.services.autonomy_policy import (
    check_monthly_quota,
    get_company_policy,
    list_policy_versions,
    preview_policy_simulation,
    run_safe_auto_steps_for_case,
    save_company_policy,
    set_policy_status,
)
from app.services.metrics_outcomes import (
    compute_company_kpis,
    generate_policy_suggestions,
    verify_case_business_outcomes,
)
from app.services.my_day import build_my_day_summary

router = APIRouter(prefix="/api/v1/crm", tags=["CRM Automation Rules & Metrics"])


class PolicyUpdateIn(BaseModel):
    allowed_templates: list[str] | None = None
    allowed_triggers: list[str] | None = None
    safe_auto_steps: list[str] | None = None
    allowed_field_updates: list[str] | None = None
    routing_default_owner: str | None = Field(default=None, max_length=120)
    min_match_confidence_pct: int | None = Field(default=None, ge=50, le=100)
    daily_action_limit: int | None = Field(default=None, ge=1, le=500)
    per_run_action_limit: int | None = Field(default=None, ge=1, le=20)
    monthly_budget_limit: int | None = Field(default=None, ge=1, le=50000)
    business_hours_only: bool | None = None
    expires_at: str | None = Field(default=None, max_length=60)
    escalation_owner: str | None = Field(default=None, max_length=120)
    permission_guards: dict[str, bool] | None = None
    status: str | None = Field(default=None, max_length=30)


class PolicyStateIn(BaseModel):
    status: str = Field(..., max_length=30)


class PolicyPreviewIn(BaseModel):
    case_id: str = Field("", max_length=80)
    policy_draft: dict[str, Any] | None = None


class AutoStepRunIn(BaseModel):
    action: str = Field(..., max_length=80)


def _require_policy_editor(account: dict[str, Any], *, require_strict_admin: bool = False) -> tuple[str, str]:
    tier = role_tier(account)
    if tier == "member":
        raise HTTPException(
            status_code=403,
            detail="Read-only access: Team members cannot modify company automation rules.",
        )
    if require_strict_admin and tier != "admin":
        raise HTTPException(
            status_code=403,
            detail="Stronger protection active: Only Workspace Admins / Super Admins can activate rules, raise credit caps, or change security guards.",
        )
    actor = str(account.get("name") or account.get("email") or "Admin")
    return actor, tier


def _permissions_payload(account: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    tier = role_tier(account)
    guards = policy.get("permission_guards") or {}
    admin_only_act = bool(guards.get("admin_only_rule_activation", True))
    return {
        "role_name": str(account.get("role_name") or "Member"),
        "role_tier": tier,
        "can_edit_draft": tier in {"admin", "manager"},
        "can_activate": tier == "admin" or (tier == "manager" and not admin_only_act),
        "can_change_guards": tier == "admin",
    }


@router.get("/policies")
def get_policies_endpoint(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    policy = get_company_policy(cid)
    return {
        "status": "ok",
        "policy": policy,
        "versions": list_policy_versions(cid),
        "quota": check_monthly_quota(cid, policy=policy),
        "permissions": _permissions_payload(account, policy),
    }


@router.put("/policies")
def save_policy_endpoint(body: PolicyUpdateIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    cur = get_company_policy(cid)
    guards = cur.get("permission_guards") or {}
    updates = {k: v for k, v in body.model_dump().items() if v is not None}

    admin_only_act = bool(guards.get("admin_only_rule_activation", True))
    will_be_active = (updates.get("status") or cur.get("status")) == "active"
    loosens_active_guards = bool(
        will_be_active
        and admin_only_act
        and (
            (
                "daily_action_limit" in updates
                and int(updates["daily_action_limit"]) > int(cur.get("daily_action_limit") or 25)
            )
            or (
                "per_run_action_limit" in updates
                and int(updates["per_run_action_limit"]) > int(cur.get("per_run_action_limit") or 5)
            )
            or (updates.get("business_hours_only") is False and cur.get("business_hours_only", True))
            or (
                "min_match_confidence_pct" in updates
                and int(updates["min_match_confidence_pct"]) < int(cur.get("min_match_confidence_pct") or 90)
            )
            or (
                "safe_auto_steps" in updates
                and set(updates["safe_auto_steps"]) != set(cur.get("safe_auto_steps") or [])
            )
        )
    )
    wants_strict = bool(
        (updates.get("status") == "active" and admin_only_act)
        or "permission_guards" in updates
        or loosens_active_guards
        or (
            "monthly_budget_limit" in updates
            and int(updates["monthly_budget_limit"]) != int(cur.get("monthly_budget_limit") or 500)
        )
    )
    actor, _tier = _require_policy_editor(account, require_strict_admin=wants_strict)

    saved = save_company_policy(company_id=cid, actor_name=actor, updates=updates)
    return {
        "status": "ok",
        "policy": saved,
        "versions": list_policy_versions(cid),
        "quota": check_monthly_quota(cid, policy=saved),
        "permissions": _permissions_payload(account, saved),
    }


@router.post("/policies/state")
def toggle_policy_state_endpoint(body: PolicyStateIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    cur = get_company_policy(cid)
    need_admin = bool((cur.get("permission_guards") or {}).get("admin_only_rule_activation", True))
    actor, _tier = _require_policy_editor(account, require_strict_admin=need_admin)
    saved = set_policy_status(company_id=cid, actor_name=actor, target_status=body.status.strip().lower())
    return {
        "status": "ok",
        "policy": saved,
        "versions": list_policy_versions(cid),
        "quota": check_monthly_quota(cid, policy=saved),
        "permissions": _permissions_payload(account, saved),
    }


@router.post("/policies/preview")
def preview_policy_endpoint(body: PolicyPreviewIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    cid = int(account["company_id"])
    estop = is_emergency_stop_active(request, cid)
    sim = preview_policy_simulation(
        company_id=cid,
        case_id=body.case_id.strip(),
        policy_draft=body.policy_draft,
        emergency_stop=estop,
    )
    return {"status": "ok", **sim}


@router.post("/policies/cases/{case_id}/auto-step")
def run_auto_step_endpoint(case_id: str, body: AutoStepRunIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    pol = get_company_policy(cid)
    if (pol.get("permission_guards") or {}).get("require_live_crm_check", True):
        account = require_crm_entitled_context(request, verify_live=True)
    cid = int(account["company_id"])
    estop = is_emergency_stop_active(request, cid)
    return run_safe_auto_steps_for_case(
        company_id=cid,
        case_id=case_id,
        action=body.action.strip(),
        emergency_stop=estop,
    )


@router.get("/metrics")
def get_company_metrics_endpoint(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    kpis = compute_company_kpis(cid)
    outcomes = verify_case_business_outcomes(cid)
    suggestions = generate_policy_suggestions(cid, kpis)
    return {
        "status": "ok",
        "kpis": kpis,
        "outcomes": outcomes,
        "suggestions": suggestions,
    }


@router.get("/my-day")
async def get_company_my_day_endpoint(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    crm_token = str(getattr(request.state, "crm_token_cache", "") or "")
    client = (
        CrmApiClient(
            crm_token=crm_token,
            company_id=int(account["company_id"]),
            request_id=request.headers.get("x-request-id") or None,
        )
        if crm_token
        else None
    )
    cid = int(account["company_id"])
    estop = is_emergency_stop_active(request, cid)
    summary = await build_my_day_summary(account=account, client=client, emergency_stop=estop)
    return {"status": "ok", **summary}
