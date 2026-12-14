"""Day 12: Safe Deterministic Hinglish Voice & Shorthand Intent Normalization."""

from __future__ import annotations

import re
from typing import Any

_REF_TOKEN_RE = re.compile(r"\b(?:QT|PO|PI|SO|LD)[-/#]?\d[\w-]*\b", re.IGNORECASE)

_VOICE_PATTERNS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (
        re.compile(
            r"\b(pending\s+approval|approvals?\s*(dikhao|batao|btao|list|kya)|approve\s+karna)\b", re.IGNORECASE
        ),
        "pending_approvals",
        "Show all pending approvals waiting for review",
    ),
    (
        re.compile(
            r"\b(blocked\s*pos?|ruke\s*(?:hue|huye)?\s*pos?|mismatch\s*pos?|pos?\s*(?:dikhao|batao|btao|check)|aaj\s+ke\s+pos?)\b",
            re.IGNORECASE,
        ),
        "blocked_pos",
        "Show blocked Purchase Orders and mismatch cases needing review",
    ),
    (
        re.compile(r"\b(pi\s+banao|proforma\s*(invoice)?\s*banao|make\s+pi)\b", re.IGNORECASE),
        "create_proforma_invoice",
        "Prepare Proforma Invoice from the latest ready quotation",
    ),
    (
        re.compile(r"\b(hot\s*leads?|aaj\s+ki\s+(enquiry|lead)|new\s+leads?\s*(dikhao|batao|btao))\b", re.IGNORECASE),
        "hot_leads",
        "Show today's hot leads and new customer enquiries",
    ),
    (
        re.compile(r"\b(pending\s+quotes?|quotation\s*(status|dikhao|batao|btao))\b", re.IGNORECASE),
        "pending_quotations",
        "Show pending quotations awaiting customer response",
    ),
    (
        re.compile(r"\b(overdue|delay\s+cases?|late\s+follow.?up|aaj\s+ke\s+follow.?up)\b", re.IGNORECASE),
        "overdue_followups",
        "Show overdue follow-ups and delayed cases",
    ),
    (
        re.compile(r"\b(aaj\s+ka\s+kaam|my\s+day\s*(dikhao|batao)?|today\s+summary)\b", re.IGNORECASE),
        "daily_summary",
        "Summarize today's pending approvals, open leads, and urgent tasks",
    ),
    (
        re.compile(
            r"\b(overdue\s*(payment|collection|receivable)|aging\s*summary|paisa\s*(baaki|baki|pending))\b",
            re.IGNORECASE,
        ),
        "overdue_collections",
        "Show overdue receivables and aging summary",
    ),
    (
        re.compile(r"\b(revenue\s*forecast|monthly\s*revenue|sale[s]?\s*forecast|aaj\s*ka\s*revenue)\b", re.IGNORECASE),
        "revenue_forecast",
        "Forecast monthly revenue",
    ),
    (
        re.compile(
            r"\b(dispatch\s*(order|list)|order[s]?\s*(dispatch|bhej|ready)|kaunse\s+order\s+bhejne)\b", re.IGNORECASE
        ),
        "orders_for_dispatch",
        "Show orders due for dispatch",
    ),
    (
        re.compile(r"\b(team\s*leaderboard|top\s*sales|best\s*performer)\b", re.IGNORECASE),
        "team_leaderboard",
        "Weekly sales team leaderboard",
    ),
)


def _nav_pattern(noun_expr: str) -> re.Pattern[str]:
    """Match English/Hinglish navigation commands in prefix (`open X`) or suffix (`X kholo`) order."""
    return re.compile(
        rf"(?:\b(?:open|go\s+to|kholo)\s+(?:{noun_expr})\b|\b(?:{noun_expr})\s+(?:kholo|open)\b)",
        re.IGNORECASE,
    )


_UI_NAV_PATTERNS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (_nav_pattern(r"my\s*day|home|dashboard"), "home", "Open Main Dashboard"),
    (_nav_pattern(r"(?:ai\s*)?inbox"), "inbox", "Open AI Inbox"),
    (_nav_pattern(r"po\s*checker|cases?"), "cases", "Open Cases & PO Checker"),
    (_nav_pattern(r"approvals?|approval\s*center"), "approval", "Open Approvals Center"),
    (_nav_pattern(r"reports?|digest|csv"), "reports", "Open Activity Reports"),
    (_nav_pattern(r"sla|monitoring|delays?"), "monitoring", "Open SLA Monitoring"),
    (_nav_pattern(r"rules?|automation\s*rules?|safety"), "rules", "Open Automation Rules"),
    (_nav_pattern(r"exceptions?|recovery"), "exceptions", "Open Step Recovery"),
)

_HINGLISH_STATUS_RE = re.compile(r"\b(ka\s+status|ke\s+baare\s+me|dikhao|batao|btao|check\s+karo)\b", re.IGNORECASE)


def normalize_hinglish_voice_command(raw_text: str) -> dict[str, Any]:
    """Map spoken Hinglish phrases into clear English Desk queries while preserving exact ref codes."""
    text = str(raw_text or "").strip()
    if not text:
        return {"raw_text": "", "normalized_query": "", "matched_intent": None, "rewritten": False, "ui_action": None}

    refs = _REF_TOKEN_RE.findall(text)
    for nav_pat, screen, nav_label in _UI_NAV_PATTERNS:
        if nav_pat.search(text):
            return {
                "raw_text": text,
                "normalized_query": nav_label,
                "matched_intent": f"navigate_{screen}",
                "rewritten": True,
                "ui_action": {"type": "navigate", "screen": screen, "label": nav_label},
            }

    for pattern, intent_key, normalized in _VOICE_PATTERNS:
        if pattern.search(text):
            suffix = f" ({', '.join(refs)})" if refs else ""
            return {
                "raw_text": text,
                "normalized_query": f"{normalized}{suffix}".strip(),
                "matched_intent": intent_key,
                "rewritten": True,
                "ui_action": None,
            }

    if refs and _HINGLISH_STATUS_RE.search(text):
        return {
            "raw_text": text,
            "normalized_query": f"Show details and status for {', '.join(refs)}",
            "matched_intent": "record_status_lookup",
            "rewritten": True,
            "ui_action": None,
        }

    return {
        "raw_text": text,
        "normalized_query": text,
        "matched_intent": None,
        "rewritten": False,
        "ui_action": None,
    }


_HINGLISH_VOCAB_RE = re.compile(
    r"\b(kya|hai|hain|ruko|batao|btao|dikhao|kholo|aaj|kal|abhi|kitna|kitne|kaun|kaunse|"
    r"banao|bhejo|mera|apna|aapka|kaise|namaste|shukriya|dhanyavaad|haan|haanji|ji|karo|"
    r"chahiye|udhar|paisa|paise|iska|uska|unki|baare|suno|accha|theek|thik|sab)\b",
    re.IGNORECASE,
)
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

_FOLLOWUP_RE = re.compile(
    r"\b(uska|uski|uske|unka|unki|iska|iski|iske|inka|inki|aur\s+detail|aur\s+batao|"
    r"his|her|their|them|that\s+(?:lead|deal|quote|quotation|order|po|case|invoice|customer)|"
    r"same\s+(?:customer|lead|order|account)|more\s+details|tell\s+me\s+more|"
    r"haan\s+(?:banao|bhejo|karo)|yes\s+(?:create|send|do\s+it|proceed))\b",
    re.IGNORECASE,
)

_DOMAIN_RULES: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "write_action",
        re.compile(r"\b(create|draft|prepare|generate|make|banao|bhejo|send|approve|reject|update|assign|add)\b", re.I),
        "Drafting Safe CRM Action",
    ),
    (
        "approvals",
        re.compile(r"\b(approv\w*|pending\s+approval|review\s+queue|wait\w*\s+approval)\b", re.I),
        "Checking Pending Approvals",
    ),
    (
        "cases_po",
        re.compile(r"\b(po\b|purchase\s*order|case[s]?|blocked|mismatch|qc)\b", re.I),
        "Checking Cases & PO Checker",
    ),
    (
        "leads",
        re.compile(r"\b(lead[s]?|hot\s+lead|pipeline|enquiry|inquiry|prospect|follow[\s-]?up)\b", re.I),
        "Scanning Live CRM Leads",
    ),
    (
        "invoices_overdue",
        re.compile(r"\b(overdue|invoice[s]?|payment[s]?|receivable[s]?|collection[s]?|revenue|forecast|sales)\b", re.I),
        "Checking Accounts & Revenue",
    ),
    (
        "orders",
        re.compile(r"\b(order[s]?|dispatch|delivery|shipment|bhej)\b", re.I),
        "Checking Orders & Dispatch",
    ),
    (
        "quotations_pi",
        re.compile(r"\b(pi\b|proforma|quote[s]?|quotation[s]?)\b", re.I),
        "Checking Quotations & PI",
    ),
)

_ACK_PHRASES: dict[str, dict[str, str]] = {
    "hinglish": {
        "write_action": "Bilkul, ruko — main aapka CRM check karke draft prepare kar raha hoon, aap confirm kar dena.",
        "approvals": "Haanji ek second ruko, main aapke pending approvals check karke batata hoon.",
        "cases_po": "Theek hai ruko, main PO aur cases file check karke batata hoon.",
        "leads": "Haan ek second ruko, main CRM me aapki hot leads aur pipeline dekh raha hoon.",
        "invoices_overdue": "Ek second dijiye, main accounts, overdue payments aur revenue numbers check kar raha hoon.",
        "orders": "Ruko, main aapke active orders aur dispatch list check karke batata hoon.",
        "quotations_pi": "Haanji ruko, main quotations aur PI details check kar raha hoon.",
        "general": "Haan ruko, main abhi aapka CRM check karke batata hoon.",
    },
    "english": {
        "write_action": "Sure, give me a second — checking CRM and preparing the draft for your confirmation.",
        "approvals": "Hold on a moment, let me check your pending approvals in CRM.",
        "cases_po": "One second, I'm pulling up your PO and cases verification status.",
        "leads": "Sure, give me a second — scanning your live CRM leads and pipeline right now.",
        "invoices_overdue": "Just a moment, checking your overdue receivables and revenue numbers.",
        "orders": "Hold on, let me check your active orders and dispatch schedule.",
        "quotations_pi": "One moment, pulling up your quotation and PI details from CRM.",
        "general": "Sure, give me a second — checking your live CRM records right now.",
    },
}


def detect_voice_style(raw_text: str, language: str = "auto") -> str:
    """Detect whether the user is conversing in Hinglish/Hindi or English."""
    text = str(raw_text or "")
    if _DEVANAGARI_RE.search(text) or _HINGLISH_VOCAB_RE.search(text):
        return "hinglish"
    if str(language or "").strip().lower().startswith("hi"):
        return "hinglish"
    return "english"


def classify_tool_domain(raw_text: str, matched_intent: str | None = None) -> tuple[str, str]:
    """Return `(domain_key, tool_step_label)` describing which CRM tools will run."""
    intent = str(matched_intent or "").lower()
    if intent == "pending_approvals":
        return "approvals", "Checking Pending Approvals"
    if intent == "blocked_po_cases":
        return "cases_po", "Checking Cases & PO Checker"
    if intent == "hot_leads":
        return "leads", "Scanning Live CRM Leads"
    if intent in {"overdue_collections", "revenue_forecast"}:
        return "invoices_overdue", "Checking Accounts & Revenue"
    if intent == "orders_for_dispatch":
        return "orders", "Checking Orders & Dispatch"
    if intent == "prepare_pi_draft":
        return "write_action", "Drafting Proforma Invoice (Confirmation Required)"

    text = str(raw_text or "")
    for domain, pat, label in _DOMAIN_RULES:
        if pat.search(text):
            return domain, label
    return "general", "Checking 96 CRM Copilot Tools"


def build_human_tool_ack(raw_text: str, *, style: str = "english", matched_intent: str | None = None) -> dict[str, str]:
    """Generate a natural human bridging line spoken while CRM tools fetch live data."""
    domain, label = classify_tool_domain(raw_text, matched_intent)
    bank = _ACK_PHRASES["hinglish" if style == "hinglish" else "english"]
    return {
        "domain": domain,
        "tool_label": label,
        "spoken_ack": bank.get(domain, bank["general"]),
    }


def is_followup_utterance(raw_text: str) -> bool:
    """Return True when the user's phrase references an earlier turn."""
    text = str(raw_text or "").strip()
    if not text:
        return False
    if _FOLLOWUP_RE.search(text):
        return True
    return len(text.split()) <= 3 and any(w in text.lower() for w in ("detail", "details", "status", "email", "phone"))
