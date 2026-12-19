"""Feature #3 Service: Appointments & 1-2-1s Tracker, Booking Link Slots, Calendly & Google Calendar Sync."""

from __future__ import annotations

import asyncio
import csv
import hashlib
import hmac
import io
import ipaddress
import json
import logging
import os
import re
import secrets
import socket
import threading
import time as _time
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from urllib.parse import urlparse

import httpx

from app.connectors.crm_client import CrmApiClient, CrmClientError
from app.core.config import get_settings
from app.core.db import store
from app.services.sla_monitor import _parse_hhmm, _parse_iso_dt, _resolve_tz, get_sla_policy
from app.services.whatsapp_followup import _extract_list, _norm_phone, _safe_csv_cell

try:
    from openai import AsyncOpenAI
except ImportError:  # pragma: no cover
    AsyncOpenAI = None

_LOG = logging.getLogger(__name__)
_APPT_COMPANY_LOCKS: dict[int, threading.Lock] = {}
_APPT_LOCKS_GUARD = threading.Lock()


def _company_appt_lock(cid: int) -> threading.Lock:
    with _APPT_LOCKS_GUARD:
        lock = _APPT_COMPANY_LOCKS.get(cid)
        if lock is None:
            lock = threading.Lock()
            _APPT_COMPANY_LOCKS[cid] = lock
        return lock

_ACTIVE_STATUSES = {"confirmed", "rescheduled"}
_ALL_APPT_STATUSES = {"confirmed", "completed", "rescheduled", "no_show", "cancelled"}
_VALID_MEETING_TYPES = {"1-2-1", "demo", "quotation_review", "discovery", "follow_up"}
_VALID_PROVIDERS = {"wesal", "calendly", "google_calendar"}
_GCAL_EVENT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,160}$")
_VALID_NOTIFY_CHANNELS = {"auto", "whatsapp", "email", "both", "none"}
_MEETING_LINK_RE = re.compile(
    r"https?://[^\s<>\"']*(?:meet\.google\.com|zoom\.us|teams\.microsoft\.com)[^\s<>\"']*", re.I
)
_BOOKING_REF_RE = re.compile(r"\b(APT-[A-Z0-9]{4,10})\b", re.I)
_EMAIL_ADDR_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_BOOKING_SENDER_RE = re.compile(
    r"(calendar-notification@google\.com|@calendar\.google\.com|notifications@calendly\.com|calendly\.com)",
    re.I,
)
_BOOKING_SUBJECT_RE = re.compile(
    r"(invitation:|accepted:|declined:|updated invitation|canceled event|cancelled event|"
    r"booking|appointment|slot|1-2-1|reschedul|google meet|meeting confirm|calendar)",
    re.I,
)
_BOOKING_BODY_SIGNAL_RE = re.compile(
    r"\b(booked|confirmed\s+(?:the|my|our)?\s*slot|slot\s*(?:confirmed|booked|locked|done)|"
    r"reschedul(?:e|ed)|shift\s+(?:our|the)?\s*(?:call|meeting)|cancel\s+(?:our|the)?\s*(?:call|meeting)|"
    r"maine\s+.*slot|slot\s+confirm\s*k(?:ar|r)|meeting\s+confirm\s*k(?:ar|r)|join\s+meet)\b",
    re.I,
)
_BOOKING_DATETIME_HINT_RE = re.compile(
    r"(\d{4}-\d{2}-\d{2}|\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{4}|"
    r"\b(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*,?\s+\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)|\d{1,2}:\d{2}\s*(?:am|pm)?)",
    re.I,
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _normalize_slug(raw: str, company_id: int) -> str:
    txt = re.sub(r"[^a-z0-9]+", "-", str(raw or "").strip().lower()).strip("-")
    if len(txt) >= 3:
        return f"{txt[:36]}-{int(company_id)}" if not txt.endswith(f"-{int(company_id)}") else txt[:44]
    return f"team-{int(company_id)}"


def _mask_secret(raw: str) -> str:
    s = str(raw or "").strip()
    if not s:
        return ""
    if len(s) <= 8:
        return "****"
    return f"****{s[-4:]}"


def _clean_external_url(raw: str, *, allow_empty: bool = True) -> str:
    s = str(raw or "").strip()
    if not s:
        return "" if allow_empty else ""
    parsed = urlparse(s)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Please enter a valid https:// or http:// booking link URL.")
    return s[:400]


_DEFAULT_REMINDER_OFFSETS = [1440, 60]
_VALID_REMINDER_TONES = {"warm_professional", "friendly_hinglish", "executive_brief"}


def _format_offset_label(offset_mins: int) -> str:
    m = max(5, int(offset_mins))
    if m % 1440 == 0:
        d = m // 1440
        return f"{d}d before" if d > 1 else "24h before"
    if m % 60 == 0:
        h = m // 60
        return f"{h}h before"
    return f"{m}m before"


def _normalize_reminder_settings(cfg: dict[str, Any] | None) -> dict[str, Any]:
    src = cfg or {}
    raw_offsets = src.get("reminder_offsets_mins")
    if isinstance(raw_offsets, list):
        cleaned = sorted({max(5, min(10080, int(x))) for x in raw_offsets if str(x).strip().isdigit()}, reverse=True)
    else:
        cleaned = list(_DEFAULT_REMINDER_OFFSETS)
    if not cleaned and "reminder_offsets_mins" not in src:
        cleaned = list(_DEFAULT_REMINDER_OFFSETS)

    raw_chs = src.get("reminder_channels")
    if isinstance(raw_chs, list):
        chs = [c for c in ("whatsapp", "email") if c in {str(x).strip().lower() for x in raw_chs}]
    else:
        chs = ["whatsapp", "email"]

    tone = str(src.get("reminder_tone") or "warm_professional").strip().lower()
    if tone not in _VALID_REMINDER_TONES:
        tone = "warm_professional"

    return {
        "reminders_enabled": bool(src.get("reminders_enabled", True)),
        "reminder_offsets_mins": cleaned,
        "reminder_channels": chs,
        "reminder_ai_enabled": bool(src.get("reminder_ai_enabled", True)),
        "reminder_tone": tone,
        "reminder_include_meet_link": bool(src.get("reminder_include_meet_link", True)),
        "reminder_dual_timezone": bool(src.get("reminder_dual_timezone", True)),
        "last_reminder_sweep_at": str(src.get("last_reminder_sweep_at") or ""),
        "last_reminder_sweep_note": str(src.get("last_reminder_sweep_note") or ""),
    }


def get_booking_settings(company_id: int, *, organization_name: str = "") -> dict[str, Any]:
    cid = int(company_id or 0)
    doc = store.booking_settings.find_one({"company_id": cid})
    if doc:
        merged = dict(doc)
        merged.pop("_id", None)
        if not merged.get("booking_slug"):
            merged["booking_slug"] = _normalize_slug(organization_name, cid)
        if not merged.get("calendly_webhook_token"):
            merged["calendly_webhook_token"] = secrets.token_hex(12)
        if organization_name and not merged.get("organization_name"):
            merged["organization_name"] = organization_name
        merged.update(_normalize_reminder_settings(merged))
        return merged

    ws_doc = store.workspaces.find_one({"company_id": cid}) or {}
    org_label = str(organization_name or ws_doc.get("company_name") or f"Workspace {cid}").strip()
    slug_seed = str(ws_doc.get("company_slug") or org_label)
    defaults = {
        "company_id": cid,
        "organization_name": org_label,
        "booking_slug": _normalize_slug(slug_seed, cid),
        "default_provider": "wesal",
        "calendly_url": "",
        "calendly_pat": "",
        "calendly_signing_key": "",
        "calendly_webhook_token": secrets.token_hex(12),
        "google_schedule_url": "",
        "google_ics_url": "",
        "default_duration_mins": 30,
        "buffer_mins": 10,
        "meeting_title_default": "1-2-1 Business Discussion",
        "auto_create_lead": False,
        "auto_log_crm_meeting": True,
        "auto_move_stage_meeting": False,
        **_normalize_reminder_settings(None),
        "last_sync_at": "",
        "last_sync_note": "",
        "updated_at": _utc_now().isoformat(),
    }
    if cid > 0:
        try:
            store.booking_settings.update_one({"company_id": cid}, {"$set": defaults}, upsert=True)
        except Exception as exc:
            _LOG.debug("Booking settings init skipped: %s", exc)
    return defaults


def _is_safe_external_url(url: str, *, resolve_dns: bool = False) -> bool:
    """Validate URL is external HTTP(S) and reject loopback/private/link-local/metadata SSRF targets."""
    clean = str(url or "").strip()
    if not clean:
        return True
    parsed = urlparse(clean)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return False
    host = (parsed.hostname or "").strip().lower()
    if not host or host in {"localhost", "localhost.localdomain", "metadata.google.internal"}:
        return False
    if host.endswith((".local", ".internal", ".localhost")):
        return False

    def _ip_is_public(ip_str: str) -> bool:
        try:
            addr = ipaddress.ip_address(ip_str.split("%", 1)[0])
        except ValueError:
            return False
        if (
            addr.is_private
            or addr.is_loopback
            or addr.is_link_local
            or addr.is_multicast
            or addr.is_reserved
            or addr.is_unspecified
        ):
            return False
        return True

    try:
        ipaddress.ip_address(host.split("%", 1)[0])
        return _ip_is_public(host)
    except ValueError:
        pass

    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, None)
        except OSError:
            return False
        for info in infos:
            sock_ip = info[4][0] if info and len(info) > 4 and info[4] else ""
            if sock_ip and not _ip_is_public(sock_ip):
                return False
    return True


def upsert_booking_settings(
    company_id: int,
    updates: dict[str, Any],
    *,
    actor_name: str = "Manager",
    organization_name: str = "",
) -> dict[str, Any]:
    cid = int(company_id or 0)
    cur = get_booking_settings(cid, organization_name=organization_name)

    provider = str(updates.get("default_provider") or cur["default_provider"]).strip().lower()
    if provider not in _VALID_PROVIDERS:
        provider = "wesal"

    calendly_url = (
        _clean_external_url(str(updates["calendly_url"]))
        if "calendly_url" in updates
        else str(cur.get("calendly_url") or "")
    )
    google_schedule_url = (
        _clean_external_url(str(updates["google_schedule_url"]))
        if "google_schedule_url" in updates
        else str(cur.get("google_schedule_url") or "")
    )
    google_ics_url = (
        _clean_external_url(str(updates["google_ics_url"]))
        if "google_ics_url" in updates
        else str(cur.get("google_ics_url") or "")
    )
    for ext_url in (calendly_url, google_schedule_url, google_ics_url):
        if ext_url and not _is_safe_external_url(ext_url):
            raise ValueError("External calendar URLs must point to valid public http/https hosts.")

    calendly_pat = str(cur.get("calendly_pat") or "")
    if "calendly_pat" in updates and str(updates["calendly_pat"] or "").strip():
        cand = str(updates["calendly_pat"]).strip()
        if not cand.startswith("****"):
            calendly_pat = cand[:500]
    if updates.get("clear_calendly_pat"):
        calendly_pat = ""

    signing_key = str(cur.get("calendly_signing_key") or "")
    if "calendly_signing_key" in updates and str(updates["calendly_signing_key"] or "").strip():
        cand_key = str(updates["calendly_signing_key"]).strip()
        if not cand_key.startswith("****"):
            signing_key = cand_key[:300]

    dur = max(15, min(120, int(updates.get("default_duration_mins", cur.get("default_duration_mins", 30)))))
    buf = max(0, min(60, int(updates.get("buffer_mins", cur.get("buffer_mins", 10)))))
    slug_raw = str(updates.get("booking_slug") or cur.get("booking_slug") or "").strip().lower()
    clean_slug = re.sub(r"[^a-z0-9-]+", "-", slug_raw).strip("-")[:48] or str(cur["booking_slug"])
    existing_slug_owner = store.booking_settings.find_one({"booking_slug": clean_slug})
    if existing_slug_owner and int(existing_slug_owner.get("company_id") or 0) not in {0, cid}:
        clean_slug = f"{clean_slug[:40]}-{cid}"

    next_doc = {
        **cur,
        "company_id": cid,
        "organization_name": organization_name or cur.get("organization_name") or f"Workspace {cid}",
        "booking_slug": clean_slug,
        "default_provider": provider,
        "provider_manual_override": bool("default_provider" in updates),
        "calendly_url": calendly_url,
        "calendly_pat": calendly_pat,
        "calendly_signing_key": signing_key,
        "google_schedule_url": google_schedule_url,
        "google_ics_url": google_ics_url,
        "default_duration_mins": dur,
        "buffer_mins": buf,
        "meeting_title_default": str(
            updates.get("meeting_title_default") or cur.get("meeting_title_default") or "1-2-1 Business Discussion"
        ).strip()[:120],
        "auto_create_lead": bool(updates.get("auto_create_lead", cur.get("auto_create_lead", False))),
        "auto_log_crm_meeting": bool(updates.get("auto_log_crm_meeting", cur.get("auto_log_crm_meeting", True))),
        "auto_move_stage_meeting": bool(
            updates.get("auto_move_stage_meeting", cur.get("auto_move_stage_meeting", False))
        ),
        "updated_by": actor_name,
        "updated_at": _utc_now().isoformat(),
    }
    store.booking_settings.update_one({"company_id": cid}, {"$set": next_doc}, upsert=True)
    return next_doc


def upsert_reminder_settings(
    company_id: int,
    updates: dict[str, Any],
    *,
    actor_name: str = "Manager",
    organization_name: str = "",
) -> dict[str, Any]:
    """Update per-company 24x7 automated meeting reminder settings cleanly."""
    cid = int(company_id or 0)
    cur = get_booking_settings(cid, organization_name=organization_name)
    merged_raw = {**cur, **(updates or {})}
    clean_rem = _normalize_reminder_settings(merged_raw)
    patch = {
        **clean_rem,
        "updated_by": actor_name,
        "updated_at": _utc_now().isoformat(),
    }
    store.booking_settings.update_one({"company_id": cid}, {"$set": patch}, upsert=True)
    return _normalize_reminder_settings({**cur, **patch})


def public_safe_settings(cfg: dict[str, Any], *, base_url: str = "") -> dict[str, Any]:
    env_pub = str(get_settings().wesal_public_url or "").strip().rstrip("/")
    prefix = env_pub or base_url.rstrip("/")
    slug = str(cfg.get("booking_slug") or f"team-{int(cfg.get('company_id') or 0)}")
    wesal_url = f"{prefix}/book/{slug}" if prefix else f"/book/{slug}"
    provider = str(cfg.get("default_provider") or "wesal")
    gcal_conn = bool(cfg.get("gcal_connected", False))
    gcal_sched = str(cfg.get("google_schedule_url") or "").strip()

    active_url = wesal_url
    effective_provider = provider
    if provider == "calendly" and cfg.get("calendly_url"):
        active_url = str(cfg["calendly_url"])
    elif gcal_sched and (provider == "google_calendar" or (provider == "wesal" and gcal_conn)):
        active_url = gcal_sched
        effective_provider = "google_calendar"

    wh_tok = str(cfg.get("calendly_webhook_token") or "")
    wh_path = f"/api/v1/crm/appointments/webhook/calendly/{wh_tok}" if wh_tok else ""
    wh_url = f"{prefix}{wh_path}" if (prefix and wh_path) else wh_path

    return {
        "organization_name": str(cfg.get("organization_name") or "Our Team"),
        "organization_tagline": str(cfg.get("organization_tagline") or ""),
        "organization_logo_url": str(cfg.get("organization_logo_url") or ""),
        "organization_website": str(cfg.get("organization_website") or ""),
        "booking_slug": slug,
        "default_provider": effective_provider,
        "wesal_booking_url": wesal_url,
        "active_booking_url": active_url,
        "gcal_connected": gcal_conn,
        "calendly_url": str(cfg.get("calendly_url") or ""),
        "calendly_pat_configured": bool(str(cfg.get("calendly_pat") or "").strip()),
        "calendly_pat_masked": _mask_secret(str(cfg.get("calendly_pat") or "")),
        "calendly_signing_configured": bool(str(cfg.get("calendly_signing_key") or "").strip()),
        "calendly_webhook_url": wh_url,
        "google_schedule_url": str(cfg.get("google_schedule_url") or ""),
        "google_ics_configured": bool(str(cfg.get("google_ics_url") or "").strip()),
        "google_ics_masked": _mask_secret(str(cfg.get("google_ics_url") or "")),
        "default_duration_mins": int(cfg.get("default_duration_mins") or 30),
        "buffer_mins": int(cfg.get("buffer_mins") or 10),
        "meeting_title_default": str(cfg.get("meeting_title_default") or "1-2-1 Business Discussion"),
        "auto_create_lead": bool(cfg.get("auto_create_lead", False)),
        "auto_log_crm_meeting": bool(cfg.get("auto_log_crm_meeting", True)),
        "auto_move_stage_meeting": bool(cfg.get("auto_move_stage_meeting", False)),
        **_normalize_reminder_settings(cfg),
        "last_sync_at": str(cfg.get("last_sync_at") or ""),
        "last_sync_note": str(cfg.get("last_sync_note") or ""),
    }


def resolve_company_by_booking_slug(company_slug: str) -> dict[str, Any] | None:
    clean = re.sub(r"[^a-z0-9-]+", "-", str(company_slug or "").strip().lower()).strip("-")
    if not clean:
        return None

    direct = store.booking_settings.find_one({"booking_slug": clean})
    if direct:
        return get_booking_settings(int(direct["company_id"]))

    # Support default workspace slugs even before manager opens booking settings
    all_ws = store.workspaces.find({})
    for ws in all_ws:
        cid = int(ws.get("company_id") or 0)
        if cid <= 0:
            continue
        ws_slug = str(ws.get("company_slug") or "").strip().lower()
        norm_ws = _normalize_slug(ws_slug or str(ws.get("company_name") or ""), cid)
        if clean in {ws_slug, norm_ws, f"team-{cid}"}:
            return get_booking_settings(cid, organization_name=str(ws.get("company_name") or ""))

    m_team = re.fullmatch(r"team-(\d+)", clean)
    if m_team:
        cid = int(m_team.group(1))
        if cid > 0 and (
            store.booking_settings.find_one({"company_id": cid})
            or store.workspaces.find_one({"company_id": cid})
            or store.workspace_members.find_one({"company_id": cid})
        ):
            return get_booking_settings(cid)
    return None


def create_booking_invite_token(
    *,
    company_id: int,
    lead_id: int | None = None,
    attendee_name: str = "",
    attendee_phone: str = "",
    attendee_email: str = "",
    attendee_company: str = "",
    meeting_type: str = "1-2-1",
) -> str:
    """Create a high-entropy single-use booking invite token holding customer details for 1-click auto-fill."""
    cid = int(company_id or 0)
    if cid <= 0:
        return ""
    tok = re.sub(r"[^A-Za-z0-9]", "", secrets.token_urlsafe(18))[:22]
    now = _utc_now()
    doc = {
        "company_id": cid,
        "invite_token": tok,
        "lead_id": int(lead_id) if lead_id else None,
        "attendee_name": str(attendee_name or "").strip()[:120],
        "attendee_phone": str(attendee_phone or "").strip()[:40],
        "attendee_email": str(attendee_email or "").strip()[:160],
        "attendee_company": str(attendee_company or "").strip()[:120],
        "meeting_type": str(meeting_type or "1-2-1").strip().lower() or "1-2-1",
        "used_at": None,
        "created_at": now.isoformat(),
        "expires_at": (now + timedelta(days=30)).isoformat(),
    }
    store.booking_invites.update_one({"invite_token": tok}, {"$set": doc}, upsert=True)
    return tok


def resolve_booking_invite(company_id: int, invite_token: str) -> dict[str, Any]:
    """Safely resolve a single-use tokenized booking invite to prefill fields (scoped to company_id)."""
    tok = re.sub(r"[^A-Za-z0-9_-]", "", str(invite_token or "").strip())
    if len(tok) < 6:
        return {"personalized": False}
    doc = store.booking_invites.find_one({"company_id": int(company_id or 0), "invite_token": tok})
    if not doc or doc.get("used_at"):
        return {"personalized": False}
    exp = _parse_iso_dt(doc.get("expires_at"))
    if exp and exp < _utc_now():
        return {"personalized": False}
    return {
        "personalized": True,
        "lead_id": doc.get("lead_id"),
        "attendee_name": str(doc.get("attendee_name") or ""),
        "attendee_phone": str(doc.get("attendee_phone") or ""),
        "attendee_email": str(doc.get("attendee_email") or ""),
        "attendee_company": str(doc.get("attendee_company") or ""),
        "meeting_type": str(doc.get("meeting_type") or "1-2-1"),
    }


def consume_booking_invite(company_id: int, invite_token: str) -> None:
    """Mark a personalized booking invite token as consumed once the booking succeeds."""
    tok = re.sub(r"[^A-Za-z0-9_-]", "", str(invite_token or "").strip())
    if len(tok) < 6:
        return
    store.booking_invites.update_one(
        {"company_id": int(company_id or 0), "invite_token": tok},
        {"$set": {"used_at": _utc_now().isoformat()}},
    )


_TZ_ALIASES = {
    "asia/calcutta": "Asia/Kolkata",
    "us/eastern": "America/New_York",
    "us/pacific": "America/Los_Angeles",
    "us/central": "America/Chicago",
    "us/mountain": "America/Denver",
    "europe/kiev": "Europe/Kyiv",
    "etc/utc": "UTC",
    "gmt": "UTC",
}


def _canonical_tz_name(raw_tz: str, *, default: str = "Asia/Kolkata") -> str:
    txt = str(raw_tz or "").strip()
    if not txt:
        return default
    return _TZ_ALIASES.get(txt.lower(), txt)


def _tz_differs(tz_a: str, tz_b: str) -> bool:
    a = _canonical_tz_name(tz_a, default="")
    b = _canonical_tz_name(tz_b, default="")
    return bool(a and b and a.lower() != b.lower())


def _host_display_dt(start_utc: str, host_tz_name: str) -> tuple[str, str]:
    dt = _parse_iso_dt(start_utc)
    if not dt:
        return "", ""
    tz = _resolve_tz(_canonical_tz_name(host_tz_name))
    local_dt = dt.astimezone(tz)
    return local_dt.date().isoformat(), local_dt.strftime("%d %b %Y, %I:%M %p")


def _format_dual_timezone_summary(
    start_utc: str,
    host_tz_name: str,
    attendee_tz_name: str,
    *,
    dual_timezone: bool = True,
) -> tuple[str, str, str, bool]:
    """Return `(host_disp, att_disp, combined_label, is_international)` cleanly."""
    clean_host = _canonical_tz_name(host_tz_name)
    clean_att = _canonical_tz_name(attendee_tz_name or clean_host, default=clean_host)
    _, host_disp = _host_display_dt(start_utc, clean_host)
    _, att_disp = _host_display_dt(start_utc, clean_att)
    differs = _tz_differs(clean_att, clean_host)
    if dual_timezone and differs and att_disp:
        summary = f"Your time: {att_disp} ({clean_att}) / Our time: {host_disp} ({clean_host})"
    else:
        summary = f"{host_disp or att_disp or start_utc} ({clean_host})"
    return host_disp, att_disp, summary, differs


def _bridge_client(company_id: int, client: CrmApiClient | None = None) -> CrmApiClient | None:
    """Return explicit client or construct one from company's persisted bridge token."""
    if client is not None:
        return client
    cid = int(company_id or 0)
    if cid <= 0:
        return None
    doc = store.booking_settings.find_one({"company_id": cid}) or {}
    tok = str(doc.get("crm_sync_token") or "").strip()
    if not tok:
        return None
    return CrmApiClient(crm_token=tok, company_id=cid)


def save_company_crm_bridge(company_id: int, crm_token: str | None) -> None:
    """Persist server-only CRM token so public bookings and background sync can reach Google Calendar."""
    cid = int(company_id or 0)
    tok = str(crm_token or "").strip()
    if cid <= 0 or not tok:
        return
    try:
        store.booking_settings.update_one(
            {"company_id": cid},
            {"$set": {"crm_sync_token": tok, "crm_bridge_updated_at": _utc_now().isoformat()}},
            upsert=True,
        )
    except Exception as exc:
        _LOG.debug("CRM booking bridge token save skipped: %s", exc)


async def _fetch_gcal_busy_periods(
    company_id: int,
    time_min_utc: datetime,
    time_max_utc: datetime,
    *,
    client: CrmApiClient | None = None,
) -> tuple[list[tuple[datetime, datetime]], bool]:
    """Query CRM Google Calendar freeBusy once for a UTC range."""
    busy_periods: list[tuple[datetime, datetime]] = []
    google_synced = False
    eff_client = _bridge_client(int(company_id or 0), client)
    if eff_client is None:
        return busy_periods, google_synced
    try:
        fb_res = await eff_client.get_calendar_freebusy(
            time_min=time_min_utc.isoformat(),
            time_max=time_max_utc.isoformat(),
        )
        fb_data = fb_res.get("data") if isinstance(fb_res, dict) else {}
        if isinstance(fb_data, dict) and fb_data.get("connected"):
            google_synced = True
            for b in fb_data.get("busy") or []:
                if not isinstance(b, dict):
                    continue
                bs = _parse_iso_dt(b.get("start"))
                be = _parse_iso_dt(b.get("end"))
                if bs and be and be > bs:
                    busy_periods.append((bs, be))
    except (CrmClientError, Exception) as exc:
        _LOG.debug("Google Calendar freeBusy skipped: %s", exc)
    return busy_periods, google_synced


def _slot_ergonomics(
    slot_start_utc: datetime,
    slot_end_utc: datetime,
    cursor_local: datetime,
    raw_busy: list[tuple[datetime, datetime]],
    day_busy_count: int,
    customer_tz_name: str,
    host_tz_name: str,
) -> tuple[int, str, str, str]:
    """Score a candidate slot using calendar breathing room, focus hours & timezone fit."""
    h_min = cursor_local.hour * 60 + cursor_local.minute
    period = "morning" if cursor_local.hour < 12 else ("afternoon" if cursor_local.hour < 17 else "evening")

    min_gap = 999.0
    for bs, be in raw_busy:
        if be <= slot_start_utc:
            min_gap = min(min_gap, (slot_start_utc - be).total_seconds() / 60.0)
        elif bs >= slot_end_utc:
            min_gap = min(min_gap, (bs - slot_end_utc).total_seconds() / 60.0)

    score = 52
    reasons: list[str] = []
    if min_gap >= 60:
        score += 24
        reasons.append("Open calendar cushion before & after — zero back-to-back rush")
    elif min_gap >= 30:
        score += 15
        reasons.append("Comfortable buffer around existing meetings")
    else:
        score += 4

    if 600 <= h_min <= 750 or 870 <= h_min <= 1020:
        score += 14
        reasons.append("Prime 1-2-1 focus window")
    elif 780 <= h_min < 840:
        score -= 16
    elif h_min >= 1050:
        score -= 8

    if day_busy_count <= 2:
        score += 6
    elif day_busy_count >= 5:
        score -= 6

    cust_tz_clean = str(customer_tz_name or "").strip() or host_tz_name
    cust_tz = _resolve_tz(cust_tz_clean)
    cust_local = slot_start_utc.astimezone(cust_tz)
    cust_label = cust_local.strftime("%I:%M %p")
    ch = cust_local.hour
    if 9 <= ch <= 18:
        score += 12
        if cust_tz_clean != host_tz_name:
            reasons.append("Ideal daytime overlap for both timezones")
    elif 7 <= ch <= 20:
        score += 4
    else:
        score -= 30
        reasons = ["Late or off-hours in your local timezone"]

    reason_txt = " · ".join(reasons[:2]) if reasons else "Balanced open slot"
    return max(0, min(100, int(score))), reason_txt, period, cust_label


def get_available_slots(
    company_id: int,
    date_iso: str,
    *,
    busy_periods: list[tuple[datetime, datetime]] | None = None,
    customer_tz: str = "",
    now_override: datetime | None = None,
) -> dict[str, Any]:
    cid = int(company_id or 0)
    try:
        target_day = date.fromisoformat(str(date_iso or "").strip()[:10])
    except ValueError as exc:
        raise ValueError("Invalid date format (expected YYYY-MM-DD).") from exc

    cfg = get_booking_settings(cid)
    sla = get_sla_policy(cid)
    host_tz_name = str(sla.get("timezone") or "Asia/Kolkata")
    host_tz = _resolve_tz(host_tz_name)
    work_days = {int(d) for d in (sla.get("working_days") or [0, 1, 2, 3, 4, 5])}
    holidays = {str(h).strip()[:10] for h in (sla.get("holidays") or [])}
    holiday_labels = dict(sla.get("holiday_labels") or {})

    iso_day = target_day.isoformat()
    if iso_day in holidays:
        label = str(holiday_labels.get(iso_day) or "Company Holiday")
        return {"date_iso": iso_day, "timezone": host_tz_name, "slots": [], "closed_reason": label}
    if target_day.weekday() not in work_days:
        return {"date_iso": iso_day, "timezone": host_tz_name, "slots": [], "closed_reason": "Company Weekly Off"}

    start_tm = _parse_hhmm(str(sla.get("work_start_hhmm") or "09:30"), time(9, 30))
    end_tm = _parse_hhmm(str(sla.get("work_end_hhmm") or "18:30"), time(18, 30))
    dur_mins = max(15, int(cfg.get("default_duration_mins") or 30))
    buf_mins = max(0, int(cfg.get("buffer_mins") or 0))

    day_start_local = datetime.combine(target_day, start_tm, tzinfo=host_tz)
    day_end_local = datetime.combine(target_day, end_tm, tzinfo=host_tz)
    day_start_utc = day_start_local.astimezone(UTC)
    day_end_utc = day_end_local.astimezone(UTC)
    now_utc = now_override or _utc_now()
    min_allowed_utc = now_utc + timedelta(minutes=15)

    raw_day_busy: list[tuple[datetime, datetime]] = []
    booked_ranges: list[tuple[datetime, datetime]] = []
    for doc in store.appointments.find({"company_id": cid}):
        if str(doc.get("status") or "confirmed").lower() not in _ACTIVE_STATUSES:
            continue
        b_start = _parse_iso_dt(doc.get("start_utc"))
        b_end = _parse_iso_dt(doc.get("end_utc"))
        if b_start and b_end:
            booked_ranges.append((b_start - timedelta(minutes=buf_mins), b_end + timedelta(minutes=buf_mins)))
            if b_start < day_end_utc and b_end > day_start_utc:
                raw_day_busy.append((b_start, b_end))
    for b_start, b_end in busy_periods or []:
        booked_ranges.append((b_start - timedelta(minutes=buf_mins), b_end + timedelta(minutes=buf_mins)))
        if b_start < day_end_utc and b_end > day_start_utc:
            raw_day_busy.append((b_start, b_end))

    day_busy_count = len(raw_day_busy)
    slots: list[dict[str, Any]] = []
    cursor_local = day_start_local
    while cursor_local + timedelta(minutes=dur_mins) <= day_end_local:
        slot_start_utc = cursor_local.astimezone(UTC)
        slot_end_utc = (cursor_local + timedelta(minutes=dur_mins)).astimezone(UTC)
        if slot_start_utc >= min_allowed_utc:
            overlaps = any(slot_start_utc < b_end and slot_end_utc > b_start for b_start, b_end in booked_ranges)
            if not overlaps:
                sc, rsn, period, cust_lbl = _slot_ergonomics(
                    slot_start_utc,
                    slot_end_utc,
                    cursor_local,
                    raw_day_busy,
                    day_busy_count,
                    customer_tz,
                    host_tz_name,
                )
                slots.append(
                    {
                        "start_utc": slot_start_utc.isoformat(),
                        "end_utc": slot_end_utc.isoformat(),
                        "label": cursor_local.strftime("%I:%M %p"),
                        "customer_label": cust_lbl,
                        "period": period,
                        "duration_mins": dur_mins,
                        "ai_score": sc,
                        "ai_recommended": False,
                        "ai_tag": "",
                        "ai_reason": rsn,
                    }
                )
        cursor_local += timedelta(minutes=dur_mins + buf_mins)

    best_slot: dict[str, Any] | None = None
    if slots:
        best_idx = max(range(len(slots)), key=lambda i: (slots[i]["ai_score"], -i))
        slots[best_idx]["ai_recommended"] = True
        slots[best_idx]["ai_tag"] = "AI Best Pick"
        best_slot = dict(slots[best_idx])

    if not slots:
        day_insight = "All slots on this day are booked — try selecting another open date."
    elif day_busy_count > 0 and best_slot:
        day_insight = (
            f"Calendar has {day_busy_count} scheduled event(s) · AI recommends {best_slot['label']} "
            f"({best_slot['ai_reason'].lower()})"
        )
    elif best_slot:
        day_insight = (
            f"Open calendar day with {len(slots)} slots · AI recommends {best_slot['label']} as calmest 1-2-1 window"
        )
    else:
        day_insight = ""

    return {
        "date_iso": iso_day,
        "timezone": host_tz_name,
        "duration_mins": dur_mins,
        "slots": slots,
        "ai_best_slot": best_slot,
        "day_insight": day_insight,
        "day_busy_count": day_busy_count,
        "closed_reason": "",
    }


async def get_available_slots_live(
    company_id: int,
    date_iso: str,
    *,
    customer_tz: str = "",
    client: CrmApiClient | None = None,
    now_override: datetime | None = None,
) -> dict[str, Any]:
    """Compute free slots while automatically subtracting busy Google Calendar intervals."""
    cid = int(company_id or 0)
    try:
        target_day = date.fromisoformat(str(date_iso or "").strip()[:10])
    except ValueError as exc:
        raise ValueError("Invalid date format (expected YYYY-MM-DD).") from exc

    sla = get_sla_policy(cid)
    host_tz = _resolve_tz(str(sla.get("timezone") or "Asia/Kolkata"))
    day_start = datetime.combine(target_day, time(0, 0), tzinfo=host_tz).astimezone(UTC)
    day_end = datetime.combine(target_day, time(23, 59, 59), tzinfo=host_tz).astimezone(UTC)

    busy_periods, google_synced = await _fetch_gcal_busy_periods(cid, day_start, day_end, client=client)

    res = get_available_slots(
        cid,
        date_iso,
        busy_periods=busy_periods,
        customer_tz=customer_tz,
        now_override=now_override,
    )
    res["google_calendar_synced"] = google_synced
    res["busy_blocked_count"] = len(busy_periods)
    return res


async def get_ai_best_slot_picks(
    company_id: int,
    *,
    customer_tz: str = "",
    days_ahead: int = 6,
    limit: int = 3,
    client: CrmApiClient | None = None,
    now_override: datetime | None = None,
) -> dict[str, Any]:
    """Analyze upcoming working days + live Google Calendar to pick the top calmest 1-2-1 slots."""
    cid = int(company_id or 0)
    sla = get_sla_policy(cid)
    host_tz_name = str(sla.get("timezone") or "Asia/Kolkata")
    host_tz = _resolve_tz(host_tz_name)
    now_utc = now_override or _utc_now()
    today_local = now_utc.astimezone(host_tz).date()
    win_start = datetime.combine(today_local, time(0, 0), tzinfo=host_tz).astimezone(UTC)
    win_end = datetime.combine(
        today_local + timedelta(days=days_ahead + 2), time(23, 59, 59), tzinfo=host_tz
    ).astimezone(UTC)

    busy_periods, google_synced = await _fetch_gcal_busy_periods(cid, win_start, win_end, client=client)

    candidates: list[dict[str, Any]] = []
    days_analyzed = 0
    for offset in range(days_ahead + 3):
        if days_analyzed >= days_ahead:
            break
        d = today_local + timedelta(days=offset)
        day_res = get_available_slots(
            cid,
            d.isoformat(),
            busy_periods=busy_periods,
            customer_tz=customer_tz,
            now_override=now_utc,
        )
        if day_res.get("closed_reason") or not day_res.get("slots"):
            continue
        days_analyzed += 1
        promptness = max(0, 6 - days_analyzed)
        for s in day_res["slots"]:
            candidates.append(
                {
                    **s,
                    "date_iso": d.isoformat(),
                    "date_label": d.strftime("%a, %d %b"),
                    "day_busy_count": int(day_res.get("day_busy_count") or 0),
                    "_rank": int(s.get("ai_score") or 0) + promptness,
                }
            )

    candidates.sort(key=lambda c: (-c["_rank"], c["start_utc"]))

    picks: list[dict[str, Any]] = []
    seen_days: set[str] = set()
    # First pick one best slot per distinct day so user sees varied day choices, then fill remainder
    for c in candidates:
        if len(picks) >= limit:
            break
        if c["date_iso"] not in seen_days:
            seen_days.add(c["date_iso"])
            picks.append(dict(c))
    if len(picks) < limit:
        picked_starts = {p["start_utc"] for p in picks}
        for c in candidates:
            if len(picks) >= limit:
                break
            if c["start_utc"] not in picked_starts:
                picked_starts.add(c["start_utc"])
                picks.append(dict(c))

    for idx, p in enumerate(picks):
        p.pop("_rank", None)
        p["ai_recommended"] = idx == 0
        p["ai_tag"] = "AI Top Pick" if idx == 0 else "Strong Fit"

    busy_total = len(busy_periods)
    if google_synced:
        summary = (
            f"Scanned {days_analyzed} open days via Google Calendar · {busy_total} busy block(s) avoided"
            if busy_total
            else f"Scanned {days_analyzed} open days via Google Calendar · host calendar is wide open"
        )
    else:
        summary = f"Analyzed next {days_analyzed} open working days using company Office Hours"

    return {
        "picks": picks,
        "google_calendar_synced": google_synced,
        "busy_blocks_found": busy_total,
        "host_timezone": host_tz_name,
        "customer_timezone": customer_tz or host_tz_name,
        "calendar_summary": summary,
    }


def match_lead_for_booking(
    leads: list[dict[str, Any]],
    *,
    email: str = "",
    phone: str = "",
) -> dict[str, Any] | None:
    em = str(email or "").strip().lower()
    ph = _norm_phone(phone)
    for ld in leads or []:
        ld_em = str(ld.get("email") or "").strip().lower()
        ld_ph = _norm_phone(str(ld.get("mobile") or ld.get("phone") or ""))
        if em and ld_em and em == ld_em:
            return ld
        if ph and ld_ph and ph == ld_ph:
            return ld
    return None


async def _lookup_crm_lead(
    client: CrmApiClient | None,
    *,
    lead_id: Any = None,
    email: str = "",
    phone: str = "",
) -> dict[str, Any] | None:
    """Resolve an existing CRM lead by ID, email, or phone (with targeted query fallback)."""
    if client is None:
        return None
    target_id = int(lead_id) if lead_id else 0
    seen_queries: list[str] = [""]
    if email.strip():
        seen_queries.append(email.strip())
    if phone.strip():
        seen_queries.append(phone.strip())

    for q in seen_queries:
        try:
            res = (
                await client.list_leads(limit=100 if not q else 25, query=q)
                if q
                else await client.list_leads(limit=100)
            )
        except (CrmClientError, Exception) as exc:
            _LOG.debug("Lead lookup query '%s' skipped: %s", q, exc)
            continue
        leads = _extract_list(res, "items", "leads")
        if target_id:
            for ld in leads:
                if int(ld.get("id") or 0) == target_id:
                    return ld
        matched = match_lead_for_booking(leads, email=email, phone=phone)
        if matched:
            return matched
    return None


async def _log_crm_lead_activity(
    client: CrmApiClient | None,
    *,
    lead_id: Any,
    activity_type: str,
    title: str,
    description: str,
    external_ref: str,
    idempotency_key: str,
    activity_date: str | None = None,
) -> bool:
    """Safely log a structured activity onto CRM lead timeline (guarantees mandatory title & valid type)."""
    if client is None or not lead_id:
        return False
    try:
        lid = int(lead_id)
    except (TypeError, ValueError):
        return False
    if lid <= 0:
        return False

    valid_types = {"note", "call", "meeting", "status_change", "quotation", "email", "task", "created"}
    atype = str(activity_type or "meeting").strip().lower()
    if atype not in valid_types:
        atype = "meeting"

    clean_title = str(title or "").strip()[:240] or "1-2-1 Appointment Activity"
    payload: dict[str, Any] = {
        "lead_id": lid,
        "activity_type": atype,
        "title": clean_title,
        "description": str(description or clean_title).strip()[:950],
        "external_ref": str(external_ref or "").strip()[:120],
        "origin": "wesal",
    }
    if activity_date:
        payload["activity_date"] = str(activity_date).strip()[:32]
    await client.create_activity(payload, idempotency_key=idempotency_key)
    return True


async def _sync_appointment_to_crm(
    *,
    company_id: int,
    appt: dict[str, Any],
    cfg: dict[str, Any],
    client: CrmApiClient | None,
) -> dict[str, Any]:
    if client is None:
        return appt
    updates: dict[str, Any] = {}
    lead_id = appt.get("lead_id")
    att_email = str(appt.get("attendee_email") or "")
    att_phone = str(appt.get("attendee_phone") or "")

    if lead_id and not str(appt.get("lead_code") or "").strip():
        try:
            matched = await _lookup_crm_lead(client, lead_id=lead_id, email=att_email, phone=att_phone)
            if matched:
                updates["lead_code"] = str(matched.get("lead_code") or f"LD-{int(lead_id):04d}")
                if not appt.get("attendee_company") and matched.get("company"):
                    updates["attendee_company"] = str(matched.get("company"))
            else:
                updates["lead_code"] = f"LD-{int(lead_id):04d}"
        except (CrmClientError, Exception) as exc:
            _LOG.debug("Lead code resolution skipped: %s", exc)
    elif not lead_id:
        try:
            matched = await _lookup_crm_lead(client, email=att_email, phone=att_phone)
            if matched:
                lead_id = int(matched["id"])
                updates["lead_id"] = lead_id
                updates["lead_code"] = str(matched.get("lead_code") or f"LD-{lead_id:04d}")
                if not appt.get("attendee_company") and matched.get("company"):
                    updates["attendee_company"] = str(matched.get("company"))
            elif cfg.get("auto_create_lead") and (att_email or att_phone):
                created = await client.create_lead(
                    {
                        "name": appt.get("attendee_name") or "New Meeting Lead",
                        "company": appt.get("attendee_company") or "",
                        "email": att_email,
                        "mobile": att_phone,
                        "status": "Meeting",
                        "source": str(appt.get("source") or "Booking Link").replace("_", " ").title(),
                    },
                    idempotency_key=f"wesal_apt_lead_{company_id}_{appt['appointment_id']}",
                )
                ld_obj = (created.get("data") or {}).get("lead") or created.get("data") or {}
                if isinstance(ld_obj, dict) and ld_obj.get("id"):
                    lead_id = int(ld_obj["id"])
                    updates["lead_id"] = lead_id
                    updates["lead_code"] = str(ld_obj.get("lead_code") or f"LD-{lead_id:04d}")
        except (CrmClientError, Exception) as exc:
            _LOG.debug("Lead lookup/create during booking skipped: %s", exc)

    if lead_id and cfg.get("auto_log_crm_meeting", True) and not appt.get("crm_activity_logged"):
        try:
            host_tz = _canonical_tz_name(str(appt.get("host_timezone") or "Asia/Kolkata"))
            att_tz = _canonical_tz_name(str(appt.get("attendee_timezone") or host_tz), default=host_tz)
            _, _, dual_time_str, _ = _format_dual_timezone_summary(
                str(appt.get("start_utc") or ""),
                host_tz,
                att_tz,
                dual_timezone=True,
            )
            title_txt = str(appt.get("title") or "1-2-1 Business Discussion").strip()
            ref_txt = str(appt.get("booking_ref") or appt.get("appointment_id") or "").strip()
            meet_note = f" · Meet: {appt['meeting_url']}" if appt.get("meeting_url") else ""
            note_txt = (
                f"1-2-1 Appointment booked ({appt.get('meeting_type', '1-2-1')} via {appt.get('source', 'booking')}): "
                f"{title_txt} on {dual_time_str}{meet_note}"
            )
            logged = await _log_crm_lead_activity(
                client,
                lead_id=int(lead_id),
                activity_type="meeting",
                title=f"1-2-1 Scheduled ({ref_txt}): {title_txt}",
                description=note_txt[:450],
                external_ref=f"wesal_apt_{company_id}_{appt['appointment_id']}",
                idempotency_key=f"wesal_apt_act_{company_id}_{appt['appointment_id']}",
            )
            if logged:
                updates["crm_activity_logged"] = True
            if cfg.get("auto_move_stage_meeting") and not appt.get("is_public_unverified"):
                await client.update_lead(
                    int(lead_id),
                    {"status": "Meeting"},
                    idempotency_key=f"wesal_apt_stg_{company_id}_{appt['appointment_id']}",
                )
        except (CrmClientError, Exception) as exc:
            _LOG.debug("CRM meeting activity log skipped: %s", exc)

    if updates:
        store.appointments.update_one(
            {"company_id": company_id, "appointment_id": appt["appointment_id"]},
            {"$set": updates},
        )
        appt = {**appt, **updates}
    return appt


async def _auto_create_gcal_event(
    *,
    company_id: int,
    appt: dict[str, Any],
    client: CrmApiClient | None,
) -> dict[str, Any]:
    """Create a Google Calendar + Google Meet invite via CRM when Calendar is connected."""
    eff_client = _bridge_client(company_id, client)
    if eff_client is None:
        return appt
    if appt.get("external_event_id") or str(appt.get("status") or "") not in _ACTIVE_STATUSES:
        return appt
    if str(appt.get("source") or "") in {"google_calendar", "calendly"}:
        return appt
    try:
        ev_title = str(appt.get("title") or "1-2-1 Business Discussion")
        ev_res = await eff_client.create_calendar_event(
            {
                "title": ev_title,
                "summary": ev_title,
                "description": (
                    f"Wesal Booking Ref: {appt.get('booking_ref')}\n"
                    f"Attendee: {appt.get('attendee_name')} ({appt.get('attendee_company') or 'Guest'})\n"
                    f"Phone: {appt.get('attendee_phone') or 'N/A'}\n"
                    f"Notes: {appt.get('note') or ''}"
                ).strip(),
                "start_utc": str(appt.get("start_utc") or ""),
                "end_utc": str(appt.get("end_utc") or ""),
                "timezone": str(appt.get("host_timezone") or "Asia/Kolkata"),
                "attendee_email": str(appt.get("attendee_email") or ""),
                "attendee_name": str(appt.get("attendee_name") or ""),
                "create_meet": True,
            }
        )
        ev_data = (ev_res.get("data") or {}) if isinstance(ev_res, dict) else {}
        if not isinstance(ev_data, dict):
            return appt
        ev_nested = ev_data.get("event") if isinstance(ev_data.get("event"), dict) else {}
        ev_id = str(ev_nested.get("id") or ev_data.get("event_id") or "").strip()
        if not ev_id:
            return appt
        meet_url = str(
            ev_nested.get("meet_link") or ev_nested.get("meeting_url") or ev_data.get("meeting_url") or ""
        ).strip()
        html_link = str(ev_nested.get("html_link") or ev_data.get("html_link") or "").strip()
        updates: dict[str, Any] = {"external_event_id": ev_id[:160]}
        if meet_url and not appt.get("meeting_url"):
            updates["meeting_url"] = meet_url[:400]
        if html_link:
            updates["google_html_link"] = html_link[:400]
        store.appointments.update_one(
            {"company_id": int(company_id), "appointment_id": appt["appointment_id"]},
            {"$set": updates},
        )
        return {**appt, **updates}
    except (CrmClientError, Exception) as exc:
        _LOG.debug("Auto Google Calendar event creation skipped: %s", exc)
        return appt


async def _auto_send_booking_confirmation(
    *,
    company_id: int,
    appt: dict[str, Any],
    cfg: dict[str, Any],
    client: CrmApiClient | None,
    emergency_stop: bool = False,
) -> dict[str, Any]:
    """Automatically send instant WhatsApp and/or Email booking confirmation with Meet link."""
    eff_client = _bridge_client(company_id, client)
    if eff_client is None or emergency_stop:
        return appt

    sent_channels: list[str] = []
    try:
        ch_res = await eff_client.get_channel_status()
        ch_data = (ch_res.get("data") or {}) if isinstance(ch_res, dict) else {}
    except (CrmClientError, Exception) as exc:
        _LOG.debug("Auto booking confirmation channel lookup skipped: %s", exc)
        return appt

    org_name = str(cfg.get("organization_name") or "Our Team")
    host_tz = _canonical_tz_name(str(appt.get("host_timezone") or "Asia/Kolkata"))
    att_tz = _canonical_tz_name(str(appt.get("attendee_timezone") or host_tz), default=host_tz)
    _, _, time_line, _ = _format_dual_timezone_summary(
        str(appt.get("start_utc") or ""),
        host_tz,
        att_tz,
        dual_timezone=bool(cfg.get("reminder_dual_timezone", True)),
    )
    meet_line = f"\nJoin link: {appt['meeting_url']}" if appt.get("meeting_url") else ""
    msg_text = (
        f"Hi {appt.get('attendee_name') or 'there'}, your 1-2-1 booking ({appt.get('booking_ref')}) with {org_name} "
        f"is confirmed for {time_line}.{meet_line}\nSee you soon!"
    )

    wa_ok = bool((ch_data.get("whatsapp") or {}).get("connected"))
    em_ok = bool((ch_data.get("email") or {}).get("connected"))
    phone = str(appt.get("attendee_phone") or "").strip()
    email = str(appt.get("attendee_email") or "").strip()

    async def _dispatch(channel_name: str, recipient_val: str) -> None:
        appr_res = await eff_client.create_approval(
            {
                "case_id": f"booking_{appt['appointment_id']}",
                "run_id": f"run_booking_{appt['appointment_id']}",
                "step_id": f"step_confirm_{channel_name}",
                "action": "send_booking_confirmation",
                "title": f"Auto booking confirmation via {channel_name.title()}",
                "payload": {
                    "channel": channel_name,
                    "recipient": recipient_val,
                    "body": msg_text,
                    "lead_id": appt.get("lead_id"),
                },
                "eligible_role": "Any_Member",
                "diff": {"channel": channel_name, "to": recipient_val, "message": msg_text},
            }
        )
        approval_id = str(((appr_res.get("data") or {}).get("approval_id")) or "").strip()
        if not approval_id:
            return
        await eff_client.decide_approval(
            approval_id,
            decision="approved",
            reason="Automatic confirmation after customer booked 1-2-1 slot",
        )
        confirm_ref = f"wesal_bk_confirm_{channel_name}_{appt['appointment_id']}"
        await eff_client.send_message(
            {
                "channel": channel_name,
                "recipient": recipient_val,
                "recipient_name": str(appt.get("attendee_name") or "Customer"),
                "subject": f"Booking Confirmed ({appt.get('booking_ref')}) — {org_name}",
                "body": msg_text,
                "lead_id": appt.get("lead_id"),
                "approval_id": approval_id,
                "external_ref": confirm_ref,
                "attempt_key": confirm_ref,
            }
        )
        sent_channels.append(channel_name)

    if wa_ok and len(re.sub(r"\D+", "", phone)) >= 7:
        try:
            await _dispatch("whatsapp", phone)
        except Exception as exc:
            _LOG.debug("Auto WhatsApp booking confirmation skipped: %s", exc)
    if em_ok and _EMAIL_ADDR_RE.match(email):
        try:
            await _dispatch("email", email)
        except Exception as exc:
            _LOG.debug("Auto Email booking confirmation skipped: %s", exc)

    if sent_channels:
        upd = {
            "confirmation_sent_via": sent_channels,
            "confirmation_sent_at": _utc_now().isoformat(),
        }
        store.appointments.update_one(
            {"company_id": int(company_id), "appointment_id": appt["appointment_id"]},
            {"$set": upd},
        )
        return {**appt, **upd}
    return appt


async def _auto_sync_gcal_event_update(
    *,
    company_id: int,
    appt: dict[str, Any],
    client: CrmApiClient | None,
    cancelled: bool = False,
) -> tuple[dict[str, Any], bool]:
    """Patch or cancel an existing Google Calendar event on booking edit, or create one if active and unlinked."""
    eff_client = _bridge_client(company_id, client)
    if eff_client is None:
        return appt, False
    ext_id = str(appt.get("external_event_id") or "").strip()
    is_real_gcal_id = bool(
        ext_id and _GCAL_EVENT_ID_RE.match(ext_id) and not ext_id.startswith("em_") and not ext_id.startswith("http")
    )
    if not is_real_gcal_id:
        if not cancelled and str(appt.get("status") or "") in _ACTIVE_STATUSES:
            before_id = str(appt.get("external_event_id") or "")
            created_doc = await _auto_create_gcal_event(company_id=company_id, appt=appt, client=eff_client)
            after_id = str(created_doc.get("external_event_id") or "")
            return created_doc, bool(after_id and after_id != before_id)
        return appt, False

    try:
        if cancelled:
            await eff_client.delete_calendar_event(ext_id)
            return appt, True

        ev_title = str(appt.get("title") or "1-2-1 Business Discussion")
        ev_res = await eff_client.update_calendar_event(
            ext_id,
            {
                "title": ev_title,
                "summary": ev_title,
                "description": (
                    f"Wesal Booking Ref: {appt.get('booking_ref')}\n"
                    f"Attendee: {appt.get('attendee_name')} ({appt.get('attendee_company') or 'Guest'})\n"
                    f"Phone: {appt.get('attendee_phone') or 'N/A'}\n"
                    f"Notes: {appt.get('note') or ''}"
                ).strip(),
                "start_utc": str(appt.get("start_utc") or ""),
                "end_utc": str(appt.get("end_utc") or ""),
                "timezone": str(appt.get("host_timezone") or "Asia/Kolkata"),
                "attendee_email": str(appt.get("attendee_email") or ""),
                "attendee_name": str(appt.get("attendee_name") or ""),
            },
        )
        ev_data = (ev_res.get("data") or {}) if isinstance(ev_res, dict) else {}
        ev_nested = ev_data.get("event") if isinstance(ev_data.get("event"), dict) else {}
        meet_url = str(
            ev_nested.get("meet_link") or ev_nested.get("meeting_url") or ev_data.get("meeting_url") or ""
        ).strip()
        html_link = str(ev_nested.get("html_link") or ev_data.get("html_link") or "").strip()
        updates: dict[str, Any] = {}
        if meet_url and not appt.get("meeting_url"):
            updates["meeting_url"] = meet_url[:400]
        if html_link:
            updates["google_html_link"] = html_link[:400]
        if updates:
            store.appointments.update_one(
                {"company_id": int(company_id), "appointment_id": appt["appointment_id"]},
                {"$set": updates},
            )
            appt = {**appt, **updates}
        return appt, True
    except (CrmClientError, Exception) as exc:
        _LOG.debug("Google Calendar event update/cancel skipped for %s: %s", ext_id, exc)
        return appt, False


async def _auto_send_booking_update_notification(
    *,
    company_id: int,
    appt: dict[str, Any],
    cfg: dict[str, Any],
    client: CrmApiClient | None,
    notify_channel: str = "auto",
    prev_start_utc: str = "",
    time_changed: bool = False,
    status_changed: bool = False,
    emergency_stop: bool = False,
) -> tuple[dict[str, Any], list[str]]:
    """Send updated schedule / reschedule / cancellation notification to attendee via selected channel(s)."""
    mode = str(notify_channel or "auto").strip().lower()
    if mode not in _VALID_NOTIFY_CHANNELS:
        mode = "auto"
    if mode == "none" or emergency_stop:
        return appt, []

    eff_client = _bridge_client(company_id, client)
    if eff_client is None:
        return appt, []

    try:
        ch_res = await eff_client.get_channel_status()
        ch_data = (ch_res.get("data") or {}) if isinstance(ch_res, dict) else {}
    except (CrmClientError, Exception) as exc:
        _LOG.debug("Booking update notification channel check skipped: %s", exc)
        return appt, []

    org_name = str(cfg.get("organization_name") or "Our Team")
    host_tz_name = _canonical_tz_name(str(appt.get("host_timezone") or "Asia/Kolkata"))
    att_tz_name = _canonical_tz_name(str(appt.get("attendee_timezone") or host_tz_name), default=host_tz_name)
    _, att_disp, new_time_str, _ = _format_dual_timezone_summary(
        str(appt.get("start_utc") or ""),
        host_tz_name,
        att_tz_name,
        dual_timezone=bool(cfg.get("reminder_dual_timezone", True)),
    )

    prev_line = ""
    if time_changed and prev_start_utc:
        _, old_disp = _host_display_dt(prev_start_utc, att_tz_name if att_disp else host_tz_name)
        if old_disp:
            prev_line = f"\nPrevious Time: {old_disp}"

    st_val = str(appt.get("status") or "confirmed").lower()
    meet_line = f"\nJoin Link: {appt['meeting_url']}" if appt.get("meeting_url") and st_val != "cancelled" else ""
    guest_first = (str(appt.get("attendee_name") or "there").strip().split() or ["there"])[0]
    ref_str = str(appt.get("booking_ref") or "")
    title_str = str(appt.get("title") or "1-2-1 Business Discussion")

    if st_val == "cancelled":
        subj_txt = f"Booking Cancelled ({ref_str}) — {org_name}"
        msg_txt = (
            f'Hi {guest_first}, please note that our scheduled meeting "{title_str}" ({ref_str}) '
            f"for {new_time_str} with {org_name} has been cancelled. Reply anytime if you'd like to pick a new slot."
        )
    elif time_changed or st_val == "rescheduled":
        subj_txt = f"Rescheduled ({ref_str}): {title_str} — {new_time_str}"[:180]
        msg_txt = (
            f"Hi {guest_first}, your booking ({ref_str}) with {org_name} has been updated!\n"
            f"Session: {title_str}{prev_line}\n"
            f"New Date & Time: {new_time_str}{meet_line}\n"
            "See you then!"
        )
    else:
        subj_txt = f"Updated Booking Details ({ref_str}) — {org_name}"[:180]
        msg_txt = (
            f'Hi {guest_first}, your booking details for "{title_str}" ({ref_str}) with {org_name} '
            f"have been updated.\nDate & Time: {new_time_str}{meet_line}"
        )

    wa_ok = bool((ch_data.get("whatsapp") or {}).get("connected"))
    em_ok = bool((ch_data.get("email") or {}).get("connected"))
    phone = str(appt.get("attendee_phone") or "").strip()
    email = str(appt.get("attendee_email") or "").strip()

    wanted = ["whatsapp", "email"] if mode in {"auto", "both"} else [mode]
    sent_channels: list[str] = []
    change_sig = hashlib.sha256(
        f"{appt.get('start_utc')}|{st_val}|{appt.get('meeting_url')}|{title_str}".encode()
    ).hexdigest()[:10]

    for ch_name in wanted:
        if ch_name == "whatsapp":
            if not (wa_ok and len(re.sub(r"\D+", "", phone)) >= 7):
                continue
            recipient_val = phone
        else:
            if not (em_ok and _EMAIL_ADDR_RE.match(email)):
                continue
            recipient_val = email

        try:
            appr_res = await eff_client.create_approval(
                {
                    "case_id": f"booking_upd_{appt['appointment_id']}",
                    "run_id": f"upd_{appt['appointment_id']}_{change_sig}",
                    "step_id": f"upd_{ch_name}",
                    "action": "send_booking_schedule_update",
                    "title": f"Schedule update via {ch_name.title()} for {appt.get('booking_ref')}",
                    "payload": {
                        "channel": ch_name,
                        "recipient": recipient_val,
                        "body": msg_txt,
                        "lead_id": appt.get("lead_id"),
                    },
                    "eligible_role": "Any_Member",
                    "diff": {"channel": ch_name, "to": recipient_val, "message": msg_txt},
                }
            )
            approval_id = str(((appr_res.get("data") or {}).get("approval_id")) or "").strip()
            if not approval_id:
                continue
            await eff_client.decide_approval(
                approval_id,
                decision="approved",
                reason="Automatic customer notification after booking edit/reschedule",
            )
            upd_ref = f"wesal_bk_upd_{ch_name}_{appt['appointment_id']}_{change_sig}"
            await eff_client.send_message(
                {
                    "channel": ch_name,
                    "recipient": recipient_val,
                    "recipient_name": str(appt.get("attendee_name") or "Customer"),
                    "subject": subj_txt,
                    "body": msg_txt,
                    "lead_id": appt.get("lead_id"),
                    "approval_id": approval_id,
                    "external_ref": upd_ref,
                    "attempt_key": upd_ref,
                }
            )
            sent_channels.append(ch_name)
        except (CrmClientError, Exception) as exc:
            _LOG.debug("Booking edit notification via %s skipped: %s", ch_name, exc)

    if appt.get("lead_id") and (time_changed or status_changed):
        try:
            st_lbl = st_val.replace("_", " ").title()
            await _log_crm_lead_activity(
                eff_client,
                lead_id=int(appt["lead_id"]),
                activity_type="meeting",
                title=f"Appointment {st_lbl} ({ref_str}): {title_str}",
                description=(
                    f"Appointment {ref_str} updated ({st_lbl}): {title_str} -> {new_time_str}"
                    + (f" · Notified via {' + '.join(sent_channels)}" if sent_channels else "")
                )[:450],
                external_ref=f"wesal_bk_upd_act_{appt['appointment_id']}_{change_sig}",
                idempotency_key=f"wesal_bk_upd_act_{appt['appointment_id']}_{change_sig}",
            )
        except (CrmClientError, Exception) as exc:
            _LOG.debug("CRM booking update activity log skipped: %s", exc)

    if sent_channels:
        upd = {
            "last_update_notified_via": sent_channels,
            "last_update_notified_at": _utc_now().isoformat(),
        }
        store.appointments.update_one(
            {"company_id": int(company_id), "appointment_id": appt["appointment_id"]},
            {"$set": upd},
        )
        appt = {**appt, **upd}
    return appt, sent_channels


async def create_or_update_appointment(
    *,
    company_id: int,
    payload: dict[str, Any],
    client: CrmApiClient | None = None,
    prevent_overlap: bool = False,
    auto_send_confirmation: bool = False,
    notify_channel: str = "none",
    sync_external_on_update: bool = False,
    emergency_stop: bool = False,
) -> dict[str, Any]:
    cid = int(company_id or 0)
    cfg = get_booking_settings(cid)
    sla = get_sla_policy(cid)
    host_tz_name = str(payload.get("host_timezone") or sla.get("timezone") or "Asia/Kolkata")
    eff_client = _bridge_client(cid, client)

    start_dt = _parse_iso_dt(payload.get("start_utc"))
    if not start_dt:
        raise ValueError("Please choose a valid appointment start date and time.")

    dur = max(15, min(240, int(payload.get("duration_minutes") or cfg.get("default_duration_mins") or 30)))
    end_dt = _parse_iso_dt(payload.get("end_utc")) or (start_dt + timedelta(minutes=dur))

    ext_id = str(payload.get("external_event_id") or "").strip()[:160]
    existing = None
    if payload.get("appointment_id"):
        existing = store.appointments.find_one({"company_id": cid, "appointment_id": str(payload["appointment_id"])})
    elif ext_id:
        existing = store.appointments.find_one({"company_id": cid, "external_event_id": ext_id})

    if prevent_overlap and not existing:
        buf_mins = max(0, int(cfg.get("buffer_mins") or 0))
        with _company_appt_lock(cid):
            for other in store.appointments.find({"company_id": cid}):
                if str(other.get("status") or "confirmed").lower() not in _ACTIVE_STATUSES:
                    continue
                o_start = _parse_iso_dt(other.get("start_utc"))
                o_end = _parse_iso_dt(other.get("end_utc"))
                if o_start and o_end:
                    if start_dt < (o_end + timedelta(minutes=buf_mins)) and end_dt > (
                        o_start - timedelta(minutes=buf_mins)
                    ):
                        raise ValueError("That time slot was just booked. Please select another slot.")

    appt_id = (
        str(existing["appointment_id"])
        if existing
        else (str(payload.get("appointment_id") or "").strip() or f"apt_{secrets.token_hex(6)}")
    )
    booking_ref = (
        str(existing.get("booking_ref") or "")
        if existing
        else f"APT-{secrets.token_hex(2).upper()}{str(int(_utc_now().timestamp()))[-2:]}"
    )
    m_type = str(payload.get("meeting_type") or (existing or {}).get("meeting_type") or "1-2-1").strip().lower()
    if m_type not in _VALID_MEETING_TYPES:
        m_type = "1-2-1"
    status_val = str(payload.get("status") or (existing or {}).get("status") or "confirmed").strip().lower()
    if status_val not in _ALL_APPT_STATUSES:
        status_val = "confirmed"

    raw_url = str(payload.get("meeting_url") or (existing or {}).get("meeting_url") or "").strip()[:400]
    if raw_url and urlparse(raw_url).scheme not in {"http", "https"}:
        raw_url = ""

    now_iso = _utc_now().isoformat()
    prev_start_iso = ""
    prev_status = ""
    time_changed = False
    status_changed = False
    url_changed = False
    title_changed = False
    note_changed = False
    email_changed = False
    if existing:
        prev_start_dt = _parse_iso_dt(existing.get("start_utc"))
        prev_start_iso = (
            prev_start_dt.astimezone(UTC).isoformat() if prev_start_dt else str(existing.get("start_utc") or "")
        )
        new_start_iso = start_dt.astimezone(UTC).isoformat()
        prev_status = str(existing.get("status") or "confirmed").lower()
        time_changed = bool(new_start_iso != prev_start_iso)
        status_changed = bool(status_val != prev_status)
        url_changed = bool(raw_url != str(existing.get("meeting_url") or ""))
        title_changed = bool(
            str(payload.get("title") or (existing or {}).get("title") or cfg["meeting_title_default"]).strip()[:160]
            != str(existing.get("title") or "")
        )
        note_val = str(payload.get("note") if payload.get("note") is not None else (existing or {}).get("note") or "")[
            :800
        ]
        note_changed = bool(note_val != str(existing.get("note") or ""))
        email_val = str(payload.get("attendee_email") or (existing or {}).get("attendee_email") or "").strip()[:160]
        email_changed = bool(email_val != str(existing.get("attendee_email") or ""))

    rem_24_flag = bool((existing or {}).get("reminder_24h_sent", False))
    rem_1h_flag = bool((existing or {}).get("reminder_1h_sent", False))
    rem_offsets_list = list((existing or {}).get("reminder_sent_offsets") or [])
    rescheduled_at_val = str((existing or {}).get("rescheduled_at") or "")
    if existing and time_changed and status_val in _ACTIVE_STATUSES:
        rem_24_flag = False
        rem_1h_flag = False
        rem_offsets_list = []
        rescheduled_at_val = now_iso

    doc = {
        **(existing or {}),
        "company_id": cid,
        "appointment_id": appt_id,
        "booking_ref": booking_ref,
        "external_event_id": ext_id,
        "source": str(payload.get("source") or (existing or {}).get("source") or "manual").strip().lower(),
        "meeting_type": m_type,
        "title": str(payload.get("title") or (existing or {}).get("title") or cfg["meeting_title_default"]).strip()[
            :160
        ],
        "attendee_name": str(payload.get("attendee_name") or (existing or {}).get("attendee_name") or "Guest").strip()[
            :120
        ],
        "attendee_company": str(
            payload.get("attendee_company")
            if payload.get("attendee_company") is not None
            else (existing or {}).get("attendee_company") or ""
        ).strip()[:120],
        "attendee_email": str(
            payload.get("attendee_email")
            if payload.get("attendee_email") is not None
            else (existing or {}).get("attendee_email") or ""
        ).strip()[:160],
        "attendee_phone": str(
            payload.get("attendee_phone")
            if payload.get("attendee_phone") is not None
            else (existing or {}).get("attendee_phone") or ""
        ).strip()[:40],
        "attendee_timezone": _canonical_tz_name(
            str(payload.get("attendee_timezone") or (existing or {}).get("attendee_timezone") or host_tz_name),
            default=host_tz_name,
        )[:64],
        "host_timezone": _canonical_tz_name(host_tz_name),
        "start_utc": start_dt.astimezone(UTC).isoformat(),
        "end_utc": end_dt.astimezone(UTC).isoformat(),
        "duration_minutes": dur,
        "meeting_url": raw_url,
        "status": status_val,
        "lead_id": payload.get("lead_id") if payload.get("lead_id") is not None else (existing or {}).get("lead_id"),
        "lead_code": str(payload.get("lead_code") or (existing or {}).get("lead_code") or ""),
        "is_public_unverified": bool(payload.get("is_public_unverified", (existing or {}).get("is_public_unverified", False))),
        "note": str(payload.get("note") if payload.get("note") is not None else (existing or {}).get("note") or "")[
            :800
        ],
        "reminder_24h_sent": rem_24_flag,
        "reminder_1h_sent": rem_1h_flag,
        "reminder_sent_offsets": rem_offsets_list,
        "reminder_history": list((existing or {}).get("reminder_history") or []),
        "reminder_count": int((existing or {}).get("reminder_count") or 0),
        "last_reminder_sent_at": str((existing or {}).get("last_reminder_sent_at") or ""),
        "last_reminder_channel": str((existing or {}).get("last_reminder_channel") or ""),
        "rescheduled_at": rescheduled_at_val,
        "crm_activity_logged": bool((existing or {}).get("crm_activity_logged", False)),
        "created_at": str((existing or {}).get("created_at") or now_iso),
        "updated_at": now_iso,
    }
    doc.pop("_id", None)
    store.appointments.update_one({"company_id": cid, "appointment_id": appt_id}, {"$set": doc}, upsert=True)

    gcal_synced_on_update = False
    notified_via: list[str] = []
    if not existing:
        doc = await _auto_create_gcal_event(company_id=cid, appt=doc, client=eff_client)
    elif sync_external_on_update and (time_changed or status_changed or title_changed or note_changed or email_changed):
        doc, gcal_synced_on_update = await _auto_sync_gcal_event_update(
            company_id=cid,
            appt=doc,
            client=eff_client,
            cancelled=(status_val == "cancelled"),
        )

    doc = await _sync_appointment_to_crm(company_id=cid, appt=doc, cfg=cfg, client=eff_client)
    if auto_send_confirmation and not existing:
        doc = await _auto_send_booking_confirmation(
            company_id=cid,
            appt=doc,
            cfg=cfg,
            client=eff_client,
            emergency_stop=emergency_stop,
        )
    elif (
        existing
        and notify_channel != "none"
        and (time_changed or status_changed or url_changed or title_changed)
        and not (status_val in {"completed", "no_show"} and not time_changed)
    ):
        doc, notified_via = await _auto_send_booking_update_notification(
            company_id=cid,
            appt=doc,
            cfg=cfg,
            client=eff_client,
            notify_channel=notify_channel,
            prev_start_utc=prev_start_iso,
            time_changed=time_changed,
            status_changed=status_changed,
            emergency_stop=emergency_stop,
        )
    elif (
        existing and doc.get("lead_id") and eff_client is not None and (status_changed or time_changed or title_changed)
    ):
        try:
            ref_str = str(doc.get("booking_ref") or doc.get("appointment_id") or "")
            title_str = str(doc.get("title") or "1-2-1 Business Discussion")
            st_lbl = status_val.replace("_", " ").title()
            _, _, upd_time_str, _ = _format_dual_timezone_summary(
                str(doc.get("start_utc") or ""),
                str(doc.get("host_timezone") or host_tz_name),
                str(doc.get("attendee_timezone") or host_tz_name),
                dual_timezone=True,
            )
            upd_sig = hashlib.sha256(
                f"{doc.get('start_utc')}|{status_val}|{doc.get('meeting_url')}|{title_str}".encode()
            ).hexdigest()[:10]
            await _log_crm_lead_activity(
                eff_client,
                lead_id=int(doc["lead_id"]),
                activity_type="meeting",
                title=f"Meeting {st_lbl} ({ref_str}): {title_str}",
                description=f"Appointment {ref_str} marked {st_lbl}: {title_str} ({upd_time_str})",
                external_ref=f"wesal_bk_status_{doc['appointment_id']}_{upd_sig}",
                idempotency_key=f"wesal_bk_status_{doc['appointment_id']}_{upd_sig}",
            )
        except (CrmClientError, Exception) as exc:
            _LOG.debug("CRM booking status activity log skipped: %s", exc)

    decorated = _decorate_appointment_row(doc, host_tz_name, rem_cfg=_normalize_reminder_settings(cfg))
    if existing:
        decorated["last_update_gcal_synced"] = gcal_synced_on_update
        decorated["last_update_notified_via"] = notified_via
    return decorated


def _decorate_appointment_row(
    doc: dict[str, Any],
    host_tz_name: str,
    *,
    rem_cfg: dict[str, Any] | None = None,
    now_override: datetime | None = None,
) -> dict[str, Any]:
    out = dict(doc)
    out.pop("_id", None)
    clean_host_tz = _canonical_tz_name(str(out.get("host_timezone") or host_tz_name))
    clean_att_tz = _canonical_tz_name(str(out.get("attendee_timezone") or clean_host_tz), default=clean_host_tz)
    host_date, host_disp = _host_display_dt(str(out.get("start_utc") or ""), clean_host_tz)
    _, att_disp, dual_summary, is_intl = _format_dual_timezone_summary(
        str(out.get("start_utc") or ""),
        clean_host_tz,
        clean_att_tz,
        dual_timezone=True,
    )
    phone_norm = _norm_phone(str(out.get("attendee_phone") or ""))
    out["host_timezone"] = clean_host_tz
    out["attendee_timezone"] = clean_att_tz
    out["host_date_iso"] = host_date
    out["host_display_time"] = host_disp
    out["attendee_display_time"] = att_disp or host_disp
    out["is_international"] = is_intl
    out["dual_display_time"] = dual_summary
    out["phone_valid"] = bool(phone_norm)

    raw_hist = out.get("reminder_history") if isinstance(out.get("reminder_history"), list) else []
    hist_sorted = sorted(raw_hist, key=lambda h: str(h.get("sent_at") or ""), reverse=True)
    formatted_hist: list[dict[str, Any]] = []
    for h in hist_sorted:
        item = dict(h)
        if not item.get("sent_display_time") and item.get("sent_at"):
            _, s_disp = _host_display_dt(str(item["sent_at"]), host_tz_name)
            item["sent_display_time"] = s_disp
        formatted_hist.append(item)

    if not formatted_hist and out.get("last_reminder_sent_at"):
        _, s_disp = _host_display_dt(str(out["last_reminder_sent_at"]), host_tz_name)
        ch_lbl = str(out.get("last_reminder_channel") or "whatsapp")
        formatted_hist.append(
            {
                "offset_mins": 0,
                "offset_label": "Reminder",
                "sent_at": str(out["last_reminder_sent_at"]),
                "sent_display_time": s_disp,
                "channels": [ch_lbl],
                "mode": "auto_ai",
                "preview": "",
            }
        )

    out["reminder_history"] = formatted_hist
    out["reminder_count"] = max(int(out.get("reminder_count") or 0), len(formatted_hist))

    next_label = ""
    cfg_r = rem_cfg or {}
    if cfg_r.get("reminders_enabled", True) and str(out.get("status") or "").lower() in _ACTIVE_STATUSES:
        start_dt = _parse_iso_dt(out.get("start_utc"))
        now_dt = now_override or _utc_now()
        if start_dt and start_dt > now_dt:
            mins_left = (start_dt - now_dt).total_seconds() / 60.0
            sent_keys = {str(x) for x in (out.get("reminder_sent_offsets") or [])}
            offsets = sorted(
                (int(o) for o in (cfg_r.get("reminder_offsets_mins") or _DEFAULT_REMINDER_OFFSETS)), reverse=True
            )
            for off in offsets:
                if f"{off}m" not in sent_keys and str(off) not in sent_keys and mins_left > 0:
                    next_label = _format_offset_label(off)
                    break
    out["next_reminder_label"] = next_label
    return out


def verify_calendly_signature(signing_key: str, header_value: str, raw_body: bytes) -> bool:
    """Verify Calendly-Webhook-Signature header (`t=<ts>,v1=<hex_sig>`) with fail-closed key & 300s replay check."""
    key = str(signing_key or "").strip()
    if not key:
        return False
    hdr = str(header_value or "").strip()
    if not hdr:
        return False
    parts = dict(item.split("=", 1) for item in hdr.split(",") if "=" in item)
    ts = parts.get("t", "").strip()
    sig = parts.get("v1", "").strip()
    if not ts or not sig:
        return False
    try:
        ts_int = int(ts)
    except ValueError:
        return False
    now_ts = int(_time.time())
    if abs(now_ts - ts_int) > 300:
        return False
    signed_payload = f"{ts}.".encode() + raw_body
    expected = hmac.new(key.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)


async def ingest_calendly_webhook(
    *,
    company_id: int,
    payload: dict[str, Any],
    client: CrmApiClient | None = None,
) -> dict[str, Any]:
    event_kind = str(payload.get("event") or "").strip().lower()
    data = payload.get("payload") if isinstance(payload.get("payload"), dict) else payload
    sched = data.get("scheduled_event") if isinstance(data.get("scheduled_event"), dict) else {}
    ext_id = str(data.get("uri") or sched.get("uri") or data.get("event_uri") or "").strip()

    status = (
        "cancelled" if "cancel" in event_kind or str(data.get("status") or "").lower() == "canceled" else "confirmed"
    )
    loc = sched.get("location") if isinstance(sched.get("location"), dict) else {}
    meet_url = str(loc.get("join_url") or data.get("join_url") or "").strip()

    phone_guess = str(data.get("text_reminder_number") or "")
    if not phone_guess and isinstance(data.get("questions_and_answers"), list):
        for qa in data["questions_and_answers"]:
            if not isinstance(qa, dict):
                continue
            q = str(qa.get("question") or "").lower()
            if any(k in q for k in ("phone", "whatsapp", "mobile", "number")):
                phone_guess = str(qa.get("answer") or "")
                break

    return await create_or_update_appointment(
        company_id=company_id,
        payload={
            "external_event_id": ext_id or f"cal_{secrets.token_hex(5)}",
            "source": "calendly",
            "meeting_type": "1-2-1",
            "title": str(sched.get("name") or data.get("event_type_name") or "Calendly 1-2-1 Booking"),
            "attendee_name": str(data.get("name") or "Calendly Guest"),
            "attendee_email": str(data.get("email") or ""),
            "attendee_phone": phone_guess,
            "attendee_timezone": str(data.get("timezone") or "UTC"),
            "start_utc": str(sched.get("start_time") or data.get("start_time") or _utc_now().isoformat()),
            "end_utc": str(sched.get("end_time") or data.get("end_time") or ""),
            "meeting_url": meet_url,
            "status": status,
        },
        client=client,
    )


def _unfold_ics_lines(ics_text: str) -> list[str]:
    lines: list[str] = []
    for raw in str(ics_text or "").splitlines():
        if raw.startswith((" ", "\t")) and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw.rstrip("\r"))
    return lines


def _parse_ics_datetime(raw_val: str, tzid: str = "", default_tz: str = "UTC") -> datetime | None:
    s = str(raw_val or "").strip()
    if not s:
        return None
    tz = _resolve_tz(tzid or default_tz)
    if s.endswith("Z") and len(s) >= 15:
        try:
            return datetime.strptime(s, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        except ValueError:
            pass
    for fmt in ("%Y%m%dT%H%M%S", "%Y%m%d"):
        try:
            naive = datetime.strptime(
                s[
                    : len(
                        fmt.replace("%Y", "2026")
                        .replace("%m", "12")
                        .replace("%d", "10")
                        .replace("%H", "10")
                        .replace("%M", "00")
                        .replace("%S", "00")
                    )
                ],
                fmt,
            )
            return naive.replace(tzinfo=tz).astimezone(UTC)
        except ValueError:
            continue
    return _parse_iso_dt(s)


def parse_ics_events(ics_text: str, *, default_tz: str = "Asia/Kolkata") -> list[dict[str, Any]]:
    """Lightweight RFC 5545 VEVENT parser for Google Calendar private iCal links."""
    events: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for line in _unfold_ics_lines(ics_text):
        if line == "BEGIN:VEVENT":
            cur = {"attendees": []}
            continue
        if line == "END:VEVENT" and cur is not None:
            if cur.get("start_utc"):
                events.append(cur)
            cur = None
            continue
        if cur is None or ":" not in line:
            continue

        left, val = line.split(":", 1)
        prop_parts = left.split(";")
        prop_name = prop_parts[0].strip().upper()
        params: dict[str, str] = {}
        for p in prop_parts[1:]:
            if "=" in p:
                pk, pv = p.split("=", 1)
                params[pk.strip().upper()] = pv.strip().strip('"')

        clean_val = val.replace("\\n", "\n").replace("\\,", ",").strip()
        if prop_name == "UID":
            cur["external_event_id"] = clean_val[:160]
        elif prop_name == "SUMMARY":
            cur["title"] = clean_val[:160]
        elif prop_name == "DESCRIPTION":
            cur["description"] = clean_val[:600]
            if not cur.get("meeting_url"):
                m_url = _MEETING_LINK_RE.search(clean_val)
                if m_url:
                    cur["meeting_url"] = m_url.group(0)
        elif prop_name == "LOCATION":
            if clean_val.startswith("http"):
                cur["meeting_url"] = clean_val[:400]
        elif prop_name == "X-GOOGLE-CONFERENCE" or prop_name == "URL":
            if clean_val.startswith("http"):
                cur["meeting_url"] = clean_val[:400]
        elif prop_name == "STATUS":
            cur["status"] = "cancelled" if clean_val.upper() == "CANCELLED" else "confirmed"
        elif prop_name == "DTSTART":
            dt = _parse_ics_datetime(clean_val, tzid=params.get("TZID", ""), default_tz=default_tz)
            if dt:
                cur["start_utc"] = dt.isoformat()
        elif prop_name == "DTEND":
            dt = _parse_ics_datetime(clean_val, tzid=params.get("TZID", ""), default_tz=default_tz)
            if dt:
                cur["end_utc"] = dt.isoformat()
        elif prop_name == "ATTENDEE":
            email_val = clean_val.replace("mailto:", "").replace("MAILTO:", "").strip()
            cur["attendees"].append({"email": email_val, "name": params.get("CN", "")})

    return events


async def sync_external_calendars(
    *,
    company_id: int,
    client: CrmApiClient | None = None,
    organization_name: str = "",
) -> dict[str, Any]:
    cid = int(company_id or 0)
    cfg = get_booking_settings(cid, organization_name=organization_name)
    sla = get_sla_policy(cid)
    host_tz = str(sla.get("timezone") or "Asia/Kolkata")
    eff_client = _bridge_client(cid, client)
    imported = 0
    notes: list[str] = []

    if eff_client is not None:
        try:
            ev_res = await eff_client.get_calendar_events(limit=50)
            ev_data = ev_res.get("data") if isinstance(ev_res, dict) else {}
            if isinstance(ev_data, dict) and (ev_data.get("connected") or ev_data.get("success")):
                gcal_items = ev_data.get("events") or ev_data.get("items") or []
                org_cal_email = str(ev_data.get("email") or ev_data.get("account_email") or "").strip().lower()
                for gev in gcal_items:
                    if not isinstance(gev, dict) or not gev.get("start"):
                        continue
                    ext_id = str(gev.get("id") or "").strip()
                    norm_atts: list[dict[str, str]] = []
                    for a in gev.get("attendees") or []:
                        if isinstance(a, dict):
                            em = str(a.get("email") or "").strip()
                            nm = str(a.get("name") or a.get("displayName") or "").strip()
                            if em:
                                norm_atts.append({"email": em, "name": nm})
                        elif str(a).strip():
                            norm_atts.append({"email": str(a).strip(), "name": ""})
                    ext_atts = [a for a in norm_atts if a["email"].lower() != org_cal_email]
                    chosen_att = ext_atts[0] if ext_atts else (norm_atts[0] if norm_atts else {"email": "", "name": ""})
                    att_email = chosen_att["email"]
                    att_name = (
                        chosen_att["name"]
                        or (att_email.split("@")[0].replace(".", " ").title() if att_email else "")
                        or "Calendar Guest"
                    )
                    ev_status = "cancelled" if str(gev.get("status") or "").lower() == "cancelled" else "confirmed"
                    await create_or_update_appointment(
                        company_id=cid,
                        payload={
                            "external_event_id": ext_id,
                            "source": "google_calendar",
                            "meeting_type": "1-2-1",
                            "title": str(gev.get("summary") or "Google Calendar 1-2-1"),
                            "attendee_name": att_name,
                            "attendee_email": att_email,
                            "attendee_timezone": host_tz,
                            "start_utc": str(gev["start"]),
                            "end_utc": str(gev.get("end") or ""),
                            "meeting_url": str(
                                gev.get("meet_link") or gev.get("meeting_url") or gev.get("html_link") or ""
                            ),
                            "status": ev_status,
                        },
                        client=eff_client,
                    )
                    imported += 1
                notes.append("CRM Google Calendar synced")
        except (CrmClientError, Exception) as exc:
            _LOG.debug("CRM Google Calendar sync skipped: %s", exc)

    pat = str(cfg.get("calendly_pat") or "").strip()
    if pat:
        try:
            async with httpx.AsyncClient(timeout=10.0) as http:
                me = await http.get("https://api.calendly.com/users/me", headers={"Authorization": f"Bearer {pat}"})
                if me.status_code == 200:
                    me_res = me.json().get("resource") or {}
                    org_uri = str(me_res.get("current_organization") or "")
                    user_uri = str(me_res.get("uri") or "")
                    ev_resp = await http.get(
                        "https://api.calendly.com/scheduled_events",
                        headers={"Authorization": f"Bearer {pat}"},
                        params={"organization": org_uri, "user": user_uri, "status": "active", "count": 20},
                    )
                    if ev_resp.status_code == 200:
                        for ev in ev_resp.json().get("collection") or []:
                            ev_uri = str(ev.get("uri") or "")
                            inv_name = "Calendly Guest"
                            inv_email = ""
                            inv_tz = host_tz
                            if ev_uri:
                                inv_resp = await http.get(
                                    f"{ev_uri}/invitees",
                                    headers={"Authorization": f"Bearer {pat}"},
                                    params={"count": 1},
                                )
                                if inv_resp.status_code == 200:
                                    inv_col = inv_resp.json().get("collection") or []
                                    if inv_col:
                                        inv_name = str(inv_col[0].get("name") or inv_name)
                                        inv_email = str(inv_col[0].get("email") or "")
                                        inv_tz = str(inv_col[0].get("timezone") or host_tz)
                            loc = ev.get("location") if isinstance(ev.get("location"), dict) else {}
                            await create_or_update_appointment(
                                company_id=cid,
                                payload={
                                    "external_event_id": ev_uri,
                                    "source": "calendly",
                                    "meeting_type": "1-2-1",
                                    "title": str(ev.get("name") or "Calendly Meeting"),
                                    "attendee_name": inv_name,
                                    "attendee_email": inv_email,
                                    "attendee_timezone": inv_tz,
                                    "start_utc": str(ev.get("start_time") or _utc_now().isoformat()),
                                    "end_utc": str(ev.get("end_time") or ""),
                                    "meeting_url": str(loc.get("join_url") or ""),
                                    "status": "confirmed",
                                },
                                client=client,
                            )
                            imported += 1
                        notes.append("Calendly synced")
                else:
                    notes.append(f"Calendly auth HTTP {me.status_code}")
        except Exception as exc:
            notes.append(f"Calendly sync error: {exc}")

    ics_url = str(cfg.get("google_ics_url") or "").strip()
    if ics_url:
        if not await asyncio.to_thread(_is_safe_external_url, ics_url, resolve_dns=True):
            notes.append("Google ICS blocked: external URL failed SSRF validation")
            ics_url = ""
    if ics_url:
        try:
            async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as http:
                resp = await http.get(ics_url)
                if resp.status_code == 200:
                    parsed_evs = parse_ics_events(resp.text, default_tz=host_tz)
                    for pev in parsed_evs[:40]:
                        att = (pev.get("attendees") or [{}])[0]
                        att_name = str(att.get("name") or att.get("email") or pev.get("title") or "Calendar Guest")
                        await create_or_update_appointment(
                            company_id=cid,
                            payload={
                                "external_event_id": str(pev.get("external_event_id") or ""),
                                "source": "google_calendar",
                                "meeting_type": "1-2-1",
                                "title": str(pev.get("title") or "Google Calendar Meeting"),
                                "attendee_name": att_name,
                                "attendee_email": str(att.get("email") or ""),
                                "attendee_timezone": host_tz,
                                "start_utc": str(pev["start_utc"]),
                                "end_utc": str(pev.get("end_utc") or ""),
                                "meeting_url": str(pev.get("meeting_url") or ""),
                                "status": str(pev.get("status") or "confirmed"),
                                "note": str(pev.get("description") or "")[:300],
                            },
                            client=client,
                        )
                        imported += 1
                    notes.append("Google Calendar (.ics) synced")
                else:
                    notes.append(f"Google ICS HTTP {resp.status_code}")
        except Exception as exc:
            notes.append(f"Google ICS sync error: {exc}")

    note_str = " · ".join(notes) if notes else "Built-in booking tracker up to date"
    store.booking_settings.update_one(
        {"company_id": cid},
        {"$set": {"last_sync_at": _utc_now().isoformat(), "last_sync_note": note_str}},
    )
    return {"imported": imported, "note": note_str}


def build_booking_invite_draft(
    *,
    recipient_name: str,
    booking_url: str,
    organization_name: str = "Our Team",
    duration_mins: int = 30,
    meeting_title: str = "1-2-1 discussion",
) -> str:
    first = (str(recipient_name or "there").strip().split() or ["there"])[0]
    return (
        f"Hi {first}, here is our booking link to pick a convenient slot for our {duration_mins}-min "
        f"{meeting_title} with {organization_name} (auto-converts to your local timezone):\n{booking_url}\n"
        "Looking forward to speaking with you!"
    )


async def build_appointments_tracker(
    *,
    company_id: int,
    organization_name: str = "",
    base_url: str = "",
    client: CrmApiClient | None = None,
) -> dict[str, Any]:
    cid = int(company_id or 0)
    cfg = get_booking_settings(cid, organization_name=organization_name)
    safe_cfg = public_safe_settings(cfg, base_url=base_url)
    sla = get_sla_policy(cid)
    host_tz_name = str(sla.get("timezone") or "Asia/Kolkata")
    host_tz = _resolve_tz(host_tz_name)
    today_iso = _utc_now().astimezone(host_tz).date().isoformat()
    week_end_iso = (_utc_now().astimezone(host_tz).date() + timedelta(days=7)).isoformat()

    crm_base = str(get_settings().crm_base_url or "").rstrip("/")
    wa_status: dict[str, Any] = {
        "connected": False,
        "label": "Not Connected",
        "connect_url": f"{crm_base}/integrations/whatsapp",
    }
    email_status: dict[str, Any] = {
        "connected": False,
        "email": "",
        "label": "Not Connected",
        "connect_url": f"{crm_base}/integrations/email",
    }
    gcal_status: dict[str, Any] = {
        "connected": False,
        "email": "",
        "booking_url": str(cfg.get("google_schedule_url") or ""),
        "label": "Not Connected",
        "connect_url": f"{crm_base}/integrations/calendar",
    }
    eff_client = _bridge_client(cid, client)
    if eff_client is not None:
        try:
            ch = await eff_client.get_channel_status()
            data_ch = (ch.get("data") or {}) if isinstance(ch, dict) else {}
            wa = data_ch.get("whatsapp") or {}
            em_ch = data_ch.get("email") or {}
            gcal = data_ch.get("google_calendar") or {}
            org_meta = data_ch.get("organization") or {}
            wa_status = {
                "connected": bool(wa.get("connected")),
                "label": str(wa.get("display_phone") or wa.get("verified_name") or wa.get("label") or "Connected"),
                "connect_url": str(wa.get("connect_url") or wa_status["connect_url"]),
            }
            if isinstance(em_ch, dict) and em_ch:
                email_status = {
                    "connected": bool(em_ch.get("connected")),
                    "email": str(em_ch.get("account_email") or em_ch.get("email") or ""),
                    "label": str(
                        em_ch.get("account_email")
                        or em_ch.get("email")
                        or ("Connected" if em_ch.get("connected") else "Not Connected")
                    ),
                    "connect_url": str(em_ch.get("connect_url") or email_status["connect_url"]),
                }
            org_patch: dict[str, Any] = {}
            if isinstance(org_meta, dict) and org_meta:
                for src_k, dst_k in (
                    ("company_name", "organization_name"),
                    ("tagline", "organization_tagline"),
                    ("logo_url", "organization_logo_url"),
                    ("website", "organization_website"),
                ):
                    v = str(org_meta.get(src_k) or "").strip()
                    if v and v != str(cfg.get(dst_k) or ""):
                        cfg[dst_k] = v
                        org_patch[dst_k] = v
                if org_patch:
                    store.booking_settings.update_one({"company_id": cid}, {"$set": org_patch}, upsert=True)
                    safe_cfg = public_safe_settings(cfg, base_url=base_url)
            if isinstance(gcal, dict) and gcal:
                is_gcal_conn = bool(gcal.get("connected"))
                crm_gcal_url = str(gcal.get("booking_url") or "").strip()
                gcal_status = {
                    "connected": is_gcal_conn,
                    "email": str(gcal.get("email") or ""),
                    "booking_url": crm_gcal_url or str(cfg.get("google_schedule_url") or ""),
                    "label": str(gcal.get("label") or ("Connected" if is_gcal_conn else "Not Connected")),
                    "connect_url": str(gcal.get("connect_url") or gcal_status["connect_url"]),
                }
                patch_cfg: dict[str, Any] = {}
                if bool(cfg.get("gcal_connected", False)) != is_gcal_conn:
                    cfg["gcal_connected"] = is_gcal_conn
                    patch_cfg["gcal_connected"] = is_gcal_conn
                if crm_gcal_url and crm_gcal_url != str(cfg.get("google_schedule_url") or ""):
                    cfg["google_schedule_url"] = crm_gcal_url
                    patch_cfg["google_schedule_url"] = crm_gcal_url
                if (
                    is_gcal_conn
                    and str(cfg.get("default_provider") or "wesal") == "wesal"
                    and not bool(cfg.get("provider_manual_override", False))
                ):
                    cfg["default_provider"] = "google_calendar"
                    patch_cfg["default_provider"] = "google_calendar"
                if patch_cfg:
                    store.booking_settings.update_one({"company_id": cid}, {"$set": patch_cfg}, upsert=True)
                safe_cfg = public_safe_settings(cfg, base_url=base_url)

                # Throttled auto-sync from CRM Google Calendar (max once per 60s on tracker load)
                last_pull_dt = _parse_iso_dt(cfg.get("last_sync_at"))
                stale_pull = (last_pull_dt is None) or ((_utc_now() - last_pull_dt).total_seconds() > 60)
                if is_gcal_conn and stale_pull:
                    try:
                        await sync_external_calendars(
                            company_id=cid, client=eff_client, organization_name=organization_name
                        )
                    except Exception as exc:
                        _LOG.debug("Background Google Calendar pull skipped: %s", exc)

            if (
                str(cfg.get("default_provider") or "wesal") == "wesal"
                and not bool(cfg.get("provider_manual_override", False))
                and (cfg.get("calendly_url") or cfg.get("calendly_pat"))
            ):
                cfg["default_provider"] = "calendly"
                store.booking_settings.update_one(
                    {"company_id": cid}, {"$set": {"default_provider": "calendly"}}, upsert=True
                )
                safe_cfg = public_safe_settings(cfg, base_url=base_url)
        except (CrmClientError, Exception) as exc:
            _LOG.debug("Channel status check skipped in appointments tracker: %s", exc)

    raw_docs = list(store.appointments.find({"company_id": cid}))
    needs_backfill = [
        d
        for d in raw_docs
        if (not d.get("lead_id") or not str(d.get("lead_code") or "").strip())
        and (d.get("lead_id") or d.get("attendee_email") or d.get("attendee_phone"))
    ]
    if needs_backfill and eff_client is not None:
        try:
            leads_res = await eff_client.list_leads(limit=100)
            cached_leads = _extract_list(leads_res, "items", "leads")
        except (CrmClientError, Exception):
            cached_leads = []
        by_id = {int(ld["id"]): ld for ld in cached_leads if ld.get("id")}
        for doc in needs_backfill:
            lid = int(doc["lead_id"]) if doc.get("lead_id") else 0
            matched = by_id.get(lid) if lid else None
            if not matched:
                matched = match_lead_for_booking(
                    cached_leads,
                    email=str(doc.get("attendee_email") or ""),
                    phone=str(doc.get("attendee_phone") or ""),
                )
            if not matched and (doc.get("attendee_email") or doc.get("attendee_phone")):
                matched = await _lookup_crm_lead(
                    eff_client,
                    lead_id=lid or None,
                    email=str(doc.get("attendee_email") or ""),
                    phone=str(doc.get("attendee_phone") or ""),
                )
            patch_lead: dict[str, Any] = {}
            if matched and matched.get("id"):
                resolved_lid = int(matched["id"])
                resolved_code = str(matched.get("lead_code") or f"LD-{resolved_lid:04d}")
                if not lid:
                    patch_lead["lead_id"] = resolved_lid
                if not str(doc.get("lead_code") or "").strip():
                    patch_lead["lead_code"] = resolved_code
                if not doc.get("attendee_company") and matched.get("company"):
                    patch_lead["attendee_company"] = str(matched.get("company"))
            elif lid and not str(doc.get("lead_code") or "").strip():
                patch_lead["lead_code"] = f"LD-{lid:04d}"
            if patch_lead:
                store.appointments.update_one(
                    {"company_id": cid, "appointment_id": doc["appointment_id"]},
                    {"$set": patch_lead},
                )
                doc.update(patch_lead)

    rem_cfg = _normalize_reminder_settings(cfg)
    raw_moms = [dict(m) for m in store.meeting_minutes.find({"company_id": cid})]
    mom_by_appt: dict[str, dict[str, Any]] = {}
    for m in raw_moms:
        m.pop("_id", None)
        aid = str(m.get("appointment_id") or "").strip()
        if aid:
            mom_by_appt[aid] = m
    raw_moms.sort(key=lambda m: str(m.get("updated_at") or ""), reverse=True)

    rows = [_decorate_appointment_row(d, host_tz_name, rem_cfg=rem_cfg) for d in raw_docs]
    for r in rows:
        linked_mom = mom_by_appt.get(str(r.get("appointment_id") or ""))
        if linked_mom:
            r["mom_id"] = str(linked_mom.get("mom_id") or "")
            r["mom_ref"] = str(linked_mom.get("mom_ref") or "")
            r["mom_status"] = str(linked_mom.get("status") or "ready")
            r["mom_next_date"] = str(linked_mom.get("next_date") or "")
            r["mom_sent_channels"] = list(linked_mom.get("sent_channels") or [])
    rows.sort(key=lambda r: (str(r.get("start_utc") or ""), str(r.get("booking_ref") or "")))

    counts = {
        "total": len(rows),
        "today": sum(1 for r in rows if r.get("host_date_iso") == today_iso and r.get("status") in _ACTIVE_STATUSES),
        "upcoming_7d": sum(
            1
            for r in rows
            if today_iso <= str(r.get("host_date_iso") or "") <= week_end_iso and r.get("status") in _ACTIVE_STATUSES
        ),
        "one_on_one": sum(1 for r in rows if r.get("meeting_type") == "1-2-1" and r.get("status") in _ACTIVE_STATUSES),
        "completed": sum(1 for r in rows if r.get("status") == "completed"),
        "cancelled_noshow": sum(1 for r in rows if r.get("status") in {"cancelled", "no_show"}),
        "reminders_sent": sum(int(r.get("reminder_count") or 0) for r in rows),
        "moms_ready": len(raw_moms),
    }

    return {
        "rows": rows,
        "moms": raw_moms[:30],
        "counts": counts,
        "settings": safe_cfg,
        "reminder_settings": rem_cfg,
        "whatsapp_status": wa_status,
        "email_status": email_status,
        "google_calendar_status": gcal_status,
        "today_iso": today_iso,
        "host_timezone": host_tz_name,
    }


def _appt_xlsx_status_style(status: str) -> tuple[str, str, str]:
    st = str(status or "confirmed").lower()
    if st == "completed":
        return "✓ Completed", "DCFCE7", "15803D"
    if st == "rescheduled":
        return "↻ Rescheduled", "DBEAFE", "1D4ED8"
    if st in {"cancelled", "no_show"}:
        return "Cancelled" if st == "cancelled" else "No-Show", "FEE2E2", "B91C1C"
    return "● Confirmed", "FEF3C7", "B45309"


def _appt_xlsx_source_style(source: str) -> tuple[str, str, str]:
    s = str(source or "manual").lower()
    if s == "calendly":
        return "Calendly", "DBEAFE", "1D4ED8"
    if s == "google_calendar":
        return "Google Calendar", "DCFCE7", "15803D"
    if s == "wesal_link":
        return "Wesal Booking Link", "EDE9FE", "6D28D9"
    return "Manual", "F1F5F9", "334155"


def export_appointments_xlsx(tracker: dict[str, Any], *, organization_name: str = "Wesal CRM") -> bytes:
    """Export Appointments & 1-2-1s Tracker as an Enterprise-styled multi-tab Excel (.xlsx) workbook."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import column_index_from_string, get_column_letter

    wb = Workbook()
    rows = list(tracker.get("rows") or [])
    counts = dict(tracker.get("counts") or {})
    today_iso = str(tracker.get("today_iso") or date.today().isoformat())
    host_tz = str(tracker.get("host_timezone") or "Asia/Kolkata")

    tab_defs = [
        ("All Appointments", "217346", rows),
        (
            "Today's 1-2-1s",
            "2563EB",
            [r for r in rows if r.get("host_date_iso") == today_iso and r.get("status") in _ACTIVE_STATUSES],
        ),
        ("Completed", "15803D", [r for r in rows if r.get("status") == "completed"]),
        ("No-Show & Cancelled", "DC2626", [r for r in rows if r.get("status") in {"cancelled", "no_show"}]),
    ]

    thin_slate = Side(style="thin", color="CBD5E1")
    thin_grid = Side(style="thin", color="E2E8F0")
    navy_div = Side(style="thin", color="3B5B8C")
    navy_bottom = Side(style="medium", color="0F2342")
    cell_border = Border(left=thin_grid, right=thin_grid, top=thin_grid, bottom=thin_grid)
    header_border = Border(left=navy_div, right=navy_div, top=navy_bottom, bottom=navy_bottom)

    cols = [
        ("#", 6, "center"),
        ("Booking Ref", 14, "center"),
        ("Attendee / Company", 28, "left"),
        ("WhatsApp Phone", 18, "left"),
        ("Email", 24, "left"),
        ("Meeting Type", 15, "center"),
        ("Booking Source", 18, "center"),
        ("Date & Time", 22, "center"),
        ("Timezone", 16, "center"),
        ("CRM Lead", 14, "center"),
        ("Meeting Link", 28, "left"),
        ("Status", 15, "center"),
        ("Notes", 28, "left"),
    ]

    for idx, (tab_title, tab_color, tab_rows) in enumerate(tab_defs):
        ws = wb.active if idx == 0 else wb.create_sheet(title=tab_title)
        ws.title = tab_title
        ws.sheet_properties.tabColor = tab_color
        ws.views.sheetView[0].showGridLines = True
        ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
        ws.page_setup.fitToWidth = 1
        ws.sheet_properties.pageSetUpPr.fitToPage = True

        ws.row_dimensions[1].height = 8
        ws.row_dimensions[2].height = 22
        ws.row_dimensions[3].height = 24
        ws.row_dimensions[4].height = 10
        ws.row_dimensions[5].height = 28

        hero_fill = PatternFill("solid", fgColor="0D2F4F")
        ws.merge_cells("A2:C2")
        ws.merge_cells("A3:C3")
        ws["A2"].value = "Appointments & 1-2-1s"
        ws["A2"].font = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
        ws["A2"].alignment = Alignment(horizontal="left", vertical="bottom", indent=1)
        ws["A3"].value = f"{_safe_csv_cell(organization_name or 'Wesal CRM')} · Calendar Tracker"
        ws["A3"].font = Font(name="Calibri", size=9.5, bold=True, color="86EFAC")
        ws["A3"].alignment = Alignment(horizontal="left", vertical="top", indent=1)
        for ci in range(1, 4):
            for ri in (2, 3):
                ws.cell(row=ri, column=ci).fill = hero_fill

        kpi_specs = [
            ("D", "E", "Today's Calls", str(int(counts.get("today") or 0)), "EFF6FF", "1D4ED8"),
            ("F", "G", "Next 7 Days", str(int(counts.get("upcoming_7d") or 0)), "FFFBEB", "B45309"),
            ("H", "I", "1-2-1 Bookings", str(int(counts.get("one_on_one") or 0)), "EEF2FF", "3730A3"),
            ("J", "K", "Completed", str(int(counts.get("completed") or 0)), "ECFDF5", "15803D"),
            ("L", "M", "Host Timezone", host_tz, "F8FAFC", "0F172A"),
        ]
        for c_start, c_end, k_lbl, k_val, bg_hex, fg_hex in kpi_specs:
            ws.merge_cells(f"{c_start}2:{c_end}2")
            ws.merge_cells(f"{c_start}3:{c_end}3")
            ws[f"{c_start}2"].value = k_lbl
            ws[f"{c_start}2"].font = Font(name="Calibri", size=9.5, bold=True, color="475569")
            ws[f"{c_start}2"].alignment = Alignment(horizontal="center", vertical="bottom")
            ws[f"{c_start}3"].value = k_val
            ws[f"{c_start}3"].font = Font(name="Calibri", size=13, bold=True, color=fg_hex)
            ws[f"{c_start}3"].alignment = Alignment(horizontal="center", vertical="top")
            fill_obj = PatternFill("solid", fgColor=bg_hex)
            si = column_index_from_string(c_start)
            ei = column_index_from_string(c_end)
            for ci in range(si, ei + 1):
                for ri in (2, 3):
                    cell = ws.cell(row=ri, column=ci)
                    cell.fill = fill_obj
                    cell.border = Border(
                        left=thin_slate if ci == si else None,
                        right=thin_slate if ci == ei else None,
                        top=thin_slate if ri == 2 else None,
                        bottom=thin_slate if ri == 3 else None,
                    )

        h_fill = PatternFill("solid", fgColor="1B365D")
        h_font = Font(name="Calibri", size=10.5, bold=True, color="FFFFFF")
        for c_idx, (c_title, c_w, align_h) in enumerate(cols, start=1):
            hc = ws.cell(row=5, column=c_idx, value=c_title)
            hc.fill = h_fill
            hc.font = h_font
            hc.border = header_border
            hc.alignment = Alignment(horizontal=align_h, vertical="center")
            ws.column_dimensions[get_column_letter(c_idx)].width = c_w

        if not tab_rows:
            ws.merge_cells("A6:M6")
            ws["A6"].value = "No appointments in this worksheet view yet."
            ws["A6"].font = Font(name="Calibri", size=10.5, italic=True, color="64748B")
            ws["A6"].alignment = Alignment(horizontal="center", vertical="center")
            ws.row_dimensions[6].height = 28
        else:
            for r_i, r in enumerate(tab_rows, start=1):
                er = 5 + r_i
                ws.row_dimensions[er].height = 30
                base_fill = PatternFill("solid", fgColor="FFFFFF" if r_i % 2 == 1 else "FAFCFF")
                comp = _safe_csv_cell(r.get("attendee_company"))
                att_lbl = _safe_csv_cell(r.get("attendee_name")) + (f" · {comp}" if comp else "")
                src_lbl, src_bg, src_fg = _appt_xlsx_source_style(str(r.get("source") or ""))
                st_lbl, st_bg, st_fg = _appt_xlsx_status_style(str(r.get("status") or ""))

                date_time_cell = (
                    f"Our: {r.get('host_display_time') or r.get('start_utc') or ''}\n"
                    f"Client: {r.get('attendee_display_time') or ''}"
                    if r.get("is_international") and r.get("attendee_display_time")
                    else _safe_csv_cell(r.get("host_display_time") or r.get("start_utc") or "")
                )

                vals = [
                    r_i,
                    _safe_csv_cell(r.get("booking_ref") or ""),
                    att_lbl,
                    str(r.get("attendee_phone") or "—"),
                    _safe_csv_cell(r.get("attendee_email") or "—"),
                    _safe_csv_cell(str(r.get("meeting_type") or "1-2-1").replace("_", " ").upper()),
                    src_lbl,
                    date_time_cell,
                    _safe_csv_cell(
                        f"Client: {r.get('attendee_timezone')} / Host: {host_tz}"
                        if r.get("is_international")
                        else (r.get("attendee_timezone") or host_tz)
                    ),
                    _safe_csv_cell(r.get("lead_code") or "Unlinked"),
                    _safe_csv_cell(r.get("meeting_url") or "—"),
                    st_lbl,
                    _safe_csv_cell(r.get("note") or ""),
                ]
                for c_idx, val in enumerate(vals, start=1):
                    c = ws.cell(row=er, column=c_idx, value=val)
                    if isinstance(val, str):
                        c.data_type = "s"
                    c.border = cell_border
                    c.fill = base_fill
                    c.font = Font(name="Calibri", size=10, color="0F172A")
                    c.alignment = Alignment(
                        horizontal=cols[c_idx - 1][2], vertical="center", wrap_text=(c_idx in (3, 8, 9, 11, 13))
                    )
                    if c_idx == 7:
                        c.fill = PatternFill("solid", fgColor=src_bg)
                        c.font = Font(name="Calibri", size=9.5, bold=True, color=src_fg)
                    elif c_idx == 12:
                        c.fill = PatternFill("solid", fgColor=st_bg)
                        c.font = Font(name="Calibri", size=9.5, bold=True, color=st_fg)

        last_r = max(6, 5 + len(tab_rows))
        ws.auto_filter.ref = f"A5:M{last_r}"
        ws.freeze_panes = "D6"

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def export_appointments_csv(tracker: dict[str, Any]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Booking Ref",
            "Title",
            "Attendee",
            "Company",
            "Phone",
            "Email",
            "Type",
            "Source",
            "Start Time (Host)",
            "Client Local Time",
            "Attendee Timezone",
            "CRM Lead",
            "Meeting Link",
            "Status",
            "Notes",
        ]
    )
    for r in tracker.get("rows") or []:
        writer.writerow(
            [
                _safe_csv_cell(r.get("booking_ref")),
                _safe_csv_cell(r.get("title")),
                _safe_csv_cell(r.get("attendee_name")),
                _safe_csv_cell(r.get("attendee_company")),
                _safe_csv_cell(r.get("attendee_phone")),
                _safe_csv_cell(r.get("attendee_email")),
                _safe_csv_cell(r.get("meeting_type")),
                _safe_csv_cell(r.get("source")),
                _safe_csv_cell(r.get("host_display_time") or r.get("start_utc")),
                _safe_csv_cell(r.get("attendee_display_time") if r.get("is_international") else "Same as Host"),
                _safe_csv_cell(r.get("attendee_timezone")),
                _safe_csv_cell(r.get("lead_code")),
                _safe_csv_cell(r.get("meeting_url")),
                _safe_csv_cell(r.get("status")),
                _safe_csv_cell(r.get("note")),
            ]
        )
    return buf.getvalue().encode("utf-8-sig")


_MONTH_MAP = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}
_ISO_DATE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
_DMY_DATE_RE = re.compile(
    r"\b(\d{1,2})\s+(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
    r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+(20\d{2})\b",
    re.I,
)
_MDY_DATE_RE = re.compile(
    r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
    r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+(\d{1,2}),?\s+(20\d{2})\b",
    re.I,
)
_TIME_12H_RE = re.compile(r"\b(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*(am|pm)\b", re.I)
_TIME_24H_RE = re.compile(r"\b([01]?\d|2[0-3]):([0-5]\d)\b")
_INVITE_EMAIL_LINE_RE = re.compile(r"(?:invitee email|attendee|guest|email)\s*[:\-]\s*([^\s<>]+@[^\s<>]+)", re.I)


def is_booking_notification_or_reply(sender_email: str, subject: str, body: str) -> bool:
    """Identify calendar notifications, Calendly confirmations, or customer slot confirmations."""
    sender_low = str(sender_email or "").strip().lower()
    subj = str(subject or "").strip()
    txt = str(body or "").strip()
    combined = f"{subj}\n{txt}"
    if _BOOKING_SENDER_RE.search(sender_low):
        return True
    has_when = bool(_BOOKING_DATETIME_HINT_RE.search(combined) or _MEETING_LINK_RE.search(combined))
    if _BOOKING_REF_RE.search(combined) and (has_when or _BOOKING_BODY_SIGNAL_RE.search(combined)):
        return True
    if _BOOKING_SUBJECT_RE.search(subj) and has_when:
        return True
    if _BOOKING_BODY_SIGNAL_RE.search(txt) and has_when:
        return True
    return False


def _parse_human_date_and_time(text: str, host_tz_name: str) -> tuple[datetime | None, datetime | None]:
    """Deterministically parse calendar invite or confirmation date/time into UTC datetimes."""
    iso_m = re.search(
        r"(20\d{2}-\d{2}-\d{2})[T ](\d{2}:\d{2}(?::\d{2})?(?:\s*(?:Z|[+-]\d{2}:?\d{2}))?)",
        text,
    )
    if iso_m:
        parsed_iso = _parse_iso_dt(f"{iso_m.group(1)}T{iso_m.group(2)}")
        if parsed_iso:
            return parsed_iso, None

    target_date: date | None = None
    m_iso = _ISO_DATE_RE.search(text)
    if m_iso:
        try:
            target_date = date.fromisoformat(m_iso.group(1))
        except ValueError:
            target_date = None
    if target_date is None:
        m_dmy = _DMY_DATE_RE.search(text)
        if m_dmy:
            try:
                target_date = date(int(m_dmy.group(3)), _MONTH_MAP[m_dmy.group(2).lower()], int(m_dmy.group(1)))
            except (KeyError, ValueError):
                target_date = None
    if target_date is None:
        m_mdy = _MDY_DATE_RE.search(text)
        if m_mdy:
            try:
                target_date = date(int(m_mdy.group(3)), _MONTH_MAP[m_mdy.group(1).lower()], int(m_mdy.group(2)))
            except (KeyError, ValueError):
                target_date = None
    if target_date is None:
        return None, None

    tz_name = host_tz_name
    if re.search(r"\b(utc|gmt)\b", text, re.I):
        tz_name = "UTC"
    elif re.search(r"\bist\b", text, re.I):
        tz_name = "Asia/Kolkata"

    tz = _resolve_tz(tz_name)
    hour, minute = 10, 0
    m_12 = _TIME_12H_RE.search(text)
    if m_12:
        h = int(m_12.group(1))
        minute = int(m_12.group(2) or 0)
        ampm = m_12.group(3).lower()
        if ampm == "pm" and h < 12:
            h += 12
        elif ampm == "am" and h == 12:
            h = 0
        hour = h
    else:
        m_24 = _TIME_24H_RE.search(text)
        if m_24:
            hour = int(m_24.group(1))
            minute = int(m_24.group(2))

    start_local = datetime.combine(target_date, time(hour, minute), tzinfo=tz)
    return start_local.astimezone(UTC), None


async def _ai_extract_booking_email(
    *,
    sender_email: str,
    sender_name: str,
    subject: str,
    body: str,
    host_tz_name: str,
) -> dict[str, Any] | None:
    """Use OpenAI when deterministic date/time parsing needs help on unstructured emails."""
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if AsyncOpenAI is None or not api_key:
        return None
    prompt = (
        "Extract meeting booking details from this email into JSON.\n"
        f"Host timezone: {host_tz_name}\n"
        f"From: {sender_name} <{sender_email}>\n"
        f"Subject: {subject}\n"
        f"Body:\n{body[:1800]}\n\n"
        "Return strict JSON with keys:\n"
        '{"is_booking": true|false, "status": "confirmed|rescheduled|cancelled", '
        '"title": "", "attendee_name": "", "attendee_email": "", '
        '"start_utc": "ISO-8601 UTC or empty", "end_utc": "ISO-8601 UTC or empty", '
        '"meeting_url": "", "booking_ref": ""}'
    )
    try:
        oai = AsyncOpenAI(api_key=api_key, timeout=10.0)
        resp = await oai.chat.completions.create(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            temperature=0.0,
            max_tokens=240,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = str(resp.choices[0].message.content or "").strip()
        m_json = re.search(r"\{[\s\S]*\}", raw)
        if not m_json:
            return None
        parsed = json.loads(m_json.group(0))
        if isinstance(parsed, dict) and parsed.get("is_booking"):
            return parsed
    except Exception as exc:
        _LOG.debug("AI booking email extraction skipped: %s", exc)
    return None


async def detect_and_ingest_booking_email(
    *,
    company_id: int,
    sender_email: str,
    sender_name: str,
    subject: str,
    body: str,
    external_message_id: str = "",
    crm_token: str | None = None,
) -> dict[str, Any]:
    """Detect booking confirmations/reschedules/cancellations from Gmail & sync into tracker."""
    if not is_booking_notification_or_reply(sender_email, subject, body):
        return {"detected": False}

    cid = int(company_id or 0)
    sla = get_sla_policy(cid)
    host_tz_name = str(sla.get("timezone") or "Asia/Kolkata")
    combined = f"{subject}\n{body}"
    low_combined = combined.lower()

    status = "confirmed"
    if any(k in low_combined for k in ("cancel", "canceled", "cancelled", "declined")):
        status = "cancelled"
    elif any(k in low_combined for k in ("reschedul", "updated invitation", "new time", "moved to")):
        status = "rescheduled"

    m_ref = _BOOKING_REF_RE.search(combined)
    booking_ref = m_ref.group(1).upper() if m_ref else ""

    m_url = _MEETING_LINK_RE.search(combined)
    meet_url = m_url.group(0) if m_url else ""

    m_inv_email = _INVITE_EMAIL_LINE_RE.search(body)
    att_email = str(m_inv_email.group(1)).strip().lower() if m_inv_email else ""
    if not att_email and not _BOOKING_SENDER_RE.search(sender_email):
        att_email = str(sender_email or "").strip().lower()
    if not att_email:
        for cand in _EMAIL_ADDR_RE.findall(body):
            c_low = cand.lower()
            if not _BOOKING_SENDER_RE.search(c_low):
                att_email = c_low
                break

    att_name = (
        sender_name
        if not _BOOKING_SENDER_RE.search(sender_email)
        else (att_email.split("@")[0].replace(".", " ").title() if att_email else "Calendar Guest")
    )
    clean_title = re.sub(
        r"^(invitation|updated invitation|canceled event|cancelled event|new event|re|fwd)\s*:\s*",
        "",
        subject.strip(),
        flags=re.I,
    )
    clean_title = clean_title.split("@")[0].strip()[:140] or "1-2-1 Business Discussion"

    start_dt, end_dt = _parse_human_date_and_time(combined, host_tz_name)
    if start_dt is None:
        ai_bk = await _ai_extract_booking_email(
            sender_email=sender_email,
            sender_name=sender_name,
            subject=subject,
            body=body,
            host_tz_name=host_tz_name,
        )
        if not ai_bk:
            return {"detected": False}
        if ai_bk.get("status") in _ALL_APPT_STATUSES:
            status = str(ai_bk["status"])
        if ai_bk.get("start_utc"):
            start_dt = _parse_iso_dt(ai_bk["start_utc"])
        if ai_bk.get("end_utc"):
            end_dt = _parse_iso_dt(ai_bk["end_utc"])
        att_email = str(ai_bk.get("attendee_email") or att_email).strip().lower()
        att_name = str(ai_bk.get("attendee_name") or att_name).strip()
        clean_title = str(ai_bk.get("title") or clean_title).strip()[:140]
        meet_url = str(ai_bk.get("meeting_url") or meet_url).strip()
        booking_ref = str(ai_bk.get("booking_ref") or booking_ref).strip().upper()

    existing_doc = None
    if booking_ref:
        existing_doc = store.appointments.find_one({"company_id": cid, "booking_ref": booking_ref})
    if not existing_doc and att_email:
        for row in store.appointments.find({"company_id": cid}):
            if str(row.get("attendee_email") or "").strip().lower() == att_email:
                existing_doc = row
                break

    if start_dt is None and existing_doc and existing_doc.get("start_utc"):
        start_dt = _parse_iso_dt(existing_doc["start_utc"])
    if start_dt is None:
        return {"detected": False}

    source_val = (
        "calendly"
        if "calendly.com" in sender_email.lower() or "calendly.com" in low_combined
        else ("google_calendar" if "google.com" in sender_email.lower() else "email_sync")
    )
    eff_client = CrmApiClient(crm_token=crm_token, company_id=cid) if crm_token else _bridge_client(cid, None)
    payload: dict[str, Any] = {
        "source": existing_doc.get("source") if existing_doc else source_val,
        "meeting_type": (existing_doc or {}).get("meeting_type") or "1-2-1",
        "title": (existing_doc or {}).get("title") or clean_title,
        "attendee_name": (existing_doc or {}).get("attendee_name") or att_name,
        "attendee_email": (existing_doc or {}).get("attendee_email") or att_email,
        "start_utc": start_dt.astimezone(UTC).isoformat(),
        "end_utc": end_dt.astimezone(UTC).isoformat() if end_dt else "",
        "meeting_url": meet_url or str((existing_doc or {}).get("meeting_url") or ""),
        "status": status,
        "note": f"Synced from email ({subject[:90]})",
    }
    if existing_doc:
        payload["appointment_id"] = existing_doc["appointment_id"]
    elif external_message_id:
        payload["external_event_id"] = f"em_{external_message_id[:120]}"

    appt = await create_or_update_appointment(company_id=cid, payload=payload, client=eff_client)
    return {
        "detected": True,
        "updated_existing": bool(existing_doc),
        "appointment_id": appt["appointment_id"],
        "booking_ref": appt["booking_ref"],
        "title": appt["title"],
        "status": appt["status"],
        "host_display_time": appt["host_display_time"],
        "meeting_url": appt.get("meeting_url") or "",
        "source": appt.get("source") or source_val,
    }


def _parse_money_float(raw: Any) -> float:
    cleaned = re.sub(r"[^0-9.]", "", str(raw or ""))
    try:
        return float(cleaned) if cleaned else 0.0
    except ValueError:
        return 0.0


async def recommend_leads_for_booking(
    *,
    company_id: int,
    client: CrmApiClient | None,
    q: str = "",
    filter_by: str = "all",
    page: int = 1,
    page_size: int = 8,
) -> dict[str, Any]:
    """Rank CRM leads with AI meeting urgency scoring, search, filtering, and pagination."""
    cid = int(company_id or 0)
    page_num = max(1, int(page or 1))
    per_page = max(4, min(25, int(page_size or 8)))
    query_txt = str(q or "").strip()
    filt = str(filter_by or "all").strip().lower()

    if client is None:
        return {
            "items": [],
            "total": 0,
            "all_contactable": 0,
            "important_count": 0,
            "ready_count": 0,
            "whatsapp_count": 0,
            "email_count": 0,
            "page": page_num,
            "page_size": per_page,
            "total_pages": 1,
        }

    leads_res, quotes_res, tasks_res = await asyncio.gather(
        client.list_leads(limit=250, query=query_txt),
        client.list_quotations(limit=120),
        client.list_tasks(limit=120),
        return_exceptions=True,
    )
    leads = [] if isinstance(leads_res, Exception) else _extract_list(leads_res, "items", "leads")
    quotes = [] if isinstance(quotes_res, Exception) else _extract_list(quotes_res, "items", "quotations")
    tasks = [] if isinstance(tasks_res, Exception) else _extract_list(tasks_res, "items", "tasks")

    now_utc = _utc_now()
    booked_lead_ids: set[int] = set()
    booked_emails: set[str] = set()
    booked_phones: set[str] = set()
    for ap in store.appointments.find({"company_id": cid}):
        if str(ap.get("status") or "").lower() not in _ACTIVE_STATUSES:
            continue
        ap_dt = _parse_iso_dt(ap.get("start_utc"))
        if ap_dt and ap_dt < (now_utc - timedelta(hours=2)):
            continue
        if ap.get("lead_id"):
            booked_lead_ids.add(int(ap["lead_id"]))
        if ap.get("attendee_email"):
            booked_emails.add(str(ap["attendee_email"]).strip().lower())
        p_norm = _norm_phone(str(ap.get("attendee_phone") or ""))
        if p_norm:
            booked_phones.add(p_norm)

    open_quote_leads: set[int] = set()
    for qt in quotes:
        st = str(qt.get("status") or "").strip().lower()
        if st in {"won", "accepted", "rejected", "cancelled", "expired", "converted"}:
            continue
        if qt.get("lead_id"):
            open_quote_leads.add(int(qt["lead_id"]))

    open_task_leads: set[int] = set()
    for tk in tasks:
        st = str(tk.get("status") or "").strip().lower()
        if st in {"done", "completed", "closed", "cancelled"}:
            continue
        if str(tk.get("entity_type") or "").lower() == "lead" and tk.get("entity_id"):
            open_task_leads.add(int(tk["entity_id"]))

    scored_rows: list[dict[str, Any]] = []
    q_low = query_txt.lower()
    for ld in leads:
        if not isinstance(ld, dict) or not ld.get("id"):
            continue
        lid = int(ld["id"])
        phone = str(ld.get("mobile") or ld.get("phone") or "").strip()
        email = str(ld.get("email") or "").strip()
        if not phone and not email:
            continue

        name = str(ld.get("name") or f"Lead #{lid}").strip()
        company = str(ld.get("company") or "").strip()
        lead_code = str(ld.get("lead_code") or f"LD-{lid:04d}").strip()
        status = str(ld.get("status") or "New Lead").strip()
        st_low = status.lower()
        ai_tier = str(ld.get("ai_tier") or "").strip()
        ai_score = int(ld.get("ai_score") or 0)
        lead_val = _parse_money_float(ld.get("lead_value"))

        has_open_quote = lid in open_quote_leads or "quot" in st_low or "proposal" in st_low
        has_open_task = lid in open_task_leads
        already_booked = (
            lid in booked_lead_ids
            or (bool(email) and email.lower() in booked_emails)
            or (bool(phone) and _norm_phone(phone) in booked_phones)
        )
        is_closed = any(k in st_low for k in ("converted", "won", "lost", "closed", "disqualified"))

        score = 15
        reasons: list[str] = []
        if has_open_quote:
            score += 34
            reasons.append("Open quotation awaiting 1-2-1 closure")
        if ai_tier.lower() == "hot" or ai_score >= 75:
            score += 28
            reasons.append(f"Hot AI priority (score {ai_score or 85})")
        elif ai_tier.lower() == "warm" or ai_score >= 55:
            score += 14
            reasons.append("Warm lead momentum")
        if any(k in st_low for k in ("interested", "negotiation", "hot", "meeting", "follow", "qualified")):
            score += 24
            reasons.append(f"Stage '{status}' needs personal 1-2-1")
        if has_open_task:
            score += 18
            reasons.append("Pending follow-up task due")
        if lead_val >= 50000:
            score += 14
            reasons.append(f"High deal value ({int(lead_val):,})")
        if phone and email:
            score += 6
        if already_booked:
            score -= 22
            reasons.append("1-2-1 already scheduled")
        if is_closed:
            score = 5
            reasons = [f"Stage is {status}"]

        if not reasons:
            reasons.append("Good fit for intro 1-2-1 discovery call")

        if is_closed:
            rec_tier = "standard"
            rec_label = "Closed"
            rank_group = 3
        elif already_booked:
            rec_tier = "booked"
            rec_label = "Booked"
            rank_group = 2
        elif score >= 45:
            rec_tier = "important"
            rec_label = "Important"
            rank_group = 0
        elif score >= 28:
            rec_tier = "ready"
            rec_label = "Ready for 1-2-1"
            rank_group = 1
        else:
            rec_tier = "standard"
            rec_label = "Standard"
            rank_group = 2

        row_obj = {
            "id": lid,
            "lead_code": lead_code,
            "name": name,
            "company": company,
            "email": email,
            "mobile": phone,
            "status": status,
            "lead_value": ld.get("lead_value") or "",
            "ai_score": ai_score,
            "ai_tier": ai_tier,
            "recommendation_tier": rec_tier,
            "recommendation_label": rec_label,
            "priority_score": max(0, min(100, score)),
            "ai_reason": " · ".join(reasons[:2]),
            "has_email": bool(email),
            "has_whatsapp": bool(_norm_phone(phone)),
            "has_upcoming_meeting": already_booked,
            "_rank_group": rank_group,
        }

        if q_low:
            hay = f"{lead_code} {name} {company} {email} {phone} {status} {row_obj['ai_reason']}".lower()
            if q_low not in hay:
                continue
        scored_rows.append(row_obj)

    scored_rows.sort(key=lambda r: (r["_rank_group"], -r["priority_score"], -r["id"]))

    important_count = sum(1 for r in scored_rows if r["recommendation_tier"] == "important")
    ready_count = sum(1 for r in scored_rows if r["recommendation_tier"] in {"important", "ready"})
    whatsapp_count = sum(1 for r in scored_rows if r["has_whatsapp"])
    email_count = sum(1 for r in scored_rows if r["has_email"])
    all_contactable = len(scored_rows)

    if filt == "important":
        filtered = [r for r in scored_rows if r["recommendation_tier"] == "important"]
    elif filt == "ready":
        filtered = [r for r in scored_rows if r["recommendation_tier"] in {"important", "ready"}]
    elif filt == "unbooked":
        filtered = [r for r in scored_rows if not r["has_upcoming_meeting"]]
    elif filt == "whatsapp":
        filtered = [r for r in scored_rows if r["has_whatsapp"]]
    elif filt == "email":
        filtered = [r for r in scored_rows if r["has_email"]]
    else:
        filtered = scored_rows

    total = len(filtered)
    total_pages = max(1, (total + per_page - 1) // per_page)
    safe_page = min(page_num, total_pages)
    start_idx = (safe_page - 1) * per_page
    page_items = filtered[start_idx : start_idx + per_page]
    for it in page_items:
        it.pop("_rank_group", None)

    return {
        "items": page_items,
        "total": total,
        "all_contactable": all_contactable,
        "important_count": important_count,
        "ready_count": ready_count,
        "whatsapp_count": whatsapp_count,
        "email_count": email_count,
        "page": safe_page,
        "page_size": per_page,
        "total_pages": total_pages,
    }


_MEETING_INTENT_RE = re.compile(
    r"\b("
    r"schedule\s+(?:a\s+|an\s+|the\s+|our\s+)?(?:quick\s+)?(?:call|meeting|demo|video\s*call|zoom|google\s*meet|1-2-1|appointment|session)|"
    r"book\s+(?:a\s+|an\s+|the\s+|our\s+)?(?:call|meeting|demo|slot|appointment|1-2-1|session)|"
    r"set\s*up\s+(?:a\s+|an\s+)?(?:call|meeting|demo|1-2-1|zoom|meet)|"
    r"arrange\s+(?:a\s+|an\s+)?(?:call|meeting|demo|1-2-1)|"
    r"(?:can|could|shall|let'?s)\s+(?:we\s+)?(?:connect|meet|hop\s+on\s+a\s+call|get\s+on\s+a\s+call|have\s+a\s+(?:quick\s+)?call|talk\s+on\s+(?:call|zoom|meet))|"
    r"(?:are\s+you|when\s+are\s+you)\s+(?:free|available)\s+(?:for\s+a\s+(?:call|meeting|demo|chat|1-2-1)|to\s+(?:connect|meet|talk|discuss))|"
    r"(?:send|share)\s+(?:me\s+|us\s+)?(?:your\s+)?(?:booking\s*link|calendar\s*link|calendly|available\s+slots?|meet\s+link|invite)|"
    r"(?:need|want|like)\s+(?:a\s+|an\s+)?(?:product\s+)?(?:demo|walkthrough|1-2-1|discovery\s+call)|"
    r"(?:meeting|call|demo|appointment)\s*(?:rakh\w*|kar\w*|schedule|fix|chahiye|chahie)|"
    r"(?:baat\s+kar|call\s+kar\w*|kab\s+baat\s+kar|slot\s+(?:bhej|share|de)|1-2-1\s+(?:kar|meeting|call))"
    r")\b",
    re.I,
)
_JOB_ALERT_OR_UNSUB_RE = re.compile(
    r"(unsubscribe\s+from\s+this\s+alert|alert\s+preferences|ready\s+to\s+interview|open\s+to\s+offers|"
    r"view\s+job|actively\s+hiring|daily_subscription_digest|team@hi\.wellfound\.com|wellfound\.com/jobs|"
    r"naukri\.com|indeed\.com|glassdoor\.com|internshala\.com)",
    re.I,
)


def detect_meeting_request_signal(subject: str, body: str, sender_email: str = "") -> dict[str, Any]:
    """Detect if a genuine inbound message is asking to schedule a meeting/demo/1-2-1."""
    subj = str(subject or "").strip()
    txt = str(body or "").strip()
    combined = f"{subj}\n{txt}"
    if _JOB_ALERT_OR_UNSUB_RE.search(f"{sender_email}\n{combined}"):
        return {"wants_meeting": False}
    m = _MEETING_INTENT_RE.search(combined)
    if not m:
        return {"wants_meeting": False}

    low = combined.lower()
    if any(k in low for k in ("demo", "walkthrough", "presentation")):
        m_type = "demo"
        title = "Product Demo & Discussion"
    elif any(k in low for k in ("quote", "quotation", "pricing", "proposal", "budget", "pi ", "commercial")):
        m_type = "quotation_review"
        title = "Quotation & Commercial Review"
    elif any(k in low for k in ("follow up", "follow-up", "update")):
        m_type = "follow_up"
        title = "Follow-Up Call"
    else:
        m_type = "1-2-1"
        title = "1-2-1 Business Discussion"

    matched_phrase = m.group(0).strip()
    return {
        "wants_meeting": True,
        "meeting_type": m_type,
        "suggested_title": title,
        "reason": f"Customer asked to schedule ({matched_phrase})",
        "matched_phrase": matched_phrase,
    }


async def prepare_inbox_meeting_suggestion(
    *,
    company_id: int,
    organization_name: str = "",
    base_url: str = "",
    sender_name: str = "",
    sender_email: str = "",
    sender_phone: str = "",
    sender_company: str = "",
    lead_id: Any = None,
    subject: str = "",
    body: str = "",
    client: CrmApiClient | None = None,
) -> dict[str, Any] | None:
    """When an email/chat asks for a meeting, pick best open slot & mint a pre-filled booking URL."""
    signal = detect_meeting_request_signal(subject, body, sender_email=sender_email)
    if not signal.get("wants_meeting"):
        return None

    cid = int(company_id or 0)
    cfg = get_booking_settings(cid, organization_name=organization_name)
    safe_cfg = public_safe_settings(cfg, base_url=base_url)
    booking_url = str(safe_cfg.get("active_booking_url") or safe_cfg.get("booking_url") or "").strip()

    if cid > 0 and (sender_name or sender_email or sender_phone):
        try:
            tok = create_booking_invite_token(
                company_id=cid,
                lead_id=int(lead_id) if lead_id else None,
                attendee_name=sender_name,
                attendee_phone=sender_phone,
                attendee_email=sender_email,
                attendee_company=sender_company,
                meeting_type=str(signal.get("meeting_type") or "1-2-1"),
            )
            if tok and booking_url and "?" not in booking_url:
                booking_url = f"{booking_url}?inv={tok}"
        except Exception as exc:
            _LOG.debug("Booking invite token creation skipped for inbox item: %s", exc)

    rec_slot: dict[str, Any] | None = None
    if cid > 0:
        try:
            picks_res = await get_ai_best_slot_picks(company_id=cid, days_ahead=5, limit=1, client=client)
            picks = list(picks_res.get("picks") or [])
            if picks:
                p = picks[0]
                rec_slot = {
                    "date_iso": str(p.get("date_iso") or ""),
                    "date_label": str(p.get("date_label") or ""),
                    "label": str(p.get("label") or ""),
                    "start_utc": str(p.get("start_utc") or ""),
                    "end_utc": str(p.get("end_utc") or ""),
                    "duration_mins": int(p.get("duration_mins") or cfg.get("default_duration_mins") or 30),
                    "ai_reason": str(p.get("ai_reason") or "Calm open calendar slot"),
                }
        except Exception as exc:
            _LOG.debug("Best slot recommendation skipped for inbox item: %s", exc)

    return {
        "wants_meeting": True,
        "meeting_type": str(signal.get("meeting_type") or "1-2-1"),
        "suggested_title": str(signal.get("suggested_title") or "1-2-1 Business Discussion"),
        "reason": str(signal.get("reason") or "Customer asked for a meeting"),
        "booking_url": booking_url,
        "recommended_slot": rec_slot,
        "booked": False,
        "booked_ref": "",
        "booked_appointment_id": "",
        "booked_meeting_url": "",
        "booked_display_time": "",
    }


def _relative_when_phrase(
    start_dt: datetime | None,
    host_tz: Any,
    *,
    now_override: datetime | None = None,
    offset_mins: int = 0,
) -> str:
    """Describe how soon the booked meeting is (today, tomorrow, in 1 hour, in 15 mins, or upcoming)."""
    if offset_mins >= 1200:
        return "scheduled in ~24 hours"
    if offset_mins == 60:
        return "starting in 1 hour"
    if 0 < offset_mins < 60:
        return f"starting in {offset_mins} minutes"
    if offset_mins > 60:
        hrs = round(offset_mins / 60)
        return f"coming up in ~{hrs} hours"
    if start_dt is None:
        return "upcoming"
    now_utc = now_override or _utc_now()
    now_local = now_utc.astimezone(host_tz)
    target_local = start_dt.astimezone(host_tz)
    delta_secs = (start_dt - now_utc).total_seconds()
    if 0 < delta_secs <= 90 * 60:
        mins = max(5, int(round(delta_secs / 60)))
        return f"starting in about {mins} minutes"
    if 0 < delta_secs <= 12 * 3600 and target_local.date() == now_local.date():
        return "coming up later today"
    if target_local.date() == (now_local.date() + timedelta(days=1)):
        return "scheduled for tomorrow"
    if target_local.date() == now_local.date():
        return "today"
    return "upcoming"


async def generate_ai_appointment_reminder(
    *,
    appt: dict[str, Any],
    channel: str = "whatsapp",
    organization_name: str = "Our Team",
    sender_name: str = "",
    rebook_url: str = "",
    offset_mins: int = 0,
    tone: str = "warm_professional",
    include_meet_link: bool = True,
    dual_timezone: bool = True,
    use_ai: bool = True,
    now_override: datetime | None = None,
) -> dict[str, str]:
    """Generate a personalized AI meeting reminder (WhatsApp or Email) for a booked appointment."""
    ch = "email" if str(channel or "").strip().lower() in {"email", "gmail"} else "whatsapp"
    guest_name = str(appt.get("attendee_name") or "there").strip()
    first_name = (guest_name.split() or ["there"])[0]
    company = str(appt.get("attendee_company") or "").strip()
    title = str(appt.get("title") or "1-2-1 Business Discussion").strip()
    booking_ref = str(appt.get("booking_ref") or "").strip()
    meet_url = str(appt.get("meeting_url") or "").strip() if include_meet_link else ""
    note_txt = str(appt.get("note") or "").strip()
    dur = int(appt.get("duration_minutes") or 30)

    host_tz_name = _canonical_tz_name(str(appt.get("host_timezone") or "Asia/Kolkata"))
    att_tz_name = _canonical_tz_name(str(appt.get("attendee_timezone") or host_tz_name), default=host_tz_name)
    start_dt = _parse_iso_dt(appt.get("start_utc"))
    host_tz = _resolve_tz(host_tz_name)
    when_hint = _relative_when_phrase(start_dt, host_tz, now_override=now_override, offset_mins=offset_mins)

    host_disp, att_disp, time_summary, _ = _format_dual_timezone_summary(
        str(appt.get("start_utc") or ""),
        host_tz_name,
        att_tz_name,
        dual_timezone=dual_timezone,
    )

    org_clean = str(organization_name or "Our Team").strip()
    sig_name = str(sender_name or org_clean).strip()
    timing_tag = f"[{_format_offset_label(offset_mins)}] " if offset_mins > 0 else ""
    subject_line = f"{timing_tag}Reminder: {title} on {att_disp or host_disp} ({booking_ref}) — {org_clean}".strip()[
        :180
    ]

    meet_block = f"\nJoin Google Meet: {meet_url}" if meet_url else ""
    agenda_block = f"\nTopic: {note_txt[:140]}" if note_txt and "Direct 1-2-1" not in note_txt else ""
    rebook_block = f"\nNeed to adjust? Pick another slot: {rebook_url}" if rebook_url else ""

    if tone == "friendly_hinglish":
        fallback_body = (
            f"Hi {first_name} ji, {org_clean} ki taraf se quick reminder — hamari {when_hint} "
            f'{dur}-min meeting "{title}" ({booking_ref}) scheduled hai!\n'
            f"Time: {time_summary}"
            f"{meet_block}"
            f"{agenda_block}\n"
            f"Milte hain session me!"
            f"{rebook_block}"
        ).strip()
    elif ch == "email":
        fallback_body = (
            f"Hi {first_name},\n\n"
            f"This is a friendly reminder for our {when_hint} {dur}-minute session: "
            f'"{title}" ({booking_ref}).\n\n'
            f"Date & Time: {time_summary}"
            f"{meet_block}"
            f"{agenda_block}\n\n"
            f"Please let us know if you need any details before we connect."
            f"{rebook_block}\n\n"
            f"Best regards,\n{sig_name}\n{org_clean}"
        ).strip()
    else:
        fallback_body = (
            f"Hi {first_name}, quick reminder from {org_clean} about our {when_hint} "
            f'{dur}-min session "{title}" ({booking_ref})!\n'
            f"When: {time_summary}"
            f"{meet_block}"
            f"{agenda_block}\n"
            f"Looking forward to speaking with you!"
            f"{rebook_block}"
        ).strip()

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not use_ai or AsyncOpenAI is None or not api_key:
        return {"subject": subject_line, "body": fallback_body, "source": "local"}

    tone_desc = (
        "friendly Indian-English / Hinglish conversational style"
        if tone == "friendly_hinglish"
        else (
            "crisp, executive, to-the-point style" if tone == "executive_brief" else "warm, polite professional style"
        )
    )
    prompt = (
        f"Write a natural, human-sounding {ch.upper()} appointment reminder in a {tone_desc} from {sig_name} ({org_clean}).\n"
        "STRICT RULES:\n"
        "1. NEVER alter or invent the date/time, timezone, booking reference, or Google Meet URL.\n"
        "2. Preserve dual timezones verbatim if provided (`Your time ... / Our time ...`).\n"
        "3. If a Google Meet link is provided below, include the EXACT URL in the message body.\n"
        "4. For WhatsApp: keep it crisp, scannable, conversational (3-5 short lines).\n"
        "5. For Email: include both a clear `subject` line and a polite, structured email `body`.\n"
        "6. Return strict JSON with keys: `subject` (string), `body` (string).\n\n"
        f"Guest Name: {guest_name}\n"
        f"Guest Company: {company or 'N/A'}\n"
        f"Booking Ref: {booking_ref}\n"
        f"Meeting Title: {title}\n"
        f"Timing Context: {when_hint}\n"
        f"Exact Scheduled Time: {time_summary} ({dur} minutes)\n"
        f"Meet URL: {meet_url or 'Will share before call'}\n"
        f"Notes/Agenda: {note_txt or '1-2-1 Business Discussion'}\n"
        f"Optional Rebook URL: {rebook_url or 'N/A'}"
    )
    try:
        oai = AsyncOpenAI(api_key=api_key, timeout=12.0)
        resp = await oai.chat.completions.create(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": "You write accurate, polite B2B appointment reminders. Preserve all times and URLs verbatim.",
                },
                {"role": "user", "content": prompt},
            ],
            max_completion_tokens=280,
        )
        raw = (resp.choices[0].message.content or "").strip() if resp.choices else ""
        parsed = json.loads(raw)
        if not isinstance(parsed, dict) or not str(parsed.get("body") or "").strip():
            return {"subject": subject_line, "body": fallback_body, "source": "local"}
        ai_subj = str(parsed.get("subject") or subject_line).strip()[:180]
        if offset_mins <= 0 and not ai_subj.lower().startswith("reminder:"):
            cleaned_sub = re.sub(r"^(?:friendly|appointment)\s+reminder\s*:\s*", "", ai_subj, flags=re.IGNORECASE).strip()
            ai_subj = f"Reminder: {cleaned_sub or ai_subj}"[:180]
        ai_body = str(parsed["body"]).strip()[:1800]
        if meet_url and meet_url not in ai_body:
            ai_body = f"{ai_body}\nJoin Link: {meet_url}"
        if booking_ref and booking_ref not in ai_body:
            ai_body = f"{ai_body}\nRef: {booking_ref}"
        return {"subject": ai_subj, "body": ai_body, "source": "ai"}
    except Exception as exc:
        _LOG.debug("AI reminder generation fallback triggered: %s", exc)
        return {"subject": subject_line, "body": fallback_body, "source": "local"}


def record_appointment_reminder_sent(
    *,
    company_id: int,
    appointment_id: str,
    channel: str,
    offset_mins: int = 0,
    channels: list[str] | None = None,
    mode: str = "auto_ai",
    preview: str = "",
) -> dict[str, Any] | None:
    """Persist reminder delivery history, sent offsets, and counts cleanly."""
    cid = int(company_id or 0)
    aid = str(appointment_id or "").strip()
    if cid <= 0 or not aid or aid in {"booking", "booking_link"}:
        return None
    doc = store.appointments.find_one({"company_id": cid, "appointment_id": aid})
    if not doc:
        return None
    ch = "email" if str(channel or "").strip().lower() in {"email", "gmail"} else "whatsapp"
    chs = list(channels) if channels else [ch]
    now_dt = _utc_now()
    now_iso = now_dt.isoformat()
    host_tz_name = str(doc.get("host_timezone") or "Asia/Kolkata")
    _, sent_disp = _host_display_dt(now_iso, host_tz_name)

    hist = list(doc.get("reminder_history") or []) if isinstance(doc.get("reminder_history"), list) else []
    sent_offsets = [str(x) for x in (doc.get("reminder_sent_offsets") or [])]
    off_key = f"{int(offset_mins)}m" if offset_mins > 0 else "manual"
    if offset_mins > 0 and off_key not in sent_offsets:
        sent_offsets.append(off_key)

    hist.append(
        {
            "offset_mins": int(offset_mins),
            "offset_label": _format_offset_label(offset_mins) if offset_mins > 0 else "Reminder",
            "sent_at": now_iso,
            "sent_display_time": sent_disp or now_iso[:16],
            "channels": chs,
            "mode": mode,
            "preview": str(preview or "")[:180],
        }
    )
    next_cnt = max(int(doc.get("reminder_count") or 0) + 1, len(hist))
    patch: dict[str, Any] = {
        "reminder_count": next_cnt,
        "reminder_history": hist,
        "reminder_sent_offsets": sent_offsets,
        "last_reminder_sent_at": now_iso,
        "last_reminder_channel": "+".join(chs),
        "updated_at": now_iso,
    }
    if int(offset_mins) == 1440:
        patch["reminder_24h_sent"] = True
    if int(offset_mins) == 60:
        patch["reminder_1h_sent"] = True
    store.appointments.update_one({"company_id": cid, "appointment_id": aid}, {"$set": patch})
    return {**doc, **patch}


def select_due_reminder_offset(
    doc: dict[str, Any],
    *,
    offsets: list[int],
    now_utc: datetime,
) -> tuple[int | None, list[int]]:
    """Determine which scheduled reminder offset (if any) should fire right now, plus stale offsets to skip."""
    if str(doc.get("status") or "confirmed").lower() not in _ACTIVE_STATUSES:
        return None, []
    start_dt = _parse_iso_dt(doc.get("start_utc"))
    if not start_dt or start_dt <= now_utc:
        return None, []

    mins_until = (start_dt - now_utc).total_seconds() / 60.0
    if mins_until <= 0:
        return None, []

    sent_keys = {str(x) for x in (doc.get("reminder_sent_offsets") or [])}
    if doc.get("reminder_24h_sent"):
        sent_keys.add("1440m")
    if doc.get("reminder_1h_sent"):
        sent_keys.add("60m")

    created_dt = _parse_iso_dt(doc.get("rescheduled_at")) or _parse_iso_dt(doc.get("created_at"))
    lead_at_creation = ((start_dt - created_dt).total_seconds() / 60.0) if created_dt else None

    due_candidates: list[int] = []
    stale_to_mark: list[int] = []
    for off in sorted({int(x) for x in offsets if int(x) >= 5}, reverse=True):
        key = f"{off}m"
        if key in sent_keys or str(off) in sent_keys:
            continue
        # If appointment was booked AFTER this reminder offset had already passed, mark stale & skip
        if lead_at_creation is not None and lead_at_creation < max(10, off - 10):
            stale_to_mark.append(off)
            continue
        # Offset becomes due once remaining time <= off (with 2m scheduler lookahead)
        if mins_until <= off + 2:
            due_candidates.append(off)

    if not due_candidates:
        return None, stale_to_mark

    # Fire only the closest upcoming due offset; older missed due offsets become stale to avoid burst spam
    chosen = min(due_candidates)
    for o in due_candidates:
        if o != chosen:
            stale_to_mark.append(o)
    return chosen, stale_to_mark


async def _dispatch_single_auto_reminder(
    eff_client: CrmApiClient,
    *,
    appt_doc: dict[str, Any],
    due_offset: int,
    ch_name: str,
    recipient_val: str,
    sub: str,
    body_txt: str,
) -> bool:
    appr = await eff_client.create_approval(
        {
            "case_id": f"auto_rem_{appt_doc['appointment_id']}",
            "run_id": f"rem_{appt_doc['appointment_id']}_{due_offset}m",
            "step_id": f"rem_{due_offset}m_{ch_name}",
            "action": f"send_{ch_name}_meeting_reminder",
            "title": f"Auto {_format_offset_label(due_offset)} {ch_name.title()} reminder to {appt_doc.get('attendee_name')}",
            "payload": {
                "channel": ch_name,
                "recipient": recipient_val,
                "body": body_txt,
                "lead_id": appt_doc.get("lead_id"),
            },
            "eligible_role": "Any_Member",
            "diff": {"channel": ch_name, "to": recipient_val, "message": body_txt},
        }
    )
    appr_id = str(((appr.get("data") or {}).get("approval_id")) or "").strip()
    if not appr_id:
        return False
    await eff_client.decide_approval(
        appr_id,
        decision="approved",
        reason=f"24x7 Online Meet Reminder Engine ({_format_offset_label(due_offset)})",
    )
    rem_ref = f"wesal_autorem_{ch_name}_{appt_doc['appointment_id']}_{due_offset}m"
    await eff_client.send_message(
        {
            "channel": ch_name,
            "recipient": recipient_val,
            "recipient_name": str(appt_doc.get("attendee_name") or "Customer"),
            "subject": sub,
            "body": body_txt,
            "lead_id": appt_doc.get("lead_id"),
            "approval_id": appr_id,
            "external_ref": rem_ref,
            "attempt_key": rem_ref,
        }
    )
    return True


async def run_appointment_reminder_sweep_for_company(
    *,
    company_id: int,
    crm_token: str | None = None,
    client: CrmApiClient | None = None,
    organization_name: str = "",
    sender_name: str = "",
    emergency_stop: bool = False,
    now_override: datetime | None = None,
    log_fn: Callable[[str, str, str], None] | None = None,
) -> dict[str, Any]:
    """Check one company's upcoming appointments and automatically dispatch due AI WhatsApp + Email reminders."""
    cid = int(company_id or 0)
    if cid <= 0:
        return {"checked": 0, "sent": 0, "skipped_reason": "invalid_company"}
    if emergency_stop:
        return {"checked": 0, "sent": 0, "skipped_reason": "emergency_stop"}

    cfg = get_booking_settings(cid, organization_name=organization_name)
    rem_cfg = _normalize_reminder_settings(cfg)
    now_utc = now_override or _utc_now()
    if not rem_cfg["reminders_enabled"]:
        return {"checked": 0, "sent": 0, "skipped_reason": "disabled"}

    enabled_channels = list(rem_cfg["reminder_channels"] or [])
    offsets = list(rem_cfg["reminder_offsets_mins"] or [])
    if not enabled_channels or not offsets:
        return {"checked": 0, "sent": 0, "skipped_reason": "no_channels_or_offsets"}

    eff_client = CrmApiClient(crm_token=crm_token, company_id=cid) if crm_token else _bridge_client(cid, client)
    if eff_client is None:
        return {"checked": 0, "sent": 0, "skipped_reason": "no_crm_session"}

    all_docs = list(store.appointments.find({"company_id": cid}))
    checked = 0
    sent_count = 0
    details: list[dict[str, Any]] = []
    ch_checked = False
    wa_ok = False
    em_ok = False
    safe_cfg = public_safe_settings(cfg)
    base_booking_url = str(safe_cfg.get("active_booking_url") or "")

    for doc in all_docs:
        due_offset, stale_offsets = select_due_reminder_offset(doc, offsets=offsets, now_utc=now_utc)
        if stale_offsets:
            prev_sent = [str(x) for x in (doc.get("reminder_sent_offsets") or [])]
            merged_sent = list(dict.fromkeys([*prev_sent, *[f"{o}m" for o in stale_offsets]]))
            store.appointments.update_one(
                {"company_id": cid, "appointment_id": doc["appointment_id"]},
                {"$set": {"reminder_sent_offsets": merged_sent}},
            )
            doc["reminder_sent_offsets"] = merged_sent

        if due_offset is None:
            continue
        checked += 1

        if not ch_checked:
            ch_checked = True
            try:
                ch_res = await eff_client.get_channel_status()
                ch_data = (ch_res.get("data") or {}) if isinstance(ch_res, dict) else {}
                wa_ok = bool((ch_data.get("whatsapp") or {}).get("connected"))
                em_ok = bool((ch_data.get("email") or {}).get("connected"))
            except (CrmClientError, Exception) as exc:
                _LOG.debug("24x7 reminder channel check failed for company %s: %s", cid, exc)
                break

        rebook_url = base_booking_url
        phone = str(doc.get("attendee_phone") or "").strip()
        email = str(doc.get("attendee_email") or "").strip()
        delivered_chs: list[str] = []
        last_preview = ""

        for ch_name in enabled_channels:
            if ch_name == "whatsapp":
                if not (wa_ok and len(re.sub(r"\D+", "", phone)) >= 7):
                    continue
                rec = phone
            else:
                if not (em_ok and _EMAIL_ADDR_RE.match(email)):
                    continue
                rec = email

            draft = await generate_ai_appointment_reminder(
                appt=doc,
                channel=ch_name,
                organization_name=organization_name or str(cfg.get("organization_name") or "Our Team"),
                sender_name=sender_name,
                rebook_url=rebook_url,
                offset_mins=due_offset,
                tone=rem_cfg["reminder_tone"],
                include_meet_link=rem_cfg["reminder_include_meet_link"],
                dual_timezone=rem_cfg["reminder_dual_timezone"],
                use_ai=rem_cfg["reminder_ai_enabled"],
                now_override=now_utc,
            )
            try:
                ok_sent = await _dispatch_single_auto_reminder(
                    eff_client,
                    appt_doc=doc,
                    due_offset=due_offset,
                    ch_name=ch_name,
                    recipient_val=rec,
                    sub=draft["subject"],
                    body_txt=draft["body"],
                )
                if ok_sent:
                    delivered_chs.append(ch_name)
                    last_preview = draft["body"][:160]
            except (CrmClientError, Exception) as exc:
                _LOG.debug(
                    "Auto %s reminder failed for appt %s (%sm): %s",
                    ch_name,
                    doc.get("booking_ref"),
                    due_offset,
                    exc,
                )

        if delivered_chs:
            record_appointment_reminder_sent(
                company_id=cid,
                appointment_id=str(doc["appointment_id"]),
                channel=delivered_chs[0],
                offset_mins=due_offset,
                channels=delivered_chs,
                mode="auto_ai" if rem_cfg["reminder_ai_enabled"] else "auto_template",
                preview=last_preview,
            )
            sent_count += 1
            if doc.get("lead_id"):
                try:
                    off_lbl = _format_offset_label(due_offset)
                    ref_s = str(doc.get("booking_ref") or doc.get("appointment_id") or "")
                    ttl_s = str(doc.get("title") or "1-2-1 Business Discussion")
                    await _log_crm_lead_activity(
                        eff_client,
                        lead_id=int(doc["lead_id"]),
                        activity_type="meeting",
                        title=f"Auto {off_lbl} Reminder Sent ({ref_s}): {ttl_s}",
                        description=(
                            f"24x7 Meet Reminder delivered via {' + '.join(delivered_chs).title()} "
                            f"to {doc.get('attendee_name') or 'Customer'} · {last_preview}"
                        )[:450],
                        external_ref=f"wesal_autorem_act_{cid}_{doc['appointment_id']}_{due_offset}m",
                        idempotency_key=f"wesal_autorem_act_{cid}_{doc['appointment_id']}_{due_offset}m",
                    )
                except (CrmClientError, Exception) as exc:
                    _LOG.debug("CRM reminder activity log skipped for appt %s: %s", doc.get("booking_ref"), exc)
            details.append(
                {
                    "booking_ref": doc.get("booking_ref"),
                    "attendee_name": doc.get("attendee_name"),
                    "offset": _format_offset_label(due_offset),
                    "channels": delivered_chs,
                }
            )
            if callable(log_fn):
                try:
                    log_fn(
                        f"[auto-reminder:{_format_offset_label(due_offset)}] {doc.get('booking_ref')} -> {doc.get('attendee_name')} ({'+'.join(delivered_chs)})",
                        last_preview,
                        "appointment_reminder",
                    )
                except Exception as exc:
                    _LOG.debug("Reminder log callback skipped: %s", exc)

    note = f"Checked {checked} upcoming booking(s) · Sent {sent_count} auto-reminder(s)"
    store.booking_settings.update_one(
        {"company_id": cid},
        {"$set": {"last_reminder_sweep_at": now_utc.isoformat(), "last_reminder_sweep_note": note}},
        upsert=True,
    )
    return {"checked": checked, "sent": sent_count, "note": note, "details": details}
