"""Referral & Training Tracking + Automated Sunday Executive Reports Service."""

from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

try:
    from openai import AsyncOpenAI
except ImportError:  # pragma: no cover
    AsyncOpenAI = None  # type: ignore[assignment]

from app.connectors.crm_client import CrmApiClient, CrmClientError, mint_service_crm_token
from app.core.db import store
from app.services.sla_monitor import get_sla_policy

_LOG = logging.getLogger(__name__)

VALID_DIRECTIONS = {"given", "received"}
VALID_REF_STAGES = {"pending", "contacted", "quoted", "won", "lost"}
VALID_TRAINING_STATUSES = {"attended", "missed", "upcoming"}


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _current_week_label(dt: datetime | None = None) -> str:
    ref = dt or _utc_now()
    iso = ref.isocalendar()
    return f"Week {iso.week} · {ref.strftime('%b %Y')}"


def _parse_iso(raw: Any) -> datetime | None:
    s = str(raw or "").strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError:
        try:
            dt = datetime.strptime(s[:10], "%Y-%m-%d").replace(tzinfo=UTC)
            return dt
        except ValueError:
            return None


def _clean_doc(doc: dict[str, Any]) -> dict[str, Any]:
    out = dict(doc)
    out.pop("_id", None)
    return out


def _delete_tenant_doc(collection: Any, filt: dict[str, Any]) -> bool:
    if hasattr(collection, "delete_one"):
        res = collection.delete_one(filt)
        return bool(getattr(res, "deleted_count", 0))
    deleted = collection.delete_many(filt)
    return bool(deleted if isinstance(deleted, int) else getattr(deleted, "deleted_count", 0))


def _safe_excel_val(val: Any) -> Any:
    if isinstance(val, (int, float)):
        return val
    s = str("" if val is None else val)
    if s.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{s}"
    return s


def default_report_settings() -> dict[str, Any]:
    return {
        "sunday_auto_enabled": True,
        "sunday_hour_local": 20,
        "inactivity_days_threshold": 14,
        "auto_send_manager_whatsapp": False,
        "auto_send_manager_email": False,
        "manager_name": "",
        "manager_phone": "",
        "manager_email": "",
    }


def get_report_settings(company_id: int) -> dict[str, Any]:
    cid = int(company_id)
    saved = store.report_settings.find_one({"company_id": cid}) or {}
    base = default_report_settings()
    if saved:
        base.update(
            {
                "sunday_auto_enabled": bool(saved.get("sunday_auto_enabled", True)),
                "sunday_hour_local": max(6, min(23, int(saved.get("sunday_hour_local", 20)))),
                "inactivity_days_threshold": max(3, min(90, int(saved.get("inactivity_days_threshold", 14)))),
                "auto_send_manager_whatsapp": bool(saved.get("auto_send_manager_whatsapp", False)),
                "auto_send_manager_email": bool(saved.get("auto_send_manager_email", False)),
                "manager_name": str(saved.get("manager_name") or "").strip()[:100],
                "manager_phone": str(saved.get("manager_phone") or "").strip()[:40],
                "manager_email": str(saved.get("manager_email") or "").strip()[:160],
                "updated_at": str(saved.get("updated_at") or ""),
            }
        )
    return base


def save_report_settings(company_id: int, updates: dict[str, Any]) -> dict[str, Any]:
    cid = int(company_id)
    cur = get_report_settings(cid)
    cur.update(
        {
            "company_id": cid,
            "sunday_auto_enabled": bool(updates.get("sunday_auto_enabled", cur["sunday_auto_enabled"])),
            "sunday_hour_local": max(6, min(23, int(updates.get("sunday_hour_local", cur["sunday_hour_local"])))),
            "inactivity_days_threshold": max(
                3, min(90, int(updates.get("inactivity_days_threshold", cur["inactivity_days_threshold"])))
            ),
            "auto_send_manager_whatsapp": bool(
                updates.get("auto_send_manager_whatsapp", cur["auto_send_manager_whatsapp"])
            ),
            "auto_send_manager_email": bool(updates.get("auto_send_manager_email", cur["auto_send_manager_email"])),
            "manager_name": str(updates.get("manager_name", cur["manager_name"])).strip()[:100],
            "manager_phone": str(updates.get("manager_phone", cur["manager_phone"])).strip()[:40],
            "manager_email": str(updates.get("manager_email", cur["manager_email"])).strip()[:160],
            "updated_at": _utc_now().isoformat(),
        }
    )
    store.report_settings.update_one({"company_id": cid}, {"$set": cur}, upsert=True)
    return get_report_settings(cid)


def sync_inbox_referrals_to_tracker(
    company_id: int,
    *,
    inbox_rows: list[dict[str, Any]] | None = None,
) -> int:
    """Idempotently mirror AI Inbox partner referrals into referral_entries as 'received'."""
    cid = int(company_id)
    if inbox_rows is None:
        ws = store.workspaces.find_one({"company_id": cid}) or {}
        inbox_rows = ws.get("inbox") if isinstance(ws.get("inbox"), list) else []
    synced = 0
    now_iso = _utc_now().isoformat()

    for item in inbox_rows:
        if not isinstance(item, dict):
            continue
        ref_meta = item.get("referral_meta") if isinstance(item.get("referral_meta"), dict) else {}
        is_ref = bool(item.get("is_referral") or ref_meta)
        if not is_ref:
            continue

        item_id = str(item.get("id") or item.get("message_id") or "")
        referrer = ref_meta.get("referrer") if isinstance(ref_meta.get("referrer"), dict) else {}
        partner_name = str(referrer.get("name") or item.get("sender") or "Referral Partner").strip()[:100]
        partner_handle = str(referrer.get("email") or item.get("handle") or "").strip()[:120]
        group_tag = str(referrer.get("group_tag") or "Partner Referral").strip()[:50]
        prospects = (
            ref_meta.get("referred_prospects")
            if isinstance(ref_meta.get("referred_prospects"), list)
            else (ref_meta.get("prospects") if isinstance(ref_meta.get("prospects"), list) else [])
        )

        if not prospects:
            prospects = [{"name": str(item.get("sender") or "Referred Prospect"), "company": ""}]

        for idx, p in enumerate(prospects):
            if not isinstance(p, dict):
                continue
            p_name = str(p.get("name") or "Referred Client").strip()[:100]
            p_comp = str(p.get("company") or "").strip()[:120]
            seed = f"{cid}:{item_id}:{idx}:{p_name.lower()}"
            ref_id = f"ref_inb_{hashlib.sha256(seed.encode('utf-8')).hexdigest()[:10]}"
            existing = store.referral_entries.find_one({"company_id": cid, "ref_id": ref_id})
            lead_code = str(p.get("lead_code") or (item.get("crm_identity") or {}).get("lead_code") or "").strip()[:30]
            stage = "contacted" if lead_code else "pending"
            doc = {
                "company_id": cid,
                "ref_id": ref_id,
                "direction": "received",
                "member_id": "default",
                "member_name": "Workspace Team",
                "partner_name": partner_name,
                "partner_handle": partner_handle,
                "group_tag": group_tag,
                "prospect_name": p_name,
                "prospect_company": p_comp,
                "deal_value": float((existing or {}).get("deal_value") or 0.0),
                "stage": str((existing or {}).get("stage") or stage),
                "lead_code": lead_code or str((existing or {}).get("lead_code") or ""),
                "source": "inbox_auto",
                "notes": str(p.get("requirement") or item.get("summary") or "").strip()[:260],
                "week_label": str((existing or {}).get("week_label") or _current_week_label()),
                "created_at": str((existing or {}).get("created_at") or item.get("time") or now_iso),
                "updated_at": now_iso,
            }
            store.referral_entries.update_one({"company_id": cid, "ref_id": ref_id}, {"$set": doc}, upsert=True)
            synced += 1
    return synced


def list_referral_entries(company_id: int) -> list[dict[str, Any]]:
    cid = int(company_id)
    rows = [_clean_doc(r) for r in store.referral_entries.find({"company_id": cid})]
    rows.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    return rows


def create_referral_entry(company_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    cid = int(company_id)
    direction = str(payload.get("direction") or "given").strip().lower()
    if direction not in VALID_DIRECTIONS:
        raise ValueError("Direction must be 'given' or 'received'.")
    stage = str(payload.get("stage") or "pending").strip().lower()
    if stage not in VALID_REF_STAGES:
        stage = "pending"

    prospect_name = str(payload.get("prospect_name") or "").strip()[:100]
    partner_name = str(payload.get("partner_name") or "").strip()[:100]
    if not prospect_name and not partner_name:
        raise ValueError("Partner or Prospect name is required.")

    now_iso = _utc_now().isoformat()
    ref_id = f"ref_{uuid.uuid4().hex[:10]}"
    doc = {
        "company_id": cid,
        "ref_id": ref_id,
        "direction": direction,
        "member_id": str(payload.get("member_id") or "default").strip()[:40] or "default",
        "member_name": str(payload.get("member_name") or "Workspace User").strip()[:100],
        "partner_name": partner_name or "Referral Partner",
        "partner_handle": str(payload.get("partner_handle") or "").strip()[:120],
        "group_tag": str(payload.get("group_tag") or "BNI / Partner").strip()[:50] or "Partner",
        "prospect_name": prospect_name or "Referred Lead",
        "prospect_company": str(payload.get("prospect_company") or "").strip()[:120],
        "deal_value": max(0.0, float(payload.get("deal_value") or 0.0)),
        "stage": stage,
        "lead_code": str(payload.get("lead_code") or "").strip()[:30],
        "source": "manual",
        "notes": str(payload.get("notes") or "").strip()[:320],
        "week_label": str(payload.get("week_label") or _current_week_label()),
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    store.referral_entries.update_one({"company_id": cid, "ref_id": ref_id}, {"$set": doc}, upsert=True)
    return _clean_doc(doc)


def update_referral_entry(company_id: int, ref_id: str, updates: dict[str, Any]) -> dict[str, Any]:
    cid = int(company_id)
    doc = store.referral_entries.find_one({"company_id": cid, "ref_id": str(ref_id)})
    if not doc:
        raise ValueError("Referral entry not found.")
    merged = _clean_doc(doc)
    if "direction" in updates and str(updates["direction"]).strip().lower() in VALID_DIRECTIONS:
        merged["direction"] = str(updates["direction"]).strip().lower()
    if "member_id" in updates and updates["member_id"] is not None:
        merged["member_id"] = str(updates["member_id"]).strip()[:40] or merged.get("member_id", "default")
    if "member_name" in updates and updates["member_name"] is not None:
        merged["member_name"] = str(updates["member_name"]).strip()[:100] or merged.get("member_name", "Team")
    if "partner_name" in updates and updates["partner_name"] is not None:
        merged["partner_name"] = str(updates["partner_name"]).strip()[:100] or merged.get("partner_name", "Partner")
    if "partner_handle" in updates and updates["partner_handle"] is not None:
        merged["partner_handle"] = str(updates["partner_handle"]).strip()[:120]
    if "group_tag" in updates and updates["group_tag"] is not None:
        merged["group_tag"] = str(updates["group_tag"]).strip()[:50]
    if "prospect_name" in updates and updates["prospect_name"] is not None:
        merged["prospect_name"] = str(updates["prospect_name"]).strip()[:100] or merged.get("prospect_name", "Client")
    if "prospect_company" in updates and updates["prospect_company"] is not None:
        merged["prospect_company"] = str(updates["prospect_company"]).strip()[:120]
    if "stage" in updates and str(updates["stage"]).strip().lower() in VALID_REF_STAGES:
        merged["stage"] = str(updates["stage"]).strip().lower()
    if "deal_value" in updates and updates["deal_value"] is not None:
        merged["deal_value"] = max(0.0, float(updates["deal_value"]))
    if "lead_code" in updates and updates["lead_code"] is not None:
        merged["lead_code"] = str(updates["lead_code"]).strip()[:30]
    if "notes" in updates and updates["notes"] is not None:
        merged["notes"] = str(updates["notes"]).strip()[:320]
    merged["updated_at"] = _utc_now().isoformat()
    store.referral_entries.update_one({"company_id": cid, "ref_id": str(ref_id)}, {"$set": merged})
    return merged


def delete_referral_entry(company_id: int, ref_id: str) -> bool:
    return _delete_tenant_doc(store.referral_entries, {"company_id": int(company_id), "ref_id": str(ref_id)})


def list_training_records(company_id: int) -> list[dict[str, Any]]:
    cid = int(company_id)
    rows = [_clean_doc(r) for r in store.training_records.find({"company_id": cid})]
    rows.sort(key=lambda r: (str(r.get("scheduled_date") or ""), str(r.get("created_at") or "")), reverse=True)
    return rows


def create_training_record(company_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    cid = int(company_id)
    title = str(payload.get("title") or "").strip()[:160]
    if not title:
        raise ValueError("Training title is required.")
    status = str(payload.get("attendance_status") or "attended").strip().lower()
    if status not in VALID_TRAINING_STATUSES:
        status = "attended"
    sched = str(payload.get("scheduled_date") or _utc_now().strftime("%Y-%m-%d")).strip()[:20]
    dt_obj = _parse_iso(sched) or _utc_now()
    now_iso = _utc_now().isoformat()
    training_id = f"trn_{uuid.uuid4().hex[:10]}"
    doc = {
        "company_id": cid,
        "training_id": training_id,
        "title": title,
        "category": str(payload.get("category") or "MSP / Networking").strip()[:60] or "Training",
        "trainer_name": str(payload.get("trainer_name") or "Chapter / Org Lead").strip()[:100],
        "scheduled_date": sched,
        "duration_mins": max(15, min(480, int(payload.get("duration_mins") or 60))),
        "member_id": str(payload.get("member_id") or "default").strip()[:40] or "default",
        "member_name": str(payload.get("member_name") or "Workspace User").strip()[:100],
        "attendance_status": status,
        "credits_earned": max(0, int(payload.get("credits_earned") or (1 if status == "attended" else 0))),
        "notes": str(payload.get("notes") or "").strip()[:300],
        "week_label": _current_week_label(dt_obj),
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    store.training_records.update_one({"company_id": cid, "training_id": training_id}, {"$set": doc}, upsert=True)
    return _clean_doc(doc)


def update_training_record(company_id: int, training_id: str, updates: dict[str, Any]) -> dict[str, Any]:
    cid = int(company_id)
    doc = store.training_records.find_one({"company_id": cid, "training_id": str(training_id)})
    if not doc:
        raise ValueError("Training record not found.")
    merged = _clean_doc(doc)
    if "title" in updates and updates["title"] is not None:
        clean_t = str(updates["title"]).strip()[:160]
        if clean_t:
            merged["title"] = clean_t
    if "category" in updates and updates["category"] is not None:
        merged["category"] = str(updates["category"]).strip()[:60] or merged.get("category", "Training")
    if "trainer_name" in updates and updates["trainer_name"] is not None:
        merged["trainer_name"] = str(updates["trainer_name"]).strip()[:100]
    if "scheduled_date" in updates and updates["scheduled_date"] is not None:
        merged["scheduled_date"] = str(updates["scheduled_date"]).strip()[:20]
    if "duration_mins" in updates and updates["duration_mins"] is not None:
        merged["duration_mins"] = max(15, min(480, int(updates["duration_mins"])))
    if "member_id" in updates and updates["member_id"] is not None:
        merged["member_id"] = str(updates["member_id"]).strip()[:40] or merged.get("member_id", "default")
    if "member_name" in updates and updates["member_name"] is not None:
        merged["member_name"] = str(updates["member_name"]).strip()[:100] or merged.get("member_name", "Member")
    if "attendance_status" in updates and updates["attendance_status"] is not None:
        st = str(updates["attendance_status"] or "").strip().lower()
        if st not in VALID_TRAINING_STATUSES:
            raise ValueError("Status must be attended, missed, or upcoming.")
        merged["attendance_status"] = st
        if st == "attended" and int(merged.get("credits_earned") or 0) == 0:
            merged["credits_earned"] = 1
        elif st == "missed":
            merged["credits_earned"] = 0
    if "notes" in updates and updates["notes"] is not None:
        merged["notes"] = str(updates["notes"]).strip()[:300]
    merged["updated_at"] = _utc_now().isoformat()
    store.training_records.update_one({"company_id": cid, "training_id": str(training_id)}, {"$set": merged})
    return merged


def delete_training_record(company_id: int, training_id: str) -> bool:
    return _delete_tenant_doc(store.training_records, {"company_id": int(company_id), "training_id": str(training_id)})


async def _fetch_crm_revenue_summary(company_id: int, crm_token: str | None) -> dict[str, Any]:
    """Pull optional live CRM deal counts & pipeline value without failing if offline."""
    cid = int(company_id)
    cases = list(store.business_cases.find({"company_id": cid}))
    pi_count = sum(1 for c in cases if c.get("pi_id"))
    order_count = sum(1 for c in cases if c.get("order_id"))
    case_value = 0.0
    for c in cases:
        try:
            case_value += float(c.get("total_amount") or c.get("po_amount") or 0.0)
        except (TypeError, ValueError):
            pass

    live_leads = 0
    live_quotes = 0
    live_orders = 0
    live_revenue = 0.0
    if crm_token:
        try:
            client = CrmApiClient(crm_token=crm_token, company_id=cid)
            l_res = await client.list_leads(limit=200)
            q_res = await client.list_quotations(limit=200)
            o_res = await client.list_orders(limit=200)
            leads_items = (l_res.get("data") or {}).get("items") or []
            quotes_items = (q_res.get("data") or {}).get("items") or []
            orders_items = (o_res.get("data") or {}).get("items") or []
            live_leads = len(leads_items)
            live_quotes = len(quotes_items)
            live_orders = len(orders_items)
            for row in orders_items:
                try:
                    live_revenue += float(row.get("grand_total") or row.get("total_amount") or 0.0)
                except (TypeError, ValueError):
                    pass
        except CrmClientError:
            pass
        except Exception as exc:
            _LOG.debug("CRM dashboard revenue fetch skipped: %s", exc)

    return {
        "pi_count": pi_count,
        "order_count": max(order_count, live_orders),
        "live_leads": live_leads,
        "live_quotes": live_quotes,
        "crm_pipeline_value": max(case_value, live_revenue),
    }


async def compute_weekly_tracking_sheet(
    *,
    company_id: int,
    organization_name: str = "Our Organization",
    crm_token: str | None = None,
    inbox_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Aggregate live Referrals Given/Received, Inactive Members, Missed Trainings, Meetings, Follow-ups & Revenue."""
    cid = int(company_id)
    now = _utc_now()
    settings = get_report_settings(cid)
    inactivity_days = int(settings["inactivity_days_threshold"])

    sync_inbox_referrals_to_tracker(cid, inbox_rows=inbox_rows)
    referrals = list_referral_entries(cid)
    trainings = list_training_records(cid)

    pitch_profiles = [_clean_doc(p) for p in store.pitch_profiles.find({"company_id": cid})]
    pitches = [_clean_doc(p) for p in store.pitch_history.find({"company_id": cid})]
    appointments = [_clean_doc(a) for a in store.appointments.find({"company_id": cid})]
    moms = [_clean_doc(m) for m in store.meeting_minutes.find({"company_id": cid})]
    followups = [_clean_doc(f) for f in store.followup_entries.find({"company_id": cid})]

    ws = store.workspaces.find_one({"company_id": cid}) or {}
    ref_cfg = ws.get("referral_settings") if isinstance(ws.get("referral_settings"), dict) else {}
    partner_cfg_rows = ref_cfg.get("partner_emails") if isinstance(ref_cfg.get("partner_emails"), list) else []

    # Build normalized Member Directory for Scorecard
    member_map: dict[str, dict[str, Any]] = {}

    def _ensure_member(key: str, name: str, role: str = "Team / Presenter", company: str = "") -> dict[str, Any]:
        clean_k = str(key or "").strip().lower() or name.strip().lower() or "default"
        if clean_k not in member_map:
            member_map[clean_k] = {
                "member_key": clean_k,
                "member_id": clean_k,
                "member_name": name.strip() or "Workspace Member",
                "profession_or_company": company.strip() or role,
                "role_type": role,
                "referrals_given": 0,
                "referrals_received": 0,
                "referral_revenue": 0.0,
                "won_referrals": 0,
                "meetings_1on1": 0,
                "pitches_done": 0,
                "trainings_attended": 0,
                "trainings_missed": 0,
                "last_activity_at": "",
                "days_inactive": 999,
                "activity_status": "Inactive",
            }
        return member_map[clean_k]

    for p in pitch_profiles:
        m = _ensure_member(
            str(p.get("member_id") or p.get("member_name")),
            str(p.get("member_name") or "Workspace User"),
            "Presenter",
            str(p.get("profession") or p.get("company_name") or ""),
        )
        m["member_id"] = str(p.get("member_id") or m["member_id"])

    for partner in partner_cfg_rows:
        if isinstance(partner, dict):
            pname = str(partner.get("name") or partner.get("email") or "Referral Partner")
            _ensure_member(
                str(partner.get("email") or pname),
                pname,
                "Partner Network",
                str(partner.get("group_tag") or "Partner"),
            )

    def _bump_date(m: dict[str, Any], ts: str) -> None:
        if ts and (not m["last_activity_at"] or ts > m["last_activity_at"]):
            m["last_activity_at"] = ts

    given_count = 0
    received_count = 0
    referral_revenue = 0.0
    won_ref_count = 0

    for r in referrals:
        direction = str(r.get("direction") or "given")
        val = float(r.get("deal_value") or 0.0)
        is_won = str(r.get("stage") or "").lower() == "won"
        ts = str(r.get("updated_at") or r.get("created_at") or "")
        if direction == "given":
            given_count += 1
            m = _ensure_member(
                str(r.get("member_id") or r.get("member_name")),
                str(r.get("member_name") or "Workspace Team"),
                "Team / Member",
                str(r.get("group_tag") or ""),
            )
            m["referrals_given"] += 1
            m["referral_revenue"] += val
            if is_won:
                m["won_referrals"] += 1
            _bump_date(m, ts)
        else:
            received_count += 1
            p_key = str(r.get("partner_handle") or r.get("partner_name") or "partner")
            m = _ensure_member(
                p_key,
                str(r.get("partner_name") or "Referral Partner"),
                "Partner / Referrer",
                str(r.get("group_tag") or ""),
            )
            m["referrals_received"] += 1
            m["referral_revenue"] += val
            if is_won:
                m["won_referrals"] += 1
            _bump_date(m, ts)
        referral_revenue += val
        if is_won:
            won_ref_count += 1

    for pit in pitches:
        key = str(pit.get("member_id") or pit.get("member_name") or "default")
        m = _ensure_member(key, str(pit.get("member_name") or "Presenter"), "Presenter")
        m["pitches_done"] += 1
        _bump_date(m, str(pit.get("created_at") or ""))

    for trn in trainings:
        key = str(trn.get("member_id") or trn.get("member_name") or "default")
        m = _ensure_member(key, str(trn.get("member_name") or "Member"), "Member")
        st = str(trn.get("attendance_status") or "attended")
        if st == "attended":
            m["trainings_attended"] += 1
            _bump_date(m, str(trn.get("scheduled_date") or trn.get("created_at") or ""))
        elif st == "missed":
            m["trainings_missed"] += 1

    # Link 1-2-1 appointments where attendee matches member or default owner handled 1-2-1
    confirmed_appts = 0
    completed_appts = 0
    upcoming_appts = 0
    one_on_one_count = 0
    for ap in appointments:
        st = str(ap.get("status") or "confirmed").lower()
        if st in {"confirmed", "rescheduled"}:
            confirmed_appts += 1
            upcoming_appts += 1
        elif st == "completed":
            completed_appts += 1
        if str(ap.get("meeting_type") or "1-2-1") == "1-2-1":
            one_on_one_count += 1
            if "default" in member_map:
                member_map["default"]["meetings_1on1"] += 1
                _bump_date(member_map["default"], str(ap.get("start_utc") or ap.get("created_at") or ""))

    # Calculate inactivity status for every tracked member
    profile_created_map = {
        str(p.get("member_id") or "").strip().lower(): _parse_iso(p.get("created_at")) for p in pitch_profiles
    }
    scorecard: list[dict[str, Any]] = []
    inactive_members: list[dict[str, Any]] = []
    for m in member_map.values():
        last_dt = _parse_iso(m["last_activity_at"])
        days_gap = max(0, (now - last_dt).days) if last_dt else 999
        total_actions = (
            m["referrals_given"]
            + m["referrals_received"]
            + m["meetings_1on1"]
            + m["pitches_done"]
            + m["trainings_attended"]
        )
        m["days_inactive"] = days_gap if total_actions > 0 else 999
        m["referral_revenue"] = round(float(m["referral_revenue"]), 2)
        created_dt = profile_created_map.get(str(m.get("member_id") or "").lower())
        is_brand_new_default = (
            str(m.get("member_id") or "") == "default"
            and created_dt is not None
            and max(0, (now - created_dt).days) < inactivity_days
            and m["trainings_missed"] == 0
        )
        if is_brand_new_default and total_actions == 0:
            m["activity_status"] = "Active"
        elif total_actions == 0 or days_gap >= inactivity_days:
            m["activity_status"] = "Inactive"
            inactive_members.append(m)
        elif m["referrals_given"] == 0 and m["trainings_missed"] > m["trainings_attended"]:
            m["activity_status"] = "At Risk"
        else:
            m["activity_status"] = "Active"
        scorecard.append(m)

    scorecard.sort(
        key=lambda row: (
            row["activity_status"] != "Inactive",
            -(row["referrals_given"] + row["referrals_received"]),
            row["member_name"],
        )
    )

    missed_trainings = [t for t in trainings if str(t.get("attendance_status") or "") == "missed"]
    attended_trainings = [t for t in trainings if str(t.get("attendance_status") or "") == "attended"]

    # Follow-ups summary (live sheet when CRM token exists, otherwise persisted entries)
    fu_pending = sum(
        1
        for f in followups
        if str(f.get("status") or "").lower() in {"due", "pending"}
        or (not f.get("status") and int(f.get("send_count") or 0) == 0)
    )
    fu_sent = sum(1 for f in followups if str(f.get("status") or "").lower() == "sent" or bool(f.get("last_sent_at")))
    fu_replied = sum(
        1
        for f in followups
        if bool(f.get("replied")) or bool(f.get("replied_at")) or str(f.get("status") or "").lower() == "replied"
    )
    if crm_token:
        try:
            from app.services.whatsapp_followup import build_today_followup_sheet

            fu_client = CrmApiClient(crm_token=crm_token, company_id=cid)
            fu_sheet = await build_today_followup_sheet(
                company_id=cid,
                client=fu_client,
                organization_name=organization_name,
            )
            fu_cnts = fu_sheet.get("counts") if isinstance(fu_sheet.get("counts"), dict) else {}
            if fu_cnts:
                fu_pending = max(fu_pending, int(fu_cnts.get("due") or fu_cnts.get("due_today") or 0))
                fu_sent = max(fu_sent, int(fu_cnts.get("sent") or fu_cnts.get("sent_today") or 0))
                fu_replied = max(fu_replied, int(fu_cnts.get("replied") or fu_cnts.get("replied_today") or 0))
        except Exception as exc:
            _LOG.debug("Live follow-up counts fallback used: %s", exc)

    crm_rev = await _fetch_crm_revenue_summary(cid, crm_token)
    total_revenue = round(referral_revenue + float(crm_rev.get("crm_pipeline_value") or 0.0), 2)

    weekly_reports = [_clean_doc(r) for r in store.weekly_reports.find({"company_id": cid})]
    weekly_reports.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)

    return {
        "organization_name": organization_name,
        "current_week": _current_week_label(now),
        "settings": settings,
        "kpis": {
            "referrals_given": given_count,
            "referrals_received": received_count,
            "won_referrals": won_ref_count,
            "referral_revenue": round(referral_revenue, 2),
            "inactive_members_count": len(inactive_members),
            "total_members": len(scorecard),
            "trainings_attended": len(attended_trainings),
            "missed_trainings_count": len(missed_trainings),
            "meetings_total": len(appointments),
            "meetings_completed": completed_appts,
            "meetings_upcoming": upcoming_appts,
            "one_on_one_count": one_on_one_count,
            "moms_logged": len(moms),
            "followups_pending": fu_pending,
            "followups_sent": fu_sent,
            "followups_replied": fu_replied,
            "crm_pi_count": crm_rev["pi_count"],
            "crm_order_count": crm_rev["order_count"],
            "crm_live_leads": crm_rev["live_leads"],
            "crm_live_quotes": crm_rev["live_quotes"],
            "total_tracked_revenue": total_revenue,
        },
        "scorecard": scorecard,
        "inactive_members": inactive_members,
        "referrals": referrals,
        "trainings": trainings,
        "missed_trainings": missed_trainings,
        "sunday_reports": weekly_reports[:25],
    }


async def _emit_prog(
    cb: Callable[[str, int, str], Awaitable[None]] | None,
    step: str,
    progress: int,
    label: str,
) -> None:
    if cb is not None:
        await cb(step, progress, label)


async def generate_sunday_weekly_report(
    *,
    company_id: int,
    organization_name: str = "Our Organization",
    crm_token: str | None = None,
    inbox_rows: list[dict[str, Any]] | None = None,
    triggered_by: str = "manual",
    progress_cb: Callable[[str, int, str], Awaitable[None]] | None = None,
) -> dict[str, Any]:
    """Compile & AI-summarize the Sunday Executive Summary across meetings, follow-ups, referrals & revenue."""
    cid = int(company_id)
    await _emit_prog(progress_cb, "collect", 20, "Collecting meetings, follow-ups, and CRM deal numbers...")
    sheet = await compute_weekly_tracking_sheet(
        company_id=cid,
        organization_name=organization_name,
        crm_token=crm_token,
        inbox_rows=inbox_rows,
    )
    k = sheet["kpis"]
    week_lbl = sheet["current_week"]

    await _emit_prog(
        progress_cb, "referrals", 52, "Analyzing referrals given vs received, inactive members & trainings..."
    )
    inactive_names = [m["member_name"] for m in sheet["inactive_members"][:6]]
    missed_titles = [f"{t['member_name']} ({t['title']})" for t in sheet["missed_trainings"][:5]]

    # Deterministic Executive Fallback
    now = _utc_now()
    period_start = (now - timedelta(days=6)).strftime("%d %b %Y")
    period_end = now.strftime("%d %b %Y")
    inactive_txt = ", ".join(inactive_names) if inactive_names else "None (All members active!)"
    missed_txt = ", ".join(missed_titles) if missed_titles else "Zero missed trainings this cycle"

    highlights = [
        f"Meetings & 1-2-1s: {k['meetings_total']} total ({k['one_on_one_count']} 1-2-1s, {k['meetings_completed']} completed, {k['meetings_upcoming']} upcoming, {k['moms_logged']} MoMs logged).",
        f"Pending Follow-Ups: {k['followups_pending']} pending/due WhatsApp follow-ups ({k['followups_sent']} sent, {k['followups_replied']} customer replies).",
        f"Referrals Given vs Received: {k['referrals_given']} Given vs {k['referrals_received']} Received ({k['won_referrals']} closed won).",
        f"Inactive & Training Alerts: {k['inactive_members_count']} inactive member(s) [{inactive_txt}]; {k['missed_trainings_count']} missed training(s) [{missed_txt}].",
        f"Revenue & Pipeline: ₹{k['total_tracked_revenue']:,.0f} combined referral + CRM pipeline ({k['crm_pi_count']} PIs, {k['crm_order_count']} Orders).",
    ]

    summary_text = (
        f"SUNDAY WEEKLY EXECUTIVE SUMMARY — {organization_name}\n"
        f"Cycle: {week_lbl} ({period_start} – {period_end})\n"
        "--------------------------------------------------\n"
        f"1. MEETINGS & 1-2-1s:\n"
        f"   • Total Tracked: {k['meetings_total']} | Completed: {k['meetings_completed']} | Upcoming: {k['meetings_upcoming']} | MoMs Synced: {k['moms_logged']}\n\n"
        f"2. PENDING FOLLOW-UPS:\n"
        f"   • Pending Today/Overdue: {k['followups_pending']} | Sent: {k['followups_sent']} | Replied: {k['followups_replied']}\n\n"
        f"3. REFERRALS & TRAINING HEALTH:\n"
        f"   • Referrals Given: {k['referrals_given']} vs Referrals Received: {k['referrals_received']} (Won: {k['won_referrals']})\n"
        f"   • Inactive Members ({k['inactive_members_count']}): {inactive_txt}\n"
        f"   • Missed Trainings ({k['missed_trainings_count']}): {missed_txt}\n\n"
        f"4. REVENUE & CRM PIPELINE:\n"
        f"   • Tracked Referral Revenue: ₹{k['referral_revenue']:,.0f} | Total Pipeline & Deals: ₹{k['total_tracked_revenue']:,.0f}\n"
        f"   • CRM Proforma Invoices: {k['crm_pi_count']} | Confirmed Sales Orders: {k['crm_order_count']}\n\n"
        "5. MONDAY TOP PRIORITIES:\n"
        f"   • Clear {k['followups_pending']} pending follow-up(s) via WhatsApp Follow-Up Sheet.\n"
        + (
            f"   • Schedule quick 1-2-1 check-in with {len(inactive_names)} inactive member(s).\n"
            if inactive_names
            else "   • Recognize active referral contributors at this week's meeting.\n"
        )
        + "   • Review pending quoted referrals and follow up to close revenue."
    )

    await _emit_prog(progress_cb, "ai_summarize", 78, "Drafting executive Sunday narrative & Monday priorities...")
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if AsyncOpenAI is not None and api_key:
        prompt = (
            f"You are an Executive Chief-of-Staff summarizing this week's CRM & networking sheet every Sunday for {organization_name}.\n"
            f"Exact verified numbers JSON: {json.dumps({'kpis': k, 'inactive_members': inactive_names, 'missed_trainings': missed_titles})}\n"
            "Return STRICT JSON with keys:\n"
            "- summary_text: Clean, crisp Sunday WhatsApp/Email executive brief covering (1) Meetings, (2) Pending Follow-ups, (3) Referrals Given vs Received + Inactive Members + Missed Trainings, (4) Revenue & Pipeline, (5) Monday Action Priorities.\n"
            "- ai_highlights: Array of 4 short punchy executive bullet points using exact numbers."
        )
        try:
            oai = AsyncOpenAI(api_key=api_key, timeout=16.0)
            resp = await oai.chat.completions.create(
                model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                temperature=0.35,
                response_format={"type": "json_object"},
                messages=[{"role": "user", "content": prompt}],
            )
            parsed = json.loads(str(resp.choices[0].message.content or "").strip())
            if isinstance(parsed, dict) and str(parsed.get("summary_text") or "").strip():
                summary_text = str(parsed["summary_text"]).strip()[:3500]
            if isinstance(parsed, dict) and isinstance(parsed.get("ai_highlights"), list) and parsed["ai_highlights"]:
                highlights = [str(x).strip()[:240] for x in parsed["ai_highlights"][:5] if str(x).strip()]
        except Exception as exc:
            _LOG.debug("Sunday AI summary fell back to deterministic executive report: %s", exc)

    report_id = f"wrep_{uuid.uuid4().hex[:10]}"
    doc = {
        "company_id": cid,
        "report_id": report_id,
        "week_label": week_lbl,
        "period_start": period_start,
        "period_end": period_end,
        "triggered_by": triggered_by,
        "summary_text": summary_text,
        "ai_highlights": highlights,
        "snapshot": k,
        "inactive_names": inactive_names,
        "missed_titles": missed_titles,
        "delivery_status": "saved",
        "created_at": now.isoformat(),
    }
    store.weekly_reports.update_one({"company_id": cid, "report_id": report_id}, {"$set": doc}, upsert=True)
    doc.pop("_id", None)
    await _emit_prog(progress_cb, "done", 100, f"Sunday Weekly Report saved ({week_lbl})!")
    return doc


def get_sunday_report_by_id(company_id: int, report_id: str) -> dict[str, Any] | None:
    doc = store.weekly_reports.find_one({"company_id": int(company_id), "report_id": str(report_id)})
    return _clean_doc(doc) if doc else None


def delete_sunday_report(company_id: int, report_id: str) -> bool:
    return _delete_tenant_doc(store.weekly_reports, {"company_id": int(company_id), "report_id": str(report_id)})


async def export_tracking_workbook_xlsx(
    *,
    company_id: int,
    organization_name: str = "Organization",
    crm_token: str | None = None,
    inbox_rows: list[dict[str, Any]] | None = None,
) -> bytes:
    """Build a multi-tab Excel (.xlsx) workbook matching the enterprise Referral & Training Sheet."""
    sheet_data = await compute_weekly_tracking_sheet(
        company_id=company_id,
        organization_name=organization_name,
        crm_token=crm_token,
        inbox_rows=inbox_rows,
    )
    wb = Workbook()
    navy_fill = PatternFill(start_color="00388B", end_color="00388B", fill_type="solid")
    head_font = Font(bold=True, color="FFFFFF", size=11)

    def _style_header(ws: Any, headers: list[str]) -> None:
        ws.append(headers)
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = navy_fill
            cell.font = head_font
            cell.alignment = Alignment(horizontal="left", vertical="center")
        ws.freeze_panes = "A2"

    # Sheet 1: Member Scorecard & Inactivity
    ws1 = wb.active
    ws1.title = "Member Scorecard"
    _style_header(
        ws1,
        [
            "Member / Partner",
            "Profession / Group",
            "Referrals Given",
            "Referrals Received",
            "Won Deals",
            "Tracked Revenue",
            "1-2-1 Meetings",
            "30s Pitches",
            "Trainings Attended",
            "Missed Trainings",
            "Days Since Activity",
            "Status",
        ],
    )
    for m in sheet_data["scorecard"]:
        ws1.append(
            [
                _safe_excel_val(m["member_name"]),
                _safe_excel_val(m["profession_or_company"]),
                m["referrals_given"],
                m["referrals_received"],
                m["won_referrals"],
                m["referral_revenue"],
                m["meetings_1on1"],
                m["pitches_done"],
                m["trainings_attended"],
                m["trainings_missed"],
                m["days_inactive"] if m["days_inactive"] < 999 else "N/A",
                _safe_excel_val(m["activity_status"]),
            ]
        )

    # Sheet 2: Referral Ledger
    ws2 = wb.create_sheet("Referral Ledger")
    _style_header(
        ws2,
        [
            "Ref ID",
            "Week",
            "Direction",
            "Member",
            "Partner / Referrer",
            "Group",
            "Prospect Name",
            "Company",
            "Deal Value",
            "Stage",
            "CRM Lead",
            "Source",
        ],
    )
    for r in sheet_data["referrals"]:
        ws2.append(
            [
                _safe_excel_val(r.get("ref_id")),
                _safe_excel_val(r.get("week_label")),
                _safe_excel_val(str(r.get("direction") or "").upper()),
                _safe_excel_val(r.get("member_name")),
                _safe_excel_val(r.get("partner_name")),
                _safe_excel_val(r.get("group_tag")),
                _safe_excel_val(r.get("prospect_name")),
                _safe_excel_val(r.get("prospect_company")),
                float(r.get("deal_value") or 0.0),
                _safe_excel_val(r.get("stage")),
                _safe_excel_val(r.get("lead_code")),
                _safe_excel_val(r.get("source")),
            ]
        )

    # Sheet 3: Training & Attendance
    ws3 = wb.create_sheet("Training Tracker")
    _style_header(
        ws3,
        [
            "Training ID",
            "Scheduled Date",
            "Title",
            "Category",
            "Member",
            "Attendance Status",
            "Credits Earned",
            "Notes",
        ],
    )
    for t in sheet_data["trainings"]:
        ws3.append(
            [
                _safe_excel_val(t.get("training_id")),
                _safe_excel_val(t.get("scheduled_date")),
                _safe_excel_val(t.get("title")),
                _safe_excel_val(t.get("category")),
                _safe_excel_val(t.get("member_name")),
                _safe_excel_val(str(t.get("attendance_status") or "").upper()),
                int(t.get("credits_earned") or 0),
                _safe_excel_val(t.get("notes")),
            ]
        )

    # Sheet 4: Sunday Reports History
    ws4 = wb.create_sheet("Sunday Summaries")
    _style_header(ws4, ["Report ID", "Week", "Triggered By", "Created At", "Executive Summary"])
    for rep in sheet_data["sunday_reports"]:
        ws4.append(
            [
                _safe_excel_val(rep.get("report_id")),
                _safe_excel_val(rep.get("week_label")),
                _safe_excel_val(rep.get("triggered_by")),
                _safe_excel_val(rep.get("created_at")),
                _safe_excel_val(rep.get("summary_text")),
            ]
        )

    # Sheet 5: Daily Bhagavad Gita & Consulting Video Tracker
    from app.services.daily_video_engine import append_video_tracker_worksheet

    append_video_tracker_worksheet(wb, company_id)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


async def run_sunday_weekly_reports_tick(
    *,
    inbox_getter: Callable[[int], list[dict[str, Any]]] | None = None,
) -> int:
    """24x7 background job: automatically compile Sunday weekly reports per tenant on Sunday >= configured hour."""
    generated = 0
    for ws in list(store.workspaces.find({})):
        cid = ws.get("company_id")
        if cid is None:
            continue
        cid_int = int(cid)
        cfg = get_report_settings(cid_int)
        if not cfg.get("sunday_auto_enabled", True):
            continue

        sla = get_sla_policy(cid_int)
        tz_name = str(sla.get("timezone") or "Asia/Kolkata")
        try:
            local_now = datetime.now(ZoneInfo(tz_name))
        except Exception:
            local_now = _utc_now()

        # Sunday == weekday() 6
        if local_now.weekday() != 6 or local_now.hour < int(cfg.get("sunday_hour_local", 20)):
            continue

        wk_lbl = _current_week_label(local_now)
        already = store.weekly_reports.find_one(
            {"company_id": cid_int, "week_label": wk_lbl, "triggered_by": "sunday_scheduler"}
        )
        if already:
            continue

        org_name = str(ws.get("company_name") or f"Org {cid_int}")
        inb = inbox_getter(cid_int) if callable(inbox_getter) else (ws.get("inbox") if isinstance(ws.get("inbox"), list) else None)
        try:
            rep = await generate_sunday_weekly_report(
                company_id=cid_int,
                organization_name=org_name,
                inbox_rows=inb,
                triggered_by="sunday_scheduler",
            )
            generated += 1
            if not bool(ws.get("emergency_stop")):
                from app.services.inbox_delivery import stream_appointment_share_delivery

                sched_crm_tok = await mint_service_crm_token(cid_int) or ""
                if not sched_crm_tok:
                    continue
                sent_channels: list[str] = []
                if cfg.get("auto_send_manager_whatsapp") and cfg.get("manager_phone"):
                    wa_done = False
                    async for ev in stream_appointment_share_delivery(
                        channel="whatsapp",
                        recipient=str(cfg["manager_phone"]),
                        recipient_name=str(cfg.get("manager_name") or "Manager"),
                        subject="",
                        body_text=str(rep.get("summary_text") or ""),
                        appointment_id=f"wrep_{rep['report_id']}",
                        mode="invite",
                        emergency_stop=False,
                        crm_token=sched_crm_tok,
                    ):
                        if isinstance(ev, dict) and ev.get("type") == "done":
                            wa_done = True
                    if wa_done:
                        sent_channels.append("whatsapp")
                if cfg.get("auto_send_manager_email") and cfg.get("manager_email"):
                    em_done = False
                    async for ev in stream_appointment_share_delivery(
                        channel="email",
                        recipient=str(cfg["manager_email"]),
                        recipient_name=str(cfg.get("manager_name") or "Manager"),
                        subject=f"Sunday Weekly Executive Summary ({wk_lbl}) — {org_name}",
                        body_text=str(rep.get("summary_text") or ""),
                        appointment_id=f"wrep_{rep['report_id']}",
                        mode="invite",
                        emergency_stop=False,
                        crm_token=sched_crm_tok,
                    ):
                        if isinstance(ev, dict) and ev.get("type") == "done":
                            em_done = True
                    if em_done:
                        sent_channels.append("email")
                if sent_channels:
                    d_status = "sent_both" if len(sent_channels) == 2 else f"sent_{sent_channels[0]}"
                    store.weekly_reports.update_one(
                        {"company_id": cid_int, "report_id": rep["report_id"]},
                        {"$set": {"delivery_status": d_status}},
                    )
        except Exception as exc:
            _LOG.debug("Sunday scheduler skipped company %s: %s", cid_int, exc)
    return generated
