"""Real-time AI draft synthesis, CRM identity lookup, and priority/topic classification for AI Inbox."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import time
from collections.abc import AsyncIterator
from typing import Any

from app.connectors.crm_client import CrmApiClient, CrmClientError

try:
    from openai import AsyncOpenAI
except ImportError:  # pragma: no cover
    AsyncOpenAI = None

_SENSITIVE_TERMS = re.compile(
    r"\b(otp|password|aadhaar|aadhar|cvv|pan card|account number|payment|discount|"
    r"refund|invoice|legal|lawyer|court|contract|gst|upi|price|quote|kitna|cost|fees|rate)\b",
    re.IGNORECASE,
)
_URGENT_TERMS = re.compile(
    r"\b(urgent|asap|immediately|today|jaldi|turant|complaint|delay|overdue|cancel)\b",
    re.IGNORECASE,
)
_QUOTE_ORDER_TERMS = re.compile(
    r"\b(po|purchase\s+order|sales\s+order|proforma|pi|quotation|quote|dispatch|delivery|"
    r"estimate|proposal|boq|kharcha|bhav|daam|budget|"
    r"place\s+(?:an?\s+)?order|new\s+order|bulk\s+order|order\s+(?:qty|quantity|status|value|confirmation|booking|dena|karna|krna))\b",
    re.IGNORECASE,
)
_ENQUIRY_TERMS = re.compile(
    r"\b(enquiry|inquiry|interested|website|service|product|demo|meeting|project|proposal|software|app|"
    r"requirement|looking\s+for|chah(?:i)?ye|chahie|bnwan(?:i|a)|banwan(?:i|a)|lagwan(?:i|a)|"
    r"karwan(?:a|i)|krwan(?:a|i)|bhej(?:o|na)|batao|btao|btana|lena\s+(?:h|hai|he)|kharidna)\b",
    re.IGNORECASE,
)
_FOLLOWUP_TERMS = re.compile(
    r"\b(follow.?up|update|status|reminder|waiting|kab|when)\b",
    re.IGNORECASE,
)
_HINGLISH_TERMS = re.compile(
    r"\b(bhai|bhaiya|namaste|ji|haan|nahi|kya|kab|kaise|kitna|bhejo|bhejna|batao|btao|"
    r"chahiye|chahye|bnwani|banwani|banwana|lagwana|karwana|krwana|kharcha|krna|karna|"
    r"jaldi|plz|aapka|aap|dhanyavaad)\b",
    re.IGNORECASE,
)
_JOB_DIGEST_TERMS = re.compile(
    r"(new job:|job alert|daily_subscription_digest|unsubscribe from this alert|unsubscribe|alert preferences|"
    r"ready to interview|open to offers|closed to offers|view job|actively hiring|"
    r"update_candidate_state|team@hi\.wellfound\.com|wellfound\.com/jobs|saved search \d+|"
    r"view image:\s*\(https?://|beehiiv\.com|substack\.com|educative\.io|crio\.in|calendarhero\.com|"
    r"dev\.to|snapchat\.com|corporatefinanceinstitute\.com|vapidkeys\.com|alerts\.sbi\.bank\.in|"
    r"e-account statement|dear investor|dear valued customer|nse/insp|clearing corporation|securities balance|"
    r"kyc information|full disclaimer|information on your upcoming meeting)",
    re.IGNORECASE,
)

# Short TTL cache: (company_id, norm_handle_or_name) -> (ts, identity_dict)
_IDENTITY_CACHE: dict[tuple[int, str], tuple[float, dict[str, Any]]] = {}
_CACHE_TTL_SECONDS = 60.0


def classify_inbox_message(item: dict[str, Any], contact: dict[str, Any] | None = None) -> dict[str, str]:
    """Classify an inbox item into consistent CRM-friendly priority and topic buckets."""
    channel = str(item.get("channel") or "gmail").lower()
    raw_prio = str(item.get("priority") or "").lower()
    body = str(item.get("body") or "")
    combined = f"{item.get('subject') or ''}\n{body}"

    if raw_prio == "spam":
        return {
            "priority_level": "low",
            "priority_label": "Spam / Low",
            "topic_category": "general",
            "topic_label": "Spam Filtered",
        }

    if _JOB_DIGEST_TERMS.search(combined):
        return {
            "priority_level": "low",
            "priority_label": "Automated / Non-Lead",
            "topic_category": "general",
            "topic_label": "Automated Notice",
        }

    is_sensitive = raw_prio == "sensitive" or bool(_SENSITIVE_TERMS.search(body))
    is_urgent = raw_prio == "urgent" or bool(_URGENT_TERMS.search(body))
    is_quote_order = bool(_QUOTE_ORDER_TERMS.search(body))
    is_enquiry = bool(item.get("lead_status")) or bool(_ENQUIRY_TERMS.search(body))
    is_followup = bool(_FOLLOWUP_TERMS.search(body))

    if channel == "notification":
        topic_category, topic_label = "alert", "System Alert"
    elif is_sensitive and is_quote_order:
        topic_category, topic_label = "pricing_payment", "Pricing & PO"
    elif is_sensitive:
        topic_category, topic_label = "pricing_payment", "Pricing & Payment"
    elif is_quote_order:
        topic_category, topic_label = "quote_order", "Quotation / Order"
    elif is_enquiry:
        topic_category, topic_label = "enquiry", "New Enquiry"
    elif is_followup:
        topic_category, topic_label = "followup", "Follow-up"
    else:
        topic_category, topic_label = "general", "General"

    if is_urgent or is_sensitive:
        priority_level = "urgent"
        priority_label = "Urgent / Sensitive" if is_sensitive else "Urgent"
    elif is_quote_order or is_enquiry or (contact and contact.get("vip")):
        priority_level = "high"
        priority_label = "Priority Enquiry"
    else:
        priority_level = "normal"
        priority_label = "Normal"

    return {
        "priority_level": priority_level,
        "priority_label": priority_label,
        "topic_category": topic_category,
        "topic_label": topic_label,
    }


def _norm_phone(val: str) -> str:
    digits = re.sub(r"\D+", "", val or "")
    return digits[-10:] if len(digits) >= 7 else ""


def _contact_identity_fallback(sender: str, handle: str, contact: dict[str, Any] | None) -> dict[str, Any]:
    if contact and contact.get("role") == "business":
        return {
            "matched": True,
            "source": "approved_contact",
            "badge": "Approved Contact",
            "name": contact.get("name") or sender,
            "company": "",
            "handle": contact.get("handle") or handle,
            "lead_id": None,
            "lead_code": "",
            "lead_status": "",
            "assigned_to": "",
            "latest_quote": None,
        }
    if contact:
        role_lbl = "Operational Staff" if contact.get("role") == "operational" else "Blocked Contact"
        return {
            "matched": True,
            "source": str(contact.get("role") or "blocked"),
            "badge": role_lbl,
            "name": contact.get("name") or sender,
            "company": "",
            "handle": contact.get("handle") or handle,
            "lead_id": None,
            "lead_code": "",
            "lead_status": "",
            "assigned_to": "",
            "latest_quote": None,
        }
    return {
        "matched": False,
        "source": "unknown",
        "badge": "New / Unknown Sender",
        "name": sender,
        "company": "",
        "handle": handle,
        "lead_id": None,
        "lead_code": "",
        "lead_status": "",
        "assigned_to": "",
        "latest_quote": None,
    }


def get_cached_identity(company_id: int, handle: str, sender: str, contact: dict[str, Any] | None) -> dict[str, Any]:
    """Return cached live CRM identity immediately for list views without blocking."""
    key_str = (handle or sender or "").strip().lower()
    if company_id > 0 and key_str:
        cached = _IDENTITY_CACHE.get((company_id, key_str))
        if cached and (time.monotonic() - cached[0]) < _CACHE_TTL_SECONDS:
            return dict(cached[1])
    return _contact_identity_fallback(sender, handle, contact)


async def resolve_crm_identity(
    *,
    company_id: int,
    crm_token: str | None,
    sender: str,
    handle: str,
    contact: dict[str, Any] | None = None,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Resolve live CRM Lead + latest Quotation identity by phone, email, or sender name."""
    fallback = _contact_identity_fallback(sender, handle, contact)
    if company_id <= 0 or not crm_token:
        return fallback

    key_str = (handle or sender or "").strip().lower()
    cache_key = (company_id, key_str)
    if not force_refresh and key_str:
        cached = _IDENTITY_CACHE.get(cache_key)
        if cached and (time.monotonic() - cached[0]) < _CACHE_TTL_SECONDS:
            return dict(cached[1])

    client = CrmApiClient(crm_token=crm_token, company_id=company_id)
    norm_handle_phone = _norm_phone(handle)
    norm_handle_email = handle.strip().lower() if "@" in (handle or "") else ""
    queries = [q for q in [norm_handle_email, norm_handle_phone, sender.strip()] if q]
    matched_lead: dict[str, Any] | None = None

    for q in queries:
        try:
            res = await client.list_leads(limit=10, query=q)
            items = (res.get("data") or {}).get("items") or []
        except CrmClientError:
            items = []
        for ld in items:
            ld_email = str(ld.get("email") or "").strip().lower()
            ld_phone = _norm_phone(str(ld.get("mobile") or ""))
            ld_name = str(ld.get("name") or "").strip().lower()
            if (
                (norm_handle_email and ld_email == norm_handle_email)
                or (norm_handle_phone and ld_phone and ld_phone == norm_handle_phone)
                or (sender.strip() and ld_name == sender.strip().lower())
            ):
                matched_lead = ld
                break
        if matched_lead:
            break

    if not matched_lead:
        if key_str:
            _IDENTITY_CACHE[cache_key] = (time.monotonic(), fallback)
        return fallback

    latest_quote: dict[str, Any] | None = None
    q_search = str(matched_lead.get("company") or matched_lead.get("name") or "").strip()
    if q_search:
        try:
            q_res = await client.list_quotations(limit=5, query=q_search)
            q_items = (q_res.get("data") or {}).get("items") or []
            if q_items:
                top_q = q_items[0]
                latest_quote = {
                    "id": top_q.get("id"),
                    "quote_number": top_q.get("quote_number") or f"QT-{top_q.get('id')}",
                    "status": top_q.get("status") or "",
                    "grand_total": top_q.get("grand_total") or top_q.get("total") or "",
                }
        except CrmClientError:
            latest_quote = None

    lead_code = str(matched_lead.get("lead_code") or f"LD-{matched_lead.get('id')}")
    company_name = str(matched_lead.get("company") or "").strip()
    identity: dict[str, Any] = {
        "matched": True,
        "source": "crm_lead",
        "badge": f"CRM {lead_code}" + (f" · {company_name}" if company_name else ""),
        "lead_id": matched_lead.get("id"),
        "lead_code": lead_code,
        "name": matched_lead.get("name") or sender,
        "company": company_name,
        "lead_status": matched_lead.get("status") or "New Lead",
        "assigned_to": matched_lead.get("assigned_to_name") or "",
        "phone": matched_lead.get("mobile") or "",
        "email": matched_lead.get("email") or "",
        "handle": handle or matched_lead.get("mobile") or matched_lead.get("email") or "",
        "approved_contact": bool(contact and contact.get("role") == "business"),
        "latest_quote": latest_quote,
    }
    if key_str:
        now_m = time.monotonic()
        if len(_IDENTITY_CACHE) > 2000:
            expired = [k for k, (ts, _) in list(_IDENTITY_CACHE.items()) if (now_m - ts) >= _CACHE_TTL_SECONDS]
            for k in expired:
                _IDENTITY_CACHE.pop(k, None)
            if len(_IDENTITY_CACHE) > 2000:
                for k in list(_IDENTITY_CACHE.keys())[:500]:
                    _IDENTITY_CACHE.pop(k, None)
        _IDENTITY_CACHE[cache_key] = (now_m, identity)
    return identity


def _format_signoff(sender_user: str = "", organization_name: str = "", *, hindi: bool = False) -> str:
    user = (sender_user or "").strip()
    org = (organization_name or "").strip()
    closing = "Dhanyavaad," if hindi else "Regards,"
    if user and org:
        return f"{closing}\n{user}\n{org}"
    if org:
        return f"{closing}\n{org}"
    if user:
        return f"{closing}\n{user}"
    return f"{closing}\nSales Team"


def _sanitize_draft_signature(
    text: str,
    sender_user: str = "",
    organization_name: str = "",
    *,
    hindi: bool = False,
) -> str:
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    user = (sender_user or "").strip()
    org = (organization_name or "").strip()
    signoff = _format_signoff(user, org, hindi=hindi)

    # Replace any leaked internal assistant / placeholder brand names
    cleaned = re.sub(
        r"(?im)(?:thanks\s+from|from|regards,?|best\s+regards,?|warm\s+regards,?)\s*(?:\n\s*)?(?:wesal\.?ai|jarvis|ai\s+assistant)\b.*$",
        "",
        cleaned,
        flags=re.DOTALL,
    ).strip()
    cleaned = re.sub(r"\b(?:wesal\.?ai|jarvis)\b", org or user or "our team", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\[(?:your\s+name|sender\s+name)\]", user or "Sales Representative", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"\[(?:company\s+name|organization(?:\s+name)?)\]", org or "Our Company", cleaned, flags=re.IGNORECASE
    )

    has_user = bool(user and user.lower() in cleaned.lower())
    has_org = bool(org and org.lower() in cleaned.lower())
    if (user or org) and not (has_user and (not org or has_org)):
        cleaned = f"{cleaned}\n\n{signoff}"
    return cleaned.strip()


def _fallback_contextual_draft(
    *,
    sender: str,
    body: str,
    tone: str,
    identity: dict[str, Any],
    classification: dict[str, str],
    sender_user: str = "",
    organization_name: str = "",
) -> str:
    first = (identity.get("name") or sender or "there").strip().split()[0]
    quote = identity.get("latest_quote") or {}
    quote_ref = f" (Ref: {quote['quote_number']})" if quote.get("quote_number") else ""
    is_hindi_or_hinglish = tone == "friendly_hinglish" or (
        tone not in {"formal_english", "short_whatsapp"}
        and (bool(re.search(r"[\u0900-\u097F]", body)) or bool(_HINGLISH_TERMS.search(body)))
    )
    is_sensitive = classification.get("topic_category") == "pricing_payment"
    signoff = _format_signoff(sender_user, organization_name, hindi=is_hindi_or_hinglish)

    if tone == "short_whatsapp":
        core = (
            f"Hi {first}, thanks for your message{quote_ref}. "
            "Checking your request now and will share the exact update shortly."
        )
        return f"{core}\n\n{signoff}"

    if tone == "payment_po_followup":
        core = (
            f"Hello {first}, following up regarding your PO / payment update{quote_ref}. "
            "Our team is verifying exact invoice and payment figures against your CRM quotation before confirming."
        )
        return f"{core}\n\n{signoff}"

    if is_hindi_or_hinglish:
        if tone == "quote_followup" and quote_ref:
            core = (
                f"Namaste {first} ji, aapke quotation{quote_ref} ke regarding follow-up ke liye dhanyavaad. "
                "Hum details verify karke aapko exact next step aur confirmation jaldi share kar rahe hain."
            )
            return f"{core}\n\n{signoff}"
        if is_sensitive or tone == "confirm_details":
            core = (
                f"Namaste {first} ji, aapka message mil gaya hai{quote_ref}. "
                "Pricing aur exact terms team se verify karne ke baad hi hum final confirmation share karenge, taaki koi galti na ho."
            )
            return f"{core}\n\n{signoff}"
        core = (
            f"Namaste {first} ji, message ke liye shukriya{quote_ref}. "
            "Main ispar check karke aapko turant update deta hoon."
        )
        return f"{core}\n\n{signoff}"

    if tone == "quote_followup" and quote_ref:
        core = (
            f"Hello {first}, thank you for reaching out regarding your quotation{quote_ref}. "
            "I am reviewing the current status with our team and will confirm the next step shortly."
        )
        return f"{core}\n\n{signoff}"
    if is_sensitive or tone == "confirm_details":
        core = (
            f"Hello {first}, thank you for your message{quote_ref}. "
            "Our team is verifying the exact pricing, quantities, and terms from your CRM record before confirming — we will send a confirmed update shortly."
        )
        return f"{core}\n\n{signoff}"
    core = (
        f"Hello {first}, thank you for contacting us{quote_ref}. "
        "We have received your message and will follow up with the exact next step shortly."
    )
    return f"{core}\n\n{signoff}"


async def stream_realtime_reply_draft(
    *,
    item: dict[str, Any],
    identity: dict[str, Any],
    classification: dict[str, str],
    tone: str = "professional",
    instruction: str = "",
    system_prompt: str = "",
    model_name: str = "gpt-4o-mini",
    sender_user: str = "",
    organization_name: str = "",
) -> AsyncIterator[dict[str, Any]]:
    """Yield SSE event dicts (`chunk` deltas followed by `done`) for real-time AI reply drafting."""
    sender = str(item.get("sender") or "Customer")
    channel = str(item.get("channel") or "whatsapp")
    body = str(item.get("body") or "")
    is_hinglish = tone == "friendly_hinglish" or (
        tone not in {"formal_english", "short_whatsapp"}
        and (bool(re.search(r"[\u0900-\u097F]", body)) or bool(_HINGLISH_TERMS.search(body)))
    )
    rep_name = (sender_user or "").strip() or "Sales Representative"
    org_name = (organization_name or "").strip() or "Our Company"
    signoff_example = _format_signoff(rep_name, org_name, hindi=is_hinglish)

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if AsyncOpenAI is not None and api_key:
        quote = identity.get("latest_quote") or {}
        crm_ctx_lines = [
            f"- Channel: {channel}",
            f"- Sender Representative: {rep_name}",
            f"- Organization / Company: {org_name}",
            f"- Customer Name: {identity.get('name') or sender}",
            f"- CRM Identity: {identity.get('badge') or 'Unknown'}",
            f"- Priority/Topic: {classification.get('priority_label')} / {classification.get('topic_label')}",
        ]
        if identity.get("company"):
            crm_ctx_lines.append(f"- Customer Company: {identity['company']}")
        if identity.get("lead_status"):
            crm_ctx_lines.append(f"- CRM Lead Stage: {identity['lead_status']}")
        if quote.get("quote_number"):
            crm_ctx_lines.append(
                f"- Linked CRM Quotation: {quote['quote_number']} (Status: {quote.get('status') or 'Active'})"
            )

        tone_guide = {
            "professional": "Clear, concise, polite business tone matching the customer's language.",
            "formal_english": "Formal, crisp English business reply. Never switch to Hindi.",
            "friendly_hinglish": "Warm, polite conversational Hinglish (Latin script Hindi + English) suitable for Indian B2B WhatsApp.",
            "short_whatsapp": "Ultra-short 2-sentence WhatsApp message that gets straight to the point.",
            "payment_po_followup": "Polite Payment / PO follow-up strictly referencing verified quote and payment details without changing numbers.",
            "confirm_details": "Politely acknowledge receipt and ask/confirm missing PO, quantity, or pricing details without guessing any figures.",
            "quote_followup": "Polite follow-up referencing the linked quotation status cleanly.",
        }.get(tone, "Clear, concise business tone.")

        user_prompt = (
            "Write a short, helpful reply to this incoming customer message.\n"
            "STRICT SAFETY & IDENTITY RULES:\n"
            "1. NEVER invent prices, discounts, tax rates, or confirmed delivery dates not explicitly given below.\n"
            "2. Reply in the SAME language the customer used (unless Friendly Hinglish tone is selected).\n"
            "3. Keep the body under 80 words, warm, accurate, and ready to send after human approval.\n"
            f"4. ALWAYS sign off cleanly using this exact sender & organization identity:\n{signoff_example}\n"
            "5. NEVER mention Wesal.ai, JARVIS, or any AI tool/assistant name anywhere in the reply.\n"
            f"6. Tone: {tone_guide}\n"
            + (f"7. Extra user instruction: {instruction.strip()}\n" if instruction.strip() else "")
            + "\nVerified CRM Context:\n"
            + "\n".join(crm_ctx_lines)
            + f"\n\nCustomer Message:\n{body}"
        )

        try:
            client = AsyncOpenAI(api_key=api_key, timeout=20.0)
            sys_msg = (
                f"You write customer-facing replies on behalf of {rep_name} at {org_name}. "
                "Never refer to Wesal.ai, JARVIS, or an AI assistant. Keep every commitment accurate."
            )
            stream = await client.chat.completions.create(
                model=os.getenv("OPENAI_MODEL", model_name or "gpt-4o-mini"),
                messages=[
                    {"role": "system", "content": sys_msg},
                    {"role": "user", "content": user_prompt},
                ],
                max_completion_tokens=220,
                stream=True,
            )
            chunks: list[str] = []
            async for event in stream:
                delta = event.choices[0].delta.content if event.choices else None
                if delta:
                    chunks.append(delta)
                    yield {"type": "delta", "chunk": delta}
            raw_text = "".join(chunks).strip()
            full_text = _sanitize_draft_signature(
                raw_text,
                rep_name,
                org_name,
                hindi=is_hinglish,
            )
            if full_text:
                yield {"type": "done", "draft": full_text, "source": "ai"}
                return
        except Exception as exc:
            # Fall back smoothly to deterministic CRM-aware draft streaming
            logging.getLogger(__name__).debug("Streaming draft fallback triggered: %s", exc)

    fallback_text = _fallback_contextual_draft(
        sender=sender,
        body=body,
        tone=tone,
        identity=identity,
        classification=classification,
        sender_user=sender_user,
        organization_name=organization_name,
    )
    words = fallback_text.split(" ")
    for idx, word in enumerate(words):
        piece = word + (" " if idx < len(words) - 1 else "")
        yield {"type": "delta", "chunk": piece}
        await asyncio.sleep(0.012)
    yield {"type": "done", "draft": fallback_text, "source": "local"}
