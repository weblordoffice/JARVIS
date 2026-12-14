"""Dedicated AI Intelligence Engine for Partner/Group Referrals:
1. Auto-detects Organization Industry, Target Deal Types & Work Profile from Organization Name + CRM Leads/Quotes (Zero-Config).
2. Accurately parses structured & messy unstructured Indian/Hinglish/English referral emails and WhatsApp messages
   across ANY networking group (BNI, Rotary, Chamber, JITO, Client Networks, or informal references).
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

from app.connectors.crm_client import CrmApiClient, CrmClientError

try:
    from openai import AsyncOpenAI
except ImportError:  # pragma: no cover
    AsyncOpenAI = None

_LOG = logging.getLogger(__name__)

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_SPACED_PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[\s.\-]*)?([6-9](?:[\s.\-]*\d){9})(?!\d)")
_BUDGET_RE = re.compile(
    r"(?:rs\.?|inr|₹|rupees?|budget|approx|worth|value)\s*[:\-~]?\s*([0-9][0-9,\.]*)\s*(lakh|lakhs|lac|lacs|l|cr|crore|crores|hazar|k)?\b"
    r"|\b([0-9][0-9,\.]*)\s*(lakh|lakhs|lac|lacs|cr|crore|crores|hazar)\b",
    re.IGNORECASE,
)
_HINGLISH_BUYING_RE = re.compile(
    r"\b("
    r"chah(?:i)?ye|chahie|bnwan(?:i|a)|banwan(?:i|a)|lagwan(?:i|a)|karwan(?:a|i)|krwan(?:a|i)|"
    r"bhej(?:o|na)|bhej\s+do|batao|btao|btana|kitn(?:a|e)|kharch(?:a)?|bhav|daam|"
    r"rate\s+(?:kya|batao|btao|chahiye|bhejo)|lena\s+(?:h|hai|he)|kharidna|"
    r"requirement\s+(?:h|hai|he)|order\s+(?:dena|karna|krna)|estimate\s+(?:bhejo|do|chahiye)"
    r")\b",
    re.IGNORECASE,
)
_VENDOR_PITCH_RE = re.compile(
    r"\b("
    r"we\s+offer\s+(?:cheap|affordable|guaranteed)|our\s+(?:agency|team)\s+helps?\s+(?:businesses|you)|"
    r"increase\s+your\s+(?:website\s+)?(?:traffic|ranking)|guest\s+post(?:ing)?|backlink(?:s)?\s+(?:service|package)|"
    r"guaranteed\s+google\s+(?:#?1|first\s+page)\s+ranking|buy\s+(?:b2b|verified)\s+(?:email\s+)?(?:database|lists?)|"
    r"hire\s+our\s+(?:dedicated\s+)?developers|white[\-\s]?label\s+partner|unsubscribe\s+from\s+this\s+list|"
    r"lottery|casino|jackpot|claim\s+your\s+prize|crypto\s+giveaway|unclaimed\s+inheritance"
    r")\b",
    re.IGNORECASE,
)
_B2B_PORTAL_CUE_RE = re.compile(
    r"\b(indiamart|tradeindia|justdial|sulekha|new\s+buy\s+lead|buyer\s+details|enquired\s+for|forwarded\s+message)\b",
    re.IGNORECASE,
)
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
_SIGNATURE_SPLIT_RE = re.compile(
    r"\n\s*(?:thanks\s*(?:&|and)?\s*regards|warm\s+regards|best\s+regards|regards|sincerely|sent\s+from\s+my\s+(?:iphone|android)|dhanyavaad)\b",
    re.IGNORECASE,
)

_NON_PERSON_EMAIL_RE = re.compile(
    r"^(?:no-?reply|donot-?reply|helpdesk|customerservice|customer-?service|clientservice|"
    r"support|grievance|compliance|investor|ignse|nse_alerts|alerts|notifications?|privacy|"
    r"legal|abuse|unsubscribe|webmaster|careers?|jobs?|newsletter|marketing|updates)@",
    re.IGNORECASE,
)
_PLACEHOLDER_PROSPECT_NAMES = {
    "valued customer",
    "dear valued customer",
    "dear investor",
    "investor",
    "customer",
    "subscriber",
    "member",
    "user",
}
_AUTOMATED_NOTICE_OR_DIGEST_RE = re.compile(
    r"(\bunsubscribe\b|\bdear investor\b|\bdear valued customer\b|\bdear shareholder\b|"
    r"\bnse/insp\b|\bbse circular\b|\bsebi circular\b|clearing corporations?|"
    r"securities balance|isin wise|kyc information|beneficial owner|smartodr\.in|"
    r"password is your pan|regulatory norms|full disclaimer|with reference to .*?circular|"
    r"refer to our list of|view image:\s*\(https?://|daily_subscription_digest|"
    r"beehiiv\.com|substack\.com|educative\.io|crio\.in|calendarhero\.com)",
    re.IGNORECASE,
)

_REFERRAL_CUE_RE = re.compile(
    r"\b("
    r"referr?(?:al|ing|ed)|i\s+am\s+referring|like\s+to\s+refer|happy\s+to\s+refer|want\s+to\s+refer|"
    r"refer\s+(?:a|an|my|our|this)\s+(?:client|friend|lead|colleague|contact|buyer)|"
    r"(?:on|with)\s+(?:my|our)\s+reference|reference\s+se|gave\s+(?:my|our)\s+reference|"
    r"(?:bni|rotary|lions|jito|tie|chamber)\s+(?:referral|lead|chapter|member|group|meeting)|"
    r"pass(?:ing)?\s+(?:a\s+)?(?:lead|referral|contact|enquiry|inquiry)|sending\s+(?:a\s+)?lead|"
    r"introducing\s+(?:you|my)|connect(?:ing)?\s+(?:you\s+)?with|"
    r"my\s+(?:friend|client|contact|associate|cousin|colleague|brother|sister|relative|neighbor|neighbour|partner|buyer)\b|"
    r"(?:share|sharing)\s+(?:this|these|one|two|\d+)?\s*(?:client|lead|contact|number|no)s?|"
    r"mera\s+(?:dost|bhai|friend|client)|mere\s+(?:friend|client|dost|jaan\s*pehchan)|"
    r"naam\s+le\s+dena|no\.?\s*diya|number\s+diya|baat\s+k(?:ar|r)\s*lena|contact\s+k(?:ar|r)\s*lena|"
    r"note\s+k(?:ar|r)\s*(?:lo|lena)|ek\s+(?:party|client|lead|banda)\s+(?:h|hai|mila)|"
    r"(?:in|un)(?:ko|he)\s+(?:chah(?:i)?ye|bnwan(?:i|a)|banwan(?:i|a)|karwan(?:a|i)|krwan(?:a|i)|need|require)|"
    r"quote\s+bhej\s+dena"
    r")\b",
    re.IGNORECASE,
)

_INDIAN_CITIES_RE = re.compile(
    r"\b(mumbai|delhi|new\s+delhi|pune|ahmedabad|surat|vadodara|rajkot|indore|bhopal|jaipur|"
    r"bangalore|bengaluru|hyderabad|chennai|kolkata|nagpur|nashik|ludhiana|chandigarh|"
    r"noida|gurgaon|gurugram|faridabad|ghaziabad|lucknow|kanpur|patna|kochi|coimbatore|thane|navi\s+mumbai)\b",
    re.IGNORECASE,
)

INDUSTRY_PRESETS: dict[str, dict[str, Any]] = {
    "software_it": {
        "label": "Software, Web & App Development",
        "deal_types": [
            "Custom Software",
            "Web / SaaS App",
            "Mobile App (iOS/Android)",
            "CRM / ERP Implementation",
            "AI & Automation",
            "E-Commerce Store",
        ],
        "default_description": "We build custom websites, web portals, mobile apps, CRM/ERP systems, billing/inventory software, and AI workflow automation for growing businesses.",
        "keywords": [
            "software",
            "website",
            "web app",
            "webapp",
            "mobile app",
            "android",
            "ios",
            "crm",
            "erp",
            "saas",
            "portal",
            "ecommerce",
            "automation",
            "ai",
            "it",
            "tech",
            "technology",
            "development",
            "developer",
            "app",
            "dashboard",
            "billing",
            "digital platform",
        ],
    },
    "manufacturing": {
        "label": "Manufacturing & Industrial Machinery",
        "deal_types": [
            "Industrial Machinery",
            "OEM / Bulk Manufacturing",
            "Pumps / Compressors / Valves",
            "Control Panels & Automation",
            "Custom Metal Fabrication",
            "AMC & Spare Parts",
        ],
        "default_description": "We manufacture and supply industrial machinery, pumps, compressors, valves, factory equipment, custom fabricated components, and OEM assemblies.",
        "keywords": [
            "machine",
            "machinery",
            "manufacturing",
            "factory",
            "plant",
            "pump",
            "pumps",
            "compressor",
            "compressors",
            "valve",
            "valves",
            "panel",
            "industrial",
            "fabrication",
            "oem",
            "spare parts",
            "cnc",
            "steel",
            "metal",
            "equipment",
            "engineering",
            "hydraulic",
        ],
    },
    "digital_marketing": {
        "label": "Digital Marketing, SEO & Branding",
        "deal_types": [
            "Performance Ads (Meta/Google)",
            "SEO & Lead Generation",
            "Social Media Management",
            "Brand Identity & Design",
            "Video & Content Marketing",
        ],
        "default_description": "We help businesses grow leads and online sales through performance marketing, SEO, social media campaigns, and brand design.",
        "keywords": [
            "marketing",
            "seo",
            "ads",
            "social media",
            "branding",
            "campaign",
            "instagram",
            "google ads",
            "meta ads",
            "lead generation",
            "digital agency",
            "advertising",
            "creative",
            "media",
        ],
    },
    "construction_interior": {
        "label": "Construction, Interiors & Architecture",
        "deal_types": [
            "Office / Commercial Interior",
            "Residential Turnkey Interior",
            "Civil Construction",
            "Modular Furniture & Fit-Out",
            "MEP & Electrical Contracting",
        ],
        "default_description": "We design and execute turnkey commercial and residential interiors, office fit-outs, civil construction, architecture, and modular furniture projects.",
        "keywords": [
            "interior",
            "interiors",
            "construction",
            "fit-out",
            "renovation",
            "civil",
            "architect",
            "architecture",
            "modular",
            "furniture",
            "building",
            "office setup",
            "turnkey",
            "contractor",
        ],
    },
    "real_estate": {
        "label": "Real Estate & Commercial Property",
        "deal_types": [
            "Office / Commercial Leasing",
            "Industrial Shed / Warehouse",
            "Residential Buying / Selling",
            "Retail Showroom Space",
            "Land & Investment Deals",
        ],
        "default_description": "We broker and advise on commercial office spaces, warehouses, retail showrooms, industrial plots, and residential properties.",
        "keywords": [
            "property",
            "real estate",
            "realty",
            "office space",
            "warehouse",
            "godown",
            "showroom",
            "lease",
            "rent",
            "flat",
            "plot",
            "land",
            "commercial space",
            "builders",
        ],
    },
    "finance_legal": {
        "label": "CA, Tax, Audit & Legal Services",
        "deal_types": [
            "GST & Income Tax Advisory",
            "Company Registration & ROC",
            "Statutory Audit & Accounting",
            "Virtual CFO & Fundraising",
            "Legal Agreements & Trademarks",
        ],
        "default_description": "We provide chartered accountancy, GST/tax compliance, company incorporation, statutory audits, legal drafting, and virtual CFO services.",
        "keywords": [
            "chartered accountant",
            "gst filing",
            "income tax",
            "taxation",
            "audit",
            "compliance",
            "trademark",
            "legal",
            "advocate",
            "law firm",
            "incorporation",
            "accounting",
            "cfo",
            "roc",
            "finance",
        ],
    },
    "healthcare": {
        "label": "Healthcare, Medical & Pharma Supply",
        "deal_types": [
            "Hospital / Clinic Equipment",
            "Diagnostic & Lab Supplies",
            "Pharma / Bulk Distribution",
            "Corporate Wellness Programs",
            "Healthcare IT / EMR",
        ],
        "default_description": "We supply medical/diagnostic equipment, clinical consumables, pharmaceutical products, and healthcare solutions.",
        "keywords": [
            "hospital",
            "clinic",
            "medical",
            "pharma",
            "diagnostic",
            "healthcare",
            "doctor",
            "lab",
            "medicine",
            "surgical",
            "wellness",
        ],
    },
    "logistics": {
        "label": "Logistics, Transport & Warehousing",
        "deal_types": [
            "FTL & Part-Load Freight",
            "3PL & Warehousing",
            "Cold Chain Transport",
            "Import / Export Customs",
            "Courier & Last-Mile Fleet",
        ],
        "default_description": "We manage B2B road freight, 3PL warehousing, cold-chain logistics, and import/export forwarding.",
        "keywords": [
            "logistics",
            "transport",
            "freight",
            "warehouse",
            "warehousing",
            "shipping",
            "cargo",
            "fleet",
            "customs",
            "dispatch",
            "courier",
            "transporter",
            "supply chain",
        ],
    },
    "education": {
        "label": "Education, Coaching & Corporate Training",
        "deal_types": [
            "Corporate / Sales Training",
            "Leadership Workshops",
            "LMS / Institutional Setup",
            "Skill Certification Programs",
        ],
        "default_description": "We deliver corporate training, business coaching, team workshops, and institutional education programs.",
        "keywords": [
            "training",
            "workshop",
            "coaching",
            "education",
            "academy",
            "institute",
            "college",
            "school",
            "edtech",
            "seminar",
            "learning",
        ],
    },
    "ecommerce_retail": {
        "label": "B2B Trading, Wholesale & Corporate Gifting",
        "deal_types": [
            "Bulk Wholesale Supply",
            "Corporate & Festive Gifting",
            "Distributor / Dealer Onboarding",
            "Private Label Manufacturing",
        ],
        "default_description": "We handle wholesale B2B product supply, corporate gifting orders, distributor partnerships, and private-label sourcing.",
        "keywords": [
            "wholesale",
            "distributor",
            "dealer",
            "gifting",
            "corporate gifts",
            "bulk supply",
            "merchandise",
            "trading",
            "traders",
            "retail",
            "fmcg",
        ],
    },
    "hr_staffing": {
        "label": "HR, Recruitment & Staffing",
        "deal_types": [
            "Tech & Product Hiring",
            "Sales & Leadership Search",
            "Contract / Temp Staffing",
            "Payroll & HR Compliance",
        ],
        "default_description": "We provide executive search, technical/sales recruitment, contract staffing, and payroll compliance services.",
        "keywords": [
            "hiring",
            "recruitment",
            "staffing",
            "manpower",
            "hr consultancy",
            "payroll",
            "talent",
            "headhunting",
            "placement",
        ],
    },
    "custom": {
        "label": "Custom Industry",
        "deal_types": [],
        "default_description": "",
        "keywords": [],
    },
}


def extract_indian_phones(text: str) -> list[str]:
    """Extract normalized 10-digit Indian phone numbers even with spaces/dashes (+91 98250 11223)."""
    found: list[str] = []
    seen: set[str] = set()
    for m in _SPACED_PHONE_RE.finditer(text or ""):
        digits = re.sub(r"\D+", "", m.group(1))
        if len(digits) == 10 and digits not in seen:
            seen.add(digits)
            found.append(digits)
    return found


def extract_indian_budget(text: str) -> str:
    """Convert '3.5L', '5 Lakhs', '50 hazar', '1.2 Cr', '4,50,000' into clean rupee string."""
    m = _BUDGET_RE.search(text or "")
    if not m:
        return ""
    num_raw = (m.group(1) or m.group(3) or "").replace(",", "")
    unit = (m.group(2) or m.group(4) or "").strip().lower()
    if not num_raw:
        return ""
    try:
        val = float(num_raw)
    except ValueError:
        return ""
    if unit in {"l", "lakh", "lakhs", "lac", "lacs"}:
        val *= 100_000
    elif unit in {"cr", "crore", "crores"}:
        val *= 10_000_000
    elif unit in {"k", "hazar"}:
        val *= 1_000
    if val <= 0:
        return ""
    return str(int(round(val)))


def extract_indian_city(text: str) -> str:
    """Extract normalized Indian city name from unstructured text."""
    m = _INDIAN_CITIES_RE.search(text or "")
    return m.group(1).title() if m else ""


def extract_company_from_unstructured_text(text: str, sender_email: str = "", sender_name: str = "") -> str:
    """Extract buyer company name from explicit phrasing, corporate suffix, or business domain."""
    txt = str(text or "")
    for pat in (
        r"(?:company|firm|organization|org|from)\s*[:\-]?\s*([A-Z][A-Za-z0-9&\.\-\s]{2,50}?(?:\s+(?:Pvt\.?\s*Ltd\.?|LLP|Limited|Industries|Enterprises|Traders|Works|Solutions|Tech|Studio|Motors|Exports|Infra|Systems))?)(?=\s*(?:,|\n|\.|$|\bneed|\blooking|\bmo\b|\bno\b|\bphone))",
        r"\b([A-Z][A-Za-z0-9&\.\-]{1,30}(?:\s+[A-Z][A-Za-z0-9&\.\-]{1,30}){0,3}\s+(?:Pvt\.?\s*Ltd\.?|LLP|Industries|Enterprises|Traders|Works|Solutions|Motors|Exports|Infra|Systems))\b",
    ):
        m = re.search(pat, txt)
        if m:
            cand = re.sub(r"\s+", " ", m.group(1)).strip(" ,.-")
            if 2 <= len(cand) <= 100 and cand.lower() != (sender_name or "").strip().lower():
                return cand[:120]

    if "@" in (sender_email or ""):
        domain = sender_email.split("@", 1)[1].strip().lower()
        if domain and domain not in _FREE_EMAIL_DOMAINS:
            root = domain.split(".")[0].replace("-", " ").replace("_", " ").strip()
            if len(root) >= 2 and root.lower() != (sender_name or "").strip().lower():
                return root.title()[:120]
    return ""


def extract_unstructured_buyer_name(subject: str, body: str, fallback_name: str = "", sender_email: str = "") -> str:
    """Clean or infer buyer contact name from Hinglish cues, greeting/signoff, or sender metadata."""
    clean_fallback = (fallback_name or "").strip()
    email_local = sender_email.split("@", 1)[0].strip().lower() if "@" in (sender_email or "") else ""
    generic_fallbacks = {"customer", "unknown", "user", "info", "sales", "contact", "admin", "enquiry", email_local}
    body_name = _extract_name_from_messy_chunk(f"{subject}\n{body}", fallback_email="")
    if clean_fallback and clean_fallback.lower() not in generic_fallbacks and "@" not in clean_fallback:
        return clean_fallback[:100]
    if body_name:
        return body_name[:100]
    for pat in (
        r"\bmera\s+naam\s+([A-Za-z][a-zA-Z]+(?:\s+[A-Za-z][a-zA-Z]+)?)\b",
        r"\bthis\s+is\s+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)?)\b",
        r"(?:thanks|regards|dhanyavaad)[\s,\-\n]+([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)?)\b",
    ):
        m = re.search(pat, body or "", re.IGNORECASE)
        if m:
            return re.sub(r"\s+", " ", m.group(1)).strip()[:100]
    if clean_fallback and "@" not in clean_fallback:
        return clean_fallback[:100]
    if email_local:
        return email_local.replace(".", " ").replace("_", " ").title()[:100]
    return "Customer"


def strip_email_signature(text: str) -> str:
    """Strip trailing sender signature block so partner phone numbers are not extracted as client numbers."""
    raw = str(text or "")
    parts = _SIGNATURE_SPLIT_RE.split(raw, maxsplit=1)
    return parts[0].strip() if parts else raw


def _score_industry_heuristically(
    *,
    organization_name: str,
    leads: list[dict[str, Any]],
    quotations: list[dict[str, Any]],
    inbox_rows: list[dict[str, Any]],
) -> tuple[str, dict[str, int], str]:
    """Score all industries deterministically from org name (4x) + CRM leads/quotes (2x) + inbox (1x)."""
    scores: dict[str, int] = {k: 0 for k in INDUSTRY_PRESETS if k != "custom"}
    org_low = f" {(organization_name or '').lower()} "

    lead_corpus = " ".join(
        f"{ld.get('company', '')} {ld.get('description', '')} {ld.get('note', '')} {ld.get('name', '')}".lower()
        for ld in leads[:35]
    )
    quote_corpus = " ".join(
        f"{qt.get('title', '')} {qt.get('subject', '')} {qt.get('notes', '')}".lower() for qt in quotations[:20]
    )
    inbox_corpus = " ".join(f"{it.get('subject', '')} {it.get('body', '')}".lower() for it in inbox_rows[:20])

    for key, preset in INDUSTRY_PRESETS.items():
        if key == "custom":
            continue
        for kw in preset.get("keywords") or []:
            pat = re.compile(rf"\b{re.escape(kw.lower())}\b")
            if pat.search(org_low):
                scores[key] += 4
            scores[key] += 2 * len(pat.findall(lead_corpus))
            scores[key] += 2 * len(pat.findall(quote_corpus))
            scores[key] += len(pat.findall(inbox_corpus))

    best_key = max(scores, key=lambda k: scores[k])
    best_score = scores[best_key]
    if best_score <= 0:
        best_key = "software_it"
        basis = f"Default baseline for {organization_name or 'workspace'} (add CRM leads or edit anytime)"
    else:
        basis_parts: list[str] = []
        if organization_name:
            basis_parts.append(f"'{organization_name}'")
        if leads:
            basis_parts.append(f"{len(leads)} CRM lead(s)")
        if quotations:
            basis_parts.append(f"{len(quotations)} quotation(s)")
        basis = "Auto-detected from " + " & ".join(basis_parts or ["workspace activity"])
    return best_key, scores, basis


async def infer_company_referral_profile(
    *,
    company_id: int,
    organization_name: str,
    crm_token: str | None = None,
    inbox_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Automatically infer exact company industry, target deals, and work profile without user setup."""
    leads: list[dict[str, Any]] = []
    quotations: list[dict[str, Any]] = []

    if crm_token and int(company_id or 0) > 0:
        client = CrmApiClient(crm_token=str(crm_token), company_id=int(company_id))
        try:
            l_res = await client.list_leads(limit=30)
            leads = list(((l_res.get("data") or {}).get("items")) or [])
        except CrmClientError as exc:
            _LOG.debug("CRM lead scan skipped during referral profile inference: %s", exc)
        except Exception as exc:
            _LOG.debug("CRM lead scan failed silently: %s", exc)
        try:
            q_res = await client.list_quotations(limit=15)
            quotations = list(((q_res.get("data") or {}).get("items")) or [])
        except CrmClientError as exc:
            _LOG.debug("CRM quotation scan skipped during referral profile inference: %s", exc)
        except Exception as exc:
            _LOG.debug("CRM quotation scan failed silently: %s", exc)

    best_key, _, basis = _score_industry_heuristically(
        organization_name=organization_name,
        leads=leads,
        quotations=quotations,
        inbox_rows=list(inbox_rows or []),
    )
    preset = INDUSTRY_PRESETS[best_key]
    out_key = best_key
    out_label = preset["label"]
    out_deals = list(preset["deal_types"][:5])
    out_desc = preset["default_description"]
    out_source = "heuristic"

    # Upgrade via OpenAI whenever organization name or real CRM leads exist
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    has_signal = bool(
        (organization_name and organization_name.lower() not in {"our company", "crm"}) or leads or quotations
    )
    if AsyncOpenAI is not None and api_key and has_signal:
        lead_lines = [
            f"- {ld.get('company') or ld.get('name') or 'Lead'}: {str(ld.get('description') or ld.get('note') or '')[:160]}"
            for ld in leads[:12]
        ]
        quote_lines = [
            f"- {qt.get('title') or qt.get('quote_number') or ''}: {str(qt.get('subject') or '')[:120]}"
            for qt in quotations[:8]
        ]
        preset_keys = ", ".join(k for k in INDUSTRY_PRESETS if k != "custom")
        ai_prompt = (
            "Infer the exact industry and ideal referral deals for this company from its Organization Name and CRM leads/quotes.\n"
            f"Organization Name: {organization_name or 'Unknown'}\n"
            f"Sample CRM Leads:\n{chr(10).join(lead_lines) if lead_lines else '(none yet)'}\n"
            f"Sample Quotations:\n{chr(10).join(quote_lines) if quote_lines else '(none yet)'}\n\n"
            f"Available industry_key presets: {preset_keys}, custom\n"
            "Return strict JSON with keys:\n"
            "- industry_key: best matching key from list above (use 'custom' only if clearly niche)\n"
            "- industry_label: clean business industry title\n"
            "- target_deal_types: array of 4 to 6 crisp deal/product/service types this company sells\n"
            "- work_description: concise 1-2 sentence plain-English summary of what deals qualify as referrals\n"
            "- reasoning: 1 short phrase citing org name / leads used"
        )
        try:
            ai = AsyncOpenAI(api_key=api_key, timeout=12.0)
            resp = await ai.chat.completions.create(
                model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": "Accurately classify B2B/B2C companies from CRM records."},
                    {"role": "user", "content": ai_prompt},
                ],
                max_completion_tokens=280,
            )
            raw = (resp.choices[0].message.content or "").strip() if resp.choices else ""
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                cand_key = str(parsed.get("industry_key") or best_key).strip().lower()
                out_key = cand_key if cand_key in INDUSTRY_PRESETS else "custom"
                cand_label = str(parsed.get("industry_label") or "").strip()[:100]
                if cand_label:
                    out_label = cand_label
                elif out_key in INDUSTRY_PRESETS and out_key != "custom":
                    out_label = INDUSTRY_PRESETS[out_key]["label"]
                cand_deals = [str(d).strip()[:60] for d in (parsed.get("target_deal_types") or []) if str(d).strip()]
                if cand_deals:
                    out_deals = cand_deals[:6]
                cand_desc = str(parsed.get("work_description") or "").strip()[:800]
                if cand_desc:
                    out_desc = cand_desc
                out_source = "ai"
                if parsed.get("reasoning"):
                    basis = str(parsed["reasoning"]).strip()[:140]
        except Exception as exc:
            _LOG.debug("AI org referral profile inference fell back to heuristic: %s", exc)

    return {
        "industry_key": out_key,
        "industry_label": out_label,
        "target_deal_types": out_deals,
        "work_description": out_desc,
        "auto_configured": True,
        "manual_override": False,
        "inferred_source": out_source,
        "inferred_summary": basis,
    }


def _industry_keywords(settings: dict[str, Any]) -> list[str]:
    key = str(settings.get("industry_key") or "custom").lower()
    kws = list((INDUSTRY_PRESETS.get(key) or {}).get("keywords") or [])
    for tok in re.findall(r"[a-zA-Z0-9]{3,}", str(settings.get("industry_label") or "")):
        if tok.lower() not in {"and", "the", "for", "custom", "industry", "services"}:
            kws.append(tok.lower())
    for deal in settings.get("target_deal_types") or []:
        for tok in re.findall(r"[a-zA-Z0-9]{3,}", str(deal)):
            if tok.lower() not in {"and", "the", "for", "app"}:
                kws.append(tok.lower())
    for tok in re.findall(r"[a-zA-Z0-9]{4,}", str(settings.get("work_description") or "")):
        low = tok.lower()
        if low not in {"with", "that", "this", "from", "help", "work", "company", "business", "growing", "projects"}:
            kws.append(low)
    return list(dict.fromkeys(kws))


def _check_industry_match_deterministic(text: str, settings: dict[str, Any]) -> bool:
    low = (text or "").lower()
    kws = _industry_keywords(settings)
    if not kws:
        return True
    return any(re.search(rf"\b{re.escape(k)}\b", low) if len(k) <= 3 else (k in low) for k in kws)


def _detect_networking_group(combined_text: str, partner_match: dict[str, Any] | None) -> str:
    if partner_match and partner_match.get("group_tag"):
        return str(partner_match["group_tag"])
    low = (combined_text or "").lower()
    for tag, pat in (
        ("BNI", r"\bbni\b"),
        ("Rotary", r"\brotary\b"),
        ("Lions Club", r"\blions\b"),
        ("Chamber", r"\bchamber\b"),
        ("JITO", r"\bjito\b"),
        ("TiE", r"\btie\b"),
        ("Business Group", r"\bchapter\b|\bnetwork\b|\bassociation\b"),
    ):
        if re.search(pat, low):
            return tag
    return "Partner Referral"


def _extract_name_from_messy_chunk(chunk: str, fallback_email: str = "") -> str:
    """Handle both formal ('Rahul Verma at...') and messy Hinglish ('ramesh nam h', 'mr kapoor')."""
    patterns = (
        r"\b([A-Za-z][a-zA-Z]+(?:\s+[A-Za-z][a-zA-Z]+)?)\s+na(?:a)?m\s+(?:h|hai|he)\b",
        r"\b(?:na(?:a)?m\s+(?:h|hai|he)?|name|client|contact|mr\.?|mrs\.?|ms\.?|shri)\s*[:\-]?\s*([A-Za-z][a-zA-Z]+(?:\s+[A-Za-z][a-zA-Z]+){0,2})\b",
        r"(?:^|[\d]+[\.\)]\s*|\-\s*)([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+){0,2})(?=\s*(?:at|from|,|\-|\(|@|needs|looking|bhai|ji|mobile|mo|no))",
        r"\b([A-Z][a-zA-Z]+)\s*(?:bhai|ji)\b",
    )
    skip_words = {
        "hi",
        "hello",
        "bhai",
        "sir",
        "team",
        "dear",
        "please",
        "fwd",
        "ek",
        "party",
        "mera",
        "mere",
        "contact",
        "number",
        "mobile",
        "urgent",
        "needs",
        "software",
        "website",
        "india",
        "today",
    }
    for pat in patterns:
        for m in re.finditer(pat, chunk, re.IGNORECASE):
            cand = re.sub(r"\s+", " ", m.group(1)).strip(" ,.-:")
            parts = [w for w in cand.split() if w.lower() not in skip_words]
            if parts:
                clean = " ".join(parts[:3]).title()
                if len(clean) >= 2:
                    return clean
    if fallback_email:
        return fallback_email.split("@", 1)[0].replace(".", " ").replace("_", " ").title()
    return "Referred Client"


def _extract_company_from_messy_chunk(chunk: str) -> str:
    patterns = (
        r"(?:at|from|at\s+company|firm|company)\s+([A-Z][A-Za-z0-9&\.\s]{2,42}?(?:Pvt\.?\s*Ltd\.?|Ltd\.?|LLP|Solutions|Tech|Industries|Systems|Corp|Enterprises|Traders|Foods|Logistics|Works|Engineering|Motors|Steels)?)(?=[,\.\-\n]|\s+(?:needs|looking|wants|in|me|on|ka|ki|ke)|$)",
        r"\b([A-Z][A-Za-z0-9&]+\s+(?:Traders|Industries|Works|Foods|Engineering|Logistics|Systems|Solutions|Enterprises|Pvt\.?\s*Ltd\.?|Ltd\.?|LLP|Motors))\b",
    )
    for pat in patterns:
        m = re.search(pat, chunk)
        if m:
            comp = re.sub(r"\s+", " ", m.group(1)).strip(" ,.-:")
            if len(comp) >= 3:
                return comp
    return ""


def parse_unstructured_referral_fallback(
    *,
    sender_name: str,
    sender_handle: str,
    subject: str,
    body: str,
    settings: dict[str, Any],
    partner_match: dict[str, Any] | None,
) -> dict[str, Any]:
    """Parse structured, semi-structured, and completely unstructured Indian/Hinglish referral text."""
    body_no_sig = strip_email_signature(body)
    combined = f"{subject}\n{body_no_sig}".strip()
    sender_low = (sender_handle or "").strip().lower()
    if partner_match is None and (
        _NON_PERSON_EMAIL_RE.search(sender_low) or _AUTOMATED_NOTICE_OR_DIGEST_RE.search(f"{subject}\n{body}")
    ):
        return {
            "is_referral": False,
            "confidence": 0.05,
            "industry_match": False,
            "reason": "Ignored automated newsletter, broker/exchange notice, or compliance message.",
            "referrer": {
                "name": sender_name or sender_handle,
                "email": sender_handle if "@" in (sender_handle or "") else "",
                "handle": sender_handle,
                "company": "",
                "group_tag": "Partner Referral",
            },
            "referred_prospects": [],
            "source": "guardrail",
        }

    cue_hits = len(_REFERRAL_CUE_RE.findall(f"{subject}\n{body}"))
    sender_digits = re.sub(r"\D+", "", sender_handle or "")[-10:]

    all_emails = [e.strip().lower() for e in _EMAIL_RE.findall(combined)]
    third_party_emails = [
        e for e in dict.fromkeys(all_emails) if e != sender_low and not _NON_PERSON_EMAIL_RE.search(e)
    ]

    prospects: list[dict[str, Any]] = []
    # Split on newlines OR inline numbered markers "1) ... 2) ..." / "1. ... 2. ..."
    raw_segments = re.split(r"(?:\r?\n+|(?=\b[1-5][\)\.]\s+))", combined)
    seen_contacts: set[str] = set()

    for seg in raw_segments:
        chunk = seg.strip()
        if not chunk:
            continue
        seg_emails = [
            e.strip().lower()
            for e in _EMAIL_RE.findall(chunk)
            if e.strip().lower() != sender_low and not _NON_PERSON_EMAIL_RE.search(e)
        ]
        seg_phones = [p for p in extract_indian_phones(chunk) if not (sender_digits and p == sender_digits)]
        if not seg_emails and not seg_phones:
            continue
        key = f"{seg_emails[0] if seg_emails else ''}|{seg_phones[0] if seg_phones else ''}"
        if key in seen_contacts:
            continue
        seen_contacts.add(key)

        city_m = _INDIAN_CITIES_RE.search(chunk)
        prospects.append(
            {
                "name": _extract_name_from_messy_chunk(chunk, seg_emails[0] if seg_emails else ""),
                "company": _extract_company_from_messy_chunk(chunk),
                "email": seg_emails[0] if seg_emails else "",
                "mobile": seg_phones[0] if seg_phones else "",
                "city": city_m.group(1).title() if city_m else "",
                "lead_value": extract_indian_budget(chunk),
                "requirement": chunk[:260],
                "confidence": 0.86,
            }
        )

    # Multi-line unstructured fallback: phone might be on line 2 and name/need on line 1!
    if len(prospects) <= 1 and (third_party_emails or extract_indian_phones(body_no_sig)):
        all_phones = [p for p in extract_indian_phones(body_no_sig) if not (sender_digits and p == sender_digits)]
        best_email = third_party_emails[0] if third_party_emails else ""
        best_phone = all_phones[0] if all_phones else ""
        if best_email or best_phone:
            city_m = _INDIAN_CITIES_RE.search(combined)
            merged_prospect = {
                "name": _extract_name_from_messy_chunk(combined, best_email),
                "company": _extract_company_from_messy_chunk(combined),
                "email": best_email,
                "mobile": best_phone,
                "city": city_m.group(1).title() if city_m else "",
                "lead_value": extract_indian_budget(combined),
                "requirement": body_no_sig[:260],
                "confidence": 0.85,
            }
            if not prospects:
                prospects.append(merged_prospect)
            elif len(prospects) == 1:
                # Enrich single-line match with missing name/company/phone/city found on adjacent lines
                cur = prospects[0]
                if cur["name"] in {"Referred Client", "Party", "No"} or "@" in cur["name"]:
                    cur["name"] = merged_prospect["name"]
                if not cur["company"]:
                    cur["company"] = merged_prospect["company"]
                if not cur["email"]:
                    cur["email"] = best_email
                if not cur["mobile"]:
                    cur["mobile"] = best_phone
                if not cur["city"]:
                    cur["city"] = merged_prospect["city"]
                if not cur["lead_value"]:
                    cur["lead_value"] = merged_prospect["lead_value"]
                cur["requirement"] = body_no_sig[:260]

    is_ref = bool(
        (cue_hits >= 1 and (prospects or third_party_emails or extract_indian_phones(body_no_sig)))
        or (partner_match is not None and (cue_hits >= 1 or bool(third_party_emails) or len(prospects) >= 1))
    )
    ind_match = _check_industry_match_deterministic(combined, settings) if is_ref else False
    group_tag = _detect_networking_group(f"{subject}\n{body}", partner_match)
    conf = 0.88 if (is_ref and prospects and (partner_match or cue_hits >= 1)) else (0.74 if is_ref else 0.10)

    return {
        "is_referral": is_ref,
        "confidence": conf,
        "industry_match": ind_match,
        "reason": (
            f"Detected {group_tag} referral from {sender_name or sender_handle}"
            + (f" ({len(prospects)} referred client(s) extracted)" if prospects else "")
            if is_ref
            else "Not a third-party referral introduction."
        ),
        "referrer": {
            "name": (partner_match or {}).get("name") or sender_name or sender_handle,
            "email": sender_handle if "@" in (sender_handle or "") else "",
            "handle": sender_handle,
            "company": "",
            "group_tag": group_tag,
        },
        "referred_prospects": prospects,
        "source": "fallback",
    }


async def deep_analyze_unstructured_referral(
    *,
    sender_name: str,
    sender_handle: str,
    subject: str,
    body: str,
    channel: str,
    settings: dict[str, Any],
    partner_match: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deep semantic + deterministic extractor for structured OR messy Indian/Hinglish referrals from any group."""
    fallback = parse_unstructured_referral_fallback(
        sender_name=sender_name,
        sender_handle=sender_handle,
        subject=subject,
        body=body,
        settings=settings,
        partner_match=partner_match,
    )
    if fallback.get("source") == "guardrail":
        return fallback
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if AsyncOpenAI is None or not api_key:
        return fallback

    industry_label = str(settings.get("industry_label") or "General Business")
    deals = ", ".join(settings.get("target_deal_types") or []) or "Standard company deals"
    work_desc = str(settings.get("work_description") or "")
    partner_note = (
        f"YES — Saved Referral Partner ({partner_match.get('name') or sender_handle}, Group: {partner_match.get('group_tag') or 'Partner'})."
        if partner_match
        else "NO — Sender not in partner list yet (analyze strictly by content anyway)."
    )

    prompt = (
        "You are an expert Indian B2B CRM Referral AI. Decide whether this incoming email/WhatsApp is a THIRD-PARTY REFERRAL "
        "(from ANY group like BNI, Rotary, Chamber, JITO, trader network, friend, existing client, or vendor passing another buyer's requirement) "
        "rather than the sender buying for their own organization.\n\n"
        "IMPORTANT — REAL-WORLD UNSTRUCTURED MESSAGES:\n"
        "Small Indian businesses often write casual, messy, unformatted, Hinglish/broken-English, forwarded snippets, or spaced phone numbers like:\n"
        '- "bhai ek party h surat me unko software bnwani h no h 98250 11223 ramesh nam h mera naam le dena"\n'
        '- "Fwd: pls contact mr kapoor delhi metal works cnc spare parts mo 9811223344 approx 3.5L"\n'
        '- "Sir ye number note krlo Vikas Traders Indore 9988776655 vikas@traders.in billing app chahye"\n'
        "Extract EVERY referred client accurately even if labels, capitalization, or punctuation are messy!\n"
        "GUARDRAIL: NEVER treat bank/broker/exchange compliance notices (NSE, BSE, SEBI, Nuvama, Zerodha), "
        "newsletters, job alerts, customer support disclaimers, or calendar bots as referrals even if they say "
        "'with reference to', 'refer to', or list a helpdesk/grievance email.\n\n"
        f"Our Organization Industry: {industry_label}\n"
        f"Target Deals We Want: {deals}\n"
        f"How We Work: {work_desc}\n"
        f"Saved Referral Partner Match: {partner_note}\n\n"
        "Return strict JSON:\n"
        "- is_referral: boolean (true ONLY when introducing/referring one or more third-party buyers)\n"
        "- confidence: float 0.0 to 1.0\n"
        "- industry_match: boolean (true if the referred need fits Our Organization Industry / Target Deals / How We Work)\n"
        "- reason: short 1-sentence reason\n"
        "- referrer_name: partner's name\n"
        "- referrer_company: partner's own company if stated (else '')\n"
        "- group_tag: exact group if mentioned (e.g. 'BNI', 'Rotary', 'Chamber', 'Client Referral', else 'Partner Referral')\n"
        "- referred_prospects: list of objects (max 5), each with:\n"
        "  {name, company, email, mobile (10 digits only, NEVER sender signature phone), city, lead_value (numeric rupees if written else ''), requirement, confidence}\n\n"
        f"Channel: {channel}\nSender Name: {sender_name}\nSender Handle: {sender_handle}\n"
        f"Subject: {subject}\nBody:\n{body[:2800]}"
    )

    try:
        client = AsyncOpenAI(api_key=api_key, timeout=16.0)
        resp = await client.chat.completions.create(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            response_format={"type": "json_object"},
            temperature=0.1,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Extract B2B/B2C referrals from structured or messy Hinglish/English emails & WhatsApp messages. "
                        "Never copy the referrer partner's own email/phone onto referred_prospects, and never invent phone numbers or rupee amounts."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            max_completion_tokens=550,
        )
        raw = (resp.choices[0].message.content or "").strip() if resp.choices else ""
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            return fallback

        sender_low = (sender_handle or "").strip().lower()
        sender_digits = re.sub(r"\D+", "", sender_handle or "")[-10:]
        body_phones = [
            p for p in extract_indian_phones(strip_email_signature(body)) if not (sender_digits and p == sender_digits)
        ]

        cleaned_prospects: list[dict[str, Any]] = []
        for idx, pr in enumerate((parsed.get("referred_prospects") or [])[:5]):
            if not isinstance(pr, dict):
                continue
            p_email = str(pr.get("email") or "").strip().lower()[:120]
            if p_email == sender_low or _NON_PERSON_EMAIL_RE.search(p_email):
                p_email = ""
            raw_mob = re.sub(r"\D+", "", str(pr.get("mobile") or ""))
            p_mob = raw_mob[-10:] if len(raw_mob) >= 10 else ""
            if sender_digits and p_mob == sender_digits:
                p_mob = ""
            if not p_mob and idx < len(fallback["referred_prospects"]):
                p_mob = fallback["referred_prospects"][idx].get("mobile") or ""
            if not p_mob and len(body_phones) == 1 and idx == 0:
                p_mob = body_phones[0]

            p_name = str(pr.get("name") or "").strip()[:100]
            if p_name.lower() in _PLACEHOLDER_PROSPECT_NAMES:
                p_name = ""
            if not (p_name or p_email or p_mob):
                continue
            if not p_email and not p_mob and not p_name:
                continue

            raw_val = re.sub(r"[^\d.]", "", str(pr.get("lead_value") or ""))
            if not raw_val and idx < len(fallback["referred_prospects"]):
                raw_val = fallback["referred_prospects"][idx].get("lead_value") or ""

            cleaned_prospects.append(
                {
                    "name": p_name
                    or (p_email.split("@")[0].replace(".", " ").title() if p_email else "Referred Client"),
                    "company": str(pr.get("company") or "").strip()[:120],
                    "email": p_email,
                    "mobile": p_mob,
                    "city": str(pr.get("city") or "").strip()[:80],
                    "lead_value": raw_val[:20],
                    "requirement": str(pr.get("requirement") or "").strip()[:300],
                    "confidence": round(max(0.0, min(1.0, float(pr.get("confidence", 0.85)))), 2),
                }
            )

        is_ref = bool(parsed.get("is_referral", False))
        if is_ref and not cleaned_prospects and fallback["referred_prospects"]:
            cleaned_prospects = fallback["referred_prospects"]
        conf = round(max(0.0, min(1.0, float(parsed.get("confidence", fallback["confidence"])))), 2)
        group_tag = str(
            parsed.get("group_tag") or (partner_match or {}).get("group_tag") or fallback["referrer"]["group_tag"]
        ).strip()[:50]

        return {
            "is_referral": is_ref,
            "confidence": conf,
            "industry_match": bool(parsed.get("industry_match", True)) if is_ref else False,
            "reason": str(parsed.get("reason") or fallback["reason"])[:240],
            "referrer": {
                "name": str(
                    parsed.get("referrer_name") or (partner_match or {}).get("name") or sender_name or sender_handle
                ).strip()[:80],
                "email": sender_handle if "@" in (sender_handle or "") else "",
                "handle": sender_handle,
                "company": str(parsed.get("referrer_company") or "").strip()[:120],
                "group_tag": group_tag or "Partner Referral",
            },
            "referred_prospects": cleaned_prospects,
            "source": "ai",
        }
    except Exception as exc:
        _LOG.debug("AI unstructured referral analysis fallback used: %s", exc)
        return fallback


def analyze_direct_unstructured_signal(
    *,
    sender_name: str,
    sender_email: str,
    subject: str,
    body: str,
    industry_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Extract Hinglish/unstructured buying intent, vendor-pitch cues, phone, budget, city & org industry fit."""
    clean_body = str(body or "").strip()
    body_no_sig = strip_email_signature(clean_body)
    combined = f"{subject}\n{clean_body}".strip()

    phones = extract_indian_phones(clean_body) or extract_indian_phones(body_no_sig)
    mobile = phones[0] if phones else ""
    budget = extract_indian_budget(combined)
    city = extract_indian_city(combined)
    name = extract_unstructured_buyer_name(subject, clean_body, sender_name, sender_email)
    company = extract_company_from_unstructured_text(combined, sender_email, name)

    hinglish_hits = len(_HINGLISH_BUYING_RE.findall(combined))
    has_portal = bool(_B2B_PORTAL_CUE_RE.search(combined))
    vendor_pitch_hits = len(_VENDOR_PITCH_RE.findall(combined))
    has_explicit_buy = bool(
        re.search(
            r"\b(we need|looking to buy|please quote|send quotation|send quote|interested in buying|want to purchase|need price|chahiye|chahye|bnwani|banwani|lagwana|quote bhejo)\b",
            combined,
            re.IGNORECASE,
        )
    )
    is_vendor_pitch = vendor_pitch_hits > 0 and not has_explicit_buy and not has_portal

    has_profile_kws = bool(industry_profile and _industry_keywords(industry_profile))
    industry_match = _check_industry_match_deterministic(combined, industry_profile) if has_profile_kws else True
    has_devanagari = bool(re.search(r"[\u0900-\u097F]", combined))
    language = "hinglish" if (hinglish_hits > 0 or has_devanagari) else "english"

    return {
        "hinglish_hits": hinglish_hits,
        "has_portal_cue": has_portal,
        "is_vendor_pitch": is_vendor_pitch,
        "industry_match": industry_match,
        "has_profile": has_profile_kws,
        "language": language,
        "extracted": {
            "name": name,
            "company": company,
            "mobile": mobile,
            "email": (sender_email or "").strip()[:120],
            "city": city,
            "lead_value": budget,
        },
    }
