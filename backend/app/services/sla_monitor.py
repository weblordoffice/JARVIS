"""Day 7 J-301: Company Calendar, Business-Hours SLA Timers, and Escalation Lifecycle."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, time, timedelta, timezone, tzinfo
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.db import store

_FALLBACK_TZ_OFFSETS: dict[str, timezone] = {
    "UTC": UTC,
    "Asia/Kolkata": timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata"),
    "Asia/Calcutta": timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata"),
    "Asia/Dubai": timezone(timedelta(hours=4), name="Asia/Dubai"),
    "Asia/Singapore": timezone(timedelta(hours=8), name="Asia/Singapore"),
    "Europe/London": UTC,
    "America/New_York": timezone(timedelta(hours=-5), name="America/New_York"),
}

_DEFAULT_SLA_POLICY: dict[str, Any] = {
    "timezone": "Asia/Kolkata",
    "working_days": [0, 1, 2, 3, 4, 5],  # Monday (0) .. Saturday (5)
    "work_start_hhmm": "09:30",
    "work_end_hhmm": "18:30",
    "holidays": [],
    "holiday_labels": {},
    "internal_warn_minutes": 120,
    "internal_breach_minutes": 240,
    "customer_warn_minutes": 480,
    "customer_breach_minutes": 960,
    "escalation_owner": "Manager",
}


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _utc_iso(dt: datetime | None = None) -> str:
    return (dt or _utc_now()).isoformat()


def _resolve_tz(tz_name: str) -> tzinfo:
    clean = str(tz_name or "UTC").strip() or "UTC"
    if clean in _FALLBACK_TZ_OFFSETS:
        try:
            return ZoneInfo(clean)
        except ZoneInfoNotFoundError:
            return _FALLBACK_TZ_OFFSETS[clean]
    try:
        return ZoneInfo(clean)
    except ZoneInfoNotFoundError:
        return UTC


def _parse_hhmm(raw: str, fallback: time) -> time:
    try:
        hh, mm = str(raw or "").strip().split(":", 1)
        return time(hour=max(0, min(23, int(hh))), minute=max(0, min(59, int(mm))))
    except Exception:
        return fallback


def _parse_iso_dt(raw: Any) -> datetime | None:
    if isinstance(raw, datetime):
        return raw if raw.tzinfo else raw.replace(tzinfo=UTC)
    s = str(raw or "").strip()
    if not s:
        return None
    try:
        parsed = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    except ValueError:
        return None


def get_sla_policy(company_id: int) -> dict[str, Any]:
    cid = int(company_id)
    doc = store.sla_policies.find_one({"company_id": cid})
    if not doc:
        return {
            "company_id": cid,
            **{k: (list(v) if isinstance(v, list) else v) for k, v in _DEFAULT_SLA_POLICY.items()},
        }
    merged = {**_DEFAULT_SLA_POLICY, **doc, "company_id": cid}
    merged.pop("_id", None)
    return merged


def upsert_sla_policy(company_id: int, updates: dict[str, Any]) -> dict[str, Any]:
    cid = int(company_id)
    cur = get_sla_policy(cid)
    clean_holidays = [
        str(h).strip()
        for h in (updates.get("holidays") if updates.get("holidays") is not None else cur.get("holidays", []))
        if str(h).strip()
    ]
    raw_days = (
        updates.get("working_days")
        if updates.get("working_days") is not None
        else cur.get("working_days", [0, 1, 2, 3, 4])
    )
    working_days = sorted({int(d) for d in raw_days if 0 <= int(d) <= 6}) or [0, 1, 2, 3, 4]
    raw_labels = (
        updates.get("holiday_labels") if updates.get("holiday_labels") is not None else cur.get("holiday_labels", {})
    )
    hol_set = set(clean_holidays)
    holiday_labels = {
        str(k).strip(): str(v).strip()[:80]
        for k, v in (raw_labels.items() if isinstance(raw_labels, dict) else [])
        if str(k).strip() in hol_set and str(v).strip()
    }
    work_start = str(updates.get("work_start_hhmm") or cur.get("work_start_hhmm") or "09:30").strip()
    work_end = str(updates.get("work_end_hhmm") or cur.get("work_end_hhmm") or "18:30").strip()
    s_t = _parse_hhmm(work_start, time(9, 30))
    e_t = _parse_hhmm(work_end, time(18, 30))
    if e_t <= s_t:
        raise ValueError("Working hours end time must be later than start time.")
    policy = {
        "company_id": cid,
        "timezone": str(updates.get("timezone") or cur.get("timezone") or "UTC").strip(),
        "working_days": working_days,
        "work_start_hhmm": f"{s_t.hour:02d}:{s_t.minute:02d}",
        "work_end_hhmm": f"{e_t.hour:02d}:{e_t.minute:02d}",
        "holidays": sorted(hol_set),
        "holiday_labels": holiday_labels,
        "internal_warn_minutes": max(1, int(updates.get("internal_warn_minutes") or cur["internal_warn_minutes"])),
        "internal_breach_minutes": max(
            1, int(updates.get("internal_breach_minutes") or cur["internal_breach_minutes"])
        ),
        "customer_warn_minutes": max(1, int(updates.get("customer_warn_minutes") or cur["customer_warn_minutes"])),
        "customer_breach_minutes": max(
            1, int(updates.get("customer_breach_minutes") or cur["customer_breach_minutes"])
        ),
        "escalation_owner": str(
            updates.get("escalation_owner")
            if updates.get("escalation_owner") is not None
            else cur.get("escalation_owner") or "Manager"
        ).strip(),
        "updated_at": _utc_iso(),
    }
    store.sla_policies.update_one({"company_id": cid}, {"$set": policy}, upsert=True)
    return policy


def compute_business_elapsed_minutes(start_at: Any, end_at: Any, policy: dict[str, Any]) -> int:
    """Count elapsed minutes strictly within configured working hours, working days, and non-holidays."""
    start_dt = _parse_iso_dt(start_at)
    end_dt = _parse_iso_dt(end_at) or _utc_now()
    if start_dt is None or end_dt <= start_dt:
        return 0

    tz = _resolve_tz(str(policy.get("timezone") or "UTC"))
    local_start = start_dt.astimezone(tz)
    local_end = end_dt.astimezone(tz)
    working_days = set(int(d) for d in (policy.get("working_days") or [0, 1, 2, 3, 4]))
    holidays = {str(h).strip() for h in (policy.get("holidays") or []) if str(h).strip()}
    start_t = _parse_hhmm(str(policy.get("work_start_hhmm") or "09:30"), time(9, 30))
    end_t = _parse_hhmm(str(policy.get("work_end_hhmm") or "18:30"), time(18, 30))
    if end_t <= start_t:
        return 0

    total_seconds = 0.0
    day_cursor = local_start.date()
    end_date = local_end.date()
    while day_cursor <= end_date:
        if day_cursor.weekday() in working_days and day_cursor.isoformat() not in holidays:
            win_start = datetime.combine(day_cursor, start_t, tzinfo=tz)
            win_end = datetime.combine(day_cursor, end_t, tzinfo=tz)
            seg_start = max(local_start, win_start)
            seg_end = min(local_end, win_end)
            if seg_end > seg_start:
                total_seconds += (seg_end - seg_start).total_seconds()
        day_cursor += timedelta(days=1)

    return max(0, int(total_seconds // 60))


def classify_case_wait_blocker(case_doc: dict[str, Any]) -> tuple[str, str, str, str] | None:
    """
    Return `(timer_kind, blocker_code, summary, current_owner)` if case is waiting/blocked, else None.
    Separates `waiting_customer` from `internal_wait` timers cleanly.
    """
    wf = str(case_doc.get("workflow_stage") or "").lower()
    st = str((case_doc.get("readiness") or {}).get("readiness") or case_doc.get("status") or "").lower()
    hs = str(case_doc.get("handoff_task_status") or "").lower()

    if wf == "completed" or hs == "completed":
        return None

    owner = str(
        case_doc.get("owner_name")
        or (case_doc.get("linked_candidate") or {}).get("assigned_to_name")
        or "Assigned Owner"
    )

    if wf in {"waiting_clarification_reply", "waiting_clarification_approval"}:
        return ("waiting_customer", "customer_reply_wait", "Waiting on customer clarification / response", owner)
    if wf in {"paused_change_impact"}:
        return ("internal_wait", "change_impact_review", "Paused for quotation change-impact review", owner)
    if wf in {
        "waiting_approval",
        "waiting_override_approval",
        "waiting_pi_approval",
        "waiting_order_approval",
        "waiting_enquiry_approval",
    }:
        return ("internal_wait", "pending_approval", "Waiting for internal team approval", owner)
    if wf in {"waiting_handoff"} or (case_doc.get("handoff_task_id") and hs != "completed"):
        return ("internal_wait", "pending_handoff", "Waiting for team handoff completion", owner)
    if wf in {"order_failed_resumable", "failed"}:
        return ("internal_wait", "workflow_exception", "Workflow paused on recoverable step failure", owner)
    if st in {"blocked", "missing_information", "needs_review"}:
        return ("internal_wait", f"intake_{st}", f"Case held on intake check ({st.replace('_', ' ')})", owner)
    return None


def evaluate_company_slas(company_id: int, *, now: datetime | None = None) -> dict[str, Any]:
    """
    Recompute business-hours SLA timers across active company cases.
    Deduplicates open warnings/escalations and auto-resolves cleared blockers without spam.
    """
    cid = int(company_id)
    now_dt = now or _utc_now()
    now_iso = _utc_iso(now_dt)
    policy = get_sla_policy(cid)

    cases = list(store.business_cases.find({"company_id": cid}))
    existing_alerts = {str(a["alert_key"]): a for a in store.sla_alerts.find({"company_id": cid})}

    active_keys: set[str] = set()
    case_timers: dict[str, dict[str, Any]] = {}

    for c in cases:
        case_id = str(c.get("case_id") or "")
        if not case_id:
            continue
        blocker = classify_case_wait_blocker(c)
        if not blocker:
            continue

        timer_kind, blocker_code, summary, owner = blocker
        start_iso = c.get("wait_started_at") or c.get("updated_at") or c.get("created_at") or now_iso
        elapsed_min = compute_business_elapsed_minutes(start_iso, now_dt, policy)
        warn_min = int(
            policy["customer_warn_minutes"] if timer_kind == "waiting_customer" else policy["internal_warn_minutes"]
        )
        breach_min = int(
            policy["customer_breach_minutes"] if timer_kind == "waiting_customer" else policy["internal_breach_minutes"]
        )

        sla_state = "breached" if elapsed_min >= breach_min else ("warning" if elapsed_min >= warn_min else "on_track")
        case_timers[case_id] = {
            "timer_kind": timer_kind,
            "blocker_code": blocker_code,
            "elapsed_business_minutes": elapsed_min,
            "warn_minutes": warn_min,
            "breach_minutes": breach_min,
            "sla_state": sla_state,
            "summary": summary,
        }

        if sla_state in {"warning", "breached"}:
            alert_key = f"{case_id}:{timer_kind}:{blocker_code}"
            active_keys.add(alert_key)
            prev = existing_alerts.get(alert_key)
            target_level = "escalated" if sla_state == "breached" else "warning"
            if prev and prev.get("status") == "open":
                patch: dict[str, Any] = {
                    "elapsed_business_minutes": elapsed_min,
                    "updated_at": now_iso,
                }
                if prev.get("level") != "escalated" and target_level == "escalated":
                    patch["level"] = "escalated"
                    patch["escalated_to"] = policy["escalation_owner"]
                    patch["escalated_at"] = now_iso
                store.sla_alerts.update_one({"company_id": cid, "alert_key": alert_key}, {"$set": patch})
            else:
                alert_id = f"sla_{secrets.token_hex(6)}"
                doc = {
                    "alert_id": alert_id,
                    "company_id": cid,
                    "alert_key": alert_key,
                    "case_id": case_id,
                    "case_title": str(c.get("title") or case_id),
                    "timer_kind": timer_kind,
                    "blocker_code": blocker_code,
                    "summary": summary,
                    "level": target_level,
                    "owner": owner,
                    "escalated_to": policy["escalation_owner"] if target_level == "escalated" else "",
                    "escalated_at": now_iso if target_level == "escalated" else None,
                    "elapsed_business_minutes": elapsed_min,
                    "warn_minutes": warn_min,
                    "breach_minutes": breach_min,
                    "status": "open",
                    "acknowledged_at": None,
                    "acknowledged_by": None,
                    "resolved_at": None,
                    "created_at": now_iso,
                    "updated_at": now_iso,
                }
                store.sla_alerts.update_one({"company_id": cid, "alert_key": alert_key}, {"$set": doc}, upsert=True)

    # Auto-close previously open alerts whose underlying blocker has resolved
    for akey, prev in existing_alerts.items():
        if prev.get("status") == "open" and akey not in active_keys:
            store.sla_alerts.update_one(
                {"company_id": cid, "alert_key": akey},
                {"$set": {"status": "resolved", "resolved_at": now_iso, "updated_at": now_iso}},
            )

    alerts = list(store.sla_alerts.find({"company_id": cid}))
    alerts.sort(key=lambda a: (0 if a.get("status") == "open" else 1, -int(a.get("elapsed_business_minutes") or 0)))
    for a in alerts:
        a.pop("_id", None)

    return {
        "policy": policy,
        "alerts": alerts,
        "case_timers": case_timers,
        "summary": {
            "open_total": sum(1 for a in alerts if a.get("status") == "open"),
            "escalated_open": sum(1 for a in alerts if a.get("status") == "open" and a.get("level") == "escalated"),
            "warning_open": sum(1 for a in alerts if a.get("status") == "open" and a.get("level") == "warning"),
            "acknowledged_open": sum(1 for a in alerts if a.get("status") == "open" and a.get("acknowledged_at")),
            "resolved_total": sum(1 for a in alerts if a.get("status") == "resolved"),
        },
    }


def is_within_business_hours(company_id: int, *, now: datetime | None = None) -> bool:
    """Return True if current company local time falls inside configured office days, hours, and non-holidays."""
    policy = get_sla_policy(int(company_id))
    now_dt = now or _utc_now()
    tz = _resolve_tz(str(policy.get("timezone") or "UTC"))
    local_now = now_dt.astimezone(tz)
    working_days = {int(d) for d in (policy.get("working_days") or [0, 1, 2, 3, 4])}
    holidays = {str(h).strip() for h in (policy.get("holidays") or []) if str(h).strip()}
    if local_now.weekday() not in working_days or local_now.date().isoformat() in holidays:
        return False
    start_t = _parse_hhmm(str(policy.get("work_start_hhmm") or "09:30"), time(9, 30))
    end_t = _parse_hhmm(str(policy.get("work_end_hhmm") or "18:30"), time(18, 30))
    return start_t <= local_now.time() <= end_t


def acknowledge_sla_alert(company_id: int, alert_id: str, actor_name: str) -> dict[str, Any] | None:
    """Mark an alert acknowledged without falsely resolving or closing the underlying blocker."""
    cid = int(company_id)
    now_iso = _utc_iso()
    alert = store.sla_alerts.find_one({"company_id": cid, "alert_id": alert_id})
    if not alert:
        return None
    store.sla_alerts.update_one(
        {"company_id": cid, "alert_id": alert_id},
        {"$set": {"acknowledged_at": now_iso, "acknowledged_by": actor_name, "updated_at": now_iso}},
    )
    updated = store.sla_alerts.find_one({"company_id": cid, "alert_id": alert_id}) or alert
    updated.pop("_id", None)
    return updated
