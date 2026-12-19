"""Day 13 & Day 14 Services: Bell Notifications, Safe Batch Approve, Daily Digest, CSV Export & Self-Fix Diagnostics."""

from __future__ import annotations

import csv
import io
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException

from app.connectors.crm_client import CrmApiClient, CrmClientError
from app.core.db import store
from app.core.utils import role_tier, utc_iso
from app.repositories.connections import connection_repo
from app.services.autonomy_policy import check_monthly_quota, get_company_policy
from app.services.metrics_outcomes import compute_company_kpis, verify_case_business_outcomes
from app.services.sla_monitor import get_sla_policy, is_within_business_hours
from app.services.workflow_orchestrator import decide_and_execute_approval

SAFE_BATCH_ACTIONS: frozenset[str] = frozenset(
    {
        "send_customer_reply",
        "send_clarification",
        "inbox_reply",
        "create_or_update_lead",
        "update_lead_stage",
    }
)

FORBIDDEN_BATCH_ACTIONS: frozenset[str] = frozenset(
    {
        "create_proforma_invoice",
        "create_sales_order",
        "approve_po_mismatch_override",
        "update_pricing_or_terms",
    }
)

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def csv_safe_cell(value: Any) -> str:
    """Escape leading spreadsheet formula triggers (=, +, -, @, tab, cr) safely before CSV export."""
    raw = str("" if value is None else value)
    stripped = raw.lstrip(" ")
    if stripped.startswith(_FORMULA_PREFIXES):
        return f"'{raw}"
    return raw


def _extract_approvals(res: Any) -> list[dict[str, Any]]:
    if not isinstance(res, dict):
        return []
    data = res.get("data")
    if isinstance(data, dict) and isinstance(data.get("items"), list):
        return [row for row in data["items"] if isinstance(row, dict)]
    if isinstance(res.get("items"), list):
        return [row for row in res["items"] if isinstance(row, dict)]
    return []


async def get_topbar_notifications(
    *,
    account: dict[str, Any],
    client: CrmApiClient | None,
) -> dict[str, Any]:
    """Return compact company-scoped notification feed for the topbar bell dropdown."""
    cid = int(account["company_id"])
    crm_degraded = client is None
    approvals: list[dict[str, Any]] = []

    if client is not None:
        try:
            a_res = await client.list_approvals(decision="pending", limit=20)
            approvals = _extract_approvals(a_res)
        except Exception:
            crm_degraded = True

    open_alerts = [a for a in store.sla_alerts.find({"company_id": cid}) if a.get("status") == "open"]
    open_alerts.sort(
        key=lambda a: (0 if a.get("level") == "escalated" else 1, -int(a.get("elapsed_business_minutes") or 0))
    )
    open_exceptions = [
        e for e in store.workflow_exceptions.find({"company_id": cid}) if e.get("status") in {"open", "retrying"}
    ]
    from app.services.po_checker_settings import get_po_checker_settings

    po_cfg = get_po_checker_settings(cid)
    auto_po_cases = [
        c
        for c in store.business_cases.find({"company_id": cid})
        if c.get("auto_ingested")
        and (
            (c.get("status") == "ready" and po_cfg.get("notify_on_ready", True))
            or (c.get("status") == "blocked" and po_cfg.get("notify_on_mismatch", True))
            or c.get("status") == "needs_review"
        )
    ]
    auto_po_cases.sort(key=lambda c: str(c.get("updated_at") or ""), reverse=True)

    items: list[dict[str, Any]] = []
    for po_case in auto_po_cases[:4]:
        st = str(po_case.get("status") or "")
        if st == "blocked":
            tone, badge = "red", "PO Mismatch"
        elif st == "ready":
            tone, badge = "green", "WhatsApp PO Ready"
        else:
            tone, badge = "amber", "PO Needs Review"
        readiness = po_case.get("readiness") if isinstance(po_case.get("readiness"), dict) else {}
        next_steps = readiness.get("next_steps") if isinstance(readiness.get("next_steps"), list) else []
        detail_msg = str(
            (next_steps[0] if next_steps else "")
            or (f"From {po_case.get('sender_name')}" if po_case.get("sender_name") else "Auto-checked via WhatsApp")
        )
        items.append(
            {
                "kind": "auto_po",
                "tone": tone,
                "badge": badge,
                "title": str(po_case.get("title") or po_case.get("case_id") or "WhatsApp PO"),
                "detail": detail_msg[:120],
                "href": "/admin/cases",
            }
        )
    for exc in open_exceptions[:3]:
        items.append(
            {
                "kind": "exception",
                "tone": "red",
                "badge": "Send Issue",
                "title": str(exc.get("action") or "CRM Update").replace("_", " ").title(),
                "detail": str(exc.get("readable_reason") or "Click to verify status in CRM safely"),
                "href": "/admin/exceptions",
            }
        )
    for app in approvals[:4]:
        items.append(
            {
                "kind": "approval",
                "tone": "blue",
                "badge": "Approval",
                "title": str(
                    app.get("title") or str(app.get("action") or "Pending Approval").replace("_", " ").title()
                ),
                "detail": str(app.get("case_id") and f"Case {app['case_id']}" or "Waiting for your review"),
                "href": "/admin/approval",
            }
        )
    for alert in open_alerts[:3]:
        is_esc = alert.get("level") == "escalated"
        items.append(
            {
                "kind": "delay",
                "tone": "red" if is_esc else "amber",
                "badge": "Urgent Delay" if is_esc else "Slow Task",
                "title": str(alert.get("case_title") or alert.get("case_id") or "Delayed Case"),
                "detail": str(alert.get("summary") or "Waiting past target response time"),
                "href": "/admin/monitoring",
            }
        )

    total_count = len(approvals) + len(open_alerts) + len(open_exceptions) + len(auto_po_cases)
    return {
        "total_count": total_count,
        "pending_approvals": len(approvals),
        "open_delays": len(open_alerts),
        "open_exceptions": len(open_exceptions),
        "auto_po_alerts": len(auto_po_cases),
        "crm_degraded": crm_degraded,
        "items": items[:10],
    }


async def batch_approve_safe_replies(
    *,
    account: dict[str, Any],
    client: CrmApiClient,
    approval_ids: list[str],
    reason: str = "",
) -> dict[str, Any]:
    """
    Safely batch-approve ONLY low-risk customer replies & lead enquiries.
    Strictly forbids commercial Proforma Invoice, Sales Order, and PO Mismatch Override approvals.
    """
    cid = int(account["company_id"])
    uid = int(account.get("crm_user_id") or 0)
    role_name = str(account.get("role_name") or "")

    clean_ids: list[str] = []
    for raw in approval_ids:
        val = str(raw or "").strip()
        if val and val not in clean_ids:
            clean_ids.append(val)
    if not clean_ids:
        raise HTTPException(status_code=422, detail="Select at least one customer reply or enquiry to approve.")
    if len(clean_ids) > 25:
        raise HTTPException(status_code=422, detail="Please batch-approve at most 25 replies at one time.")

    try:
        pending_res = await client.list_approvals(decision="pending", limit=100)
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    pending_rows = _extract_approvals(pending_res)
    by_id = {str(r.get("approval_id") or r.get("id") or ""): r for r in pending_rows}

    pol = get_company_policy(cid)
    two_person = bool((pol.get("permission_guards") or {}).get("two_person_check", False))

    # Pre-validate ALL items atomically before executing any write
    for aid in clean_ids:
        row = by_id.get(aid)
        if not row:
            raise HTTPException(status_code=404, detail=f"Pending approval {aid} was not found or is already decided.")
        act = str(row.get("action") or "").strip().lower()
        if act in FORBIDDEN_BATCH_ACTIONS or act not in SAFE_BATCH_ACTIONS:
            raise HTTPException(
                status_code=403,
                detail=(
                    f"Action '{act or aid}' requires single-item review and cannot be batch-approved. "
                    "Only customer replies and enquiry updates allow batch approval."
                ),
            )
        if two_person and uid and int(row.get("requested_by_user_id") or 0) == uid:
            raise HTTPException(
                status_code=403,
                detail=f"Two-person check is active: another teammate must approve {aid}.",
            )

    approved_results: list[dict[str, Any]] = []
    for aid in clean_ids:
        res = await decide_and_execute_approval(
            company_id=cid,
            crm_user_id=uid,
            client=client,
            approval_id=aid,
            decision="approved",
            reason=reason or "Batch approved low-risk reply",
            role_name=role_name,
        )
        approved_results.append({"approval_id": aid, "result": res.get("result")})

    return {
        "approved_count": len(approved_results),
        "approved": approved_results,
    }


async def build_daily_digest(
    *,
    account: dict[str, Any],
    client: CrmApiClient | None,
    emergency_stop: bool,
) -> dict[str, Any]:
    """Generate a clear 10:00 AM business summary respecting company SLA calendar & holidays."""
    cid = int(account["company_id"])
    sla_policy = get_sla_policy(cid)
    within_hours = is_within_business_hours(cid)
    crm_degraded = client is None

    approvals: list[dict[str, Any]] = []
    if client is not None:
        try:
            a_res = await client.list_approvals(decision="pending", limit=50)
            approvals = _extract_approvals(a_res)
        except Exception:
            crm_degraded = True

    cases = list(store.business_cases.find({"company_id": cid}))
    blocked_pos = [
        c
        for c in cases
        if str(c.get("workflow_stage") or "").lower() != "completed"
        and str((c.get("readiness") or {}).get("readiness") or c.get("status") or "").lower()
        in {"blocked", "missing_information", "needs_review"}
    ]
    overdue_handoffs = [
        c for c in cases if c.get("handoff_task_id") and str(c.get("handoff_task_status") or "").lower() != "completed"
    ]
    open_alerts = [a for a in store.sla_alerts.find({"company_id": cid}) if a.get("status") == "open"]
    escalated_delays = [a for a in open_alerts if a.get("level") == "escalated"]

    company_name = str(account.get("company_name") or f"Org {cid}")
    cal_note = "Inside company working hours" if within_hours else "Outside working hours / Company Holiday"
    lines = [
        f"Morning Summary — {company_name}",
        f"Calendar: {cal_note} ({sla_policy.get('timezone', 'Asia/Kolkata')})",
        f"- Pending Approvals: {len(approvals)}",
        f"- Blocked / Mismatch POs: {len(blocked_pos)}",
        f"- Open Team Handoffs: {len(overdue_handoffs)}",
        f"- Urgent Delays: {len(escalated_delays)}",
    ]
    if emergency_stop:
        lines.append("- Notice: Emergency Automation Pause is currently ON.")

    highlights = [
        {
            "label": "Pending Approvals",
            "count": len(approvals),
            "href": "/admin/approval",
        },
        {
            "label": "Blocked / Missing POs",
            "count": len(blocked_pos),
            "href": "/admin/cases",
        },
        {
            "label": "Open Team Handoffs",
            "count": len(overdue_handoffs),
            "href": "/admin/cases",
        },
        {
            "label": "Urgent Delays",
            "count": len(escalated_delays),
            "href": "/admin/monitoring",
        },
    ]

    return {
        "company_id": cid,
        "generated_at": utc_iso(),
        "within_business_hours": within_hours,
        "calendar_note": cal_note,
        "crm_degraded": crm_degraded,
        "counts": {
            "pending_approvals": len(approvals),
            "blocked_pos": len(blocked_pos),
            "overdue_handoffs": len(overdue_handoffs),
            "escalated_delays": len(escalated_delays),
        },
        "highlights": highlights,
        "summary_text": "\n".join(lines),
    }


def save_daily_digest_snapshot(cid: int, digest: dict[str, Any], actor_name: str) -> dict[str, Any]:
    day_key = datetime.now(UTC).strftime("%Y-%m-%d")
    snap_key = f"digest_{day_key}"
    payload = {
        "company_id": int(cid),
        "snapshot_key": snap_key,
        "recorded_by": actor_name,
        "digest": digest,
        "updated_at": utc_iso(),
    }
    store.crm_snapshots.update_one(
        {"company_id": int(cid), "snapshot_key": snap_key},
        {"$set": payload},
        upsert=True,
    )
    return {"snapshot_key": snap_key, **digest}


def export_company_metrics_csv(company_id: int) -> bytes:
    """Export company KPIs & confirmed CRM outcomes cleanly as UTF-8 CSV with formula-injection protection."""
    cid = int(company_id)
    kpis = compute_company_kpis(cid)
    outcomes = verify_case_business_outcomes(cid)

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow([csv_safe_cell("Section"), csv_safe_cell("Name"), csv_safe_cell("Value"), csv_safe_cell("Details")])

    kpi_rows = [
        (
            "KPI",
            "Cases Linked Correctly (%)",
            kpis.get("cases_linked_correctly_pct", 0),
            f"{kpis.get('cases_linked_correctly_count', 0)} of {kpis.get('total_cases', 0)}",
        ),
        ("KPI", "PO Details Fixed", kpis.get("extraction_corrections_required", 0), "Manual overrides"),
        ("KPI", "Completed Deals", kpis.get("completed_cases", 0), f"{kpis.get('blocked_cases', 0)} waiting/blocked"),
        ("KPI", "Median Completion", kpis.get("median_completion_label", "-"), ""),
        ("KPI", "Avg Approval Wait", kpis.get("avg_approval_wait_label", "-"), ""),
        (
            "KPI",
            "Duplicate Incidents",
            kpis.get("duplicate_incidents", 0),
            f"{kpis.get('duplicate_prevented_count', 0)} stopped",
        ),
        ("KPI", "Human Touches / Run", kpis.get("human_interventions_per_run", 0), ""),
        ("KPI", "Credits / Completed Deal", kpis.get("cost_per_completed_case", 0), ""),
    ]
    for sec, name, val, det in kpi_rows:
        writer.writerow([csv_safe_cell(sec), csv_safe_cell(name), csv_safe_cell(val), csv_safe_cell(det)])

    writer.writerow([])
    writer.writerow(
        [
            csv_safe_cell("Outcome Case ID"),
            csv_safe_cell("Case Title"),
            csv_safe_cell("Quote"),
            csv_safe_cell("PI Number"),
            csv_safe_cell("Order Number"),
            csv_safe_cell("Status"),
        ]
    )
    for row in outcomes.get("recent_outcomes") or []:
        writer.writerow(
            [
                csv_safe_cell(row.get("case_id", "")),
                csv_safe_cell(row.get("title", "")),
                csv_safe_cell(row.get("quote_number", "")),
                csv_safe_cell(row.get("pi_number", "")),
                csv_safe_cell(row.get("order_number", "")),
                csv_safe_cell(row.get("confirmed_outcome", "")),
            ]
        )

    return ("\ufeff" + buf.getvalue()).encode("utf-8")


async def build_self_fix_diagnostics(
    *,
    account: dict[str, Any],
    client: CrmApiClient | None,
    emergency_stop: bool,
) -> dict[str, Any]:
    """Return plain-English self-service troubleshooter cards with 1-click fix links."""
    cid = int(account["company_id"])
    tier = role_tier(account)
    conn = connection_repo.get_by_company(cid)
    quota = check_monthly_quota(cid)
    policy = get_company_policy(cid)
    open_exc = [
        e for e in store.workflow_exceptions.find({"company_id": cid}) if e.get("status") in {"open", "retrying"}
    ]

    cards: list[dict[str, Any]] = []

    if emergency_stop:
        cards.append(
            {
                "key": "emergency_stop",
                "severity": "red",
                "title": "All Automation Is Currently Paused",
                "explanation": "Emergency Stop is switched ON, so no auto-steps or scheduled customer messages can run.",
                "fix_label": "Open Safety & Resume" if tier == "admin" else "Ask Admin to Resume",
                "fix_href": "/admin/security",
            }
        )

    if client is None or account.get("auth_mode") != "crm":
        cards.append(
            {
                "key": "crm_session",
                "severity": "amber",
                "title": "CRM Session Needs Reconnect",
                "explanation": "Your browser link to CRM expired or was opened outside CRM.",
                "fix_label": "Check Account Link",
                "fix_href": "/admin/profile",
            }
        )
    else:
        try:
            ch = await client.get_channel_status()
            data = (ch.get("data") if isinstance(ch, dict) else {}) or {}
            wa_ok = bool((data.get("whatsapp") or {}).get("connected"))
            em_ok = bool((data.get("email") or data.get("gmail") or {}).get("connected"))
            if not wa_ok and not em_ok:
                cards.append(
                    {
                        "key": "channels_disconnected",
                        "severity": "amber",
                        "title": "WhatsApp & Gmail Are Not Connected",
                        "explanation": "Approved replies cannot go out until at least one messaging channel is linked in CRM.",
                        "fix_label": "Connect Channel",
                        "fix_href": "/admin/channels",
                    }
                )
        except Exception:
            cards.append(
                {
                    "key": "crm_unreachable",
                    "severity": "red",
                    "title": "Cannot Reach CRM Server Right Now",
                    "explanation": "Wesal.ai could not reach your CRM backend. Make sure the CRM service is running, then click Refresh.",
                    "fix_label": "Check System Status",
                    "fix_href": "/admin/health",
                }
            )

    rem_month = max(0, int(quota.get("limit_month") or 0) - int(quota.get("used_month") or 0))
    rem_today = max(0, int(quota.get("limit_today") or 0) - int(quota.get("used_today") or 0))
    if not quota.get("allowed", True) or rem_month <= 10 or rem_today <= 0:
        cards.append(
            {
                "key": "quota_low",
                "severity": "amber",
                "title": "Daily or Monthly Automation Limit Almost Full",
                "explanation": f"Today left: {rem_today} | Month left: {rem_month}.",
                "fix_label": "Review Limits",
                "fix_href": "/admin/rules",
            }
        )

    if policy.get("status") != "active":
        cards.append(
            {
                "key": "rules_paused",
                "severity": "blue",
                "title": "Safe Background Automation Is Paused",
                "explanation": "Manual checks and approvals work fine, while background auto-linking stays off until turned ON.",
                "fix_label": "Review Automation Rules",
                "fix_href": "/admin/rules",
            }
        )

    if open_exc:
        cards.append(
            {
                "key": "open_exceptions",
                "severity": "red",
                "title": f"{len(open_exc)} Step(s) Had a Temporary Send Error",
                "explanation": "Check CRM status safely first so completed invoices/orders are never duplicated.",
                "fix_label": "Open Recovery Queue",
                "fix_href": "/admin/exceptions",
            }
        )

    if conn and conn.get("connection_status") in {"paused", "revoked"}:
        cards.append(
            {
                "key": "workspace_paused",
                "severity": "red",
                "title": f"Workspace Link Is {str(conn.get('connection_status')).title()}",
                "explanation": "An admin paused this workspace connection in CRM Plan Settings.",
                "fix_label": "View Account Status",
                "fix_href": "/admin/profile",
            }
        )

    healthy = len(cards) == 0
    return {
        "healthy": healthy,
        "cards": cards,
        "summary": (
            "Everything looks healthy — CRM connection, channels, limits, and rules have no issues."
            if healthy
            else f"{len(cards)} item(s) need attention — pick a quick fix below."
        ),
    }
