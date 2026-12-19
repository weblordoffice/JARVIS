"""Feature #2 Service: Live WhatsApp Follow-Up Today Sheet + Meta Template Sync + Reply Auto-Tracker."""

from __future__ import annotations

import asyncio
import csv
import io
import logging
import os
import re
from datetime import UTC, date, datetime, timedelta
from typing import Any

from app.connectors.crm_client import CrmApiClient
from app.core.db import store
from app.services.inbox_ai import _sanitize_draft_signature

try:
    from openai import AsyncOpenAI
except ImportError:  # pragma: no cover
    AsyncOpenAI = None

_LOG = logging.getLogger(__name__)

_CLOSED_LEAD_STAGES = {"won", "lost", "disqualified", "converted", "closed"}
_CLOSED_QUOTE_STATUSES = {"accepted", "won", "rejected", "cancelled", "expired", "converted"}
_CSV_DANGEROUS_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

STARTER_WHATSAPP_TEMPLATES: list[dict[str, Any]] = [
    {
        "name": "followup_quote_check",
        "label": "Quotation Check-In",
        "language": "en_US",
        "category": "UTILITY",
        "meta_approved": False,
        "source": "preset",
        "param_count": 3,
        "body_text": (
            "Hi {{1}}, checking in on quotation {{2}} shared from {{3}}. "
            "Please let us know if you need any updates or would like a quick 5-minute call."
        ),
    },
    {
        "name": "followup_new_lead_hinglish",
        "label": "Friendly Hinglish Intro / Follow-Up",
        "language": "en",
        "category": "UTILITY",
        "meta_approved": False,
        "source": "preset",
        "param_count": 3,
        "body_text": (
            "Namaste {{1}} ji, {{3}} se follow-up kar rahe hain regarding {{2}}. "
            "Kya aaj ya kal ek quick call par details discuss kar sakte hain?"
        ),
    },
    {
        "name": "followup_gentle_nudge",
        "label": "Polite Follow-Up Nudge",
        "language": "en_US",
        "category": "UTILITY",
        "meta_approved": False,
        "source": "preset",
        "param_count": 3,
        "body_text": (
            "Hello {{1}}, just following up regarding {{2}} with {{3}}. "
            "Happy to share any extra details whenever you are ready to proceed!"
        ),
    },
    {
        "name": "followup_urgent_decision",
        "label": "Pending Confirmation / Next Step",
        "language": "en_US",
        "category": "UTILITY",
        "meta_approved": False,
        "source": "preset",
        "param_count": 3,
        "body_text": (
            "Hi {{1}}, your request for {{2}} with {{3}} is pending confirmation. "
            "Let us know your timeline so our team can prioritize your schedule."
        ),
    },
]


def _norm_phone(val: str) -> str:
    digits = re.sub(r"\D+", "", str(val or ""))
    return digits[-10:] if len(digits) >= 7 else ""


def _parse_iso_date(raw: Any) -> date | None:
    s = str(raw or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(s[: len(fmt.replace("T", " "))], fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _parse_iso_dt(raw: Any) -> datetime | None:
    s = str(raw or "").strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)
    except ValueError:
        d = _parse_iso_date(s)
        return datetime.combine(d, datetime.min.time(), tzinfo=UTC) if d else None


def get_followup_settings(company_id: int) -> dict[str, Any]:
    cid = int(company_id or 0)
    doc = store.followup_settings.find_one({"company_id": cid}) if cid > 0 else None
    defaults: dict[str, Any] = {
        "company_id": cid,
        "stale_quote_days": 2,
        "default_template_name": "",
        "preferred_language": "auto",
        "daily_limit": 50,
        "auto_prepare_morning": True,
        "include_new_leads": True,
    }
    if not isinstance(doc, dict):
        return defaults
    return {
        "company_id": cid,
        "stale_quote_days": max(0, min(30, int(doc.get("stale_quote_days", 2)))),
        "default_template_name": str(doc.get("default_template_name") or "").strip()[:80],
        "preferred_language": str(doc.get("preferred_language") or "auto").strip()[:20],
        "daily_limit": max(1, min(200, int(doc.get("daily_limit", 50)))),
        "auto_prepare_morning": bool(doc.get("auto_prepare_morning", True)),
        "include_new_leads": bool(doc.get("include_new_leads", True)),
        "updated_at": doc.get("updated_at") or "",
        "updated_by": doc.get("updated_by") or "",
    }


def upsert_followup_settings(company_id: int, payload: dict[str, Any], actor_name: str = "") -> dict[str, Any]:
    cid = int(company_id or 0)
    cur = get_followup_settings(cid)
    clean = {
        "company_id": cid,
        "stale_quote_days": max(0, min(30, int(payload.get("stale_quote_days", cur["stale_quote_days"])))),
        "default_template_name": str(payload.get("default_template_name", cur["default_template_name"]) or "").strip()[
            :80
        ],
        "preferred_language": str(payload.get("preferred_language", cur["preferred_language"]) or "auto").strip()[:20],
        "daily_limit": max(1, min(200, int(payload.get("daily_limit", cur["daily_limit"])))),
        "auto_prepare_morning": bool(payload.get("auto_prepare_morning", cur["auto_prepare_morning"])),
        "include_new_leads": bool(payload.get("include_new_leads", cur["include_new_leads"])),
        "updated_at": datetime.now().isoformat(),
        "updated_by": actor_name[:100],
    }
    store.followup_settings.update_one(
        {"company_id": cid},
        {"$set": clean},
        upsert=True,
    )
    return clean


def render_whatsapp_template(body_text: str, params: list[str]) -> str:
    rendered = str(body_text or "").strip()
    if not rendered:
        return ""
    for idx, val in enumerate(params, start=1):
        rendered = rendered.replace(f"{{{{{idx}}}}}", str(val or "").strip() or "-")
    rendered = re.sub(r"\{\{\d+\}\}", "-", rendered)
    return rendered


def _merge_templates(meta_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()
    for row in meta_rows:
        if not isinstance(row, dict) or not row.get("name"):
            continue
        name = str(row["name"]).strip()
        lang = str(row.get("language") or "en_US").strip()
        seen_keys.add((name.lower(), lang.lower()))
        merged.append(
            {
                "name": name,
                "label": f"{name} (Meta Approved · {lang})",
                "language": lang,
                "category": str(row.get("category") or "UTILITY").upper(),
                "meta_approved": True,
                "source": "meta_waba",
                "param_count": int(row.get("param_count") or 0),
                "body_text": str(row.get("body_text") or "Hi {{1}}, following up regarding {{2}} from {{3}}."),
            }
        )
    for preset in STARTER_WHATSAPP_TEMPLATES:
        key = (preset["name"].lower(), preset["language"].lower())
        if key not in seen_keys:
            merged.append(dict(preset))
    return merged


def _pick_default_template(
    *,
    templates: list[dict[str, Any]],
    window_status: str,
    due_reason_code: str,
    preferred_name: str = "",
    preferred_lang: str = "auto",
) -> dict[str, Any]:
    if preferred_name:
        exact = next((t for t in templates if t["name"] == preferred_name), None)
        if exact:
            return exact

    meta_list = [t for t in templates if t.get("meta_approved")]
    if window_status == "template_recommended" and meta_list:
        non_hello = [t for t in meta_list if t["name"].lower() != "hello_world"]
        if non_hello:
            return non_hello[0]
        return meta_list[0]

    if preferred_lang == "hinglish":
        hi = next((t for t in templates if "hinglish" in t["name"]), None)
        if hi:
            return hi
    if due_reason_code == "quote_pending":
        qt = next((t for t in templates if "quote" in t["name"]), None)
        if qt:
            return qt
    if due_reason_code == "task_due":
        ur = next((t for t in templates if "urgent" in t["name"]), None)
        if ur:
            return ur
    return templates[0] if templates else dict(STARTER_WHATSAPP_TEMPLATES[0])


def _extract_list(res: Any, *keys: str) -> list[dict[str, Any]]:
    if not isinstance(res, dict):
        return []
    data = res.get("data")
    if isinstance(data, dict):
        for k in keys or ("items",):
            val = data.get(k)
            if isinstance(val, list):
                return [x for x in val if isinstance(x, dict)]
    for k in keys or ("items",):
        val = res.get(k)
        if isinstance(val, list):
            return [x for x in val if isinstance(x, dict)]
    return []


async def build_today_followup_sheet(
    *,
    company_id: int,
    client: CrmApiClient | None,
    inbox_rows: list[dict[str, Any]] | None = None,
    organization_name: str = "Our Team",
    today: date | None = None,
) -> dict[str, Any]:
    """Assemble Today's CRM Follow-Up Sheet combining Leads, Tasks, Quotations, Meta Templates & Inbox replies."""
    cid = int(company_id or 0)
    today_dt = today or date.today()
    today_iso = today_dt.isoformat()
    settings = get_followup_settings(cid)

    leads: list[dict[str, Any]] = []
    tasks: list[dict[str, Any]] = []
    quotes: list[dict[str, Any]] = []
    wa_status: dict[str, Any] = {"connected": False, "display_phone": ""}
    meta_templates: list[dict[str, Any]] = []
    crm_degraded = client is None

    if client is not None:
        results = await asyncio.gather(
            client.list_leads(limit=250),
            client.list_tasks(limit=100),
            client.list_quotations(limit=100),
            client.get_channel_status(),
            client.list_whatsapp_templates(),
            return_exceptions=True,
        )
        leads_res, tasks_res, quotes_res, ch_res, tpl_res = results
        if isinstance(leads_res, Exception):
            crm_degraded = True
        else:
            leads = _extract_list(leads_res, "items")
        if not isinstance(tasks_res, Exception):
            tasks = _extract_list(tasks_res, "items", "tasks")
        if not isinstance(quotes_res, Exception):
            quotes = _extract_list(quotes_res, "items", "quotations")
        if not isinstance(ch_res, Exception) and isinstance(ch_res, dict):
            ch_data = ch_res.get("data") if isinstance(ch_res.get("data"), dict) else ch_res
            wa_raw = ch_data.get("whatsapp") if isinstance(ch_data.get("whatsapp"), dict) else {}
            wa_status = {
                "connected": bool(wa_raw.get("connected")),
                "display_phone": str(wa_raw.get("display_phone") or wa_raw.get("display_phone_number") or ""),
                "verified_name": str(wa_raw.get("verified_name") or ""),
                "connect_url": str(wa_raw.get("connect_url") or ""),
            }
        if not isinstance(tpl_res, Exception) and isinstance(tpl_res, dict):
            meta_templates = _extract_list(tpl_res, "templates")

    templates = _merge_templates(meta_templates)

    # Index inbound WhatsApp messages by normalized phone for 24h window & auto-reply detection
    inbound_wa_by_phone: dict[str, dict[str, Any]] = {}
    for msg in inbox_rows or []:
        if str(msg.get("channel") or "").lower() != "whatsapp":
            continue
        p_norm = _norm_phone(str(msg.get("handle") or ""))
        if not p_norm:
            continue
        m_dt = _parse_iso_dt(msg.get("time")) or datetime.min.replace(tzinfo=UTC)
        prev = inbound_wa_by_phone.get(p_norm)
        if prev is None or m_dt > (prev.get("_dt") or datetime.min.replace(tzinfo=UTC)):
            inbound_wa_by_phone[p_norm] = {
                "_dt": m_dt,
                "body": str(msg.get("body") or ""),
                "time": str(msg.get("time") or ""),
            }

    # Index open CRM tasks by lead_id and lead name
    tasks_by_lead_id: dict[int, list[dict[str, Any]]] = {}
    for tk in tasks:
        st = str(tk.get("status") or "").strip().lower()
        if st in {"done", "completed", "cancelled", "closed"}:
            continue
        lid = tk.get("lead_id")
        if lid:
            try:
                tasks_by_lead_id.setdefault(int(lid), []).append(tk)
            except (TypeError, ValueError):
                pass

    # Index active CRM quotations by lead_id or customer/company lowercase
    quotes_by_lead: dict[int, dict[str, Any]] = {}
    quotes_by_name: dict[str, dict[str, Any]] = {}
    for qt in quotes:
        q_st = str(qt.get("status") or "").strip().lower()
        if q_st in _CLOSED_QUOTE_STATUSES:
            continue
        qlid = qt.get("lead_id")
        if qlid:
            try:
                quotes_by_lead.setdefault(int(qlid), qt)
            except (TypeError, ValueError):
                pass
        for field in ("customer_name", "company", "client_name"):
            val = str(qt.get(field) or "").strip().lower()
            if val:
                quotes_by_name.setdefault(val, qt)

    saved_entries = {
        str(doc.get("followup_key")): doc
        for doc in store.followup_entries.find({"company_id": cid})
        if doc.get("followup_key")
    }

    now_dt = datetime.now(UTC)
    rows: list[dict[str, Any]] = []
    seen_keys: set[str] = set()

    for ld in leads:
        lid = int(ld.get("id") or 0)
        if lid <= 0:
            continue
        f_key = f"lead_{lid}"
        seen_keys.add(f_key)
        entry = saved_entries.get(f_key) or {}

        stage = str(ld.get("status") or "New Lead").strip()
        stage_low = stage.lower()
        name = str(ld.get("name") or "Lead").strip()
        company = str(ld.get("company") or "").strip()
        mobile = str(ld.get("mobile") or ld.get("phone") or "").strip()
        p_norm = _norm_phone(mobile)
        first_name = (name.split()[0] if name else "there")[:40]
        lead_code = str(ld.get("lead_code") or f"LD-{lid:04d}")

        last_sent_at = str(entry.get("last_sent_at") or "")
        sent_today = last_sent_at[:10] == today_iso
        snooze_until = _parse_iso_date(entry.get("snooze_until") or entry.get("next_followup_date"))
        is_snoozed = bool(snooze_until and snooze_until > today_dt)
        done_today = str(entry.get("done_date") or "") == today_iso

        if stage_low in _CLOSED_LEAD_STAGES and not sent_today and entry.get("status") != "replied":
            continue

        # Check matching task due / overdue
        due_task = None
        for tk in tasks_by_lead_id.get(lid, []):
            td = _parse_iso_date(tk.get("due_date") or tk.get("due_at"))
            if td is None or td <= today_dt:
                due_task = tk
                break

        # Check pending quote
        matched_quote = quotes_by_lead.get(lid)
        if matched_quote is None:
            matched_quote = quotes_by_name.get(company.lower()) or quotes_by_name.get(name.lower())

        quote_age_days = 0
        if matched_quote:
            q_dt = _parse_iso_date(matched_quote.get("created_at") or matched_quote.get("quote_date"))
            if q_dt:
                quote_age_days = max(0, (today_dt - q_dt).days)

        lead_created_dt = _parse_iso_date(ld.get("created_at"))
        lead_age_days = max(0, (today_dt - lead_created_dt).days) if lead_created_dt else 0

        # Determine why this lead needs a follow-up today
        reason_code = "active_pipeline"
        urgency = "normal"
        reason_today = f"CRM stage '{stage}' — ready for follow-up"
        focus_subject = company or stage

        if due_task:
            td = _parse_iso_date(due_task.get("due_date") or due_task.get("due_at"))
            overdue = bool(td and td < today_dt)
            reason_code = "task_due"
            urgency = "urgent"
            reason_today = (
                f"Overdue task: {due_task.get('title') or 'Follow up'}"
                if overdue
                else f"Task due today: {due_task.get('title') or 'Follow up'}"
            )
            focus_subject = str(due_task.get("title") or company or stage)[:80]
        elif matched_quote and quote_age_days >= settings["stale_quote_days"]:
            q_num = str(matched_quote.get("quote_number") or f"QT-{matched_quote.get('id')}")
            reason_code = "quote_pending"
            urgency = "high"
            reason_today = f"Quotation {q_num} open ({quote_age_days}d) — awaiting confirmation"
            focus_subject = f"Quotation {q_num}"
        elif snooze_until and snooze_until <= today_dt:
            reason_code = "scheduled"
            urgency = "high"
            reason_today = f"Scheduled follow-up for {snooze_until.isoformat()}"
        elif stage_low in {"follow-up", "negotiation"}:
            reason_code = "pipeline_followup"
            urgency = "high"
            reason_today = f"Active {stage} stage ({lead_age_days}d) — keep deal warm"
        elif stage_low in {"new lead", "contacted"}:
            if not settings["include_new_leads"] and not sent_today and not entry:
                continue
            reason_code = "new_lead"
            urgency = "high" if lead_age_days >= 1 else "normal"
            reason_today = (
                f"New Lead check-in ({lead_age_days}d old)"
                if lead_age_days
                else "Fresh New Lead — quick WhatsApp hello"
            )

        # 24h WhatsApp customer service window detection
        last_inb = inbound_wa_by_phone.get(p_norm)
        inb_dt = last_inb.get("_dt") if last_inb else None
        within_24h = bool(inb_dt and (now_dt - inb_dt) <= timedelta(hours=24))
        window_status = "open_24h" if within_24h else "template_recommended"

        # Auto-reply status detection
        last_sent_dt = _parse_iso_dt(last_sent_at)
        replied_after_send = (
            bool(inb_dt and last_sent_dt and inb_dt > last_sent_dt) or str(entry.get("status") or "") == "replied"
        )

        if done_today:
            row_status = "done"
        elif is_snoozed:
            row_status = "snoozed"
        elif replied_after_send:
            row_status = "replied"
        elif sent_today:
            row_status = "sent"
        else:
            row_status = "due"

        sel_tpl_name = str(entry.get("selected_template") or settings["default_template_name"] or "")
        chosen_tpl = _pick_default_template(
            templates=templates,
            window_status=window_status,
            due_reason_code=reason_code,
            preferred_name=sel_tpl_name,
            preferred_lang=settings["preferred_language"],
        )
        tpl_params = [
            first_name,
            focus_subject,
            organization_name or "our team",
        ]
        custom_draft = str(entry.get("draft_body") or "").strip()
        rendered_draft = custom_draft or render_whatsapp_template(chosen_tpl["body_text"], tpl_params)

        rows.append(
            {
                "followup_key": f_key,
                "lead_id": lid,
                "lead_code": lead_code,
                "name": name,
                "company": company,
                "mobile": mobile,
                "phone_valid": bool(p_norm),
                "email": str(ld.get("email") or ""),
                "stage": stage,
                "lead_value": str(ld.get("lead_value") or ""),
                "assigned_to": str(ld.get("assigned_to_name") or ""),
                "quote_id": matched_quote.get("id") if matched_quote else None,
                "quote_number": (
                    str(matched_quote.get("quote_number") or f"QT-{matched_quote.get('id')}") if matched_quote else ""
                ),
                "reason_code": reason_code,
                "reason_today": reason_today,
                "urgency": urgency,
                "status": row_status,
                "window_status": window_status,
                "selected_template": chosen_tpl["name"],
                "template_language": chosen_tpl["language"],
                "template_meta_approved": bool(chosen_tpl.get("meta_approved")),
                "template_params": (
                    tpl_params[: max(1, int(chosen_tpl.get("param_count") or 3))]
                    if int(chosen_tpl.get("param_count") or 0) > 0
                    else []
                ),
                "draft_body": rendered_draft,
                "has_custom_draft": bool(custom_draft),
                "next_followup_date": str(entry.get("next_followup_date") or entry.get("snooze_until") or today_iso),
                "note": str(entry.get("note") or ""),
                "last_sent_at": last_sent_at,
                "sent_count": int(entry.get("sent_count") or 0),
                "last_reply_preview": str((last_inb or {}).get("body") or entry.get("last_reply_preview") or "")[:160],
                "replied_at": (
                    str((last_inb or {}).get("time") or entry.get("replied_at") or "")
                    if row_status == "replied"
                    else ""
                ),
            }
        )

    # Sort Sheet rows cleanly: Due Urgent -> Due High -> Due Normal -> Replied -> Sent -> Snoozed/Done
    status_rank = {"due": 0, "replied": 1, "sent": 2, "snoozed": 3, "done": 4}
    urg_rank = {"urgent": 0, "high": 1, "normal": 2}
    rows.sort(
        key=lambda r: (
            status_rank.get(r["status"], 9),
            urg_rank.get(r["urgency"], 9),
            0 if r["phone_valid"] else 1,
            -int(r["lead_id"] or 0),
        )
    )

    counts = {
        "total": len(rows),
        "due_today": sum(1 for r in rows if r["status"] == "due"),
        "urgent": sum(1 for r in rows if r["status"] == "due" and r["urgency"] == "urgent"),
        "sent_today": sum(1 for r in rows if r["status"] == "sent"),
        "replied": sum(1 for r in rows if r["status"] == "replied"),
        "snoozed": sum(1 for r in rows if r["status"] == "snoozed"),
        "meta_templates": sum(1 for t in templates if t.get("meta_approved")),
        "missing_phone": sum(1 for r in rows if r["status"] == "due" and not r["phone_valid"]),
    }

    return {
        "rows": rows,
        "counts": counts,
        "templates": templates,
        "whatsapp_status": wa_status,
        "settings": settings,
        "today_iso": today_iso,
        "crm_degraded": crm_degraded,
    }


def upsert_followup_entry_state(company_id: int, followup_key: str, fields: dict[str, Any]) -> dict[str, Any]:
    cid = int(company_id or 0)
    key = str(followup_key or "").strip()[:80]
    existing = store.followup_entries.find_one({"company_id": cid, "followup_key": key}) or {
        "company_id": cid,
        "followup_key": key,
        "sent_count": 0,
        "sent_history": [],
    }
    updated = {**existing, **fields, "company_id": cid, "followup_key": key, "updated_at": datetime.now().isoformat()}
    store.followup_entries.update_one(
        {"company_id": cid, "followup_key": key},
        {"$set": updated},
        upsert=True,
    )
    return updated


def record_followup_sent_success(
    *,
    company_id: int,
    followup_key: str,
    lead_id: int | None,
    recipient: str,
    body_text: str,
    template_name: str,
    delivery_info: dict[str, Any],
    actor_name: str,
) -> dict[str, Any]:
    cid = int(company_id or 0)
    key = str(followup_key or "").strip()[:80]
    existing = store.followup_entries.find_one({"company_id": cid, "followup_key": key}) or {}
    now_iso = datetime.now().isoformat()
    hist = list(existing.get("sent_history") or [])
    hist.append(
        {
            "sent_at": now_iso,
            "recipient": recipient,
            "template_name": template_name,
            "body": body_text[:1000],
            "provider_message_id": str(delivery_info.get("provider_message_id") or ""),
            "from_account": str(delivery_info.get("from_account") or ""),
            "sent_by": actor_name or "Sales Team",
        }
    )
    fields = {
        "lead_id": lead_id or existing.get("lead_id"),
        "recipient_phone": _norm_phone(recipient),
        "status": "sent",
        "last_sent_at": now_iso,
        "last_template": template_name,
        "last_message": body_text[:1000],
        "draft_body": body_text[:2000],
        "selected_template": template_name or existing.get("selected_template") or "",
        "sent_count": int(existing.get("sent_count") or 0) + 1,
        "sent_history": hist[-20:],
        "snooze_until": "",
        "done_date": "",
    }
    return upsert_followup_entry_state(cid, key, fields)


def mark_followup_replied_by_phone(company_id: int, phone: str, reply_preview: str = "") -> int:
    """Auto-update Follow-Up Sheet entries to 'replied' when an inbound WhatsApp arrives from a lead."""
    cid = int(company_id or 0)
    norm = _norm_phone(phone)
    if cid <= 0 or not norm:
        return 0
    matched = store.followup_entries.find({"company_id": cid, "recipient_phone": norm})
    count = 0
    now_iso = datetime.now().isoformat()
    for row in matched:
        if row.get("status") in {"sent", "due", "snoozed"} or not row.get("replied_at"):
            upsert_followup_entry_state(
                cid,
                str(row["followup_key"]),
                {
                    "status": "replied",
                    "replied_at": now_iso,
                    "last_reply_preview": str(reply_preview or "")[:180],
                },
            )
            count += 1
    return count


async def generate_ai_followup_draft(
    *,
    lead_name: str,
    company: str,
    reason_today: str,
    quote_number: str = "",
    stage: str = "",
    tone: str = "polite_english",
    sender_user: str = "Sales Team",
    organization_name: str = "Our Company",
) -> dict[str, str]:
    """Generate personalized WhatsApp follow-up draft with deterministic fallback."""
    first = (lead_name or "there").strip().split()[0]
    focus = f"quotation {quote_number}" if quote_number else (company or stage or "your requirement")
    t = (tone or "polite_english").strip().lower()

    if t == "friendly_hinglish":
        fallback = (
            f"Namaste {first} ji, {organization_name} se {sender_user} bol raha hu. "
            f"{focus} ke regarding follow-up kar rahe the — kya aaj ek 5-minute call pe aage ka plan finalize karein?"
        )
    elif t == "short_nudge":
        fallback = (
            f"Hi {first}, quick check-in regarding {focus} from {organization_name}. Any update on your timeline?"
        )
    elif t == "quote_closing":
        fallback = (
            f"Hello {first}, following up on {focus} from {organization_name}. "
            "Let us know if you need any clarification on pricing or delivery schedule so we can prioritize your slot."
        )
    else:
        fallback = (
            f"Hello {first}, checking in from {organization_name} regarding {focus}. "
            "We would love to answer any questions and help you move forward smoothly."
        )
    fallback_clean = _sanitize_draft_signature(
        fallback, sender_user, organization_name, hindi=(t == "friendly_hinglish")
    )

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if AsyncOpenAI is None or not api_key:
        return {"draft": fallback_clean, "source": "local"}

    prompt = (
        "Write a concise, natural WhatsApp follow-up message (2-4 short sentences max, easy to read on mobile).\n"
        f"Tone: {t}\n"
        f"Customer First Name: {first}\n"
        f"Company: {company or 'N/A'}\n"
        f"CRM Stage: {stage or 'Active'}\n"
        f"Why Following Up Today: {reason_today}\n"
        f"Quotation Reference: {quote_number or 'None'}\n"
        f"Sender: {sender_user} at {organization_name}\n"
        "Rules: Never invent prices, discounts, or dates not given above. End politely."
    )
    try:
        ai = AsyncOpenAI(api_key=api_key, timeout=12.0)
        resp = await ai.chat.completions.create(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            messages=[
                {
                    "role": "system",
                    "content": "You write crisp B2B/B2C WhatsApp follow-up messages for Indian sales teams.",
                },
                {"role": "user", "content": prompt},
            ],
            max_completion_tokens=160,
        )
        raw = (resp.choices[0].message.content or "").strip() if resp.choices else ""
        if raw:
            return {
                "draft": _sanitize_draft_signature(
                    raw, sender_user, organization_name, hindi=(t == "friendly_hinglish")
                ),
                "source": "ai",
            }
    except Exception as exc:
        _LOG.debug("AI follow-up draft fallback used: %s", exc)
    return {"draft": fallback_clean, "source": "local"}


def _safe_csv_cell(val: Any) -> str:
    txt = str(val or "").replace("\r", " ").replace("\n", " ").strip()
    if txt.startswith(_CSV_DANGEROUS_PREFIXES):
        return "'" + txt
    return txt


def _format_xlsx_date(val: Any) -> str:
    txt = str(val or "").strip()
    if not txt:
        return "—"
    try:
        dt = datetime.fromisoformat(txt[:10])
        return dt.strftime("%d %b %Y")
    except ValueError:
        return txt[:16]


def _xlsx_stage_style(stage: str) -> tuple[str, str]:
    low = str(stage or "").lower()
    if "quot" in low or "propos" in low:
        return "DBEAFE", "1D4ED8"
    if "new" in low:
        return "EDE9FE", "6D28D9"
    if "contact" in low:
        return "DCFCE7", "15803D"
    if "negot" in low or "warm" in low or "follow" in low:
        return "FEF3C7", "B45309"
    return "F1F5F9", "334155"


def _xlsx_urgency_style(urg: str) -> tuple[str, str, str]:
    u = str(urg or "normal").lower()
    if u == "urgent":
        return "● Urgent", "FEE2E2", "B91C1C"
    if u == "high":
        return "● High", "FFE4E6", "BE123C"
    return "● Normal", "F1F5F9", "475569"


def _xlsx_status_style(status: str) -> tuple[str, str, str]:
    st = str(status or "due").lower()
    if st == "replied":
        return "✓ Replied", "DCFCE7", "15803D"
    if st == "sent":
        return "✓ Sent", "DBEAFE", "1D4ED8"
    if st == "snoozed":
        return "Later", "F1F5F9", "475569"
    if st == "done":
        return "Done", "E2E8F0", "334155"
    return "● Due", "FEF3C7", "B45309"


def _populate_followup_worksheet(
    ws: Any,
    *,
    rows: list[dict[str, Any]],
    counts: dict[str, Any],
    organization_name: str,
    today_iso: str,
) -> None:
    """Apply Enterprise Excel styling matching Wesal's reference workbook layout."""
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    font_name = "Calibri"
    thin_slate = Side(style="thin", color="CBD5E1")
    thin_grid = Side(style="thin", color="E2E8F0")
    navy_div = Side(style="thin", color="3B5B8C")
    navy_bottom = Side(style="medium", color="0F2342")

    card_border = Border(left=thin_slate, right=thin_slate, top=thin_slate, bottom=thin_slate)
    cell_border = Border(left=thin_grid, right=thin_grid, top=thin_grid, bottom=thin_grid)
    header_border = Border(left=navy_div, right=navy_div, top=navy_bottom, bottom=navy_bottom)

    ws.views.sheetView[0].showGridLines = True
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    ws.row_dimensions[1].height = 8
    ws.row_dimensions[2].height = 22
    ws.row_dimensions[3].height = 24
    ws.row_dimensions[4].height = 10
    ws.row_dimensions[5].height = 28

    # Hero Card Banner (Columns A-C, Rows 2-3)
    hero_fill = PatternFill("solid", fgColor="0D2F4F")
    hero_border = Border(
        left=Side(style="medium", color="15803D"),
        right=Side(style="medium", color="15803D"),
        top=Side(style="medium", color="15803D"),
        bottom=Side(style="medium", color="15803D"),
    )
    ws.merge_cells("A2:C2")
    ws.merge_cells("A3:C3")
    hero_top = ws["A2"]
    hero_top.value = "CRM Leads Follow-up"
    hero_top.font = Font(name=font_name, size=14, bold=True, color="FFFFFF")
    hero_top.alignment = Alignment(horizontal="left", vertical="bottom", indent=1)
    hero_sub = ws["A3"]
    hero_sub.value = f"{_safe_csv_cell(organization_name or 'Wesal CRM')} · WhatsApp Campaigns"
    hero_sub.font = Font(name=font_name, size=9.5, bold=True, color="86EFAC")
    hero_sub.alignment = Alignment(horizontal="left", vertical="top", indent=1)
    for col_idx in range(1, 4):
        for r_idx in (2, 3):
            c = ws.cell(row=r_idx, column=col_idx)
            c.fill = hero_fill
            c.border = Border(
                left=hero_border.left if col_idx == 1 else None,
                right=hero_border.right if col_idx == 3 else None,
                top=hero_border.top if r_idx == 2 else None,
                bottom=hero_border.bottom if r_idx == 3 else None,
            )

    total_n = int(counts.get("total") or 0)
    replied_n = int(counts.get("replied") or 0)
    reply_pct = round((replied_n / total_n) * 100, 1) if total_n > 0 else 0.0

    kpi_specs = [
        ("D", "E", "Total Leads", str(total_n), "EFF6FF", "1D4ED8"),
        ("F", "G", "High Urgency", str(int(counts.get("urgent") or 0)), "FFF1F2", "B91C1C"),
        ("H", "I", "Due Follow-ups", str(int(counts.get("due_today") or 0)), "FFFBEB", "B45309"),
        ("J", "K", "Followed Today", str(int(counts.get("sent_today") or 0)), "EEF2FF", "3730A3"),
        ("L", "M", "Replied Rate", f"{replied_n} ({reply_pct}%)", "ECFDF5", "15803D"),
        ("N", "P", "Follow-up Date", _format_xlsx_date(today_iso), "F8FAFC", "0F172A"),
    ]
    for c_start, c_end, kpi_label, kpi_val, bg_hex, val_hex in kpi_specs:
        ws.merge_cells(f"{c_start}2:{c_end}2")
        ws.merge_cells(f"{c_start}3:{c_end}3")
        lbl_cell = ws[f"{c_start}2"]
        lbl_cell.value = kpi_label
        lbl_cell.font = Font(name=font_name, size=9.5, bold=True, color="475569")
        lbl_cell.alignment = Alignment(horizontal="center", vertical="bottom")

        val_cell = ws[f"{c_start}3"]
        val_cell.value = kpi_val
        val_cell.font = Font(name=font_name, size=14, bold=True, color=val_hex)
        val_cell.alignment = Alignment(horizontal="center", vertical="top")

        fill_obj = PatternFill("solid", fgColor=bg_hex)
        from openpyxl.utils import column_index_from_string

        s_idx = column_index_from_string(c_start)
        e_idx = column_index_from_string(c_end)
        for col_idx in range(s_idx, e_idx + 1):
            for r_idx in (2, 3):
                c = ws.cell(row=r_idx, column=col_idx)
                c.fill = fill_obj
                c.border = Border(
                    left=thin_slate if col_idx == s_idx else None,
                    right=thin_slate if col_idx == e_idx else None,
                    top=thin_slate if r_idx == 2 else None,
                    bottom=thin_slate if r_idx == 3 else None,
                )

    columns: list[tuple[str, int, str]] = [
        ("#", 6, "center"),
        ("Lead Code", 13, "center"),
        ("Customer / Company", 28, "left"),
        ("WhatsApp Number", 18, "left"),
        ("CRM Stage", 16, "center"),
        ("Why Follow-Up Today", 28, "left"),
        ("Urgency", 13, "center"),
        ("24h Window", 18, "center"),
        ("Template", 24, "left"),
        ("✨ AI Ready Message", 46, "left"),
        ("Status", 14, "center"),
        ("Next Follow-up", 15, "center"),
        ("Last Sent", 15, "center"),
        ("Sent Count", 12, "center"),
        ("Last Reply", 26, "left"),
        ("Notes", 24, "left"),
    ]

    header_fill = PatternFill("solid", fgColor="1B365D")
    header_font = Font(name=font_name, size=10.5, bold=True, color="FFFFFF")
    for idx, (col_title, col_width, _) in enumerate(columns, start=1):
        h_cell = ws.cell(row=5, column=idx, value=col_title)
        h_cell.fill = header_fill
        h_cell.font = header_font
        h_cell.border = header_border
        h_cell.alignment = Alignment(
            horizontal="center" if idx in (1, 2, 5, 7, 11, 12, 13, 14) else "left", vertical="center"
        )
        ws.column_dimensions[get_column_letter(idx)].width = col_width

    even_fill = PatternFill("solid", fgColor="FAFCFF")
    odd_fill = PatternFill("solid", fgColor="FFFFFF")
    ai_fill = PatternFill("solid", fgColor="ECFDF5")

    if not rows:
        ws.merge_cells("A6:P6")
        empty_cell = ws["A6"]
        empty_cell.value = "No follow-up rows match this worksheet filter today."
        empty_cell.font = Font(name=font_name, size=10.5, italic=True, color="64748B")
        empty_cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[6].height = 30
        for col_idx in range(1, 17):
            ws.cell(row=6, column=col_idx).border = cell_border
    else:
        for i, r in enumerate(rows, start=1):
            excel_row = 5 + i
            ws.row_dimensions[excel_row].height = 32
            base_fill = odd_fill if i % 2 == 1 else even_fill

            customer_label = _safe_csv_cell(r.get("name"))
            comp = _safe_csv_cell(r.get("company"))
            if comp:
                customer_label = f"{customer_label} · {comp}"

            mobile_txt = str(r.get("mobile") or "Missing").strip()
            stage_txt = _safe_csv_cell(r.get("stage") or "Active Lead")
            stage_bg, stage_fg = _xlsx_stage_style(stage_txt)
            urg_txt, urg_bg, urg_fg = _xlsx_urgency_style(str(r.get("urgency") or "normal"))
            st_txt, st_bg, st_fg = _xlsx_status_style(str(r.get("status") or "due"))
            win_txt = "Chat Active (24h)" if r.get("window_status") == "open_24h" else "Template Ready"

            row_vals = [
                i,
                _safe_csv_cell(r.get("lead_code") or f"LD-{r.get('lead_id') or i}"),
                customer_label,
                mobile_txt,
                stage_txt,
                _safe_csv_cell(r.get("reason_today")),
                urg_txt,
                win_txt,
                _safe_csv_cell(r.get("selected_template") or "Auto Draft"),
                _safe_csv_cell(r.get("draft_body")),
                st_txt,
                _format_xlsx_date(r.get("next_followup_date")),
                _format_xlsx_date(r.get("last_sent_at")),
                int(r.get("sent_count") or 0),
                _safe_csv_cell(r.get("last_reply_preview") or "—"),
                _safe_csv_cell(r.get("note") or ""),
            ]

            for col_idx, val in enumerate(row_vals, start=1):
                c = ws.cell(row=excel_row, column=col_idx, value=val)
                if isinstance(val, str):
                    c.data_type = "s"
                _, _, align_h = columns[col_idx - 1]
                wrap = col_idx in (3, 6, 10, 15, 16)
                c.alignment = Alignment(horizontal=align_h, vertical="center", wrap_text=wrap)
                c.border = cell_border
                c.fill = base_fill
                c.font = Font(name=font_name, size=10, color="0F172A")

                if col_idx == 1:
                    c.fill = PatternFill("solid", fgColor="F1F5F9")
                    c.font = Font(name=font_name, size=9.5, bold=True, color="64748B")
                elif col_idx == 2:
                    c.font = Font(name=font_name, size=10, bold=True, color="1E293B")
                elif col_idx == 3:
                    c.font = Font(name=font_name, size=10, bold=True, color="0F172A")
                elif col_idx == 4:
                    c.font = Font(
                        name=font_name,
                        size=10,
                        bold=True,
                        color="15803D" if r.get("phone_valid") else "DC2626",
                    )
                elif col_idx == 5:
                    c.fill = PatternFill("solid", fgColor=stage_bg)
                    c.font = Font(name=font_name, size=9.5, bold=True, color=stage_fg)
                elif col_idx == 7:
                    c.fill = PatternFill("solid", fgColor=urg_bg)
                    c.font = Font(name=font_name, size=9.5, bold=True, color=urg_fg)
                elif col_idx == 8:
                    c.font = Font(
                        name=font_name,
                        size=9.5,
                        bold=True,
                        color="15803D" if r.get("window_status") == "open_24h" else "475569",
                    )
                elif col_idx == 10:
                    c.fill = ai_fill
                    c.font = Font(name=font_name, size=9.5, color="064E3B")
                elif col_idx == 11:
                    c.fill = PatternFill("solid", fgColor=st_bg)
                    c.font = Font(name=font_name, size=9.5, bold=True, color=st_fg)
                elif col_idx == 14:
                    c.font = Font(name=font_name, size=10, bold=True, color="1E40AF")

    last_row = max(6, 5 + len(rows))
    ws.auto_filter.ref = f"A5:P{last_row}"
    ws.freeze_panes = "D6"
    _ = card_border  # referenced cleanly for KPI block consistency


def export_followup_sheet_xlsx(sheet: dict[str, Any], *, organization_name: str = "Wesal CRM") -> bytes:
    """Export Today's Follow-Up Sheet as an Enterprise-styled multi-tab Excel (.xlsx) workbook."""
    from openpyxl import Workbook

    wb = Workbook()
    rows = list(sheet.get("rows") or [])
    counts = dict(sheet.get("counts") or {})
    today_iso = str(sheet.get("today_iso") or date.today().isoformat())

    tab_defs: list[tuple[str, str, list[dict[str, Any]]]] = [
        ("Leads Follow-up", "217346", rows),
        ("Today's Follow-ups", "2563EB", [r for r in rows if r.get("status") == "due"]),
        ("Urgent Leads", "DC2626", [r for r in rows if r.get("urgency") in {"urgent", "high"}]),
        ("Sent & Replied", "15803D", [r for r in rows if r.get("status") in {"sent", "replied"}]),
    ]

    for idx, (tab_title, tab_color, tab_rows) in enumerate(tab_defs):
        ws = wb.active if idx == 0 else wb.create_sheet(title=tab_title)
        ws.title = tab_title
        ws.sheet_properties.tabColor = tab_color
        _populate_followup_worksheet(
            ws,
            rows=tab_rows,
            counts=counts,
            organization_name=organization_name,
            today_iso=today_iso,
        )

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def export_followup_sheet_csv(sheet: dict[str, Any]) -> bytes:
    """Export Today's Follow-Up Sheet as Google Sheets / Excel safe UTF-8 CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Lead Code",
            "Customer Name",
            "Company",
            "WhatsApp Number",
            "CRM Stage",
            "Why Follow-Up Today",
            "Urgency",
            "24h Window",
            "Template",
            "Status",
            "Next Follow-Up Date",
            "Last Sent At",
            "Sent Count",
            "Last Reply Preview",
            "Notes",
        ]
    )
    for r in sheet.get("rows") or []:
        writer.writerow(
            [
                _safe_csv_cell(r.get("lead_code")),
                _safe_csv_cell(r.get("name")),
                _safe_csv_cell(r.get("company")),
                _safe_csv_cell(r.get("mobile")),
                _safe_csv_cell(r.get("stage")),
                _safe_csv_cell(r.get("reason_today")),
                _safe_csv_cell(r.get("urgency")),
                _safe_csv_cell("24h Open" if r.get("window_status") == "open_24h" else "Meta Template Recommended"),
                _safe_csv_cell(r.get("selected_template")),
                _safe_csv_cell(r.get("status")),
                _safe_csv_cell(r.get("next_followup_date")),
                _safe_csv_cell(r.get("last_sent_at")),
                _safe_csv_cell(r.get("sent_count")),
                _safe_csv_cell(r.get("last_reply_preview")),
                _safe_csv_cell(r.get("note")),
            ]
        )
    return buf.getvalue().encode("utf-8-sig")
