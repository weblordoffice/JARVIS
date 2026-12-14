"""Email Inbox Sync, Smart Filtering, AI Lead Qualification & Auto-Creation (Feature #1)."""

from __future__ import annotations

import hashlib
import inspect
import json
import logging
import os
import re
from collections.abc import Callable
from datetime import datetime
from typing import Any

from app.connectors.crm_client import CrmApiClient, CrmClientError
from app.services.appointments import (
    detect_and_ingest_booking_email,
    is_booking_notification_or_reply,
    prepare_inbox_meeting_suggestion,
)
from app.services.inbox_ai import (
    classify_inbox_message,
    resolve_crm_identity,
    stream_realtime_reply_draft,
)
from app.services.referral_intelligence import analyze_direct_unstructured_signal
from app.services.referral_sync import (
    apply_referral_result_to_inbox_item,
    process_referral_message,
)

try:
    from openai import AsyncOpenAI
except ImportError:  # pragma: no cover
    AsyncOpenAI = None

_LOG = logging.getLogger(__name__)

_AUTO_SENDER_RE = re.compile(
    r"(?:^|[._\-+])(no-?reply|donot-?reply|mailer-daemon|postmaster|notifications?|bounces?|"
    r"newsletters?|marketing|updates|alerts?|digest|jobs?|careers?|talent|recruiting|"
    r"customerservice|customer-?service|clientservice|helpdesk|grievance|compliance|"
    r"investor|promotions?|promo|campaign|offers|learning|informational|editorial)@"
    r"|^(?:team@hi\.|team@crio\.in|team@vapidkeys\.com|yo@dev\.to|a@calendarhero\.com|calendar-?notification@)",
    re.IGNORECASE,
)
_AUTO_SENDER_DOMAIN_RE = re.compile(
    r"(^|\.)(wellfound\.com|angel\.co|naukri\.com|indeed\.com|linkedin\.com|glassdoor\.com|"
    r"internshala\.com|foundit\.in|instahyre\.com|hirist\.com|cutshort\.io|weekday\.works|"
    r"beehiiv\.com|substack\.com|mailchimp\.com|list-manage\.com|convertkit\.com|sendgrid\.net|"
    r"mailgun\.org|hubspotemail\.net|hs-emails\.com|brevo\.com|sendinblue\.com|klaviyo\.com|"
    r"constantcontact\.com|campaignmonitor\.com|mailerlite\.com|intercom-mail\.com|"
    r"educative\.io|crio\.in|coursera\.org|udemy\.com|edx\.org|scaler\.com|upgrad\.com|"
    r"codingninjas\.com|leetcode\.com|hackerrank\.com|calendarhero\.com|calendly\.com|"
    r"nse\.co\.in|bseindia\.com|cdslindia\.com|nsdl\.co\.in|nuvama\.com|zerodha\.com|"
    r"groww\.in|upstox\.com|angelone\.in|icicidirect\.com|hdfcsec\.com|kotaksecurities\.com|"
    r"alerts\.sbi\.bank\.in|bank\.in|dev\.to|snapchat\.com|corporatefinanceinstitute\.com|vapidkeys\.com)$",
    re.IGNORECASE,
)
_B2B_MARKETPLACE_PORTAL_RE = re.compile(
    r"\b(indiamart|tradeindia|justdial|sulekha|new\s+buy\s+lead|buyer\s+details)\b",
    re.IGNORECASE,
)
_HARD_BULK_OR_NOTICE_RE = re.compile(
    r"(\bunsubscribe\b|unsubscribe from this alert|unsubscribe from this list|"
    r"manage preferences|update your preferences|view in browser|email preferences|"
    r"daily_subscription_digest|utm_source=subscription-digest|utm_medium=email|"
    r"view image:\s*\(https?://|follow image link:\s*https?://|sponsored spotlight|"
    r"try now\s*→|get the resource\s*→|learn\.educative\.io/e3t/|"
    r"\bdear investor\b|\bdear valued customer\b|\bdear shareholder\b|"
    r"\bnse/insp\b|\bbse circular\b|\bsebi circular\b|clearing corporations?|"
    r"securities balance|isin wise|kyc information|beneficial owner|"
    r"e-account statement|ending tonight.*save up to|remember this\?|"
    r"password is your pan|smartodr\.in|regulatory norms|full disclaimer|"
    r"do not reply to this (?:email|message)|this is an automated (?:email|message|alert)|"
    r"information on your upcoming meeting)",
    re.IGNORECASE,
)
_PROMO_SUBJECT_RE = re.compile(
    r"\b(unsubscribe|otp|verification code|security alert|password reset|digest|newsletter|"
    r"sale ends|promotional|subscription_digest|webinar|weekly picks|ai picks of the day)\b",
    re.IGNORECASE,
)
_JOB_ALERT_OR_DIGEST_RE = re.compile(
    r"(new job:|job alert|daily_subscription_digest|unsubscribe from this alert|alert preferences|"
    r"ready to interview|open to offers|closed to offers|view job|actively hiring|"
    r"saved search \d+|update_candidate_state|view all jobs|matching your alert|"
    r"planning a job switch|career goals|strengthen your technical skills)",
    re.IGNORECASE,
)
_BUSINESS_SIGNAL_RE = re.compile(
    r"\b(quote|quotation|po|purchase order|proforma|price|pricing|enquiry|inquiry|delivery|dispatch|invoice|demo|requirement|"
    r"looking\s+for|qty|pcs|piece|units|indiamart|tradeindia|justdial|sulekha|"
    r"place\s+(?:an?\s+)?order|new\s+order|bulk\s+order|"
    r"chah(?:i)?ye|chahie|bnwan(?:i|a)|banwan(?:i|a)|lagwan(?:i|a)|karwan(?:a|i)|krwan(?:a|i)|"
    r"bhej(?:o|na)|batao|btao|btana|kitn(?:a|e)|kharch(?:a)?|bhav|daam|rate|budget)\b",
    re.IGNORECASE,
)
_NON_LEAD_RE = re.compile(
    r"\b(resume|cv|job application|hiring|vacancy|bank statement|otp|password reset|unsubscribe|invoice overdue|payment receipt)\b",
    re.IGNORECASE,
)
_SPAM_JUNK_RE = re.compile(
    r"\b(lottery|casino|jackpot|claim your prize|congratulations you won|bitcoin doubling|crypto giveaway|"
    r"guaranteed google (?:#?1|first page) ranking|buy cheap backlinks|guest post opportunity|"
    r"viagra|cialis|unclaimed inheritance|loan approved instantly)\b",
    re.IGNORECASE,
)
_PHONE_RE = re.compile(r"(?:\+?91[\s\-]?)?([6-9](?:[\s.\-]*\d){9})\b")
_FREE_EMAIL_DOMAINS = {
    "gmail.com",
    "yahoo.com",
    "yahoo.in",
    "outlook.com",
    "hotmail.com",
    "icloud.com",
    "proton.me",
    "protonmail.com",
    "rediffmail.com",
}


def is_ignorable_automated_email(sender_email: str, subject: str, body: str) -> bool:
    """Ignore bulk newsletters, job alerts, broker/exchange compliance notices, calendar bots & OTP mail."""
    email_low = (sender_email or "").strip().lower()
    domain = email_low.split("@", 1)[1].strip() if "@" in email_low else ""
    subj = (subject or "").strip()
    txt = (body or "").strip()
    combined = f"{subj}\n{txt}"
    if _AUTO_SENDER_RE.search(email_low):
        return True
    if domain and _AUTO_SENDER_DOMAIN_RE.search(domain):
        return True
    if _JOB_ALERT_OR_DIGEST_RE.search(combined):
        return True
    is_b2b_portal = bool(_B2B_MARKETPLACE_PORTAL_RE.search(combined))
    if not is_b2b_portal and _HARD_BULK_OR_NOTICE_RE.search(combined):
        return True
    if _PROMO_SUBJECT_RE.search(combined) and not is_b2b_portal:
        return True
    return False


def is_obvious_spam_junk(sender_email: str, subject: str, body: str) -> bool:
    """Reject clear scam/casino/SEO-blast mail from the Spam folder before AI qualification."""
    if is_ignorable_automated_email(sender_email, subject, body):
        return True
    combined = f"{subject}\n{body}".strip()
    if _SPAM_JUNK_RE.search(combined):
        return True
    if _NON_LEAD_RE.search(combined) and not _BUSINESS_SIGNAL_RE.search(combined):
        return True
    return False


def _extract_signature_phone(text: str) -> str:
    m = _PHONE_RE.search(text or "")
    return m.group(1) if m else ""


def _infer_company_from_email(sender_email: str, sender_name: str) -> str:
    if "@" not in (sender_email or ""):
        return ""
    domain = sender_email.split("@", 1)[1].strip().lower()
    if not domain or domain in _FREE_EMAIL_DOMAINS:
        return ""
    root = domain.split(".")[0].replace("-", " ").replace("_", " ").strip()
    if len(root) < 2 or root.lower() == (sender_name or "").strip().lower():
        return ""
    return root.title()


def _fallback_lead_qualification(
    *,
    sender_name: str,
    sender_email: str,
    subject: str,
    body: str,
    classification: dict[str, Any],
    industry_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministic fallback lead scoring & Hinglish/unstructured entity extraction."""
    combined = f"{subject}\n{body}".strip()
    topic = str(classification.get("topic_category") or "")
    has_non_lead = bool(_NON_LEAD_RE.search(combined))
    biz_hits = len(_BUSINESS_SIGNAL_RE.findall(combined))

    sig = analyze_direct_unstructured_signal(
        sender_name=sender_name,
        sender_email=sender_email,
        subject=subject,
        body=body,
        industry_profile=industry_profile,
    )
    hinglish_hits = int(sig.get("hinglish_hits") or 0)
    is_vendor_pitch = bool(sig.get("is_vendor_pitch"))
    has_portal = bool(sig.get("has_portal_cue"))
    industry_match = bool(sig.get("industry_match", True))

    if is_vendor_pitch:
        is_genuine = False
        confidence = 0.20
        category = "vendor_pitch"
        reason = "Detected unsolicited vendor or agency sales pitch rather than a buyer enquiry."
    elif has_non_lead and biz_hits == 0 and hinglish_hits == 0:
        is_genuine = False
        confidence = 0.15
        category = "non_lead"
        reason = "Detected automated alert, job, or non-sales email."
    elif topic in {"quote_order", "pricing_payment", "enquiry"} or biz_hits >= 1 or hinglish_hits >= 1 or has_portal:
        is_genuine = True
        total_signals = biz_hits + hinglish_hits + (2 if has_portal else 0) + (1 if industry_match else 0)
        confidence = (
            0.90
            if total_signals >= 3
            else (0.86 if total_signals >= 2 or topic in {"quote_order", "enquiry"} else 0.78)
        )
        category = "quotation_request" if topic in {"quote_order", "pricing_payment"} else "enquiry"
        lang_tag = "Hinglish/Unstructured " if sig.get("language") == "hinglish" else ""
        reason = f"Genuine {lang_tag}business interest detected ({classification.get('topic_label') or 'Enquiry'})."
    else:
        is_genuine = False
        confidence = 0.40
        category = "non_lead"
        reason = "General message without explicit buying, quotation, or product enquiry signals."

    ex = dict(sig.get("extracted") or {})
    mobile = str(ex.get("mobile") or _extract_signature_phone(body) or "")
    company = str(ex.get("company") or _infer_company_from_email(sender_email, sender_name) or "")
    name = str(ex.get("name") or sender_name or sender_email.split("@")[0] or "Customer").strip()[:100]
    req_line = f"{subject}: {body.strip()}" if subject and subject != "(No Subject)" else body.strip()
    return {
        "is_genuine_lead": is_genuine,
        "confidence": confidence,
        "lead_category": category,
        "industry_match": industry_match,
        "language": str(sig.get("language") or "english"),
        "reason": reason,
        "source": "heuristic",
        "auto_created": False,
        "extracted": {
            "name": name,
            "company": company[:120],
            "mobile": mobile,
            "email": sender_email.strip()[:120],
            "city": str(ex.get("city") or "")[:80],
            "lead_value": str(ex.get("lead_value") or "")[:20],
            "requirement": re.sub(r"\s+", " ", req_line).strip()[:350],
        },
    }


async def qualify_email_for_crm_lead(
    *,
    sender_name: str,
    sender_email: str,
    subject: str,
    body: str,
    classification: dict[str, Any],
    industry_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Use company-aware AI (with Hinglish/unstructured fallback) to qualify leads & extract CRM fields."""
    if is_ignorable_automated_email(sender_email, subject, body):
        return {
            "is_genuine_lead": False,
            "confidence": 0.05,
            "lead_category": "non_lead",
            "industry_match": False,
            "language": "english",
            "reason": "Ignored automated newsletter, digest, or job-alert email.",
            "source": "guardrail",
            "auto_created": False,
            "extracted": {
                "name": (sender_name or "Automated Sender").strip()[:100],
                "company": "",
                "mobile": "",
                "email": sender_email.strip()[:120],
                "city": "",
                "lead_value": "",
                "requirement": "",
            },
        }
    fallback = _fallback_lead_qualification(
        sender_name=sender_name,
        sender_email=sender_email,
        subject=subject,
        body=body,
        classification=classification,
        industry_profile=industry_profile,
    )
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if AsyncOpenAI is None or not api_key:
        return fallback

    prof = industry_profile or {}
    ind_label = str(prof.get("industry_label") or "").strip()
    deals_txt = ", ".join(str(d) for d in (prof.get("target_deal_types") or []) if str(d).strip())
    work_desc = str(prof.get("work_description") or "").strip()[:300]
    company_ctx = (
        f"Our Organization Industry: {ind_label}\nTarget Products/Deals: {deals_txt}\nWhat We Do: {work_desc}\n\n"
        if (ind_label or deals_txt or work_desc)
        else ""
    )

    prompt = (
        "Analyze this incoming email (may be formal English, messy unstructured Indian English, Hinglish/Roman Hindi, forwarded thread, or B2B portal enquiry) "
        "and decide whether the sender is a GENUINE SALES LEAD / BUYER looking to buy, enquire, or request a quote.\n"
        + company_ctx
        + "IMPORTANT DISTINCTIONS:\n"
        "- Mark is_genuine_lead=true ONLY for real human/organization buyers asking for products/services, quotes, prices, demos, site visits, or orders — EVEN IF written in casual/messy Hinglish like 'bhai website bnwani h rate btao' or '20 hp pump chahye surat me'.\n"
        "- Mark is_genuine_lead=false & lead_category='non_lead' for newsletters, Substack/Beehiiv/EdTech digests (Educative, Crio, WhatTheAI), job alerts (Wellfound, Naukri, LinkedIn), stock exchange/broker/KYC alerts (NSE, BSE, Nuvama, banks), OTPs, and calendar/meeting reminder bots (CalendarHero).\n"
        "- Mark is_genuine_lead=false & lead_category='vendor_pitch' if the sender is trying to SELL services TO us (cold agency outreach, backlinks, hiring, scams).\n"
        "Return strict JSON with keys:\n"
        "- is_genuine_lead: boolean\n"
        "- confidence: number from 0.0 to 1.0\n"
        "- lead_category: one of ['enquiry', 'quotation_request', 'purchase_order', 'demo_request', 'partnership', 'vendor_pitch', 'non_lead']\n"
        "- industry_match: boolean (true if the buyer's need fits our organization's industry/deals, or if our industry is not restricted)\n"
        "- language: one of ['english', 'hinglish', 'hindi', 'other']\n"
        "- reason: concise 1-sentence reason\n"
        "- name: buyer full name (from header, message text like 'ramesh nam h', or sign-off)\n"
        "- company: buyer company name if stated or clear from non-free domain (else empty string)\n"
        "- mobile: normalized 10-digit Indian mobile digits if present (normalize '98250 11223' -> '9825011223'; NEVER invent)\n"
        "- city: Indian/global city if stated (else empty string)\n"
        "- lead_value: numeric rupee amount only if stated (convert '3.5L' -> '350000', '50k' -> '50000'; NEVER guess)\n"
        "- requirement: clear 1-2 sentence English summary of what the buyer wants\n\n"
        f"From Name: {sender_name}\nFrom Email: {sender_email}\nSubject: {subject}\nBody:\n{body[:3200]}"
    )

    try:
        client = AsyncOpenAI(api_key=api_key, timeout=15.0)
        resp = await client.chat.completions.create(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an expert Indian & international B2B/B2C sales lead qualifier. "
                        "You understand messy Hinglish, Roman Hindi, broken punctuation, Indian mobile formats, and Lakh/Crore budgets accurately. "
                        "Never invent phone numbers, cities, or monetary amounts."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            max_completion_tokens=320,
        )
        raw = (resp.choices[0].message.content or "").strip() if resp.choices else ""
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            return fallback

        raw_mobile = re.sub(r"\D+", "", str(parsed.get("mobile") or ""))
        clean_mobile = raw_mobile[-10:] if len(raw_mobile) >= 10 else fallback["extracted"]["mobile"]
        raw_val = re.sub(r"[^\d.]", "", str(parsed.get("lead_value") or "")) or fallback["extracted"]["lead_value"]

        lead_cat = str(parsed.get("lead_category") or fallback["lead_category"])[:40].lower()
        is_genuine = bool(parsed.get("is_genuine_lead", False))
        if lead_cat in {"vendor_pitch", "non_lead"}:
            is_genuine = False

        conf = float(parsed.get("confidence", fallback["confidence"]))
        conf = max(0.0, min(1.0, conf))
        return {
            "is_genuine_lead": is_genuine,
            "confidence": round(conf, 2),
            "lead_category": lead_cat,
            "industry_match": bool(parsed.get("industry_match", fallback.get("industry_match", True))),
            "language": str(parsed.get("language") or fallback.get("language") or "english")[:20],
            "reason": str(parsed.get("reason") or fallback["reason"])[:240],
            "source": "ai",
            "auto_created": False,
            "extracted": {
                "name": str(parsed.get("name") or fallback["extracted"]["name"]).strip()[:100],
                "company": str(parsed.get("company") or fallback["extracted"]["company"]).strip()[:120],
                "mobile": clean_mobile,
                "email": sender_email.strip()[:120],
                "city": str(parsed.get("city") or fallback["extracted"]["city"]).strip()[:80],
                "lead_value": raw_val[:20],
                "requirement": str(parsed.get("requirement") or fallback["extracted"]["requirement"]).strip()[:400],
            },
        }
    except Exception as exc:
        _LOG.debug("AI lead qualification fallback used: %s", exc)
        return fallback


async def create_crm_lead_from_email(
    *,
    company_id: int,
    crm_token: str,
    sender_name: str,
    sender_email: str,
    subject: str,
    body: str,
    extracted: dict[str, Any] | None = None,
    source_label: str = "Gmail",
    auto_created: bool = False,
) -> dict[str, Any]:
    """Create a CRM Lead from an incoming email (with deterministic idempotency & activity log)."""
    ex = extracted or {}
    clean_email = str(ex.get("email") or sender_email or "").strip()[:120]
    clean_mobile = re.sub(r"\D+", "", str(ex.get("mobile") or ""))[-11:]
    if not clean_email and not clean_mobile:
        return {"ok": False, "error": "Lead requires an email address or mobile number."}

    clean_name = str(ex.get("name") or sender_name or clean_email.split("@")[0] or "Customer").strip()[:100]
    clean_company = str(ex.get("company") or "").strip()[:120]
    clean_city = str(ex.get("city") or "").strip()[:100]
    clean_val = str(ex.get("lead_value") or "").strip()[:40]
    req_txt = str(ex.get("requirement") or f"{subject}: {body[:250]}").strip()[:1500]

    payload: dict[str, Any] = {
        "name": clean_name,
        "status": "New Lead",
        "source": source_label,
        "description": req_txt,
        "note": (
            f"Auto-qualified from email ({subject[:80]})" if auto_created else f"Added from AI Inbox ({subject[:80]})"
        ),
    }
    if clean_email:
        payload["email"] = clean_email
    if clean_mobile:
        payload["mobile"] = clean_mobile
    if clean_company:
        payload["company"] = clean_company
    if clean_city:
        payload["city"] = clean_city
    if clean_val:
        payload["lead_value"] = clean_val

    idem_seed = f"{company_id}:{(clean_email or clean_mobile).lower()}"
    idem_key = f"wesal_email_lead_{hashlib.sha256(idem_seed.encode('utf-8')).hexdigest()[:16]}"

    client = CrmApiClient(crm_token=str(crm_token), company_id=company_id)
    try:
        res = await client.create_lead(payload, idempotency_key=idem_key)
    except CrmClientError as exc:
        return {"ok": False, "error": exc.detail}

    data = res.get("data") if isinstance(res.get("data"), dict) else res
    lead_id = data.get("id") or res.get("id")
    if not lead_id:
        return {"ok": False, "error": "CRM did not return the new lead ID."}

    lead_code = str(data.get("lead_code") or f"LD-{int(lead_id):04d}")
    company_out = str(data.get("company") or clean_company).strip()

    try:
        await client.create_activity(
            {
                "lead_id": int(lead_id),
                "activity_type": "email",
                "title": f"Inbound Email: {subject[:120]}" if subject else "Inbound Customer Email",
                "description": body[:1000],
            },
            idempotency_key=f"wesal_email_act_{hashlib.sha256((idem_seed + subject).encode('utf-8')).hexdigest()[:16]}",
        )
    except Exception as exc:
        _LOG.debug("Optional lead activity log failed for lead %s: %s", lead_id, exc)

    identity = {
        "matched": True,
        "source": "crm_lead",
        "badge": f"CRM {lead_code}" + (f" · {company_out}" if company_out else ""),
        "lead_id": int(lead_id),
        "lead_code": lead_code,
        "name": str(data.get("name") or clean_name),
        "company": company_out,
        "lead_status": str(data.get("status") or "New Lead"),
        "assigned_to": str(data.get("assigned_to_name") or ""),
        "phone": str(data.get("mobile") or clean_mobile),
        "email": str(data.get("email") or clean_email),
        "handle": clean_email or clean_mobile,
        "approved_contact": True,
        "auto_created": auto_created,
        "latest_quote": None,
    }
    return {"ok": True, "lead": data, "crm_identity": identity}


async def build_reply_draft_for_email(
    *,
    item: dict[str, Any],
    identity: dict[str, Any],
    classification: dict[str, Any],
    sender_user: str,
    organization_name: str,
) -> tuple[str, str]:
    """Generate a ready-to-approve email draft using real-time AI (falling back cleanly)."""
    draft_text = ""
    draft_source = "local"
    async for ev in stream_realtime_reply_draft(
        item=item,
        identity=identity,
        classification=classification,
        sender_user=sender_user,
        organization_name=organization_name,
        tone="professional",
    ):
        if ev.get("type") == "done":
            draft_text = str(ev.get("draft") or "").strip()
            draft_source = str(ev.get("source") or "ai")
            break
    ms = item.get("meeting_suggestion") if isinstance(item.get("meeting_suggestion"), dict) else None
    if ms and ms.get("wants_meeting") and ms.get("booking_url"):
        b_url = str(ms["booking_url"])
        if b_url not in draft_text:
            slot = ms.get("recommended_slot") or {}
            slot_hint = (
                f" (our AI suggests {slot['date_label']} at {slot['label']})"
                if slot.get("date_label") and slot.get("label")
                else ""
            )
            draft_text = (
                f"{draft_text}\n\nYou can pick a convenient 1-2-1 slot directly here{slot_hint}: {b_url}".strip()
            )
    return draft_text, draft_source


async def _emit_sync_progress(
    on_progress: Callable[[dict[str, Any]], Any] | None,
    payload: dict[str, Any],
) -> None:
    if on_progress is None:
        return
    try:
        res = on_progress(payload)
        if inspect.isawaitable(res):
            await res
    except Exception as exc:
        _LOG.debug("Email sync progress callback failed: %s", exc)


async def fetch_and_prepare_synced_emails(
    *,
    company_id: int,
    crm_token: str | None,
    sender_user: str,
    organization_name: str,
    existing_keys: set[str],
    contacts_by_handle: dict[str, dict[str, Any]],
    limit: int = 15,
    auto_create_leads: bool = True,
    emergency_stop: bool = False,
    referral_settings: dict[str, Any] | None = None,
    base_url: str = "",
    on_progress: Callable[[dict[str, Any]], Any] | None = None,
) -> dict[str, Any]:
    """Pull unread emails via CRM bridge, qualify leads with AI, auto-create genuine leads, and pre-draft replies."""
    if not crm_token:
        await _emit_sync_progress(
            on_progress,
            {
                "stage": "warning",
                "percent": 100,
                "label": "CRM Session Needed",
                "detail": "Launch Wesal.ai inside your CRM workspace to sync Gmail or Email.",
                "active": False,
                "connected": False,
            },
        )
        return {
            "ok": False,
            "connected": False,
            "reconnect_required": False,
            "connect_url": "",
            "account_email": "",
            "fetched_count": 0,
            "skipped_count": 0,
            "drafted_count": 0,
            "leads_created_count": 0,
            "error": "Launch Wesal.ai inside your CRM workspace to sync Gmail or Email.",
            "prepared_items": [],
        }

    await _emit_sync_progress(
        on_progress,
        {
            "stage": "connecting",
            "percent": 15,
            "label": "Connecting to Gmail",
            "detail": "Checking connected Gmail / IMAP channel via CRM...",
            "active": True,
        },
    )

    client = CrmApiClient(crm_token=str(crm_token), company_id=company_id)
    try:
        res = await client.fetch_email_inbox(limit=limit)
    except CrmClientError as exc:
        await _emit_sync_progress(
            on_progress,
            {
                "stage": "warning",
                "percent": 100,
                "label": "Gmail Connection Failed",
                "detail": exc.detail,
                "active": False,
                "connected": False,
            },
        )
        return {
            "ok": False,
            "connected": False,
            "reconnect_required": False,
            "connect_url": "",
            "account_email": "",
            "fetched_count": 0,
            "skipped_count": 0,
            "drafted_count": 0,
            "leads_created_count": 0,
            "error": exc.detail,
            "prepared_items": [],
        }

    data = res.get("data") if isinstance(res.get("data"), dict) else res
    connected = bool(data.get("connected", False))
    reconnect_required = bool(data.get("reconnect_required", False))
    connect_url = str(data.get("connect_url") or "")
    account_email = str(data.get("account_email") or "")
    err_msg = str(data.get("error") or "")
    raw_items = data.get("items") if isinstance(data.get("items"), list) else []

    if not connected or reconnect_required or (err_msg and not raw_items):
        await _emit_sync_progress(
            on_progress,
            {
                "stage": "warning",
                "percent": 100,
                "label": "Gmail Permission Needed" if reconnect_required else "Email Not Connected",
                "detail": err_msg or "Connect or reconnect Gmail inside CRM Integrations.",
                "active": False,
                "connected": connected,
                "reconnect_required": reconnect_required,
                "account_email": account_email,
                "fetched_count": len(raw_items),
            },
        )
        return {
            "ok": False,
            "connected": connected,
            "reconnect_required": reconnect_required,
            "connect_url": connect_url,
            "account_email": account_email,
            "fetched_count": len(raw_items),
            "skipped_count": 0,
            "drafted_count": 0,
            "leads_created_count": 0,
            "error": err_msg,
            "prepared_items": [],
        }

    await _emit_sync_progress(
        on_progress,
        {
            "stage": "fetching",
            "percent": 35,
            "label": "Fetched Inbox & Spam Emails",
            "detail": (
                f"Checked {account_email or 'Gmail'} (Inbox & Spam): {len(raw_items)} unread email(s) found."
                if raw_items
                else f"Checked {account_email or 'Gmail'} (Inbox & Spam): 0 unread emails waiting."
            ),
            "active": True,
            "connected": True,
            "account_email": account_email,
            "fetched_count": len(raw_items),
        },
    )

    candidates: list[dict[str, Any]] = []
    skipped = 0
    seen_batch: set[str] = set()
    for em in raw_items:
        if not isinstance(em, dict):
            continue
        sender_email = str(em.get("sender_email") or "").strip().lower()
        sender_name = str(em.get("sender_name") or sender_email or "Customer").strip()
        subject = str(em.get("subject") or "(No Subject)").strip()
        body_text = str(em.get("body") or "").strip() or subject
        ext_msg_id = str(em.get("external_message_id") or em.get("gmail_id") or "").strip()
        ext_thread_id = str(em.get("thread_id") or "").strip()
        folder = str(em.get("folder") or "inbox").strip().lower()

        if not sender_email:
            skipped += 1
            continue
        if account_email and sender_email == account_email.strip().lower():
            skipped += 1
            continue

        dedup_token = (ext_msg_id or f"{sender_email}|{subject[:60]}|{body_text[:60]}").lower()
        if dedup_token in existing_keys or dedup_token in seen_batch:
            skipped += 1
            continue
        is_booking_signal = is_booking_notification_or_reply(sender_email, subject, body_text)
        if not is_booking_signal:
            if folder == "spam":
                if is_obvious_spam_junk(sender_email, subject, body_text):
                    skipped += 1
                    continue
            elif is_ignorable_automated_email(sender_email, subject, body_text):
                skipped += 1
                continue
        seen_batch.add(dedup_token)
        candidates.append(
            {
                "sender_email": sender_email,
                "sender_name": sender_name,
                "subject": subject,
                "body_text": body_text,
                "ext_msg_id": ext_msg_id,
                "ext_thread_id": ext_thread_id,
                "dedup_token": dedup_token,
                "folder": folder,
                "is_booking_signal": is_booking_signal,
            }
        )

    await _emit_sync_progress(
        on_progress,
        {
            "stage": "filtering",
            "percent": 55,
            "label": "Filtered Noise & Spam Junk",
            "detail": (
                f"{len(candidates)} candidate email(s) queued from Inbox & Spam · {skipped} skipped."
                if raw_items
                else "Inbox & Spam checked — no unread noise or duplicates."
            ),
            "active": True,
            "connected": True,
            "account_email": account_email,
            "fetched_count": len(raw_items),
            "skipped_count": skipped,
            "total_candidates": len(candidates),
        },
    )

    prepared: list[dict[str, Any]] = []
    drafted = 0
    leads_created = 0
    spam_rescued = 0
    referrals_count = 0
    thank_you_sent_count = 0
    bookings_synced_count = 0
    meeting_requests_count = 0
    partner_hits: list[dict[str, Any]] = []
    total_cand = len(candidates)

    for idx, em in enumerate(candidates, start=1):
        sender_email = em["sender_email"]
        sender_name = em["sender_name"]
        subject = em["subject"]
        body_text = em["body_text"]
        ext_msg_id = em["ext_msg_id"]
        ext_thread_id = em["ext_thread_id"]
        dedup_token = em["dedup_token"]
        folder = em.get("folder") or "inbox"
        from_spam = folder == "spam"

        await _emit_sync_progress(
            on_progress,
            {
                "stage": "qualifying",
                "percent": 55 + int(22 * idx / max(1, total_cand)),
                "label": f"AI Lead Check ({idx}/{total_cand})",
                "detail": (
                    f"Checking Spam email for real lead: {sender_name} ({sender_email})..."
                    if from_spam
                    else f"Matching CRM contacts & qualifying {sender_name} ({sender_email})..."
                ),
                "active": True,
                "connected": True,
                "account_email": account_email,
                "fetched_count": len(raw_items),
                "skipped_count": skipped,
                "processed_count": idx - 1,
                "total_candidates": total_cand,
                "leads_created_count": leads_created,
                "drafted_count": drafted,
                "spam_rescued_count": spam_rescued,
            },
        )

        contact = contacts_by_handle.get(sender_email)
        role = str((contact or {}).get("role") or "")
        body_with_subject = f"Subject: {subject}\n\n{body_text}" if subject else body_text

        base_item: dict[str, Any] = {
            "company_id": company_id,
            "channel": "gmail",
            "sender": sender_name,
            "handle": sender_email,
            "subject": subject,
            "body": body_with_subject[:4000],
            "external_message_id": ext_msg_id,
            "external_thread_id": ext_thread_id,
            "time": datetime.now().isoformat(),
            "synced_from_email": True,
            "folder": folder,
            "from_spam_folder": from_spam,
        }
        identity = await resolve_crm_identity(
            company_id=company_id,
            crm_token=crm_token,
            sender=sender_name,
            handle=sender_email,
            contact=contact,
        )
        classification = classify_inbox_message(base_item, contact)
        base_item.update(classification)
        base_item["priority"] = "urgent" if classification["priority_level"] == "urgent" else "business"

        bk_res: dict[str, Any] = {"detected": False}
        if role not in {"operational", "blocked"}:
            bk_res = await detect_and_ingest_booking_email(
                company_id=company_id,
                sender_email=sender_email,
                sender_name=sender_name,
                subject=subject,
                body=body_text,
                external_message_id=ext_msg_id,
                crm_token=crm_token,
            )
        if bk_res.get("detected"):
            bookings_synced_count += 1
            base_item["crm_identity"] = identity
            base_item["booking_sync"] = bk_res
            base_item["category"] = "appointment"
            base_item["intent"] = "appointment"
            base_item["intent_label"] = "Booking Synced"
            base_item["status"] = (
                "pending" if not str(sender_email).startswith(("calendar-notification@", "notifications@")) else "sent"
            )
            base_item["decision"] = "reply" if base_item["status"] == "pending" else "auto_synced"
            base_item["draft"] = (
                f"Hi {sender_name.split()[0]}, noted! Your {bk_res.get('booking_ref')} booking for "
                f"{bk_res.get('host_display_time')} has been updated on our calendar."
                if base_item["status"] == "pending"
                else ""
            )
            base_item["reason"] = (
                f"AI synced booking {bk_res.get('booking_ref')} ({bk_res.get('status')}) for "
                f"{bk_res.get('host_display_time')} automatically into Appointments Tracker."
            )
            existing_keys.add(dedup_token)
            prepared.append(base_item)
            continue

        ref_res: dict[str, Any] = {"is_referral": False}
        if role not in {"operational", "blocked"}:
            ref_res = await process_referral_message(
                company_id=company_id,
                crm_token=crm_token,
                channel="gmail",
                sender_name=sender_name,
                sender_handle=sender_email,
                subject=subject,
                body=body_text,
                external_message_id=ext_msg_id,
                external_thread_id=ext_thread_id,
                sender_user=sender_user,
                organization_name=organization_name,
                referral_settings=referral_settings,
                emergency_stop=emergency_stop,
                create_lead_fn=create_crm_lead_from_email,
            )

        if ref_res.get("is_referral"):
            ref_meta = ref_res["referral_meta"]
            if from_spam and not ref_meta.get("industry_match"):
                skipped += 1
                existing_keys.add(dedup_token)
                continue
            if from_spam:
                spam_rescued += 1
            referrals_count += 1
            leads_created += int(ref_res.get("leads_created_count") or 0)
            if ref_res.get("thank_you_auto_sent"):
                thank_you_sent_count += 1
            elif ref_res.get("thank_you_draft"):
                drafted += 1
            if isinstance(ref_meta.get("partner_increment"), dict):
                partner_hits.append(ref_meta["partner_increment"])
            apply_referral_result_to_inbox_item(
                base_item,
                ref_res,
                organization_name=organization_name,
                from_spam=from_spam,
            )
            existing_keys.add(dedup_token)
            prepared.append(base_item)
            continue

        is_matched_crm_contact = bool(identity.get("matched")) and identity.get("source") in {
            "crm_lead",
            "crm_contact",
            "approved_contact",
        }
        if role not in {"operational", "blocked"} and not bk_res.get("detected"):
            if is_ignorable_automated_email(sender_email, subject, body_text):
                skipped += 1
                existing_keys.add(dedup_token)
                continue

        ai_qual: dict[str, Any] | None = None
        if role not in {"operational", "blocked"} and identity.get("source") != "crm_lead":
            ai_qual = await qualify_email_for_crm_lead(
                sender_name=sender_name,
                sender_email=sender_email,
                subject=subject,
                body=body_text,
                classification=classification,
                industry_profile=referral_settings,
            )

        if from_spam:
            is_known_customer = bool(identity.get("matched")) and role not in {"operational", "blocked"}
            is_genuine_spam_lead = bool(
                ai_qual and ai_qual.get("is_genuine_lead") and float(ai_qual.get("confidence") or 0) >= 0.70
            )
            if not is_known_customer and not is_genuine_spam_lead:
                skipped += 1
                existing_keys.add(dedup_token)
                continue
            spam_rescued += 1

        if (
            not from_spam
            and role not in {"operational", "blocked"}
            and not is_matched_crm_contact
            and ai_qual is not None
            and not ai_qual.get("is_genuine_lead")
            and str(ai_qual.get("lead_category") or "") != "vendor_pitch"
        ):
            skipped += 1
            existing_keys.add(dedup_token)
            continue

        if (
            ai_qual is not None
            and auto_create_leads
            and not emergency_stop
            and ai_qual.get("is_genuine_lead")
            and float(ai_qual.get("confidence") or 0) >= 0.80
        ):
            created_res = await create_crm_lead_from_email(
                company_id=company_id,
                crm_token=crm_token,
                sender_name=sender_name,
                sender_email=sender_email,
                subject=subject,
                body=body_text,
                extracted=ai_qual.get("extracted"),
                source_label="Gmail Spam AI" if from_spam else "Gmail AI",
                auto_created=True,
            )
            if created_res.get("ok") and isinstance(created_res.get("crm_identity"), dict):
                identity = created_res["crm_identity"]
                ai_qual["auto_created"] = True
                ai_qual["lead_id"] = identity.get("lead_id")
                ai_qual["lead_code"] = identity.get("lead_code")
                leads_created += 1

        base_item["crm_identity"] = identity
        if ai_qual is not None:
            base_item["ai_lead_analysis"] = ai_qual
            if ai_qual.get("is_genuine_lead"):
                base_item["lead_status"] = "new"

        if role not in {"operational", "blocked"}:
            ai_ext = (ai_qual or {}).get("extracted") if isinstance(ai_qual, dict) else {}
            meeting_sug = await prepare_inbox_meeting_suggestion(
                company_id=company_id,
                organization_name=organization_name,
                base_url=base_url,
                sender_name=str(identity.get("name") or (ai_ext or {}).get("name") or sender_name or ""),
                sender_email=sender_email,
                sender_phone=str(identity.get("phone") or (ai_ext or {}).get("mobile") or ""),
                sender_company=str(identity.get("company") or (ai_ext or {}).get("company") or ""),
                lead_id=identity.get("lead_id"),
                subject=subject,
                body=body_text,
                client=client,
            )
            if meeting_sug and meeting_sug.get("wants_meeting"):
                base_item["meeting_suggestion"] = meeting_sug
                base_item["category"] = "appointment"
                meeting_requests_count += 1

        if role in {"operational", "blocked"}:
            base_item["status"] = "skipped"
            base_item["decision"] = "skip"
            base_item["draft"] = ""
            base_item["reason"] = "Skipped automatically because sender is marked operational/blocked."
        else:
            await _emit_sync_progress(
                on_progress,
                {
                    "stage": "drafting",
                    "percent": 77 + int(18 * idx / max(1, total_cand)),
                    "label": f"Drafting AI Reply ({idx}/{total_cand})",
                    "detail": (
                        f"Generating reply draft for {sender_name}"
                        + (" (rescued from Spam)" if from_spam else "")
                        + (f" · Linked {identity.get('lead_code')}" if identity.get("lead_code") else "")
                    ),
                    "active": True,
                    "connected": True,
                    "account_email": account_email,
                    "fetched_count": len(raw_items),
                    "skipped_count": skipped,
                    "processed_count": idx,
                    "total_candidates": total_cand,
                    "leads_created_count": leads_created,
                    "drafted_count": drafted,
                    "spam_rescued_count": spam_rescued,
                },
            )
            draft_text, draft_src = await build_reply_draft_for_email(
                item=base_item,
                identity=identity,
                classification=classification,
                sender_user=sender_user,
                organization_name=organization_name,
            )
            base_item["status"] = "pending"
            base_item["decision"] = "reply"
            base_item["draft"] = draft_text
            base_item["draft_source"] = draft_src
            base_item["auto_drafted"] = bool(draft_text)
            if from_spam and identity.get("auto_created"):
                base_item["reason"] = (
                    f"Rescued genuine lead ({identity.get('lead_code')}) from Spam & drafted 1-tap reply."
                )
            elif from_spam:
                base_item["reason"] = "Rescued customer email from Spam folder with AI reply draft ready."
            elif identity.get("auto_created"):
                base_item["reason"] = f"AI qualified genuine lead ({identity.get('lead_code')}) & drafted 1-tap reply."
            else:
                base_item["reason"] = "Synced from Gmail with AI reply draft ready for 1-tap approval."
            if draft_text:
                drafted += 1

        existing_keys.add(dedup_token)
        prepared.append(base_item)

    return {
        "ok": True,
        "connected": True,
        "reconnect_required": False,
        "connect_url": connect_url,
        "account_email": account_email,
        "fetched_count": len(raw_items),
        "skipped_count": skipped,
        "drafted_count": drafted,
        "leads_created_count": leads_created,
        "spam_rescued_count": spam_rescued,
        "referrals_count": referrals_count,
        "thank_you_auto_sent_count": thank_you_sent_count,
        "bookings_synced_count": bookings_synced_count,
        "meeting_requests_count": meeting_requests_count,
        "partner_hits": partner_hits,
        "error": "",
        "prepared_items": prepared,
    }
