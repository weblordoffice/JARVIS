"""Zero-Cost Minutes of Meeting (MoM) Engine: File/Audio/Text Capture, AI 5-Part Formatting & CRM Sync."""

from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import re
import uuid
import zipfile
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from defusedxml import ElementTree as DefusedET
from pypdf import PdfReader

try:
    from openai import AsyncOpenAI
except ImportError:  # pragma: no cover
    AsyncOpenAI = None  # type: ignore[assignment]

from app.connectors.crm_client import CrmApiClient, CrmClientError
from app.core.db import store
from app.services.appointments import (
    _canonical_tz_name,
    _format_dual_timezone_summary,
    _log_crm_lead_activity,
    _lookup_crm_lead,
)
from app.services.sla_monitor import get_sla_policy
from app.services.voice_engine import transcribe_voice_audio

_LOG = logging.getLogger(__name__)

MAX_MOM_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_TRANSCRIPT_CHARS = 30000

TEXT_EXTENSIONS = {".txt", ".md", ".csv", ".log", ".vtt", ".srt"}
DOC_EXTENSIONS = {".pdf", ".docx"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".webm", ".ogg", ".mp4", ".mpeg", ".mpga"}
ALL_SUPPORTED_EXTENSIONS = TEXT_EXTENSIONS | DOC_EXTENSIONS | AUDIO_EXTENSIONS

_VTT_TIMESTAMP_RE = re.compile(r"^\s*(?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3}\s*-->\s*(?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3}.*$")
_VTT_VOICE_TAG_RE = re.compile(r"<v\s+([^>]+)>", re.I)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_DATE_ISO_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
_DATE_DMY_RE = re.compile(
    r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s*(20\d{2})?\b",
    re.I,
)
_COMMERCIAL_SIGNAL_RE = re.compile(
    r"\b(quote|quotation|pricing|price|proposal|budget|order|po|purchase|invoice|pi|"
    r"demo|sample|trial|contract|requirement|follow[- ]?up|next\s+(?:week|call|meeting|date)|"
    r"interest(?:ed)?|bhej(?:na|enge)|rate|discount|deal|approve|confirm)\b",
    re.I,
)

_MONTH_NUM = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _decode_bytes_safe(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _clean_caption_transcript(raw_text: str) -> str:
    """Strip WebVTT/SRT cue indices and timestamps while preserving speaker dialogue turns."""
    out_lines: list[str] = []
    for line in str(raw_text or "").splitlines():
        s = line.strip()
        if not s:
            continue
        up = s.upper()
        if up.startswith("WEBVTT") or up.startswith("KIND:") or up.startswith("LANGUAGE:") or up == "NOTE":
            continue
        if s.isdigit():
            continue
        if _VTT_TIMESTAMP_RE.match(s):
            continue
        v_match = _VTT_VOICE_TAG_RE.search(s)
        if v_match:
            speaker = v_match.group(1).strip()
            spoken = _HTML_TAG_RE.sub("", _VTT_VOICE_TAG_RE.sub("", s)).strip()
            if spoken:
                out_lines.append(f"{speaker}: {spoken}")
            continue
        cleaned = _HTML_TAG_RE.sub("", s).strip()
        if cleaned:
            out_lines.append(cleaned)
    return "\n".join(out_lines)


def _extract_docx_text(raw: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        info = zf.getinfo("word/document.xml")
        if info.file_size > MAX_MOM_UPLOAD_BYTES:
            raise ValueError("Word document XML exceeds 10 MB uncompressed safety limit.")
        xml_bytes = zf.read("word/document.xml")
    root = DefusedET.fromstring(xml_bytes)
    paragraphs: list[str] = []
    for p in root.iter():
        if p.tag.endswith("}p"):
            chunks = [el.text for el in p.iter() if el.tag.endswith("}t") and el.text]
            joined = "".join(chunks).strip()
            if joined:
                paragraphs.append(joined)
    return "\n".join(paragraphs)


def _extract_pdf_text(raw: bytes) -> str:
    reader = PdfReader(io.BytesIO(raw))
    pages: list[str] = []
    for pg in reader.pages[:40]:
        txt = (pg.extract_text() or "").strip()
        if txt:
            pages.append(txt)
    return "\n\n".join(pages)


async def extract_transcript_from_upload(
    *,
    filename: str,
    content_bytes: bytes,
    content_type: str = "",
) -> dict[str, Any]:
    """Extract clean transcript text from .vtt/.srt/.txt/.md/.pdf/.docx or audio recordings."""
    if not content_bytes:
        raise ValueError("Uploaded file is empty. Please upload a valid transcript, document, or audio file.")
    if len(content_bytes) > MAX_MOM_UPLOAD_BYTES:
        raise ValueError("Uploaded file exceeds 10 MB limit. Please upload a smaller file.")

    ext = Path(str(filename or "notes.txt").strip()).suffix.lower()
    if ext not in ALL_SUPPORTED_EXTENSIONS:
        raise ValueError(
            "Unsupported file type. Upload .vtt, .srt, .txt, .md, .pdf, .docx, or audio (.mp3, .wav, .m4a, .webm)."
        )

    if ext in AUDIO_EXTENSIONS:
        res = await transcribe_voice_audio(
            audio_bytes=content_bytes,
            filename=filename or f"meeting{ext}",
            content_type=content_type or "audio/webm",
        )
        txt = str(res.get("text") or "").strip()[:MAX_TRANSCRIPT_CHARS]
        if not txt:
            raise ValueError("Could not extract speech from this audio file. Please paste notes manually.")
        return {"text": txt, "input_source": "audio_upload", "file_ext": ext}

    if ext == ".pdf":
        try:
            txt = _extract_pdf_text(content_bytes)
        except Exception as exc:
            raise ValueError("Could not read PDF text. If it is scanned image PDF, please paste the text.") from exc
    elif ext == ".docx":
        try:
            txt = _extract_docx_text(content_bytes)
        except Exception as exc:
            raise ValueError("Could not read Word (.docx) file. Please verify the file or paste notes.") from exc
    else:
        raw_text = _decode_bytes_safe(content_bytes)
        txt = _clean_caption_transcript(raw_text) if ext in {".vtt", ".srt"} else raw_text

    cleaned = re.sub(r"\r\n?", "\n", txt).strip()[:MAX_TRANSCRIPT_CHARS]
    if not cleaned:
        raise ValueError("No readable meeting text was found in this uploaded file.")
    return {"text": cleaned, "input_source": "file_upload", "file_ext": ext}


def _normalize_next_date(raw_date: str) -> tuple[str, str]:
    txt = str(raw_date or "").strip()
    if not txt:
        return "", ""
    m_iso = _DATE_ISO_RE.search(txt)
    if m_iso:
        iso = m_iso.group(1)
        try:
            dt = datetime.strptime(iso, "%Y-%m-%d").date()
            return iso, dt.strftime("%d %b %Y")
        except ValueError:
            return iso, txt[:80]
    m_dmy = _DATE_DMY_RE.search(txt)
    if m_dmy:
        day_i = int(m_dmy.group(1))
        mon_i = _MONTH_NUM.get(m_dmy.group(2).lower()[:3], 0)
        yr_i = int(m_dmy.group(3)) if m_dmy.group(3) else _utc_now().year
        if 1 <= day_i <= 31 and 1 <= mon_i <= 12:
            try:
                dt = datetime(yr_i, mon_i, day_i).date()
                if dt < (_utc_now().date() - timedelta(days=30)) and not m_dmy.group(3):
                    dt = datetime(yr_i + 1, mon_i, day_i).date()
                return dt.isoformat(), dt.strftime("%d %b %Y")
            except ValueError:
                pass
    return "", txt[:80]


def _normalize_action_items(raw_items: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    if isinstance(raw_items, str):
        raw_list = [ln.strip(" -*\t[]xX") for ln in raw_items.splitlines() if ln.strip()]
    elif isinstance(raw_items, list):
        raw_list = raw_items
    else:
        raw_list = []

    for entry in raw_list[:12]:
        if isinstance(entry, dict):
            raw_t = str(entry.get("task") or entry.get("title") or "").strip()
            parts = [p.strip() for p in raw_t.split("|")] if "|" in raw_t else [raw_t]
            task_txt = parts[0][:220]
            owner_txt = (
                str(entry.get("owner") or (parts[1] if len(parts) > 1 else "") or "Our Team").strip()[:60] or "Our Team"
            )
            if len(parts) > 1 and str(entry.get("owner") or "") in {"", "Our Team"}:
                owner_txt = parts[1][:60] or owner_txt
            due_raw = str(entry.get("due_date") or (parts[2] if len(parts) > 2 else "") or "").strip()
            due_iso, _ = _normalize_next_date(due_raw)
            crm_tid = entry.get("crm_task_id")
        else:
            raw_s = str(entry or "").strip()
            parts = [p.strip() for p in raw_s.split("|")] if "|" in raw_s else [raw_s]
            task_txt = parts[0][:220]
            owner_txt = parts[1][:60] if len(parts) > 1 and parts[1] else "Our Team"
            due_raw = parts[2] if len(parts) > 2 else ""
            due_iso, _ = _normalize_next_date(due_raw)
            crm_tid = None
        if not task_txt:
            continue
        items.append(
            {
                "task": task_txt,
                "owner": owner_txt,
                "due_date": due_iso or (due_raw[:32] if isinstance(entry, dict) else ""),
                "crm_task_id": int(crm_tid) if crm_tid else None,
            }
        )
    return items


def _heuristic_extract_mom(raw_text: str, *, customer_name: str, org_name: str) -> dict[str, Any]:
    """Deterministic fallback extractor supporting English & Hinglish rough notes."""
    lines = [ln.strip() for ln in re.sub(r"\r\n?", "\n", raw_text).splitlines() if ln.strip()]
    discussion_pts: list[str] = []
    give_pts: list[str] = []
    ask_pts: list[str] = []
    actions: list[dict[str, Any]] = []
    next_date_raw = ""

    section = "discussion"
    for ln in lines:
        low = ln.lower()
        if re.match(r"^(?:discussion|summary|key points|notes)\s*[:\-]", low):
            section = "discussion"
            val = ln.split(":", 1)[-1].strip() if ":" in ln else ""
            if val:
                discussion_pts.append(val)
            continue
        if re.match(
            r"^(?:give|what we offered|offered|shared|commitment|hamne kya (?:offer|commit)[^:\-]*)\s*[:\-]",
            low,
        ):
            section = "give"
            val = ln.split(":", 1)[-1].strip() if ":" in ln else ""
            if val:
                give_pts.append(val)
            continue
        if re.match(
            r"^(?:ask|client ask|requirements?|needs?|client ki demand[^:\-]*)\s*[:\-]",
            low,
        ):
            section = "ask"
            val = ln.split(":", 1)[-1].strip() if ":" in ln else ""
            if val:
                ask_pts.append(val)
            continue
        if re.match(r"^(?:action\s*items?|next\s*steps?|to[\s-]*do|tasks?)\s*[:\-]", low):
            section = "action"
            val = ln.split(":", 1)[-1].strip() if ":" in ln else ""
            if val:
                actions.append({"task": val.lstrip("-*• "), "owner": "Our Team", "due_date": ""})
            continue
        if re.match(
            r"^(?:next\s*(?:date|call|meeting|follow[- ]?up(?:\s+date)?)|agla\s*(?:call|meeting|follow[- ]?up))\s*[:\-]",
            low,
        ):
            next_date_raw = ln.split(":", 1)[-1].strip()
            section = "next_date"
            continue

        clean_ln = ln.lstrip("-*•[] ").strip()
        if section == "give" or re.search(r"\b(we will share|we offered|send quote|bhejenge|demo access)\b", low):
            give_pts.append(clean_ln)
        elif section == "ask" or re.search(
            r"\b(client asked|requested|wants|chahiye|referral ask|need[s]? quote)\b", low
        ):
            ask_pts.append(clean_ln)
        elif section == "action" or ln.startswith(("- [ ]", "* [ ]", "TODO", "Action:")):
            actions.append({"task": clean_ln, "owner": "Our Team", "due_date": ""})
        else:
            discussion_pts.append(clean_ln)

        if not next_date_raw and re.search(r"\b(next|follow[- ]?up|agla|milte)\b", low):
            if _DATE_ISO_RE.search(ln) or _DATE_DMY_RE.search(ln):
                next_date_raw = ln

    if not discussion_pts and lines:
        discussion_pts = lines[:4]
    if not give_pts:
        give_pts = [f"{org_name} walked through solution scope and commercial support options."]
    if not ask_pts:
        ask_pts = [f"{customer_name} to share confirmation / final feedback on proposed next steps."]
    if not actions:
        actions = [{"task": f"Share summary & follow up with {customer_name}", "owner": "Our Team", "due_date": ""}]

    iso_nd, lbl_nd = _normalize_next_date(next_date_raw)
    if not lbl_nd:
        iso_nd, lbl_nd = _normalize_next_date(raw_text)

    has_intent = bool(_COMMERCIAL_SIGNAL_RE.search(raw_text) or iso_nd or len(actions) >= 1)
    return {
        "discussion": "\n".join(f"• {p}" for p in discussion_pts[:6]),
        "give": "\n".join(f"• {p}" for p in give_pts[:4]),
        "ask": "\n".join(f"• {p}" for p in ask_pts[:4]),
        "action_items": _normalize_action_items(actions),
        "next_date": iso_nd,
        "next_date_label": lbl_nd or "To be confirmed mutually",
        "commercial_intent": {
            "should_convert_to_lead": has_intent,
            "suggested_stage": "Interested" if has_intent else "Meeting",
            "reason": (
                "Commercial discussion / follow-up commitments identified in meeting notes."
                if has_intent
                else "General relationship call noted."
            ),
        },
        "source": "deterministic",
    }


async def generate_structured_mom(
    *,
    raw_notes: str,
    title: str = "1-2-1 Business Discussion",
    customer_name: str = "Client",
    customer_company: str = "",
    organization_name: str = "Our Team",
    host_timezone: str = "Asia/Kolkata",
    attendee_timezone: str = "",
    start_utc: str = "",
) -> dict[str, Any]:
    """Format raw meeting transcript/notes into 5-part MoM (`Discussion / Give / Ask / Action Items / Next Date`)."""
    cleaned = str(raw_notes or "").strip()[:MAX_TRANSCRIPT_CHARS]
    if not cleaned:
        raise ValueError("Please paste meeting notes, record voice summary, or upload a transcript file first.")

    base = _heuristic_extract_mom(cleaned, customer_name=customer_name, org_name=organization_name)
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if AsyncOpenAI is not None and api_key:
        prompt = (
            "You are Wesal.ai's B2B Meeting Secretary. Extract clean structured Minutes of Meeting (MoM) "
            "from raw notes/transcripts (which may be English, Hinglish, or Indian business shorthand).\n"
            f"Organization: {organization_name}\n"
            f"Meeting Title: {title}\n"
            f"Client: {customer_name}" + (f" ({customer_company})" if customer_company else "") + "\n"
            "Return STRICT JSON with keys:\n"
            "- discussion: concise bullet string (`• ...`) summarizing main topics discussed\n"
            "- give: concise bullet string (`• ...`) of what our organization offered, committed, or shared\n"
            "- ask: concise bullet string (`• ...`) of what client requested OR our next/referral ask\n"
            "- action_items: array of up to 6 objects `{task, owner, due_date}` (due_date YYYY-MM-DD or '')\n"
            "- next_date: YYYY-MM-DD or '' if not explicitly agreed\n"
            "- next_date_label: friendly date/time string or 'To be confirmed mutually'\n"
            "- should_convert_to_lead: boolean (true if commercial requirement, quote, demo, or follow-up is clear)\n"
            "- suggested_stage: one of 'Meeting', 'Interested', 'Proposal'\n"
            "- intent_reason: 1 short sentence explaining commercial lead signal\n\n"
            f"Transcript / Notes:\n{cleaned[:14000]}"
        )
        try:
            oai = AsyncOpenAI(api_key=api_key, timeout=18.0)
            resp = await oai.chat.completions.create(
                model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                temperature=0.2,
                response_format={"type": "json_object"},
                messages=[{"role": "user", "content": prompt}],
            )
            raw_json = str(resp.choices[0].message.content or "").strip()
            parsed = json.loads(raw_json)
            if isinstance(parsed, dict) and parsed.get("discussion"):
                iso_nd, lbl_nd = _normalize_next_date(
                    str(parsed.get("next_date") or parsed.get("next_date_label") or "")
                )
                next_lbl = str(parsed.get("next_date_label") or lbl_nd or base["next_date_label"]).strip()[:100]
                stage = str(parsed.get("suggested_stage") or "Meeting").strip()
                if stage not in {"Meeting", "Interested", "Proposal"}:
                    stage = "Interested"
                base = {
                    "discussion": str(parsed.get("discussion") or base["discussion"]).strip()[:2000],
                    "give": str(parsed.get("give") or base["give"]).strip()[:1200],
                    "ask": str(parsed.get("ask") or base["ask"]).strip()[:1200],
                    "action_items": _normalize_action_items(parsed.get("action_items")) or base["action_items"],
                    "next_date": iso_nd,
                    "next_date_label": next_lbl,
                    "commercial_intent": {
                        "should_convert_to_lead": bool(parsed.get("should_convert_to_lead", True)),
                        "suggested_stage": stage,
                        "reason": str(parsed.get("intent_reason") or base["commercial_intent"]["reason"]).strip()[:220],
                    },
                    "source": "ai",
                }
        except Exception as exc:
            _LOG.debug("AI MoM structuring fell back cleanly: %s", exc)

    msgs = compose_mom_messages(
        title=title,
        customer_name=customer_name,
        organization_name=organization_name,
        discussion=base["discussion"],
        give=base["give"],
        ask=base["ask"],
        action_items=base["action_items"],
        next_date_label=base["next_date_label"],
        start_utc=start_utc,
        host_timezone=host_timezone,
        attendee_timezone=attendee_timezone,
    )
    return {**base, **msgs}


def compose_mom_messages(
    *,
    title: str,
    customer_name: str,
    organization_name: str,
    discussion: str,
    give: str,
    ask: str,
    action_items: list[dict[str, Any]],
    next_date_label: str,
    start_utc: str = "",
    host_timezone: str = "Asia/Kolkata",
    attendee_timezone: str = "",
) -> dict[str, str]:
    """Render clean WhatsApp and Email MoM drafts using exact 5 sections and dual timezone."""
    first = (str(customer_name or "there").strip().split() or ["there"])[0]
    time_line = ""
    if start_utc:
        _, _, dual_s, _ = _format_dual_timezone_summary(
            start_utc,
            _canonical_tz_name(host_timezone),
            _canonical_tz_name(attendee_timezone or host_timezone, default=host_timezone),
            dual_timezone=True,
        )
        time_line = f"\nHeld on: {dual_s}"

    act_lines = (
        "\n".join(
            f"- {it.get('task')} ({it.get('owner') or 'Team'}"
            + (f" · Due {it.get('due_date')}" if it.get("due_date") else "")
            + ")"
            for it in (action_items or [])
        )
        or "- Follow up on discussed next steps"
    )
    nd_lbl = str(next_date_label or "To be confirmed mutually").strip()

    wa_msg = (
        f"*Minutes of Meeting — {title}*{time_line}\n"
        f"Hi {first}, thank you for speaking with {organization_name}! Here is our quick recap:\n\n"
        f"*Discussion:*\n{discussion}\n\n"
        f"*Give (Our Commitments):*\n{give}\n\n"
        f"*Ask (Next Needs):*\n{ask}\n\n"
        f"*Action Items:*\n{act_lines}\n\n"
        f"*Next Date:* {nd_lbl}"
    ).strip()

    email_subj = f"Minutes of Meeting: {title} — {organization_name}"[:180]
    email_body = (
        f"Hi {first},\n\n"
        f'Thank you for your time during our session "{title}" with {organization_name}.'
        f"{time_line}\n\n"
        f"Here are the structured Minutes of Meeting:\n\n"
        f"1. Discussion:\n{discussion}\n\n"
        f"2. Give:\n{give}\n\n"
        f"3. Ask:\n{ask}\n\n"
        f"4. Action Items:\n{act_lines}\n\n"
        f"5. Next Date:\n{nd_lbl}\n\n"
        f"Please reply anytime if you'd like to adjust any item.\n"
        f"Warm regards,\n{organization_name}"
    ).strip()

    return {
        "whatsapp_message": wa_msg[:1950],
        "email_subject": email_subj,
        "email_body": email_body[:3800],
    }


def _compact_crm_mom_description(mom: dict[str, Any]) -> str:
    acts = "; ".join(it.get("task", "") for it in (mom.get("action_items") or [])[:4] if it.get("task"))
    return (
        f"Discussion: {mom.get('discussion', '')[:220]} | "
        f"Give: {mom.get('give', '')[:160]} | "
        f"Ask: {mom.get('ask', '')[:160]} | "
        f"Actions: {acts[:180] or 'None'} | "
        f"Next Date: {mom.get('next_date_label') or mom.get('next_date') or 'TBD'}"
    )[:940]


async def push_mom_action_items_to_crm(
    *,
    company_id: int,
    mom_id: str,
    client: CrmApiClient | None,
) -> dict[str, Any]:
    """Create idempotent CRM Tasks from extracted MoM action items when a CRM Lead is linked."""
    doc = store.meeting_minutes.find_one({"company_id": int(company_id), "mom_id": str(mom_id)})
    if not doc:
        raise ValueError("Minutes of Meeting record not found.")
    if client is None:
        raise ValueError("CRM workspace connection required to push tasks.")
    lead_id = doc.get("lead_id")
    if not lead_id:
        raise ValueError("Link or create a CRM Lead first before creating CRM Tasks.")

    items = list(doc.get("action_items") or [])
    created_count = 0
    for idx, it in enumerate(items):
        if it.get("crm_task_id"):
            continue
        task_txt = str(it.get("task") or "").strip()
        if not task_txt:
            continue
        payload: dict[str, Any] = {
            "title": task_txt[:180],
            "entity_type": "lead",
            "entity_id": int(lead_id),
            "priority": "high" if idx == 0 else "medium",
            "description": f"From MoM {doc.get('mom_ref') or mom_id} · Owner: {it.get('owner') or 'Team'}",
            "external_ref": f"wesal_mom_task_{mom_id}_{idx}",
        }
        if it.get("due_date"):
            payload["due_date"] = str(it["due_date"])[:10]
        try:
            res = await client.create_task(
                payload,
                idempotency_key=f"wesal_mom_task_{company_id}_{mom_id}_{idx}",
            )
            tdata = (res.get("data") or {}) if isinstance(res, dict) else {}
            tid = tdata.get("id") or res.get("id")
            if tid:
                it["crm_task_id"] = int(tid)
                created_count += 1
        except (CrmClientError, Exception) as exc:
            _LOG.debug("MoM action item push skipped for idx %s: %s", idx, exc)

    if created_count:
        store.meeting_minutes.update_one(
            {"company_id": int(company_id), "mom_id": str(mom_id)},
            {"$set": {"action_items": items, "tasks_synced_at": _utc_now().isoformat()}},
        )
        doc["action_items"] = items
    return {"created_count": created_count, "action_items": items}


async def sync_mom_to_crm(
    *,
    company_id: int,
    mom: dict[str, Any],
    client: CrmApiClient | None,
    auto_convert_lead: bool = True,
    force_create_lead: bool = False,
    push_tasks: bool = False,
) -> dict[str, Any]:
    """Ensure MoM links/converts CRM Lead and logs structured MoM activity (+ optional Tasks)."""
    if client is None:
        return mom

    cid = int(company_id)
    lead_id = mom.get("lead_id")
    lead_code = str(mom.get("lead_code") or "").strip()
    auto_created_lead = False
    att_email = str(mom.get("attendee_email") or "").strip()
    att_phone = str(mom.get("attendee_phone") or "").strip()
    att_name = str(mom.get("attendee_name") or "Meeting Contact").strip()

    if not lead_id and (att_email or att_phone):
        try:
            matched = await _lookup_crm_lead(client, email=att_email, phone=att_phone)
            if matched and matched.get("id"):
                lead_id = int(matched["id"])
                lead_code = str(matched.get("lead_code") or f"LD-{lead_id:04d}")
        except (CrmClientError, Exception) as exc:
            _LOG.debug("MoM lead lookup skipped: %s", exc)

    intent = mom.get("commercial_intent") if isinstance(mom.get("commercial_intent"), dict) else {}
    should_create = force_create_lead or (auto_convert_lead and bool(intent.get("should_convert_to_lead", False)))
    if not lead_id and should_create and (att_name or att_email or att_phone):
        try:
            created = await client.create_lead(
                {
                    "name": att_name,
                    "company": str(mom.get("attendee_company") or ""),
                    "email": att_email,
                    "mobile": att_phone,
                    "status": str(intent.get("suggested_stage") or "Meeting"),
                    "source": "Minutes of Meeting AI",
                    "notes": _compact_crm_mom_description(mom)[:450],
                },
                idempotency_key=f"wesal_mom_lead_{cid}_{mom['mom_id']}",
            )
            ld_obj = (created.get("data") or {}).get("lead") or created.get("data") or {}
            if isinstance(ld_obj, dict) and ld_obj.get("id"):
                lead_id = int(ld_obj["id"])
                lead_code = str(ld_obj.get("lead_code") or f"LD-{lead_id:04d}")
                auto_created_lead = True
        except (CrmClientError, Exception) as exc:
            _LOG.debug("MoM auto lead creation skipped: %s", exc)

    crm_activity_logged = bool(mom.get("crm_activity_logged"))
    if lead_id:
        mom["lead_id"] = int(lead_id)
        mom["lead_code"] = lead_code or f"LD-{int(lead_id):04d}"
        mom["auto_created_lead"] = auto_created_lead or bool(mom.get("auto_created_lead"))
        try:
            rev_sig = hashlib.sha256(
                f"{mom.get('discussion')}|{mom.get('give')}|{mom.get('ask')}|{mom.get('next_date')}".encode()
            ).hexdigest()[:8]
            ref_s = str(mom.get("booking_ref") or mom.get("mom_ref") or mom["mom_id"])
            ttl_s = str(mom.get("title") or "Meeting")
            ok = await _log_crm_lead_activity(
                client,
                lead_id=int(lead_id),
                activity_type="meeting",
                title=f"Minutes of Meeting ({ref_s}): {ttl_s}",
                description=_compact_crm_mom_description(mom),
                external_ref=f"wesal_mom_{mom['mom_id']}",
                idempotency_key=f"wesal_mom_act_{cid}_{mom['mom_id']}_{rev_sig}",
            )
            if ok:
                crm_activity_logged = True
        except (CrmClientError, Exception) as exc:
            _LOG.debug("MoM CRM activity log skipped: %s", exc)

    upd: dict[str, Any] = {
        "lead_id": mom.get("lead_id"),
        "lead_code": str(mom.get("lead_code") or ""),
        "auto_created_lead": bool(mom.get("auto_created_lead")),
        "crm_activity_logged": crm_activity_logged,
        "updated_at": _utc_now().isoformat(),
    }
    store.meeting_minutes.update_one({"company_id": cid, "mom_id": mom["mom_id"]}, {"$set": upd})
    mom.update(upd)

    if mom.get("appointment_id"):
        apt_upd: dict[str, Any] = {
            "mom_id": mom["mom_id"],
            "mom_status": str(mom.get("status") or "ready"),
            "mom_next_date": str(mom.get("next_date") or ""),
            "mom_updated_at": upd["updated_at"],
        }
        if mom.get("lead_id"):
            apt_upd["lead_id"] = int(mom["lead_id"])
            apt_upd["lead_code"] = str(mom.get("lead_code") or "")
        store.appointments.update_one(
            {"company_id": cid, "appointment_id": str(mom["appointment_id"])}, {"$set": apt_upd}
        )

    if push_tasks and mom.get("lead_id"):
        task_res = await push_mom_action_items_to_crm(company_id=cid, mom_id=mom["mom_id"], client=client)
        mom["action_items"] = task_res["action_items"]
    return mom


async def _emit_mom_progress(
    cb: Callable[[str, int, str], Awaitable[None]] | None,
    step: str,
    progress: int,
    label: str,
) -> None:
    if cb is not None:
        await cb(step, progress, label)


async def create_or_update_mom_from_input(
    *,
    company_id: int,
    organization_name: str,
    raw_notes: str = "",
    file_name: str = "",
    file_bytes: bytes | None = None,
    file_content_type: str = "",
    appointment_id: str = "",
    lead_id: int | None = None,
    title: str = "",
    attendee_name: str = "",
    attendee_company: str = "",
    attendee_phone: str = "",
    attendee_email: str = "",
    input_mode: str = "paste",
    auto_convert_lead: bool = True,
    force_create_lead: bool = False,
    push_tasks: bool = False,
    mark_completed: bool = True,
    client: CrmApiClient | None = None,
    progress_cb: Callable[[str, int, str], Awaitable[None]] | None = None,
) -> dict[str, Any]:
    """Run complete zero-cost MoM pipeline: extract -> format -> store -> update appointment & CRM Lead."""
    cid = int(company_id or 0)
    await _emit_mom_progress(progress_cb, "extract", 18, "Reading notes and preparing transcript...")
    appt_doc = (
        store.appointments.find_one({"company_id": cid, "appointment_id": appointment_id.strip()})
        if appointment_id.strip()
        else None
    )

    eff_notes = str(raw_notes or "").strip()
    eff_source = input_mode or "paste"
    if file_bytes:
        await _emit_mom_progress(
            progress_cb,
            "extract",
            30,
            f"Extracting meeting content from {file_name or 'uploaded file'}...",
        )
        extracted = await extract_transcript_from_upload(
            filename=file_name or "transcript.txt",
            content_bytes=file_bytes,
            content_type=file_content_type,
        )
        eff_notes = (f"{extracted['text']}\n\n{eff_notes}".strip() if eff_notes else extracted["text"])[
            :MAX_TRANSCRIPT_CHARS
        ]
        eff_source = extracted["input_source"]

    if not eff_notes:
        raise ValueError("Please upload a meeting transcript/audio file or paste/record your notes first.")

    sla = get_sla_policy(cid)
    host_tz = _canonical_tz_name(str((appt_doc or {}).get("host_timezone") or sla.get("timezone") or "Asia/Kolkata"))
    att_tz = _canonical_tz_name(str((appt_doc or {}).get("attendee_timezone") or host_tz), default=host_tz)

    eff_title = str(title or (appt_doc or {}).get("title") or "1-2-1 Business Discussion").strip()
    eff_name = str(attendee_name or (appt_doc or {}).get("attendee_name") or "Client").strip()
    eff_company = str(attendee_company or (appt_doc or {}).get("attendee_company") or "").strip()
    eff_phone = str(attendee_phone or (appt_doc or {}).get("attendee_phone") or "").strip()
    eff_email = str(attendee_email or (appt_doc or {}).get("attendee_email") or "").strip()
    eff_lead_id = lead_id if lead_id else (appt_doc or {}).get("lead_id")
    eff_lead_code = str((appt_doc or {}).get("lead_code") or "").strip()

    if eff_lead_id and client is not None and not (eff_name and eff_name != "Client"):
        try:
            ld = await _lookup_crm_lead(client, lead_id=eff_lead_id)
            if ld:
                eff_name = str(ld.get("name") or eff_name)
                eff_company = str(ld.get("company") or eff_company)
                eff_phone = str(ld.get("mobile") or ld.get("phone") or eff_phone)
                eff_email = str(ld.get("email") or eff_email)
                eff_lead_code = str(ld.get("lead_code") or f"LD-{int(eff_lead_id):04d}")
        except (CrmClientError, Exception) as exc:
            _LOG.debug("MoM pre-fill lead lookup skipped: %s", exc)

    await _emit_mom_progress(
        progress_cb,
        "format",
        54,
        "AI formatting Discussion, Give, Ask, Action Items & Next Date...",
    )
    formatted = await generate_structured_mom(
        raw_notes=eff_notes,
        title=eff_title,
        customer_name=eff_name,
        customer_company=eff_company,
        organization_name=organization_name or "Our Team",
        host_timezone=host_tz,
        attendee_timezone=att_tz,
        start_utc=str((appt_doc or {}).get("start_utc") or ""),
    )

    existing_mom = (
        store.meeting_minutes.find_one({"company_id": cid, "appointment_id": appointment_id.strip()})
        if appointment_id.strip()
        else None
    )
    mom_id = str((existing_mom or {}).get("mom_id") or f"mom_{uuid.uuid4().hex[:10]}")
    mom_ref = str((existing_mom or {}).get("mom_ref") or f"MOM-{uuid.uuid4().hex[:6].upper()}")
    now_iso = _utc_now().isoformat()

    doc: dict[str, Any] = {
        "company_id": cid,
        "mom_id": mom_id,
        "mom_ref": mom_ref,
        "appointment_id": str((appt_doc or {}).get("appointment_id") or ""),
        "booking_ref": str((appt_doc or {}).get("booking_ref") or ""),
        "lead_id": int(eff_lead_id) if eff_lead_id else None,
        "lead_code": eff_lead_code,
        "title": eff_title[:160],
        "attendee_name": eff_name[:120],
        "attendee_company": eff_company[:120],
        "attendee_phone": eff_phone[:40],
        "attendee_email": eff_email[:160],
        "host_timezone": host_tz,
        "attendee_timezone": att_tz,
        "start_utc": str((appt_doc or {}).get("start_utc") or ""),
        "input_source": eff_source,
        "source_filename": str(file_name or "")[:160],
        "raw_notes": eff_notes[:MAX_TRANSCRIPT_CHARS],
        "discussion": formatted["discussion"],
        "give": formatted["give"],
        "ask": formatted["ask"],
        "action_items": formatted["action_items"],
        "next_date": formatted["next_date"],
        "next_date_label": formatted["next_date_label"],
        "whatsapp_message": formatted["whatsapp_message"],
        "email_subject": formatted["email_subject"],
        "email_body": formatted["email_body"],
        "commercial_intent": formatted["commercial_intent"],
        "generation_mode": formatted["source"],
        "status": str((existing_mom or {}).get("status") or "ready"),
        "sent_channels": list((existing_mom or {}).get("sent_channels") or []),
        "sent_at": str((existing_mom or {}).get("sent_at") or ""),
        "auto_created_lead": bool((existing_mom or {}).get("auto_created_lead", False)),
        "crm_activity_logged": bool((existing_mom or {}).get("crm_activity_logged", False)),
        "created_at": str((existing_mom or {}).get("created_at") or now_iso),
        "updated_at": now_iso,
    }
    doc.pop("_id", None)
    store.meeting_minutes.update_one({"company_id": cid, "mom_id": mom_id}, {"$set": doc}, upsert=True)

    if appt_doc and mark_completed and str(appt_doc.get("status") or "").lower() not in {"completed", "cancelled"}:
        store.appointments.update_one(
            {"company_id": cid, "appointment_id": appt_doc["appointment_id"]},
            {"$set": {"status": "completed", "updated_at": now_iso}},
        )

    await _emit_mom_progress(progress_cb, "lead_crm", 80, "Syncing CRM Lead, timeline activity & Tasks...")
    doc = await sync_mom_to_crm(
        company_id=cid,
        mom=doc,
        client=client,
        auto_convert_lead=auto_convert_lead,
        force_create_lead=force_create_lead,
        push_tasks=push_tasks,
    )
    doc.pop("_id", None)
    await _emit_mom_progress(progress_cb, "done", 100, "Minutes of Meeting ready & synced to CRM!")
    return doc


async def update_mom_fields(
    *,
    company_id: int,
    mom_id: str,
    organization_name: str,
    updates: dict[str, Any],
    client: CrmApiClient | None = None,
) -> dict[str, Any]:
    """Save user edits to MoM sections and re-sync CRM timeline if linked."""
    cid = int(company_id)
    doc = store.meeting_minutes.find_one({"company_id": cid, "mom_id": mom_id})
    if not doc:
        raise ValueError("Minutes of Meeting record not found.")

    merged = dict(doc)
    merged.pop("_id", None)
    for k in ("discussion", "give", "ask", "next_date_label", "whatsapp_message", "email_subject", "email_body"):
        if k in updates and updates[k] is not None:
            merged[k] = str(updates[k]).strip()
    if "next_date" in updates and updates["next_date"] is not None:
        iso_nd, lbl_nd = _normalize_next_date(str(updates["next_date"]))
        merged["next_date"] = iso_nd
        if not updates.get("next_date_label") and lbl_nd:
            merged["next_date_label"] = lbl_nd
    if "action_items" in updates and updates["action_items"] is not None:
        old_task_ids = {
            str(it.get("task") or "").strip().lower(): it.get("crm_task_id")
            for it in (doc.get("action_items") or [])
            if it.get("crm_task_id")
        }
        norm_actions = _normalize_action_items(updates["action_items"])
        for it in norm_actions:
            key_t = str(it.get("task") or "").strip().lower()
            if not it.get("crm_task_id") and key_t in old_task_ids:
                it["crm_task_id"] = old_task_ids[key_t]
        merged["action_items"] = norm_actions

    regen = bool(updates.get("regenerate_messages", False))
    if regen or not updates.get("whatsapp_message") or not updates.get("email_body"):
        composed = compose_mom_messages(
            title=str(merged.get("title") or "1-2-1 Discussion"),
            customer_name=str(merged.get("attendee_name") or "Client"),
            organization_name=organization_name or "Our Team",
            discussion=str(merged.get("discussion") or ""),
            give=str(merged.get("give") or ""),
            ask=str(merged.get("ask") or ""),
            action_items=list(merged.get("action_items") or []),
            next_date_label=str(merged.get("next_date_label") or ""),
            start_utc=str(merged.get("start_utc") or ""),
            host_timezone=str(merged.get("host_timezone") or "Asia/Kolkata"),
            attendee_timezone=str(merged.get("attendee_timezone") or "Asia/Kolkata"),
        )
        if regen or "whatsapp_message" not in updates or not updates.get("whatsapp_message"):
            merged["whatsapp_message"] = composed["whatsapp_message"]
        if regen or "email_body" not in updates or not updates.get("email_body"):
            merged["email_body"] = composed["email_body"]

    merged["updated_at"] = _utc_now().isoformat()
    store.meeting_minutes.update_one({"company_id": cid, "mom_id": mom_id}, {"$set": merged})
    return await sync_mom_to_crm(
        company_id=cid,
        mom=merged,
        client=client,
        auto_convert_lead=False,
        force_create_lead=False,
        push_tasks=False,
    )


def record_mom_sent(company_id: int, mom_id: str, channel: str) -> dict[str, Any] | None:
    cid = int(company_id)
    doc = store.meeting_minutes.find_one({"company_id": cid, "mom_id": mom_id})
    if not doc:
        return None
    chs = list(dict.fromkeys([*(doc.get("sent_channels") or []), channel]))
    now_iso = _utc_now().isoformat()
    upd = {"status": "sent", "sent_channels": chs, "sent_at": now_iso, "updated_at": now_iso}
    store.meeting_minutes.update_one({"company_id": cid, "mom_id": mom_id}, {"$set": upd})
    if doc.get("appointment_id"):
        store.appointments.update_one(
            {"company_id": cid, "appointment_id": str(doc["appointment_id"])},
            {"$set": {"mom_status": "sent", "mom_sent_channels": chs, "mom_updated_at": now_iso}},
        )
    out = {**doc, **upd}
    out.pop("_id", None)
    return out


def list_company_moms(company_id: int, limit: int = 40) -> list[dict[str, Any]]:
    rows = [dict(d) for d in store.meeting_minutes.find({"company_id": int(company_id)})]
    for r in rows:
        r.pop("_id", None)
    rows.sort(key=lambda r: str(r.get("updated_at") or ""), reverse=True)
    return rows[: max(1, min(100, int(limit or 40)))]


def get_mom_by_id(company_id: int, mom_id: str) -> dict[str, Any] | None:
    doc = store.meeting_minutes.find_one({"company_id": int(company_id), "mom_id": str(mom_id)})
    if not doc:
        return None
    out = dict(doc)
    out.pop("_id", None)
    return out


def get_mom_for_appointment(company_id: int, appointment_id: str) -> dict[str, Any] | None:
    doc = store.meeting_minutes.find_one({"company_id": int(company_id), "appointment_id": str(appointment_id)})
    if not doc:
        return None
    out = dict(doc)
    out.pop("_id", None)
    return out
