"""Day 10: Role-Tailored 'My Day' Action Hub & Guided 3-Step Setup Summary."""

from __future__ import annotations

import asyncio
from typing import Any

from app.connectors.crm_client import CrmApiClient
from app.core.db import store
from app.core.utils import role_tier
from app.repositories.connections import connection_repo

_NEED_ATTENTION_STAGES = {
    "blocked",
    "missing_information",
    "needs_review",
    "waiting_clarification_reply",
    "waiting_clarification_approval",
    "waiting_override_approval",
    "paused_change_impact",
    "order_failed_resumable",
    "failed",
}

_ROLE_GREETINGS: dict[str, str] = {
    "admin": "Everything important across approvals, delays, and company safety — in one view.",
    "manager": "Your team's urgent approvals, delayed customer replies, and active POs.",
    "member": "Focus on today's customer messages, PO checks, and follow-ups.",
}

_ROLE_LABELS: dict[str, str] = {
    "admin": "Workspace Admin · Full Control",
    "manager": "Sales Manager · Team Queue",
    "member": "Sales Desk · Daily Tasks",
}


def _extract_approvals(res: Any) -> list[dict[str, Any]]:
    if not isinstance(res, dict):
        return []
    data = res.get("data")
    if isinstance(data, dict):
        items = data.get("items") or data.get("approvals")
        if isinstance(items, list):
            return [row for row in items if isinstance(row, dict)]
    raw_items = res.get("items") or res.get("approvals")
    if isinstance(raw_items, list):
        return [row for row in raw_items if isinstance(row, dict)]
    return []


def _extract_channels(res: Any) -> tuple[bool, bool, str]:
    if not isinstance(res, dict):
        return False, False, ""
    data = res.get("data")
    if not isinstance(data, dict):
        data = res
    wa = data.get("whatsapp") if isinstance(data.get("whatsapp"), dict) else {}
    em = data.get("email") if isinstance(data.get("email"), dict) else {}
    gm = data.get("gmail") if isinstance(data.get("gmail"), dict) else {}
    wa_ok = bool(wa.get("connected"))
    em_ok = bool(em.get("connected") or gm.get("connected"))
    parts: list[str] = []
    if wa_ok:
        parts.append("WhatsApp")
    if em_ok:
        parts.append("Gmail")
    return wa_ok, em_ok, " & ".join(parts)


def _needs_attention(case_doc: dict[str, Any]) -> bool:
    wf = str(case_doc.get("workflow_stage") or "").lower()
    if wf == "completed" or str(case_doc.get("handoff_task_status") or "").lower() == "completed":
        return False
    st = str((case_doc.get("readiness") or {}).get("readiness") or case_doc.get("status") or "").lower()
    return wf in _NEED_ATTENTION_STAGES or st in _NEED_ATTENTION_STAGES


def _is_open_case(case_doc: dict[str, Any]) -> bool:
    wf = str(case_doc.get("workflow_stage") or "").lower()
    hs = str(case_doc.get("handoff_task_status") or "").lower()
    return wf != "completed" and hs != "completed"


async def build_my_day_summary(
    *,
    account: dict[str, Any],
    client: CrmApiClient | None,
    emergency_stop: bool,
) -> dict[str, Any]:
    """Assemble role-tailored 'My Day' summary, 3-step setup status, and urgent queue safely."""
    cid = int(account["company_id"])
    tier = role_tier(account)

    conn = connection_repo.get_by_company(cid)
    sla_doc = store.sla_policies.find_one({"company_id": cid})
    policy_doc = store.automation_policies.find_one({"company_id": cid, "policy_key": "company_default"})

    cases = list(store.business_cases.find({"company_id": cid}))
    open_cases = [c for c in cases if _is_open_case(c)]
    attention_cases = [c for c in cases if _needs_attention(c)]

    open_alerts = [a for a in store.sla_alerts.find({"company_id": cid}) if a.get("status") == "open"]
    escalated_alerts = [a for a in open_alerts if a.get("level") == "escalated"]
    open_exceptions = [
        e for e in store.workflow_exceptions.find({"company_id": cid}) if e.get("status") in {"open", "retrying"}
    ]

    pending_approvals: list[dict[str, Any]] = []
    wa_connected = False
    email_connected = False
    channels_label = ""
    crm_degraded = client is None

    if client is not None:
        approvals_res, channel_res = await asyncio.gather(
            client.list_approvals(decision="pending", limit=50),
            client.get_channel_status(),
            return_exceptions=True,
        )
        if isinstance(approvals_res, Exception):
            crm_degraded = True
        else:
            pending_approvals = _extract_approvals(approvals_res)

        if isinstance(channel_res, Exception):
            crm_degraded = True
        else:
            wa_connected, email_connected, channels_label = _extract_channels(channel_res)

    crm_link_done = account.get("auth_mode") == "crm" and (
        conn is None or conn.get("connection_status", "active") == "active"
    )
    channels_done = wa_connected or email_connected
    has_calendar = sla_doc is not None
    rules_active = bool(policy_doc and policy_doc.get("status") == "active")
    calendar_rules_done = has_calendar and rules_active

    if channels_done:
        ch_detail = f"{channels_label} ready for customer replies"
        ch_cta = "Connected"
    elif crm_degraded:
        ch_detail = "CRM is offline right now — connect or verify once CRM is running"
        ch_cta = "Check Channels"
    else:
        ch_detail = "Link your company WhatsApp or Gmail inside CRM Integrations"
        ch_cta = "Open Channels"

    if calendar_rules_done:
        rules_detail = "Office hours and daily safety limits are turned on"
        rules_cta = "Ready"
    elif not has_calendar:
        rules_detail = "Pick your company working hours & Indian holidays so timers stay accurate"
        rules_cta = "Set Office Hours"
    else:
        rules_detail = "Review your daily caps and switch safe automation rules ON"
        rules_cta = "Turn On Rules"

    setup_checklist = [
        {
            "key": "crm_link",
            "step_number": 1,
            "title": "CRM Account Linked",
            "detail": (
                f"Connected to {account.get('company_name') or 'CRM Workspace'}"
                if crm_link_done
                else "Open Wesal.ai from your CRM sidebar to connect"
            ),
            "done": crm_link_done,
            "href": "/admin/profile",
            "cta_label": "Connected" if crm_link_done else "Check Link",
        },
        {
            "key": "channels",
            "step_number": 2,
            "title": "WhatsApp or Email Ready",
            "detail": ch_detail,
            "done": channels_done,
            "href": "/admin/channels",
            "cta_label": ch_cta,
        },
        {
            "key": "calendar_and_rules",
            "step_number": 3,
            "title": "Office Hours & Safe Rules",
            "detail": rules_detail,
            "done": calendar_rules_done,
            "href": "/admin/monitoring" if not has_calendar else "/admin/rules",
            "cta_label": rules_cta,
        },
    ]
    setup_done_count = sum(1 for item in setup_checklist if item["done"])

    delays_total = len(open_alerts) + len(open_exceptions)
    delays_href = "/admin/exceptions" if len(open_exceptions) > len(open_alerts) else "/admin/monitoring"

    if tier == "admin":
        safety_state = "STOPPED" if emergency_stop else ("ON" if rules_active else "PAUSED")
        safety_tone = "red" if emergency_stop else ("green" if rules_active else "neutral")
        action_cards = [
            {
                "key": "pending_approvals",
                "title": "Waiting for Your Approval",
                "count": len(pending_approvals),
                "display_value": str(len(pending_approvals)),
                "hint": "Orders & customer replies waiting for sign-off",
                "cta_label": "Review Approvals",
                "href": "/admin/approval",
                "tone": "blue" if pending_approvals else "neutral",
            },
            {
                "key": "needs_attention",
                "title": "POs & Cases to Check",
                "count": len(attention_cases),
                "display_value": str(len(attention_cases)),
                "hint": "Missing info, price differences, or customer wait",
                "cta_label": "Open Cases",
                "href": "/admin/cases",
                "tone": "amber" if attention_cases else "neutral",
            },
            {
                "key": "overdue_followups",
                "title": "Overdue & Send Issues",
                "count": delays_total,
                "display_value": str(delays_total),
                "hint": "Delayed follow-ups or messages needing retry",
                "cta_label": "Fix Now",
                "href": delays_href,
                "tone": "red" if (escalated_alerts or open_exceptions) else ("amber" if open_alerts else "neutral"),
            },
            {
                "key": "safety_rules",
                "title": "Automation Safety",
                "count": 1 if rules_active and not emergency_stop else 0,
                "display_value": safety_state,
                "hint": "Emergency pause is ON" if emergency_stop else "Control daily auto-tasks & spending limits",
                "cta_label": "Safety Rules" if not emergency_stop else "Emergency Stop",
                "href": "/admin/security" if emergency_stop else "/admin/rules",
                "tone": safety_tone,
            },
        ]
    elif tier == "manager":
        action_cards = [
            {
                "key": "pending_approvals",
                "title": "Team Approvals Waiting",
                "count": len(pending_approvals),
                "display_value": str(len(pending_approvals)),
                "hint": "Quotations, orders & customer messages to approve",
                "cta_label": "Review Queue",
                "href": "/admin/approval",
                "tone": "blue" if pending_approvals else "neutral",
            },
            {
                "key": "needs_attention",
                "title": "POs Needing Review",
                "count": len(attention_cases),
                "display_value": str(len(attention_cases)),
                "hint": "Orders paused for missing details or changes",
                "cta_label": "Check Cases",
                "href": "/admin/cases",
                "tone": "amber" if attention_cases else "neutral",
            },
            {
                "key": "overdue_followups",
                "title": "Delayed Follow-ups",
                "count": delays_total,
                "display_value": str(delays_total),
                "hint": "Cases waiting longer than target response time",
                "cta_label": "View Delays",
                "href": delays_href,
                "tone": "red" if (escalated_alerts or open_exceptions) else ("amber" if open_alerts else "neutral"),
            },
            {
                "key": "team_work",
                "title": "Active Team Cases",
                "count": len(open_cases),
                "display_value": str(len(open_cases)),
                "hint": "Open customer deals currently moving forward",
                "cta_label": "Open Inbox",
                "href": "/admin/inbox",
                "tone": "green" if open_cases else "neutral",
            },
        ]
    else:
        action_cards = [
            {
                "key": "needs_attention",
                "title": "Cases Needing Your Reply",
                "count": len(attention_cases),
                "display_value": str(len(attention_cases)),
                "hint": "Draft a quick update or double-check PO details",
                "cta_label": "Open Cases",
                "href": "/admin/cases",
                "tone": "amber" if attention_cases else "neutral",
            },
            {
                "key": "my_work",
                "title": "Open Customer Threads",
                "count": len(open_cases),
                "display_value": str(len(open_cases)),
                "hint": "Active WhatsApp & Gmail customer conversations",
                "cta_label": "Open AI Inbox",
                "href": "/admin/inbox",
                "tone": "blue" if open_cases else "neutral",
            },
            {
                "key": "pending_approvals",
                "title": "Waiting on Manager",
                "count": len(pending_approvals),
                "display_value": str(len(pending_approvals)),
                "hint": "Orders or replies submitted for manager sign-off",
                "cta_label": "Check Status",
                "href": "/admin/approval",
                "tone": "neutral",
            },
            {
                "key": "help_ask",
                "title": "Ask Wesal Assistant",
                "count": 1,
                "display_value": "Ready",
                "hint": "Compare quotes, draft replies, or search leads",
                "cta_label": "Open Desk",
                "href": "/admin/desk",
                "tone": "green",
            },
        ]

    priority_items: list[dict[str, Any]] = []
    for exc in open_exceptions[:2]:
        priority_items.append(
            {
                "kind": "send_issue",
                "badge": "Needs Retry",
                "tone": "red",
                "title": str(exc.get("action") or "CRM Update").replace("_", " ").title(),
                "subtitle": str(exc.get("readable_reason") or "Temporary CRM send issue — click to retry safely"),
                "href": "/admin/exceptions",
                "cta_label": "Recover",
            }
        )
    for alert in escalated_alerts[:2]:
        if len(priority_items) >= 4:
            break
        priority_items.append(
            {
                "kind": "delay",
                "badge": "Urgent Delay",
                "tone": "red",
                "title": str(alert.get("case_title") or alert.get("case_id") or "Delayed Case"),
                "subtitle": str(alert.get("summary") or "Waiting past target response time"),
                "href": "/admin/monitoring",
                "cta_label": "Check Delay",
            }
        )
    for app in pending_approvals[:2]:
        if len(priority_items) >= 4:
            break
        title = str(
            app.get("title")
            or app.get("summary")
            or str(app.get("action_type") or "Approval Request").replace("_", " ").title()
        )
        priority_items.append(
            {
                "kind": "approval",
                "badge": "Approval",
                "tone": "blue",
                "title": title,
                "subtitle": str(app.get("reason") or app.get("entity_label") or "Waiting for team sign-off"),
                "href": "/admin/approval",
                "cta_label": "Review",
            }
        )
    for case_doc in attention_cases[:2]:
        if len(priority_items) >= 4:
            break
        priority_items.append(
            {
                "kind": "case",
                "badge": "Check PO",
                "tone": "amber",
                "title": str(case_doc.get("title") or case_doc.get("case_id") or "Customer Case"),
                "subtitle": str(
                    case_doc.get("next_action_summary")
                    or case_doc.get("customer_name")
                    or "Needs quick review before creating an order"
                ),
                "href": "/admin/cases",
                "cta_label": "Open Case",
            }
        )

    return {
        "role_tier": tier,
        "role_label": _ROLE_LABELS.get(tier, _ROLE_LABELS["member"]),
        "role_greeting": _ROLE_GREETINGS.get(tier, _ROLE_GREETINGS["member"]),
        "emergency_stop": bool(emergency_stop),
        "crm_degraded": crm_degraded,
        "setup_done_count": setup_done_count,
        "setup_total_count": len(setup_checklist),
        "setup_complete": setup_done_count == len(setup_checklist),
        "setup_checklist": setup_checklist,
        "action_cards": action_cards,
        "priority_items": priority_items[:4],
    }
