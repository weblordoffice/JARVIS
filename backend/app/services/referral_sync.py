"""Partner & Networking Referral Workflow: Multi-Lead Creation, Client Intro & Auto Thank-You Reply."""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import datetime
from typing import Any

from app.connectors.crm_client import CrmApiClient, CrmClientError
from app.services.inbox_ai import _sanitize_draft_signature
from app.services.referral_intelligence import (
    INDUSTRY_PRESETS,
    deep_analyze_unstructured_referral,
    infer_company_referral_profile,
)

_LOG = logging.getLogger(__name__)


def default_referral_settings() -> dict[str, Any]:
    preset = INDUSTRY_PRESETS["software_it"]
    return {
        "enabled": True,
        "scan_all_emails": True,
        "auto_create_referral_leads": True,
        "auto_send_thank_you": True,
        "auto_draft_client_outreach": True,
        "industry_key": "software_it",
        "industry_label": preset["label"],
        "target_deal_types": list(preset["deal_types"][:4]),
        "work_description": preset["default_description"],
        "partner_emails": [],
        "auto_configured": False,
        "manual_override": False,
        "inferred_source": "",
        "inferred_summary": "",
    }


def _normalize_partner_entry(entry: Any) -> dict[str, Any] | None:
    if isinstance(entry, str):
        em = entry.strip().lower()
        if not em or ("@" not in em and len(re.sub(r"\D+", "", em)) < 8):
            return None
        return {
            "email": em,
            "name": "",
            "group_tag": "Partner Referral",
            "referrals_count": 0,
            "leads_created_count": 0,
            "last_referral_at": "",
        }
    if not isinstance(entry, dict):
        return None
    em = str(entry.get("email") or entry.get("handle") or "").strip().lower()
    if not em or ("@" not in em and len(re.sub(r"\D+", "", em)) < 8):
        return None
    return {
        "email": em[:120],
        "name": str(entry.get("name") or "").strip()[:80],
        "group_tag": str(entry.get("group_tag") or "Partner Referral").strip()[:50] or "Partner Referral",
        "referrals_count": int(entry.get("referrals_count") or 0),
        "leads_created_count": int(entry.get("leads_created_count") or 0),
        "last_referral_at": str(entry.get("last_referral_at") or "").strip()[:40],
    }


def normalize_referral_settings(
    raw: dict[str, Any] | None,
    *,
    preserve_stats_from: dict[str, Any] | None = None,
) -> dict[str, Any]:
    base = default_referral_settings()
    src = raw if isinstance(raw, dict) else {}

    ind_key = str(src.get("industry_key") or base["industry_key"]).strip().lower()
    if ind_key not in INDUSTRY_PRESETS:
        ind_key = "custom"
    preset = INDUSTRY_PRESETS[ind_key]

    ind_label = str(src.get("industry_label") or "").strip()[:100]
    if not ind_label or (ind_key != "custom" and ind_label == "Custom Industry"):
        ind_label = preset["label"]

    raw_deals = src.get("target_deal_types")
    deals: list[str] = []
    if isinstance(raw_deals, list):
        seen_d: set[str] = set()
        for item in raw_deals:
            clean = str(item or "").strip()[:60]
            if clean and clean.lower() not in seen_d:
                seen_d.add(clean.lower())
                deals.append(clean)
    if not deals and ind_key != "custom":
        deals = list(preset["deal_types"][:4])

    work_desc = str(src.get("work_description") if "work_description" in src else base["work_description"]).strip()[
        :800
    ]
    if not work_desc and ind_key != "custom":
        work_desc = preset["default_description"]

    prev_stats: dict[str, dict[str, Any]] = {}
    if isinstance(preserve_stats_from, dict):
        for p in preserve_stats_from.get("partner_emails") or []:
            if isinstance(p, dict) and p.get("email"):
                prev_stats[str(p["email"]).strip().lower()] = p

    raw_partners = src.get("partner_emails")
    partners: list[dict[str, Any]] = []
    seen_p: set[str] = set()
    if isinstance(raw_partners, list):
        for p in raw_partners:
            norm = _normalize_partner_entry(p)
            if norm and norm["email"] not in seen_p:
                seen_p.add(norm["email"])
                old = prev_stats.get(norm["email"])
                if old:
                    norm["referrals_count"] = max(norm["referrals_count"], int(old.get("referrals_count") or 0))
                    norm["leads_created_count"] = max(
                        norm["leads_created_count"], int(old.get("leads_created_count") or 0)
                    )
                    if not norm["last_referral_at"]:
                        norm["last_referral_at"] = str(old.get("last_referral_at") or "")
                partners.append(norm)

    return {
        "enabled": bool(src.get("enabled", base["enabled"])),
        "scan_all_emails": bool(src.get("scan_all_emails", base["scan_all_emails"])),
        "auto_create_referral_leads": bool(src.get("auto_create_referral_leads", base["auto_create_referral_leads"])),
        "auto_send_thank_you": bool(src.get("auto_send_thank_you", base["auto_send_thank_you"])),
        "auto_draft_client_outreach": bool(src.get("auto_draft_client_outreach", base["auto_draft_client_outreach"])),
        "industry_key": ind_key,
        "industry_label": ind_label,
        "target_deal_types": deals[:16],
        "work_description": work_desc,
        "partner_emails": partners[:100],
        "auto_configured": bool(src.get("auto_configured", False)),
        "manual_override": bool(src.get("manual_override", False)),
        "inferred_source": str(src.get("inferred_source") or "").strip()[:30],
        "inferred_summary": str(src.get("inferred_summary") or "").strip()[:200],
    }


def match_saved_partner(settings: dict[str, Any], handle: str) -> dict[str, Any] | None:
    clean = (handle or "").strip().lower()
    digits = re.sub(r"\D+", "", clean)[-10:]
    if not clean:
        return None
    for p in settings.get("partner_emails") or []:
        if not isinstance(p, dict):
            continue
        p_val = str(p.get("email") or "").strip().lower()
        if not p_val:
            continue
        if p_val == clean:
            return dict(p)
        p_digits = re.sub(r"\D+", "", p_val)[-10:]
        if digits and len(digits) >= 10 and p_digits == digits:
            return dict(p)
    return None


async def analyze_referral_message(
    *,
    sender_name: str,
    sender_handle: str,
    subject: str,
    body: str,
    channel: str,
    settings: dict[str, Any],
    partner_match: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Delegate deep structured & messy-unstructured referral analysis to referral_intelligence."""
    return await deep_analyze_unstructured_referral(
        sender_name=sender_name,
        sender_handle=sender_handle,
        subject=subject,
        body=body,
        channel=channel,
        settings=settings,
        partner_match=partner_match,
    )


def build_referrer_thank_you_draft(
    *,
    referrer_name: str,
    prospects: list[dict[str, Any]],
    created_leads: list[dict[str, Any]],
    industry_match: bool,
    industry_label: str,
    sender_user: str,
    organization_name: str,
    channel: str,
    body_text: str,
) -> str:
    """Draft a warm Thank-You reply back to the referrer citing referred clients / CRM leads."""
    del channel
    first = (referrer_name or "Partner").strip().split()[0]
    hindi = bool(
        re.search(
            r"[\u0900-\u097F]|\b(bhai|ji|mera|mere|dost|client|baat|aap|dhanyawad|nam|chahye|bnwani)\b",
            body_text.lower(),
        )
    )
    client_names = [
        f"{p.get('name')}" + (f" ({p.get('company')})" if p.get("company") else "")
        for p in prospects[:3]
        if p.get("name")
    ]
    clients_str = ", ".join(client_names) if client_names else "your referral"
    codes = [str(ld.get("lead_code")) for ld in created_leads if ld.get("lead_code")]
    crm_note = f" (CRM Ref: {', '.join(codes)})" if codes else ""

    if not industry_match:
        msg = (
            f"Hi {first},\n\n"
            f"Thank you so much for thinking of us and sharing {clients_str}! "
            f"Right now our core focus is {industry_label}, so this requirement sits slightly outside our scope — "
            f"still really appreciate you sending business our way."
        )
    elif hindi:
        msg = (
            f"Namaste {first} ji,\n\n"
            f"Bahut bahut dhanyavaad {clients_str} ka referral share karne ke liye! "
            f"Humne unki detail CRM me add kar li hai{crm_note} aur humari team turant unse connect kar rahi hai. "
            f"Aapke support ke liye dil se shukriya!"
        )
    else:
        msg = (
            f"Hi {first},\n\n"
            f"Thank you so much for referring {clients_str} to {organization_name or 'us'}! "
            f"We have logged the enquiry in our CRM{crm_note} and are reaching out to them right away. "
            f"We truly appreciate the trust and support."
        )
    return _sanitize_draft_signature(msg, sender_user or "Sales Team", organization_name or "Our Company")


def build_referred_client_outreach_draft(
    *,
    prospect: dict[str, Any],
    referrer_name: str,
    organization_name: str,
    sender_user: str,
) -> str:
    """Prepare warm introductory outreach draft for the referred client referencing the partner."""
    c_first = (str(prospect.get("name") or "there").strip().split()[0]) or "there"
    req_txt = str(prospect.get("requirement") or "your upcoming project requirement").strip()
    if len(req_txt) > 140:
        req_txt = req_txt[:137].rstrip() + "..."
    ref = (referrer_name or "our partner").strip()
    org = (organization_name or "our team").strip()
    msg = (
        f"Hello {c_first},\n\n"
        f"{ref} shared your contact with us at {org} regarding {req_txt}.\n\n"
        f"We would love to understand your exact requirements and share how we can help. "
        f"Could you let me know a convenient time for a quick 10-minute call today or tomorrow?"
    )
    return _sanitize_draft_signature(msg, sender_user or "Sales Team", org)


async def send_referral_reply_via_crm(
    *,
    crm_token: str,
    company_id: int,
    channel: str,
    recipient_handle: str,
    recipient_name: str,
    subject: str,
    body_text: str,
    lead_id: int | None = None,
    thread_id: str = "",
    in_reply_to: str = "",
    case_id: str = "referral_auto",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Dispatch referral Thank-You or client outreach through CRM connected Email / WhatsApp."""
    crm_channel = "email" if channel in {"gmail", "email"} else "whatsapp"
    clean_to = (recipient_handle or "").strip()
    if not clean_to or not body_text.strip():
        return {"ok": False, "error": "Missing recipient or message body."}

    client = CrmApiClient(crm_token=str(crm_token), company_id=company_id)
    try:
        ch_res = await client.get_channel_status()
        ch_data = (ch_res.get("data") or {}) if isinstance(ch_res, dict) else {}
        ch_info = ch_data.get(crm_channel) if isinstance(ch_data.get(crm_channel), dict) else {}
        if not ch_info.get("connected"):
            return {"ok": False, "error": f"{crm_channel.title()} channel is not connected in CRM."}

        from_acct = str(
            ch_info.get("email") or ch_info.get("display_phone") or ch_info.get("display_name") or crm_channel
        )
        payload: dict[str, Any] = {
            "channel": crm_channel,
            "recipient": clean_to,
            "recipient_name": (recipient_name or clean_to)[:80],
            "subject": subject[:250],
            "body": body_text.strip(),
            "lead_id": lead_id,
            "case_id": case_id,
            "external_ref": idempotency_key
            or f"ref_{hashlib.sha256((clean_to + body_text).encode('utf-8')).hexdigest()[:16]}",
            "require_connected": True,
        }
        if crm_channel == "email":
            if in_reply_to:
                payload["in_reply_to"] = in_reply_to
            if thread_id:
                payload["thread_id"] = thread_id

        send_res = await client.send_message(payload)
        msg_data = send_res.get("data") if isinstance(send_res.get("data"), dict) else {}
        if msg_data.get("delivery_status") == "failed":
            return {"ok": False, "error": str(msg_data.get("error_message") or "Delivery failed.")}
        return {
            "ok": True,
            "crm_channel": crm_channel,
            "from_account": from_acct,
            "provider_message_id": str(msg_data.get("message_id") or msg_data.get("id") or ""),
        }
    except CrmClientError as exc:
        return {"ok": False, "error": exc.detail}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


async def process_referral_message(
    *,
    company_id: int,
    crm_token: str | None,
    channel: str,
    sender_name: str,
    sender_handle: str,
    subject: str,
    body: str,
    external_message_id: str = "",
    external_thread_id: str = "",
    sender_user: str = "Sales Team",
    organization_name: str = "Our Company",
    referral_settings: dict[str, Any] | None = None,
    emergency_stop: bool = False,
    create_lead_fn: Any = None,
) -> dict[str, Any]:
    """Unified referral processing pipeline across Email (Inbox & Spam) and WhatsApp / manual messages."""
    settings = normalize_referral_settings(referral_settings)
    if not settings.get("enabled", True):
        return {"is_referral": False}

    partner_match = match_saved_partner(settings, sender_handle)
    if partner_match is None:
        if not settings.get("scan_all_emails", True):
            return {"is_referral": False}
        if channel in {"gmail", "email"}:
            from app.services.email_sync import is_ignorable_automated_email

            if is_ignorable_automated_email(sender_handle, subject, body):
                return {"is_referral": False}

    analysis = await analyze_referral_message(
        sender_name=sender_name,
        sender_handle=sender_handle,
        subject=subject,
        body=body,
        channel=channel,
        settings=settings,
        partner_match=partner_match,
    )
    if not analysis.get("is_referral"):
        return {"is_referral": False, "analysis": analysis}

    if create_lead_fn is None:
        from app.services.email_sync import create_crm_lead_from_email

        create_lead_fn = create_crm_lead_from_email

    referrer = analysis.get("referrer") or {}
    ref_name = str(referrer.get("name") or sender_name or sender_handle).strip()
    ref_group = str(referrer.get("group_tag") or (partner_match or {}).get("group_tag") or "Partner Referral").strip()
    prospects = list(analysis.get("referred_prospects") or [])
    ind_match = bool(analysis.get("industry_match", True))
    conf = float(analysis.get("confidence") or 0.0)

    created_leads: list[dict[str, Any]] = []
    if (
        ind_match
        and crm_token
        and settings.get("auto_create_referral_leads", True)
        and not emergency_stop
        and conf >= 0.72
    ):
        for pr in prospects:
            if not (pr.get("email") or pr.get("mobile")):
                continue
            ref_req = (
                f"Referred by {ref_name} ({sender_handle}, {ref_group}). "
                f"Requirement: {pr.get('requirement') or body[:300]}"
            )
            res = await create_lead_fn(
                company_id=company_id,
                crm_token=str(crm_token),
                sender_name=str(pr.get("name") or "Referred Client"),
                sender_email=str(pr.get("email") or ""),
                subject=subject,
                body=ref_req,
                extracted={
                    "name": pr.get("name") or "Referred Client",
                    "company": pr.get("company") or "",
                    "mobile": pr.get("mobile") or "",
                    "email": pr.get("email") or "",
                    "city": pr.get("city") or "",
                    "lead_value": pr.get("lead_value") or "",
                    "requirement": ref_req,
                },
                source_label=ref_group[:100] or "Partner Referral",
                auto_created=True,
            )
            if res.get("ok") and isinstance(res.get("crm_identity"), dict):
                ident = res["crm_identity"]
                pr["lead_id"] = ident.get("lead_id")
                pr["lead_code"] = ident.get("lead_code")
                pr["auto_created"] = True
                created_leads.append(ident)

    thank_you_draft = build_referrer_thank_you_draft(
        referrer_name=ref_name,
        prospects=prospects,
        created_leads=created_leads,
        industry_match=ind_match,
        industry_label=str(settings.get("industry_label") or ""),
        sender_user=sender_user,
        organization_name=organization_name,
        channel=channel,
        body_text=body,
    )

    outreach_drafts: list[dict[str, Any]] = []
    if ind_match and settings.get("auto_draft_client_outreach", True):
        for idx, pr in enumerate(prospects):
            pr_email = str(pr.get("email") or "").strip()
            pr_mobile = str(pr.get("mobile") or "").strip()
            pref_ch = (
                "whatsapp"
                if (pr_mobile and not pr_email) or (pr_mobile and channel == "whatsapp")
                else ("email" if pr_email else "whatsapp")
            )
            outreach_drafts.append(
                {
                    "prospect_index": idx,
                    "name": pr.get("name") or "Referred Client",
                    "company": pr.get("company") or "",
                    "email": pr_email,
                    "mobile": pr_mobile,
                    "preferred_channel": pref_ch,
                    "lead_id": pr.get("lead_id"),
                    "lead_code": pr.get("lead_code") or "",
                    "subject": f"Reaching out via {ref_name} — {organization_name or 'Introduction'}",
                    "draft": build_referred_client_outreach_draft(
                        prospect=pr,
                        referrer_name=ref_name,
                        organization_name=organization_name,
                        sender_user=sender_user,
                    ),
                    "sent": False,
                    "sent_at": "",
                    "sent_channel": "",
                }
            )

    thank_you_auto_sent = False
    thank_you_delivery: dict[str, Any] = {}
    if (
        ind_match
        and settings.get("auto_send_thank_you", True)
        and not emergency_stop
        and crm_token
        and sender_handle
        and (created_leads or conf >= 0.80)
    ):
        reply_subj = (
            subject
            if str(subject or "").lower().startswith("re:")
            else (f"Re: {subject}" if subject else f"Thank you for referring to {organization_name}")
        )
        lead_id_first = int(created_leads[0]["lead_id"]) if created_leads and created_leads[0].get("lead_id") else None
        deliv = await send_referral_reply_via_crm(
            crm_token=str(crm_token),
            company_id=company_id,
            channel=channel,
            recipient_handle=sender_handle,
            recipient_name=ref_name,
            subject=reply_subj,
            body_text=thank_you_draft,
            lead_id=lead_id_first,
            thread_id=external_thread_id,
            in_reply_to=external_message_id,
            case_id=f"referral_{hashlib.sha256((sender_handle + body[:60]).encode('utf-8')).hexdigest()[:12]}",
            idempotency_key=f"wesal_ref_ty_{hashlib.sha256((str(company_id) + sender_handle + (external_message_id or body[:80])).encode('utf-8')).hexdigest()[:18]}",
        )
        thank_you_delivery = deliv
        if deliv.get("ok"):
            thank_you_auto_sent = True

    first_lead = created_leads[0] if created_leads else None
    partner_badge = f"Referral · {ref_group}"
    crm_identity: dict[str, Any] = {
        "matched": True,
        "source": "referral_partner",
        "badge": (
            f"{partner_badge} · {first_lead.get('lead_code')}"
            if first_lead and first_lead.get("lead_code")
            else partner_badge
        ),
        "is_referral": True,
        "partner_name": ref_name,
        "partner_handle": sender_handle,
        "partner_group": ref_group,
        "saved_partner": partner_match is not None,
        "lead_id": first_lead.get("lead_id") if first_lead else None,
        "lead_code": first_lead.get("lead_code") if first_lead else "",
        "name": ref_name,
        "company": referrer.get("company") or (first_lead.get("company") if first_lead else ""),
        "lead_status": "New Lead" if created_leads else "",
        "auto_created": bool(created_leads),
        "latest_quote": None,
    }

    referral_status = (
        "off_target"
        if not ind_match
        else ("thank_you_sent" if thank_you_auto_sent else ("leads_created" if created_leads else "referral_detected"))
    )

    referral_meta = {
        "is_referral": True,
        "referral_status": referral_status,
        "confidence": conf,
        "industry_match": ind_match,
        "industry_label": str(settings.get("industry_label") or ""),
        "reason": analysis.get("reason") or "",
        "referrer": referrer,
        "saved_partner": partner_match is not None,
        "referred_prospects": prospects,
        "created_leads": created_leads,
        "outreach_drafts": outreach_drafts,
        "thank_you_draft": thank_you_draft,
        "thank_you_auto_sent": thank_you_auto_sent,
        "thank_you_sent_at": datetime.now().isoformat() if thank_you_auto_sent else "",
        "thank_you_delivery": thank_you_delivery,
        "partner_increment": {
            "email": sender_handle.strip().lower(),
            "name": ref_name,
            "group_tag": ref_group,
            "leads_delta": len(created_leads),
        },
    }

    return {
        "is_referral": True,
        "referral_status": referral_status,
        "referral_meta": referral_meta,
        "crm_identity": crm_identity,
        "created_leads": created_leads,
        "thank_you_draft": thank_you_draft,
        "thank_you_auto_sent": thank_you_auto_sent,
        "thank_you_delivery": thank_you_delivery,
        "prospects_count": len(prospects),
        "leads_created_count": len(created_leads),
    }


def apply_referral_result_to_inbox_item(
    base_item: dict[str, Any],
    ref_res: dict[str, Any],
    *,
    organization_name: str = "Our Company",
    from_spam: bool = False,
) -> dict[str, Any]:
    """Stamp unified referral identity, CRM leads, Thank-You history, and client outreach drafts onto an inbox row."""
    meta = ref_res["referral_meta"]
    created_leads = ref_res.get("created_leads") or []
    thank_you_draft = str(ref_res.get("thank_you_draft") or "")
    auto_sent = bool(ref_res.get("thank_you_auto_sent"))
    deliv = ref_res.get("thank_you_delivery") or {}
    ref_name = str((meta.get("referrer") or {}).get("name") or base_item.get("sender") or "Partner")

    base_item["is_referral"] = True
    base_item["referral_status"] = ref_res["referral_status"]
    base_item["referral_meta"] = meta
    base_item["crm_identity"] = ref_res["crm_identity"]
    base_item["topic_category"] = "enquiry"
    base_item["topic_label"] = "Partner Referral"
    base_item["priority"] = "business"
    base_item["priority_level"] = "high"
    base_item["priority_label"] = "Referral Lead"
    base_item["lead_status"] = "new"
    base_item["decision"] = "reply"
    base_item["draft"] = thank_you_draft
    base_item["draft_source"] = "referral_ai"
    base_item["auto_drafted"] = bool(thank_you_draft)

    codes = ", ".join(str(ld.get("lead_code") or "") for ld in created_leads if ld.get("lead_code"))
    spam_note = " (rescued from Spam)" if from_spam else ""

    if auto_sent:
        sent_at = str(meta.get("thank_you_sent_at") or datetime.now().isoformat())
        base_item["status"] = "replied"
        history = base_item.setdefault("sent_history", [])
        history.append(
            {
                "id": f"sent_ref_{int(datetime.now().timestamp())}_{len(history) + 1}",
                "direction": "outbound",
                "body": thank_you_draft,
                "channel": str(base_item.get("channel") or "gmail"),
                "crm_channel": str(
                    deliv.get("crm_channel") or ("email" if base_item.get("channel") == "gmail" else "whatsapp")
                ),
                "sent_by": "Wesal.ai Auto Thank-You",
                "organization": organization_name,
                "from_account": str(deliv.get("from_account") or ""),
                "provider_message_id": str(deliv.get("provider_message_id") or ""),
                "sent_at": sent_at,
                "source": "referral_auto_thank_you",
            }
        )
        base_item["reason"] = (
            f"Referral{spam_note}: Created {len(created_leads)} CRM Lead(s) ({codes or 'saved'}) & auto-sent Thank-You reply to {ref_name}."
            if created_leads
            else f"Referral{spam_note} identified & auto-sent Thank-You reply to {ref_name}."
        )
    else:
        base_item["status"] = "pending"
        if not meta.get("industry_match", True):
            base_item["reason"] = (
                f"Referral detected from {ref_name}, but requirement sits outside configured Industry profile — polite reply drafted for 1-tap review."
            )
        elif created_leads:
            base_item["reason"] = (
                f"Referral{spam_note}: Created CRM Lead(s) ({codes}) & drafted Thank-You reply to {ref_name} for 1-tap review."
            )
        else:
            base_item["reason"] = (
                f"Referral{spam_note} from {ref_name} — add missing client phone/email in drawer to create CRM Lead & send Thank-You."
            )

    return base_item


__all__ = [
    "INDUSTRY_PRESETS",
    "analyze_referral_message",
    "apply_referral_result_to_inbox_item",
    "build_referred_client_outreach_draft",
    "build_referrer_thank_you_draft",
    "default_referral_settings",
    "infer_company_referral_profile",
    "match_saved_partner",
    "normalize_referral_settings",
    "process_referral_message",
    "send_referral_reply_via_crm",
]
