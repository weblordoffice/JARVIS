"""Day 8 J-401 & J-402: Controlled Automation Policies, Safe Test Preview, and Live Stop Gates."""

from __future__ import annotations

import secrets
import threading
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException

from app.core.db import store
from app.repositories.connections import connection_repo
from app.services.sla_monitor import is_within_business_hours
from app.services.workflow_engine import record_usage

_USAGE_RUN_LOCK = threading.Lock()

SAFE_AUTO_STEPS: tuple[str, ...] = (
    "link_matched_case",
    "create_internal_task",
    "assign_routing_owner",
    "attach_verified_evidence",
    "escalate_overdue_sla",
)

# Commercial / customer-facing actions always stay gated by human approval unless explicitly approved
LOCKED_APPROVAL_ACTIONS: tuple[str, ...] = (
    "create_proforma_invoice",
    "create_sales_order",
    "update_pricing_or_terms",
    "send_customer_message",
    "send_customer_reply",
    "send_clarification",
)

SAFE_WRITABLE_FIELDS: tuple[str, ...] = (
    "task_owner",
    "case_link",
    "internal_notes",
    "sla_escalation",
)

_DEFAULT_POLICY: dict[str, Any] = {
    "policy_key": "company_default",
    "policy_version": 1,
    "status": "paused",  # Safe by default until an admin turns it on
    "activated_by": "",
    "activated_at": None,
    "expires_at": "",
    "allowed_templates": ["po_to_order", "new_enquiry"],
    "allowed_triggers": ["customer_po.checked", "quotation.updated", "lead.created"],
    "safe_auto_steps": ["link_matched_case", "attach_verified_evidence", "escalate_overdue_sla"],
    "always_ask_approval": list(LOCKED_APPROVAL_ACTIONS),
    "allowed_field_updates": ["case_link", "internal_notes", "sla_escalation"],
    "routing_default_owner": "Sales Manager",
    "min_match_confidence_pct": 90,
    "daily_action_limit": 25,
    "per_run_action_limit": 5,
    "monthly_budget_limit": 500,
    "business_hours_only": True,
    "escalation_owner": "Manager",
    "permission_guards": {
        "admin_only_rule_activation": True,
        "admin_only_order_approval": True,
        "two_person_check": False,
        "require_live_crm_check": True,
    },
}


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _utc_iso(dt: datetime | None = None) -> str:
    return (dt or _utc_now()).isoformat()


def _parse_iso(raw: Any) -> datetime | None:
    s = str(raw or "").strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError:
        return None


def get_company_policy(company_id: int) -> dict[str, Any]:
    """Return active or saved company automation policy with safe non-technical defaults."""
    cid = int(company_id)
    doc = store.automation_policies.find_one({"company_id": cid, "policy_key": "company_default"})
    conn = connection_repo.get_by_company(cid) or {}
    plan_limit = int(conn.get("monthly_run_limit") or 500)
    if not doc:
        return {
            "company_id": cid,
            **{k: (list(v) if isinstance(v, list) else v) for k, v in _DEFAULT_POLICY.items()},
            "monthly_budget_limit": min(_DEFAULT_POLICY["monthly_budget_limit"], plan_limit) if plan_limit > 0 else 500,
            "always_ask_approval": list(LOCKED_APPROVAL_ACTIONS),
        }
    merged = {**_DEFAULT_POLICY, **doc, "company_id": cid}
    merged["always_ask_approval"] = list(LOCKED_APPROVAL_ACTIONS)
    merged.pop("_id", None)
    return merged


def list_policy_versions(company_id: int) -> list[dict[str, Any]]:
    """Return saved version history snapshots for this company."""
    cid = int(company_id)
    rows = [
        r
        for r in store.automation_policies.find({"company_id": cid})
        if str(r.get("policy_key") or "").startswith("company_v")
    ]
    rows.sort(key=lambda r: int(r.get("policy_version") or 0), reverse=True)
    for r in rows:
        r.pop("_id", None)
    return rows


def save_company_policy(
    *,
    company_id: int,
    actor_name: str,
    updates: dict[str, Any],
    activate: bool | None = None,
) -> dict[str, Any]:
    """Validate and store a new versioned company automation policy without enabling commercial bypasses."""
    cid = int(company_id)
    cur = get_company_policy(cid)
    next_ver = int(cur.get("policy_version") or 0) + 1

    # Strictly enforce whitelist for safe steps & fields (commercial actions stay approval-gated)
    req_steps = [
        str(s).strip()
        for s in (
            updates.get("safe_auto_steps")
            if updates.get("safe_auto_steps") is not None
            else cur.get("safe_auto_steps", [])
        )
    ]
    bad_steps = [s for s in req_steps if s in LOCKED_APPROVAL_ACTIONS]
    if bad_steps:
        raise HTTPException(
            status_code=403,
            detail=f"Safety lock: {', '.join(bad_steps)} always requires your team's approval and cannot run automatically.",
        )
    safe_steps = [s for s in req_steps if s in SAFE_AUTO_STEPS]

    req_fields = [
        str(f).strip()
        for f in (
            updates.get("allowed_field_updates")
            if updates.get("allowed_field_updates") is not None
            else cur.get("allowed_field_updates", [])
        )
    ]
    allowed_fields = [f for f in req_fields if f in SAFE_WRITABLE_FIELDS]

    next_status = str(cur.get("status") or "paused")
    if activate is True:
        conn = connection_repo.get_by_company(cid) or {}
        if conn and conn.get("connection_status") in {"paused", "revoked"}:
            raise HTTPException(
                status_code=403, detail=f"Cannot turn on rules while CRM workspace is {conn['connection_status']}."
            )
        next_status = "active"
    elif activate is False:
        next_status = "paused"
    elif updates.get("status") in {"active", "paused", "draft"}:
        next_status = str(updates["status"])

    req_guards = updates.get("permission_guards")
    cur_guards = dict(cur.get("permission_guards") or _DEFAULT_POLICY["permission_guards"])
    if isinstance(req_guards, dict):
        next_guards = {
            "admin_only_rule_activation": bool(
                req_guards.get("admin_only_rule_activation", cur_guards.get("admin_only_rule_activation", True))
            ),
            "admin_only_order_approval": bool(
                req_guards.get("admin_only_order_approval", cur_guards.get("admin_only_order_approval", True))
            ),
            "two_person_check": bool(req_guards.get("two_person_check", cur_guards.get("two_person_check", False))),
            "require_live_crm_check": bool(
                req_guards.get("require_live_crm_check", cur_guards.get("require_live_crm_check", True))
            ),
        }
    else:
        next_guards = cur_guards

    now_iso = _utc_iso()
    policy_doc = {
        "company_id": cid,
        "policy_key": "company_default",
        "policy_version": next_ver,
        "status": next_status,
        "activated_by": actor_name if next_status == "active" else str(cur.get("activated_by") or actor_name),
        "activated_at": now_iso if next_status == "active" else cur.get("activated_at"),
        "expires_at": str(
            updates.get("expires_at") if updates.get("expires_at") is not None else cur.get("expires_at") or ""
        ).strip(),
        "allowed_templates": [
            str(t).strip()
            for t in (
                updates.get("allowed_templates")
                if updates.get("allowed_templates") is not None
                else cur.get("allowed_templates", [])
            )
            if str(t).strip()
        ],
        "allowed_triggers": [
            str(t).strip()
            for t in (
                updates.get("allowed_triggers")
                if updates.get("allowed_triggers") is not None
                else cur.get("allowed_triggers", [])
            )
            if str(t).strip()
        ],
        "safe_auto_steps": safe_steps,
        "always_ask_approval": list(LOCKED_APPROVAL_ACTIONS),
        "allowed_field_updates": allowed_fields,
        "routing_default_owner": str(
            updates.get("routing_default_owner") or cur.get("routing_default_owner") or "Sales Manager"
        ).strip(),
        "min_match_confidence_pct": max(
            50, min(100, int(updates.get("min_match_confidence_pct") or cur.get("min_match_confidence_pct") or 90))
        ),
        "daily_action_limit": max(
            1, min(500, int(updates.get("daily_action_limit") or cur.get("daily_action_limit") or 25))
        ),
        "per_run_action_limit": max(
            1, min(20, int(updates.get("per_run_action_limit") or cur.get("per_run_action_limit") or 5))
        ),
        "monthly_budget_limit": max(
            1, min(50000, int(updates.get("monthly_budget_limit") or cur.get("monthly_budget_limit") or 500))
        ),
        "business_hours_only": bool(
            updates.get("business_hours_only")
            if updates.get("business_hours_only") is not None
            else cur.get("business_hours_only", True)
        ),
        "escalation_owner": str(updates.get("escalation_owner") or cur.get("escalation_owner") or "Manager").strip(),
        "permission_guards": next_guards,
        "updated_by": actor_name,
        "updated_at": now_iso,
    }

    store.automation_policies.update_one(
        {"company_id": cid, "policy_key": "company_default"},
        {"$set": policy_doc},
        upsert=True,
    )
    version_snap = {**policy_doc, "policy_key": f"company_v{next_ver}"}
    store.automation_policies.update_one(
        {"company_id": cid, "policy_key": version_snap["policy_key"]},
        {"$set": version_snap},
        upsert=True,
    )
    return policy_doc


def set_policy_status(*, company_id: int, actor_name: str, target_status: str) -> dict[str, Any]:
    if target_status not in {"active", "paused"}:
        raise HTTPException(status_code=422, detail="Status must be 'active' or 'paused'.")
    return save_company_policy(
        company_id=company_id,
        actor_name=actor_name,
        updates={},
        activate=(target_status == "active"),
    )


def check_monthly_quota(company_id: int, *, policy: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute current month and daily usage vs limits; never mutates records."""
    cid = int(company_id)
    pol = policy or get_company_policy(cid)
    now = _utc_now()
    period = now.strftime("%Y-%m")
    today_prefix = now.date().isoformat()

    entries = list(store.usage_ledger.find({"company_id": cid, "period": period}))
    used_month = sum(int(e.get("units") or 1) for e in entries)
    used_today = sum(
        int(e.get("units") or 1) for e in entries if str(e.get("created_at") or "").startswith(today_prefix)
    )

    conn = connection_repo.get_by_company(cid) or {}
    plan_limit = int(conn.get("monthly_run_limit") or 500)
    policy_cap = int(pol.get("monthly_budget_limit") or plan_limit or 500)
    effective_month_limit = min(plan_limit, policy_cap) if plan_limit > 0 else policy_cap
    daily_limit = int(pol.get("daily_action_limit") or 25)

    allowed = (used_month < effective_month_limit) and (used_today < daily_limit)
    reason = ""
    if used_month >= effective_month_limit:
        reason = f"Monthly automation allowance reached ({used_month} of {effective_month_limit} credits used)."
    elif used_today >= daily_limit:
        reason = f"Daily automation safety limit reached ({used_today} of {daily_limit} actions today)."

    return {
        "allowed": allowed,
        "used_month": used_month,
        "limit_month": effective_month_limit,
        "used_today": used_today,
        "limit_today": daily_limit,
        "reason": reason,
    }


def get_monthly_plan_usage(company_id: int, *, monthly_limit_override: int | None = None) -> dict[str, Any]:
    """Return company-wide monthly AI run consumption vs plan allowance."""
    cid = int(company_id or 0)
    conn = connection_repo.get_by_company(cid) or {}
    override_val = int(monthly_limit_override or 0)
    plan_limit = override_val if override_val > 0 else int(conn.get("monthly_run_limit") or 500)
    period = _utc_now().strftime("%Y-%m")
    entries = list(store.usage_ledger.find({"company_id": cid, "period": period}))
    used_month = sum(int(e.get("units") or 1) for e in entries)
    remaining = max(0, plan_limit - used_month) if plan_limit > 0 else 999999
    return {
        "period": period,
        "used_month": used_month,
        "limit_month": plan_limit,
        "remaining_month": remaining,
        "exceeded": plan_limit > 0 and used_month >= plan_limit,
    }


def consume_company_ai_run(
    *,
    company_id: int,
    action: str,
    units: int = 1,
    user_id: str = "",
    monthly_limit_override: int | None = None,
    metadata: dict[str, Any] | None = None,
    company_slug: str = "",
) -> dict[str, Any]:
    """Enforce monthly AI run allowance for a company workspace and record consumption."""
    cid = int(company_id or 0)
    if cid <= 0:
        return {"allowed": True, "used_month": 0, "limit_month": 0, "remaining_month": 0}

    units_int = max(1, int(units or 1))
    conn = connection_repo.get_by_company(cid) or {}
    override_val = int(monthly_limit_override or 0)
    plan_limit = override_val if override_val > 0 else int(conn.get("monthly_run_limit") or 500)
    now = _utc_now()
    period = now.strftime("%Y-%m")
    with _USAGE_RUN_LOCK:
        entries = list(store.usage_ledger.find({"company_id": cid, "period": period}))
        used_month = sum(int(e.get("units") or 1) for e in entries)

        if plan_limit > 0 and (used_month + units_int) > plan_limit:
            crm_base = str(conn.get("crm_base_url") or "").rstrip("/")
            slug = str(conn.get("slug") or company_slug or "").strip("/")
            upgrade_hint = f" Upgrade your plan at {crm_base}/{slug}/subscription" if (crm_base and slug) else ""
            raise HTTPException(
                status_code=402,
                detail=(
                    f"Monthly AI run allowance reached ({used_month} / {plan_limit} runs used this month)."
                    f"{upgrade_hint}"
                ),
            )

        store.usage_ledger.insert_one(
            {
                "ledger_id": f"use_{secrets.token_hex(6)}",
                "company_id": cid,
                "period": period,
                "run_id": f"ai_{action}",
                "step_id": str(user_id or ""),
                "action": action,
                "units": units_int,
                "metadata": metadata or {},
                "created_at": now.isoformat(),
            }
        )
        new_used = used_month + units_int
    return {
        "allowed": True,
        "used_month": new_used,
        "limit_month": plan_limit,
        "remaining_month": max(0, plan_limit - new_used) if plan_limit > 0 else 999999,
    }


def enforce_and_record_ai_run(
    account: dict[str, Any],
    *,
    action: str,
    units: int = 1,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Enforce plan monthly AI run allowance (`200`/`500`/`2000`) and meter execution."""
    if not account or account.get("auth_mode") != "crm" or not account.get("company_id"):
        return {"allowed": True, "used_month": 0, "limit_month": 0, "remaining_month": 0}

    return consume_company_ai_run(
        company_id=int(account["company_id"]),
        action=action,
        units=units,
        user_id=str(account.get("crm_user_id") or ""),
        metadata=metadata,
        company_slug=str(account.get("company_slug") or ""),
    )


def evaluate_auto_step_gate(
    *,
    company_id: int,
    action: str,
    case_doc: dict[str, Any] | None = None,
    emergency_stop: bool = False,
) -> dict[str, Any]:
    """
    Day 8 J-402 deterministic stop-gate check run before executing any step automatically:
    1. Emergency Pause off
    2. CRM connection & plan active
    3. Rule status active & not expired
    4. Business hours guard (if enabled)
    5. Action is inside company safe steps (never commercial write without approval)
    6. Monthly / daily allowance remaining
    """
    cid = int(company_id)
    if emergency_stop:
        raise HTTPException(
            status_code=403, detail="Workspace Emergency Stop is turned on. All automatic steps are paused."
        )

    conn = connection_repo.get_by_company(cid) or {}
    if conn and conn.get("connection_status") in {"paused", "revoked"}:
        raise HTTPException(
            status_code=403, detail=f"Workspace CRM link is {conn['connection_status']}; pending steps stopped."
        )

    selected_ai = str(conn.get("selected_ai") or "both")
    if selected_ai not in {"wesal_ai", "both"}:
        raise HTTPException(status_code=403, detail="Current workspace plan does not include Wesal.ai automation.")

    pol = get_company_policy(cid)
    if pol.get("status") != "active":
        raise HTTPException(
            status_code=403, detail="Automation Rules are currently Paused. Turn them on to allow safe automatic steps."
        )

    exp_dt = _parse_iso(pol.get("expires_at"))
    if exp_dt and exp_dt <= _utc_now():
        raise HTTPException(status_code=403, detail="Automation rule schedule has expired and paused safely.")

    if action in LOCKED_APPROVAL_ACTIONS:
        raise HTTPException(
            status_code=403,
            detail=f"Action '{action.replace('_', ' ')}' affects money or customer messages and always requires human approval.",
        )
    if action not in set(pol.get("safe_auto_steps") or []):
        raise HTTPException(
            status_code=403,
            detail=f"Action '{action.replace('_', ' ')}' is not enabled in your Automation Rules.",
        )

    if pol.get("business_hours_only") and not is_within_business_hours(cid):
        raise HTTPException(
            status_code=403, detail="Outside company working hours or on a company holiday — paused safely."
        )

    if case_doc and (case_doc.get("change_impact") and not case_doc["change_impact"].get("resolved")):
        raise HTTPException(status_code=409, detail="Quotation changed in CRM; review changes before continuing.")

    quota = check_monthly_quota(cid, policy=pol)
    if not quota["allowed"]:
        raise HTTPException(status_code=429, detail=quota["reason"])

    return {"allowed": True, "policy": pol, "quota": quota}


def preview_policy_simulation(
    *,
    company_id: int,
    case_id: str = "",
    policy_draft: dict[str, Any] | None = None,
    emergency_stop: bool = False,
) -> dict[str, Any]:
    """
    Day 8 J-401 Dry-Run Mode ('Test Before Turning On'):
    Simulates what would happen on real cases step-by-step with ZERO CRM writes and ZERO customer sends.
    """
    cid = int(company_id)
    base_pol = get_company_policy(cid)
    sim_pol = {**base_pol, **(policy_draft or {})}
    safe_set = set(sim_pol.get("safe_auto_steps") or [])
    quota = check_monthly_quota(cid, policy=sim_pol)
    in_hours = is_within_business_hours(cid)

    if case_id:
        cases = list(store.business_cases.find({"company_id": cid, "case_id": case_id}))
    else:
        cases = list(store.business_cases.find({"company_id": cid}))
        cases.sort(key=lambda c: str(c.get("updated_at") or ""), reverse=True)
        cases = cases[:5]

    if not cases:
        cases = [
            {
                "case_id": "sample_po_case",
                "title": "Sample Customer PO Check",
                "sender_name": "Sample Buyer",
                "status": "ready",
                "workflow_stage": "ready",
                "linking_confidence": 96,
            }
        ]

    case_previews: list[dict[str, Any]] = []
    counts = {"would_run": 0, "would_ask_approval": 0, "would_hold": 0}

    for c in cases:
        readiness = str((c.get("readiness") or {}).get("readiness") or c.get("status") or "ready").lower()
        has_change_pause = bool((c.get("change_impact") or {}) and not (c.get("change_impact") or {}).get("resolved"))
        conf = int(c.get("linking_confidence") or 95)

        steps_preview: list[dict[str, str]] = []

        def _classify_step(
            step_name: str,
            action_key: str,
            *,
            needs_approval: bool = False,
            custom_hold: str = "",
            out_steps: list[dict[str, str]] = steps_preview,
        ) -> None:
            if emergency_stop:
                st, reason = "would_hold", "Paused because Emergency Stop is ON."
            elif custom_hold:
                st, reason = "would_hold", custom_hold
            elif needs_approval or action_key in LOCKED_APPROVAL_ACTIONS:
                st, reason = (
                    "would_ask_approval",
                    "Always waits for team approval before changing CRM money records or replying.",
                )
            elif not quota["allowed"]:
                st, reason = "would_hold", quota["reason"]
            elif sim_pol.get("business_hours_only") and not in_hours:
                st, reason = "would_hold", "Waiting for company office hours (or non-holiday day)."
            elif action_key in safe_set:
                st, reason = "would_run", "Allowed in your safe automation rules."
            else:
                st, reason = "would_hold", "Auto-step is turned off in your rules."
            counts[st] += 1
            out_steps.append({"step_title": step_name, "action": action_key, "outcome": st, "reason": reason})

        link_hold = (
            "Low match confidence or needs review."
            if (readiness in {"blocked", "needs_review"} and conf < int(sim_pol.get("min_match_confidence_pct") or 90))
            else ""
        )
        _classify_step("1. Match Customer & Quotation", "link_matched_case", custom_hold=link_hold)
        _classify_step(
            "2. Check PO Proof & Assign Owner",
            "assign_routing_owner",
            custom_hold=(
                "Waiting for PO mismatch / missing info fix."
                if readiness in {"blocked", "missing_information"}
                else ("Quotation updated in CRM — review changes first." if has_change_pause else "")
            ),
        )
        _classify_step("3. Create Proforma Invoice in CRM", "create_proforma_invoice", needs_approval=True)
        _classify_step("4. Create Sales Order in CRM", "create_sales_order", needs_approval=True)
        _classify_step("5. Reply to Customer (WhatsApp / Email)", "send_customer_message", needs_approval=True)

        case_previews.append(
            {
                "case_id": str(c.get("case_id") or ""),
                "case_title": str(c.get("title") or c.get("sender_name") or c.get("case_id") or "Case"),
                "readiness": readiness,
                "steps": steps_preview,
            }
        )

    return {
        "dry_run": True,
        "crm_writes": 0,
        "messages_sent": 0,
        "note": "Test preview only — nothing was changed in your CRM or sent to any customer.",
        "summary": counts,
        "cases": case_previews,
    }


def run_safe_auto_steps_for_case(
    *,
    company_id: int,
    case_id: str,
    action: str,
    emergency_stop: bool = False,
) -> dict[str, Any]:
    """Execute one bounded non-commercial step on a case after passing all Day 8 J-402 gates."""
    cid = int(company_id)
    case_doc = store.business_cases.find_one({"company_id": cid, "case_id": case_id})
    if not case_doc:
        raise HTTPException(status_code=404, detail="Case not found in this workspace.")

    gate = evaluate_auto_step_gate(
        company_id=cid,
        action=action,
        case_doc=case_doc,
        emergency_stop=emergency_stop,
    )
    pol = gate["policy"]
    now_iso = _utc_iso()

    patch: dict[str, Any] = {"updated_at": now_iso, "last_auto_action": action, "last_auto_action_at": now_iso}
    note = ""
    if action == "assign_routing_owner":
        owner = str(pol.get("routing_default_owner") or "Sales Manager")
        patch["owner_name"] = owner
        note = f"Assigned case owner to {owner} via Automation Rule v{pol.get('policy_version', 1)}."
    elif action == "attach_verified_evidence":
        patch["evidence_attached_at"] = now_iso
        note = "Marked verified PO proof lines ready for approver review."
    elif action == "link_matched_case":
        patch["auto_linked_verified"] = True
        note = "Confirmed high-confidence customer & quotation link."
    else:
        note = f"Ran safe step: {action.replace('_', ' ')}."

    store.business_cases.update_one({"company_id": cid, "case_id": case_id}, {"$set": patch})
    record_usage(
        company_id=cid,
        action=f"auto:{action}",
        run_id=str(case_doc.get("workflow_run_id") or case_id),
        step_id=action,
        metadata={"policy_version": pol.get("policy_version", 1), "case_id": case_id},
    )
    fresh_quota = check_monthly_quota(cid, policy=pol)
    return {"status": "executed", "case_id": case_id, "action": action, "summary": note, "quota": fresh_quota}
