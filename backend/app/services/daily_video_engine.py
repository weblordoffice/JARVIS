"""Daily Bhagavad Gita & Consulting Video Studio Engine (Zero-Repeat Shlokas, 30-60s Scripts, Social Captions & Daily Tracker)."""

from __future__ import annotations

import io
import json
import logging
import os
import re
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

from app.core.db import store
from app.services.referral_intelligence import infer_company_referral_profile

_LOG = logging.getLogger(__name__)
_IST_ZONE = ZoneInfo("Asia/Kolkata")


def is_video_mp4_render_enabled() -> bool:
    """Return True only when automated HD MP4 video generation is explicitly enabled."""
    return os.getenv("ENABLE_DAILY_VIDEO_RENDER", "").strip().lower() in {"1", "true", "yes", "on"}


VALID_VIDEO_MODES = ("gita", "consulting")
VALID_VIDEO_STATUSES = ("drafted", "recorded", "edited", "posted", "skipped")
VALID_PLATFORMS = ("instagram", "youtube", "linkedin")

VALID_VIDEO_TONES = {
    "warm_hinglish": "Friendly Hinglish (India Best Seller)",
    "crisp_english": "Crisp Business English (LinkedIn & Global)",
    "hindi": "Clear Hindi (Devanagari)",
    "founder_story": "Founder Storyteller (Warm & Direct)",
}

# Chapter focus presets for AI-driven selection across all 700 Bhagavad Gita shlokas.
AI_GITA_CHAPTER_FILTERS: list[dict[str, Any]] = [
    {"shloka_id": "ch_2", "ref": "Chapter 2 (AI Choice)", "theme": "Equanimity, Calm & Rejection Resilience"},
    {"shloka_id": "ch_3", "ref": "Chapter 3 (AI Choice)", "theme": "Consistent Execution & Leading by Example"},
    {"shloka_id": "ch_4", "ref": "Chapter 4 (AI Choice)", "theme": "Continuous Learning, Mentorship & Discovery"},
    {"shloka_id": "ch_6", "ref": "Chapter 6 (AI Choice)", "theme": "Focus, Discipline & Mastering Distractions"},
    {"shloka_id": "ch_12", "ref": "Chapter 12 (AI Choice)", "theme": "Empathy, Client Care & Unshakeable Composure"},
    {"shloka_id": "ch_16", "ref": "Chapter 16 (AI Choice)", "theme": "Fearless Pricing, Integrity & Non-Anger"},
    {"shloka_id": "ch_17", "ref": "Chapter 17 (AI Choice)", "theme": "Truthful Speech, Sales Trust & Giving Back"},
    {"shloka_id": "ch_18", "ref": "Chapter 18 (AI Choice)", "theme": "Craft Mastery, Delegation & Strategy"},
]

# Offline emergency fallback shloka pool (only used when AI service is unavailable or offline).
GITA_SHLOKA_BANK: list[dict[str, Any]] = [
    {
        "shloka_id": "bg_2_47",
        "ref": "BG 2.47",
        "chapter": 2,
        "verse": 47,
        "theme": "Focus on Execution, Not Deal Anxiety",
        "sanskrit_devanagari": "कर्मण्येवाधिकारस्ते मा फलेषु कदाचन।",
        "transliteration": "Karmanye vadhikaraste ma phaleshu kadachana",
        "core_meaning": "You have the right to dedicated action alone, never to obsess over outcomes.",
        "business_angle": "Chasing client replies with anxiety ruins sales calls; focus on crisp daily outreach, quality delivery, and honest follow-ups.",
        "action_seed": "Make your top 5 pending customer follow-up calls today without worrying about immediate yes or no.",
    },
    {
        "shloka_id": "bg_2_48",
        "ref": "BG 2.48",
        "chapter": 2,
        "verse": 48,
        "theme": "Balance in Profit, Loss & Rejections",
        "sanskrit_devanagari": "योगस्थः कुरु कर्माणि सङ्गं त्यक्त्वा धनञ्जय। सिद्ध्यसिद्ध्योः समो भूत्वा।",
        "transliteration": "Yogasthah kuru karmani sangam tyaktva dhananjaya, siddhy-asiddhyoh samo bhutva",
        "core_meaning": "Stay balanced in both victory and setback while giving your full effort.",
        "business_angle": "One big order shouldn't make us overconfident, and one lost quotation shouldn't shake a whole week.",
        "action_seed": "Review one lost deal calmly today and write down 1 improvement for your next quote.",
    },
    {
        "shloka_id": "bg_3_21",
        "ref": "BG 3.21",
        "chapter": 3,
        "verse": 21,
        "theme": "Founder Discipline Sets Team Culture",
        "sanskrit_devanagari": "यद्यदाचरति श्रेष्ठस्तत्तदेवेतरो जनः।",
        "transliteration": "Yad yad acharati shreshthas tat tad evetaro janah",
        "core_meaning": "Whatever standards a leader practices daily, the entire team naturally follows.",
        "business_angle": "Staff rarely copy what a founder lectures; they copy how punctual, polite, and organized the owner is every day.",
        "action_seed": "Model one disciplined habit for your team today — start your morning huddle or CRM update on dot time.",
    },
    {
        "shloka_id": "bg_3_8",
        "ref": "BG 3.8",
        "chapter": 3,
        "verse": 8,
        "theme": "Consistent Daily Action Beats Big Plans",
        "sanskrit_devanagari": "नियतं कुरु कर्म त्वं कर्म ज्यायो ह्यकर्मणः।",
        "transliteration": "Niyatam kuru karma tvam karma jyayo hy akarmanah",
        "core_meaning": "Perform your scheduled duty consistently, because disciplined action is far superior to waiting passively.",
        "business_angle": "Waiting for the 'perfect market' or 'perfect brochure' costs more revenue than launching simple improvements today.",
        "action_seed": "Ship one pending quotation, proposal, or customer check-in that you were postponing for perfection.",
    },
    {
        "shloka_id": "bg_6_5",
        "ref": "BG 6.5",
        "chapter": 6,
        "verse": 5,
        "theme": "Self-Accountability & Upgrading Yourself",
        "sanskrit_devanagari": "उद्धरेदात्मनात्मानं नात्मानमवसादयेत्।",
        "transliteration": "Uddhared atmanatmanam natmanam avasadayet",
        "core_meaning": "Elevate yourself through your own disciplined mind; do not pull yourself down with self-doubt.",
        "business_angle": "In MSME business, market slowdown or competitors are external — your mindset, pricing clarity, and learning speed decide growth.",
        "action_seed": "Spend 20 uninterrupted minutes today upgrading one core sales or product skill.",
    },
    {
        "shloka_id": "bg_2_50",
        "ref": "BG 2.50",
        "chapter": 2,
        "verse": 50,
        "theme": "Excellence in Craft & Systems (Yoga = Skill)",
        "sanskrit_devanagari": "योगः कर्मसु कौशलम्।",
        "transliteration": "Yogah karmasu kaushalam",
        "core_meaning": "True mastery is excellence, grace, and precision in everyday work.",
        "business_angle": "Customers remember error-free invoices, on-time dispatch, and zero-follow-up service far longer than cheap discounts.",
        "action_seed": "Fix one recurring operational friction or checklist step in your delivery process today.",
    },
    {
        "shloka_id": "bg_17_15",
        "ref": "BG 17.15",
        "chapter": 17,
        "verse": 15,
        "theme": "Trust-Building Sales & Client Speech",
        "sanskrit_devanagari": "अनुद्वेगकरं वाक्यं सत्यं प्रियहितं च यत्।",
        "transliteration": "Anudvega-karam vakyam satyam priya-hitam cha yat",
        "core_meaning": "Speak words that are calm, truthful, pleasant, and genuinely beneficial to the listener.",
        "business_angle": "Pushy sales scripts break trust; honest clarity about pricing, timelines, and client benefit creates lifelong referrals.",
        "action_seed": "Give every prospect today transparent delivery timelines even if it takes extra explanation.",
    },
    {
        "shloka_id": "bg_18_45",
        "ref": "BG 18.45",
        "chapter": 18,
        "verse": 45,
        "theme": "Owning Your Niche Without Distraction",
        "sanskrit_devanagari": "स्वे स्वे कर्मण्यभिरतः संसिद्धिं लभते नरः।",
        "transliteration": "Sve sve karmany abhiratah samsiddhim labhate narah",
        "core_meaning": "A person attains mastery and fulfillment by dedicating deeply to their true craft.",
        "business_angle": "Chasing 10 unrelated side-businesses dilutes your brand; becoming the #1 specialist in your niche wins high-margin deals.",
        "action_seed": "Write down your single strongest customer problem and highlight it in today's conversations.",
    },
    {
        "shloka_id": "bg_6_26",
        "ref": "BG 6.26",
        "chapter": 6,
        "verse": 26,
        "theme": "Refocusing Attention During Busy Days",
        "sanskrit_devanagari": "यतो यतो निश्चलति मनश्चञ्चलमस्थिरम्। ततस्ततो नियम्यैतदात्मन्येव वशं नयेत्।",
        "transliteration": "Yato yato nishchalati manash chanchalam asthiram, tatas tato niyamyaitat",
        "core_meaning": "Whenever the restless mind wanders, gently bring it back to what truly matters.",
        "business_angle": "Notifications, WhatsApp pings, and small fires hijack a founder's whole day unless we consciously return to high-value tasks.",
        "action_seed": "Block a 45-minute zero-phone deep work window today for your highest-priority client proposal.",
    },
    {
        "shloka_id": "bg_2_14",
        "ref": "BG 2.14",
        "chapter": 2,
        "verse": 14,
        "theme": "Navigating Temporary Market Cycles",
        "sanskrit_devanagari": "मात्रास्पर्शास्तु कौन्तेय शीतोष्णसुखदुःखदाः। आगमापायिनोऽनित्यास्तांस्तितिक्षस्व।",
        "transliteration": "Matra-sparshas tu kaunteya shitoshna-sukha-duhkha-dah, agamapayino nityas",
        "core_meaning": "Good phases and tough seasons come and go like summer and winter; endure with steadiness.",
        "business_angle": "Every industry has slow months and cashflow dips; steady founders protect cash, serve existing clients better, and prepare for the upswing.",
        "action_seed": "Check in warmly with 3 loyal past clients today just to ask how their business is doing.",
    },
    {
        "shloka_id": "bg_3_19",
        "ref": "BG 3.19",
        "chapter": 3,
        "verse": 19,
        "theme": "Quiet Leadership & Ownership",
        "sanskrit_devanagari": "तस्मादसक्तः सततं कार्यं कर्म समाचर।",
        "transliteration": "Tasmad asaktah satatam karyam karma samachara",
        "core_meaning": "Without ego-attachment or drama, consistently execute the work that needs to be done.",
        "business_angle": "Silent reliability — answering emails fast, fixing mistakes early, and keeping promises — builds stronger authority than loud marketing.",
        "action_seed": "Clear one unglamorous backlog task today that your clients or teammates will quietly appreciate.",
    },
    {
        "shloka_id": "bg_4_34",
        "ref": "BG 4.34",
        "chapter": 4,
        "verse": 34,
        "theme": "Mentorship & Asking Customers Deep Questions",
        "sanskrit_devanagari": "तद्विद्धि प्रणिपातेन परिप्रश्नेन सेवया।",
        "transliteration": "Tad viddhi pranipatena pariprashnena sevaya",
        "core_meaning": "Learn deep truth through humility, thoughtful questioning, and genuine service.",
        "business_angle": "The best sales discovery and mentorship breakthroughs happen when founders listen twice as much as they pitch.",
        "action_seed": "In your next client meeting, ask 2 open 'why' questions before talking about your product.",
    },
    {
        "shloka_id": "bg_16_1",
        "ref": "BG 16.1",
        "chapter": 16,
        "verse": 1,
        "theme": "Fearless Pricing & Transparent Values",
        "sanskrit_devanagari": "अभयं सत्त्वसंशुद्धिर्ज्ञानयोगव्यवस्थितिः।",
        "transliteration": "Abhayam sattva-samshuddhir jnana-yoga-vyavasthitih",
        "core_meaning": "Fearlessness, purity of intent, and clarity of wisdom are the foundational virtues.",
        "business_angle": "Fear makes owners slash prices below profit; knowing your real value lets you quote confidently and walk away from toxic deals.",
        "action_seed": "Hold firm on your fair value today instead of giving an unnecessary panic discount.",
    },
    {
        "shloka_id": "bg_18_14",
        "ref": "BG 18.14",
        "chapter": 18,
        "verse": 14,
        "theme": "The 5 Factors Behind Every Business Win",
        "sanskrit_devanagari": "अधिष्ठानं तथा कर्ता करणं च पृथग्विधम्। विविधाश्च पृथक्चेष्टा दैवं चैवात्र पञ्चमम्।",
        "transliteration": "Adhishthanam tatha karta karanam cha prithag-vidham",
        "core_meaning": "Success blends the setup, the doer, the tools, diverse efforts, and grace/timing.",
        "business_angle": "Even a brilliant salesperson struggles with broken tools or unclear systems; upgrade your CRM, team skills, and processes together.",
        "action_seed": "Audit which of your 4 levers (setup, person, tools, follow-up effort) needs tightening this week.",
    },
    {
        "shloka_id": "bg_18_30",
        "ref": "BG 18.30",
        "chapter": 18,
        "verse": 30,
        "theme": "Strategic Clarity: What to Say No To",
        "sanskrit_devanagari": "प्रवृत्तिं च निवृत्तिं च कार्याकार्ये भयाभये। बन्धं मोक्षं च या वेत्ति बुद्धिः सा पार्थ सात्त्विकी।",
        "transliteration": "Pravrittim cha nivrittim cha karyakarye bhayabhaye",
        "core_meaning": "Sattvic intelligence clearly knows what to start, what to stop, and when to act.",
        "business_angle": "Saying 'yes' to every low-margin custom request chokes delivery for your best clients; sharp 'no's protect profitability.",
        "action_seed": "Identify 1 low-value time drain or wrong-fit task to stop or delegate this week.",
    },
    {
        "shloka_id": "bg_17_20",
        "ref": "BG 17.20",
        "chapter": 17,
        "verse": 20,
        "theme": "Generous Networking & Referral Giving",
        "sanskrit_devanagari": "दातव्यमिति यद्दानं दीयतेऽनुपकारिणे। देशे काले च पात्रे च तद्दानं सात्त्विकं स्मृतम्।",
        "transliteration": "Datavyam iti yad danam diyate nupakarine",
        "core_meaning": "Help given at the right time to the right person without expecting instant return is highest.",
        "business_angle": "In BNI and business communities, Givers Gain works only when you introduce partners sincerely without keeping score on every favor.",
        "action_seed": "Pass 1 genuinely useful introduction or helpful resource to a business partner today.",
    },
    {
        "shloka_id": "bg_6_35",
        "ref": "BG 6.35",
        "chapter": 6,
        "verse": 35,
        "theme": "Practice + Consistency Tames Chaos",
        "sanskrit_devanagari": "असंशयं महाबाहो मनो दुर्निग्रहं चलम्। अभ्यासेन तु कौन्तेय वैराग्येण च गृह्यते।",
        "transliteration": "Asamshayam maha-baho mano durnigraham chalam, abhyasena tu kaunteya",
        "core_meaning": "Though the mind is restless and hard to tame, steady daily practice masters it.",
        "business_angle": "Daily content, daily CRM tracking, or daily follow-ups feel hard for 7 days — after 30 days of abhyasa, your brand compounds automatically.",
        "action_seed": "Commit to one small 10-minute daily habit (video, CRM check, or thank-you call) for the next 7 days.",
    },
    {
        "shloka_id": "bg_18_63",
        "ref": "BG 18.63",
        "chapter": 18,
        "verse": 63,
        "theme": "Empowering Teams Instead of Micromanaging",
        "sanskrit_devanagari": "विमृश्यैतदशेषेण यथेच्छसि तथा कुरु।",
        "transliteration": "Vimrishyaitad asheshena yathechchhasi tatha kuru",
        "core_meaning": "After sharing full clarity and wisdom, trust people to decide and own their action.",
        "business_angle": "Micromanagement keeps a company stuck at 10 people; sharing clear SOPs and trusting managers builds scalable leaders.",
        "action_seed": "Define clear done-criteria on one delegated task today and let your teammate run with it.",
    },
    {
        "shloka_id": "bg_3_12",
        "ref": "BG 3.12",
        "chapter": 3,
        "verse": 12,
        "theme": "Ecosystem Thinking & Vendor/Partner Gratitude",
        "sanskrit_devanagari": "तैर्दत्तानप्रदायैभ्यो यो भुङ्क्ते स्तेन एव सः।",
        "transliteration": "Tair dattan apradayebhyo yo bhunkte stena eva sah",
        "core_meaning": "Receiving value from an ecosystem without giving back breaks harmony.",
        "business_angle": "Long-lasting companies treat vendors, staff, and referral partners fairly — appreciating them builds an unstoppable support network.",
        "action_seed": "Send a quick genuine thank-you message to 1 vendor, teammate, or partner who helped you recently.",
    },
    {
        "shloka_id": "bg_2_70",
        "ref": "BG 2.70",
        "chapter": 2,
        "verse": 70,
        "theme": "Staying Centered Like the Ocean",
        "sanskrit_devanagari": "आपूर्यमाणमचलप्रतिष्ठं समुद्रमापः प्रविशन्ति यद्वत्।",
        "transliteration": "Apuryamanam achala-pratishtham samudram apah pravishanti yadvat",
        "core_meaning": "Just as rivers enter the ocean yet it stays steady and unshaken, stay calm amidst inflows.",
        "business_angle": "When multiple client urgencies hit on Monday morning, an ocean-calm founder prioritizes methodically instead of spreading panic.",
        "action_seed": "Write your top 3 priorities on paper before checking noisy chat threads this morning.",
    },
    {
        "shloka_id": "bg_4_38",
        "ref": "BG 4.38",
        "chapter": 4,
        "verse": 38,
        "theme": "Nothing Beats Industry Knowledge & Wisdom",
        "sanskrit_devanagari": "न हि ज्ञानेन सदृशं पवित्रमिह विद्यते।",
        "transliteration": "Na hi jnanena sadrisham pavitram iha vidyate",
        "core_meaning": "In this world, nothing purifies and empowers work like true knowledge.",
        "business_angle": "Educating buyers with clear specs, ROI math, and real knowledge beats flashy gimmicks every time.",
        "action_seed": "Share 1 educational tip today that helps your customer avoid a costly buying mistake.",
    },
    {
        "shloka_id": "bg_16_2",
        "ref": "BG 16.2",
        "chapter": 16,
        "verse": 2,
        "theme": "Integrity & Restraint Under Conflict",
        "sanskrit_devanagari": "अहिंसा सत्यमक्रोधस्त्यागः शान्तिरपैशुनम्।",
        "transliteration": "Ahimsa satyam akrodhas tyagah shantir apaishunam",
        "core_meaning": "Non-harm, truthfulness, freedom from anger, peace, and avoiding fault-finding uplift everyone.",
        "business_angle": "Never badmouth competitors in front of clients; speaking about your own quality with zero anger commands instant respect.",
        "action_seed": "Handle any tough customer feedback or delayed payment today with calm firmness and zero anger.",
    },
    {
        "shloka_id": "bg_11_33",
        "ref": "BG 11.33",
        "chapter": 11,
        "verse": 33,
        "theme": "Be an Instrument of Excellence",
        "sanskrit_devanagari": "निमित्तमात्रं भव सव्यसाचिन्।",
        "transliteration": "Nimitta-matram bhava savyasachin",
        "core_meaning": "Rise up, become a focused instrument of positive action, and claim your responsibility.",
        "business_angle": "Stop waiting for referrals or leads to magically appear — become the proactive catalyst in your industry network.",
        "action_seed": "Reach out to 2 dream prospects or strategic partners proactively before day end.",
    },
    {
        "shloka_id": "bg_18_47",
        "ref": "BG 18.47",
        "chapter": 18,
        "verse": 47,
        "theme": "Authentic Business Strategy Over Copycatting",
        "sanskrit_devanagari": "श्रेयान्स्वधर्मो विगुणः परधर्मात्स्वनुष्ठितात्।",
        "transliteration": "Shreyan sva-dharmo vigunah para-dharmat sv-anushthitat",
        "core_meaning": "Your own authentic path, even with small imperfections, is better than blindly copying another.",
        "business_angle": "Copying a competitor's discount strategy or ad style hides your uniqueness; highlight your own real strength and story.",
        "action_seed": "Record today's short video in your own natural voice rather than copying someone else's script style.",
    },
]

CONSULTING_TOPICS: list[str] = [
    "Why slashing prices kills MSME margins — and how to sell value instead",
    "3 costly mistakes customers make before choosing our industry service",
    "One real client win this week & how we solved their bottleneck fast",
    "Why slow follow-ups lose 60% of warm inquiries (and our 24-hour rule)",
    "How to build repeatable referral trust inside business networks",
    "3 questions every business owner should ask before signing a vendor contract",
    "Behind the scenes: how we guarantee zero-surprise delivery & quality",
    "How disciplined weekly reviews turn chaotic teams into predictable winners",
]


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _ist_now(now: datetime | None = None) -> datetime:
    base = now or _utc_now()
    if base.tzinfo is None:
        base = base.replace(tzinfo=UTC)
    return base.astimezone(_IST_ZONE)


def _today_ist(now: datetime | None = None) -> str:
    return _ist_now(now).strftime("%Y-%m-%d")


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


def _sanitize_post_url(raw: str | None) -> str:
    val = str(raw or "").strip()[:500]
    if not val:
        return ""
    if not re.match(r"^https?://", val, flags=re.IGNORECASE):
        raise ValueError("Post link must start with https:// or http:// (or leave blank).")
    return val


def _validate_date_ist(raw: str | None) -> str:
    val = str(raw or "").strip()
    if not val:
        return _today_ist()
    try:
        datetime.strptime(val, "%Y-%m-%d")
        return val
    except ValueError as exc:
        raise ValueError("Date must be in YYYY-MM-DD format.") from exc


def compute_video_metrics(script_text: str, target_seconds: int = 45) -> dict[str, Any]:
    """Compute spoken word count & speaking duration (~2.5 words/sec for calm video delivery)."""
    clean = str(script_text or "").strip()
    words = [w for w in re.split(r"\s+", clean) if w]
    wc = len(words)
    target = max(30, min(60, int(target_seconds or 45)))
    est_sec = round(wc / 2.5) if wc else 0
    low_ok = max(22, target - 7)
    high_ok = target + 6
    if wc == 0:
        status = "Empty"
        color = "slate"
    elif est_sec < low_ok:
        status = f"Too Short (~{est_sec}s · add ~{max(6, int((low_ok - est_sec) * 2.5))} words)"
        color = "warning"
    elif est_sec > high_ok:
        status = f"Slightly Long (~{est_sec}s · trim ~{max(6, int((est_sec - target) * 2.5))} words)"
        color = "warning"
    else:
        status = f"Spot On (~{est_sec}s for {target}s Reel/Short)"
        color = "success"
    return {
        "word_count": wc,
        "estimated_seconds": est_sec,
        "target_seconds": target,
        "pacing_status": status,
        "pacing_color": color,
    }


def _normalize_platforms(raw: Any) -> dict[str, dict[str, Any]]:
    src = raw if isinstance(raw, dict) else {}
    out: dict[str, dict[str, Any]] = {}
    for p in VALID_PLATFORMS:
        item = src.get(p) if isinstance(src.get(p), dict) else {}
        url_raw = str(item.get("url") or "").strip()[:500]
        safe_url = url_raw if re.match(r"^https?://", url_raw, flags=re.IGNORECASE) else ""
        out[p] = {
            "posted": bool(item.get("posted", False)),
            "url": safe_url,
        }
    return out


def get_video_settings(company_id: int) -> dict[str, Any]:
    """Return tenant-scoped Daily Video automation settings."""
    cid = int(company_id)
    doc = store.video_settings.find_one({"company_id": cid}) or {}
    return {
        "company_id": cid,
        "auto_generate_daily": bool(doc.get("auto_generate_daily", True)),
        "morning_hour_ist": int(doc.get("morning_hour_ist", 7)),
        "morning_minute_ist": int(doc.get("morning_minute_ist", 30)),
        "default_tone": (
            str(doc.get("default_tone") or "warm_hinglish")
            if str(doc.get("default_tone") or "") in VALID_VIDEO_TONES
            else "warm_hinglish"
        ),
        "default_duration": (
            int(doc.get("default_duration", 45)) if int(doc.get("default_duration", 45)) in (30, 45, 60) else 45
        ),
        "auto_send_whatsapp": bool(doc.get("auto_send_whatsapp", False)),
        "recipient_phone": str(doc.get("recipient_phone") or ""),
        "recipient_name": str(doc.get("recipient_name") or "Business Owner"),
        "auto_send_email": bool(doc.get("auto_send_email", False)),
        "recipient_email": str(doc.get("recipient_email") or ""),
        "last_auto_date_ist": str(doc.get("last_auto_date_ist") or ""),
        "updated_at": str(doc.get("updated_at") or ""),
    }


def save_video_settings(company_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    """Validate and persist Daily Video morning automation settings for a company."""
    cid = int(company_id)
    prev = get_video_settings(cid)
    auto_wa = bool(payload.get("auto_send_whatsapp", False))
    auto_em = bool(payload.get("auto_send_email", False))
    phone = str(payload.get("recipient_phone") or "").strip()[:30]
    email = str(payload.get("recipient_email") or "").strip()[:160]
    if auto_wa and not phone:
        raise ValueError("Please enter a WhatsApp number before enabling automatic morning WhatsApp script delivery.")
    if auto_em and not email:
        raise ValueError("Please enter an Email address before enabling automatic morning Email script delivery.")

    tone = str(payload.get("default_tone") or prev["default_tone"]).strip()
    if tone not in VALID_VIDEO_TONES:
        tone = "warm_hinglish"
    dur = int(payload.get("default_duration") or prev["default_duration"] or 45)
    if dur not in (30, 45, 60):
        dur = 45

    doc = {
        "company_id": cid,
        "auto_generate_daily": bool(payload.get("auto_generate_daily", True)),
        "morning_hour_ist": max(0, min(23, int(payload.get("morning_hour_ist", 7)))),
        "morning_minute_ist": max(0, min(59, int(payload.get("morning_minute_ist", 30)))),
        "default_tone": tone,
        "default_duration": dur,
        "auto_send_whatsapp": auto_wa,
        "recipient_phone": phone,
        "recipient_name": str(payload.get("recipient_name") or prev["recipient_name"] or "Business Owner").strip()[
            :100
        ],
        "auto_send_email": auto_em,
        "recipient_email": email,
        "last_auto_date_ist": prev.get("last_auto_date_ist") or "",
        "updated_at": _utc_now().isoformat(),
    }
    store.video_settings.update_one({"company_id": cid}, {"$set": doc}, upsert=True)
    return _clean_doc(doc)


def _shloka_by_id(shloka_id: str) -> dict[str, Any] | None:
    sid = str(shloka_id or "").strip().lower()
    for item in GITA_SHLOKA_BANK:
        if item["shloka_id"] == sid:
            return item
    return None


def _pick_fresh_shloka(requested_id: str, recent_logs: list[dict[str, Any]]) -> dict[str, Any]:
    req = str(requested_id or "auto").strip().lower()
    if req != "auto":
        found = _shloka_by_id(req)
        if found:
            return found

    recent_ids = [
        str(entry.get("shloka_id") or "")
        for entry in recent_logs
        if str(entry.get("video_mode") or "gita") == "gita" and entry.get("shloka_id")
    ]
    for shloka in GITA_SHLOKA_BANK:
        if shloka["shloka_id"] not in recent_ids[:20]:
            return shloka
    for shloka in GITA_SHLOKA_BANK:
        if shloka["shloka_id"] != (recent_ids[0] if recent_ids else ""):
            return shloka
    return GITA_SHLOKA_BANK[0]


def _build_social_captions(
    *,
    video_mode: str,
    title: str,
    ref_label: str,
    verse_text: str,
    meaning_text: str,
    business_lesson: str,
    one_action: str,
    organization_name: str,
) -> dict[str, str]:
    org_tag = re.sub(r"[^a-zA-Z0-9]", "", organization_name or "Business")[:24] or "Business"
    if video_mode == "consulting":
        ig = (
            f"💡 {title}\n\n"
            f"📌 Key Insight: {business_lesson}\n"
            f"✅ Today's Action: {one_action}\n\n"
            f"Save this reel for your team & follow @{org_tag} for daily business clarity.\n"
            f"#BusinessTips #IndianBusiness #MSMEIndia #Entrepreneurship #SalesStrategy #{org_tag}"
        )
        yt = (
            f"{title} | 60-Sec Business Consulting (#Shorts)\n\n"
            f"In today's video:\n• {business_lesson}\n• Action step: {one_action}\n\n"
            f"Subscribe for daily practical business lessons from {organization_name}.\n"
            f"#Shorts #BusinessGrowth #IndianEntrepreneurs #{org_tag}"
        )
        li = (
            f"Most teams miss this simple truth: {business_lesson}\n\n"
            f"One practical step for founders today:\n→ {one_action}\n\n"
            f"What has worked best in your company? Share below.\n\n"
            f"#Leadership #B2BIndia #MSME #BusinessOperations #{org_tag}"
        )
    else:
        ig = (
            f"🪷 Daily Bhagavad Gita for Business Owners ({ref_label})\n\n"
            f"✨ {verse_text}\n"
            f"Meaning: {meaning_text}\n\n"
            f"💼 Business Lesson: {business_lesson}\n"
            f"🎯 One Action Today: {one_action}\n\n"
            f"Save & share with a fellow founder!\n"
            f"#BhagavadGita #GitaForBusiness #IndianEntrepreneurs #FounderMindset #KarmaYoga #{org_tag}"
        )
        yt = (
            f"{ref_label}: {title} | Gita Wisdom for Business Owners #Shorts\n\n"
            f"Shloka: {verse_text}\n"
            f"Lesson: {business_lesson}\n"
            f"Today's 1 Action: {one_action}\n\n"
            f"#BhagavadGita #Shorts #BusinessMindset #IndianBusiness #{org_tag}"
        )
        li = (
            f"Ancient Indian wisdom meets modern boardrooms — {ref_label}: {title}\n\n"
            f"Verse: {verse_text}\n"
            f"Meaning: {meaning_text}\n\n"
            f"What it teaches founders & sales leaders:\n{business_lesson}\n\n"
            f"One action for your team today:\n→ {one_action}\n\n"
            f"#BhagavadGita #Leadership #IndianBusiness #Entrepreneurship #{org_tag}"
        )
    return {"instagram": ig, "youtube": yt, "linkedin": li}


def _deterministic_video_content(
    *,
    video_mode: str,
    shloka: dict[str, Any] | None,
    custom_topic: str,
    organization_name: str,
    user_name: str,
    industry_label: str,
    tone: str,
    target_seconds: int,
) -> dict[str, Any]:
    org = organization_name or "Our Company"
    speaker = user_name or "Founder"
    ind = industry_label or "Business Solutions"

    if video_mode == "consulting":
        topic = (custom_topic or CONSULTING_TOPICS[0]).strip()
        if tone == "hindi":
            verse_text = f"बिज़नेस इनसाइट: {topic}"
            meaning_text = f"आज के बाज़ार में {ind} ग्राहकों को सबसे ज़्यादा भरोसा स्पष्टता और समय पर सेवा से मिलता है।"
            business_lesson = f"{org} में हमने देखा है कि जब मालिक सही सवाल पूछते हैं और क्वालिटी पर टिके रहते हैं, तो रेफरल और मुनाफ़ा दोनों अपने आप बढ़ते हैं।"
            one_action = f"आज अपने 3 मुख्य ग्राहकों से {topic.lower()} पर सीधी बात करें और एक क्लियर नेक्स्ट स्टेप तय करें।"
            spoken = (
                f"नमस्ते दोस्तों, मैं {speaker} हूँ {org} से। आज की कंसल्टिंग बात: {topic}. "
                f"{meaning_text} {business_lesson} आज का एक आसान एक्शन: {one_action} धन्यवाद!"
            )
        elif tone == "crisp_english":
            verse_text = f"Business Focus: {topic}"
            meaning_text = (
                f"In {ind}, buyers stay loyal to partners who solve problems transparently rather than cutting corners."
            )
            business_lesson = f"At {org}, focusing on predictable quality and crisp follow-ups protects margins and drives warm referrals."
            one_action = (
                "Audit one active client conversation today and send a clear value-first next step before 5 PM."
            )
            spoken = (
                f"Hi everyone, I'm {speaker} from {org}. Let's talk about {topic}. "
                f"{meaning_text} {business_lesson} Your one action for today: {one_action} Save this and follow for more!"
            )
        else:
            verse_text = f"Consulting Topic: {topic}"
            meaning_text = (
                f"{ind} me log sasta vendor nahi, dependable partner dhoondhte hain jo time aur paisa dono bachaye."
            )
            business_lesson = f"{org} me hamara real experience yahi hai — jab aap customer ka problem pehle samajhte ho, toh margin protect hota hai aur referrals double hote hain."
            one_action = "Aaj apni team ke saath 1 active client deal review kijiye aur clear value highlight kijiye."
            spoken = (
                f"Namaste founders! Main {speaker} hoon {org} se. Aaj ka practical business tip: {topic}. "
                f"{meaning_text} {business_lesson} Aaj ka 1 simple action: {one_action} Save & follow for daily clarity!"
            )
        if target_seconds >= 60:
            spoken += " Comment 'GROWTH' below agar aapko is topic par hamari checklist chahiye."
        captions = _build_social_captions(
            video_mode="consulting",
            title=topic,
            ref_label="Consulting",
            verse_text=verse_text,
            meaning_text=meaning_text,
            business_lesson=business_lesson,
            one_action=one_action,
            organization_name=org,
        )
        return {
            "title": topic[:140],
            "shloka_id": "",
            "shloka_ref": "Consulting",
            "verse_text": verse_text,
            "meaning_text": meaning_text,
            "business_lesson": business_lesson,
            "one_action": one_action,
            "spoken_script": re.sub(r"\s+", " ", spoken).strip(),
            "captions": captions,
            "ai_mode": "deterministic",
        }

    assert shloka is not None
    ref = shloka["ref"]
    theme = shloka["theme"]
    sanskrit_line = f"{shloka['sanskrit_devanagari']} ({shloka['transliteration']})"
    if tone == "hindi":
        meaning = shloka["core_meaning"]
        lesson = f"व्यापार और {ind} में: {shloka['business_angle']}" if ind else shloka["business_angle"]
        action = shloka["action_seed"]
        spoken = (
            f"नमस्ते बिज़नेस लीडर्स! आज की भगवद् गीता सीख, {ref}: {shloka['transliteration']}. "
            f"इसका सरल अर्थ है — {meaning} व्यापार के लिए सीख: {lesson} "
            f"आज का एक ठोस कदम: {action} ऐसे ही दैनिक गीता बिज़नेस लेसन के लिए फॉलो करें।"
        )
    elif tone == "crisp_english":
        meaning = shloka["core_meaning"]
        lesson = f"For founders in {ind}: {shloka['business_angle']}"
        action = shloka["action_seed"]
        spoken = (
            f"Good morning founders — I'm {speaker} from {org}. Today's Bhagavad Gita lesson from {ref}: "
            f"\"{shloka['transliteration']}.\" It simply means: {meaning} "
            f"Here is the business takeaway: {lesson} "
            f"One action for today: {action} Save this and share with a fellow business owner."
        )
    else:
        meaning = shloka["core_meaning"]
        lesson = f"{org} aur {ind} jaise har business ke liye lesson: {shloka['business_angle']}"
        action = shloka["action_seed"]
        spoken = (
            f"Namaste business owners! Main {speaker} hoon {org} se. Aaj ka Bhagavad Gita shloka hai {ref}: "
            f"\"{shloka['transliteration']}.\" Iska matlab simple hai — {meaning} "
            f"Business lesson: {lesson} "
            f"Aaj ka 1 clear action: {action} Video pasand aaye toh save kijiye aur kal fir milte hain!"
        )
    if target_seconds >= 60:
        spoken += f" Remember {ref} whenever today feels overwhelming — stay steady and serve your customers well."
    captions = _build_social_captions(
        video_mode="gita",
        title=theme,
        ref_label=ref,
        verse_text=sanskrit_line,
        meaning_text=meaning,
        business_lesson=lesson,
        one_action=action,
        organization_name=org,
    )
    return {
        "title": f"{ref} · {theme}",
        "shloka_id": shloka["shloka_id"],
        "shloka_ref": ref,
        "verse_text": sanskrit_line,
        "meaning_text": meaning,
        "business_lesson": lesson,
        "one_action": action,
        "spoken_script": re.sub(r"\s+", " ", spoken).strip(),
        "captions": captions,
        "ai_mode": "deterministic",
    }


async def _emit_prog(
    cb: Callable[[str, int, str], Awaitable[None]] | None,
    step: str,
    progress: int,
    label: str,
) -> None:
    if cb is not None:
        await cb(step, progress, label)


async def generate_daily_video_script(
    *,
    company_id: int,
    organization_name: str = "Our Company",
    user_name: str = "Business Owner",
    crm_token: str | None = None,
    video_mode: str = "gita",
    shloka_id: str = "auto",
    custom_topic: str = "",
    tone: str = "warm_hinglish",
    target_seconds: int = 45,
    date_ist: str = "",
    replace_video_id: str = "",
    triggered_by: str = "manual",
    progress_cb: Callable[[str, int, str], Awaitable[None]] | None = None,
) -> dict[str, Any]:
    """Generate a 30-60s Gita/Consulting video script + IG/YT/LI captions and save to Daily Video Tracker."""
    cid = int(company_id)
    mode = str(video_mode or "gita").strip().lower()
    if mode not in VALID_VIDEO_MODES:
        mode = "gita"
    clean_tone = tone if tone in VALID_VIDEO_TONES else "warm_hinglish"
    secs = 30 if int(target_seconds or 45) <= 35 else (60 if int(target_seconds or 45) >= 55 else 45)
    clean_date = _validate_date_ist(date_ist)

    await _emit_prog(progress_cb, "context", 18, "Checking your industry context & zero-repeat video history...")
    recent_logs = [_clean_doc(d) for d in store.daily_video_logs.find({"company_id": cid})]
    recent_logs.sort(key=lambda d: (str(d.get("date_ist") or ""), str(d.get("created_at") or "")), reverse=True)

    ws = store.workspaces.find_one({"company_id": cid}) or {}
    ref_cfg = ws.get("referral_settings") if isinstance(ws.get("referral_settings"), dict) else {}
    industry_label = str(ref_cfg.get("industry_profile") or ws.get("industry_profile") or "").strip()
    if not industry_label and crm_token:
        try:
            inferred = await infer_company_referral_profile(
                company_id=cid,
                organization_name=organization_name,
                crm_token=crm_token,
            )
            industry_label = str(inferred.get("industry_label") or "").strip()
        except Exception as exc:
            _LOG.debug("Video studio industry inference skipped: %s", exc)
    industry_label = industry_label or f"{organization_name} Business"

    used_refs = [
        str(entry.get("shloka_ref") or "").strip()
        for entry in recent_logs
        if str(entry.get("video_mode") or "gita") == "gita" and entry.get("shloka_ref")
    ][:60]
    used_titles = [str(entry.get("title") or "").strip() for entry in recent_logs if entry.get("title")][:30]

    req_shloka = str(shloka_id or "auto").strip()
    chapter_match = re.match(r"^ch_(\d{1,2})$", req_shloka.lower())
    chapter_filter = int(chapter_match.group(1)) if chapter_match else 0
    explicit_shloka = None if (req_shloka.lower() == "auto" or chapter_match) else _shloka_by_id(req_shloka)

    await _emit_prog(
        progress_cb,
        "topic",
        45,
        (
            "AI is selecting a fresh Shloka across all 700 Gita verses..."
            if mode == "gita" and not explicit_shloka
            else (
                f"Framing {explicit_shloka['ref']} for {organization_name}..."
                if explicit_shloka
                else "AI is crafting a high-impact Consulting business topic..."
            )
        ),
    )

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    word_goal = round(secs * 2.5)
    ai_result: dict[str, Any] | None = None

    await _emit_prog(
        progress_cb, "ai_write", 72, "Writing 4-part teleprompter script & Instagram/YouTube/LinkedIn captions..."
    )

    if AsyncOpenAI is not None and api_key:
        tone_desc = VALID_VIDEO_TONES[clean_tone]
        if mode == "gita":
            if explicit_shloka:
                gita_directive = (
                    f"Use Bhagavad Gita {explicit_shloka['ref']}: {explicit_shloka['sanskrit_devanagari']} "
                    f"({explicit_shloka['transliteration']})."
                )
            elif chapter_filter:
                gita_directive = (
                    f"Autonomously pick a deeply relevant, authentic shloka from Bhagavad Gita Chapter {chapter_filter} "
                    f"for an Indian business founder in {industry_label}. NEVER repeat any of these already-used verses: {used_refs}."
                )
            else:
                gita_directive = (
                    f"Autonomously choose ONE fresh, authentic Bhagavad Gita shloka across ANY of the 18 Chapters (all 700 verses) "
                    f"that teaches a razor-sharp business lesson for {organization_name} ({industry_label}). "
                    f"STRICTLY do not repeat any verse in this list: {used_refs}. Prefer lesser-repeated gems as well as timeless classics."
                )
            topic_context = f"{gita_directive}\nAngle hint: {custom_topic or 'Connect deeply to daily sales, customer trust, leadership, and cashflow discipline.'}"
        else:
            topic_context = (
                f"Consulting Video replacing today's Gita slot for {organization_name} ({industry_label}). "
                f"Requested Topic: {custom_topic or 'Autonomously pick a practical, high-ROI consulting lesson or myth-buster never covered before.'} "
                f"Avoid repeating recent titles: {used_titles}."
            )

        prompt = (
            f"You are an expert executive video scriptwriter for Indian business owners & MSME founders.\n"
            f"Speaker: {user_name} from {organization_name} ({industry_label}).\n"
            f"Style/Language: {tone_desc}. Target speaking time: {secs} seconds (~{word_goal} words, strictly between {max(65, word_goal - 20)} and {word_goal + 20} words).\n"
            f"Assignment:\n{topic_context}\n\n"
            "Return STRICT JSON with keys:\n"
            "- shloka_ref: Exact Gita citation e.g. 'BG 6.23' or 'BG 12.15' (or 'Consulting' if consulting mode)\n"
            "- theme_title: Crisp 4-7 word theme title (max 80 chars)\n"
            "- verse_text: Authentic Sanskrit Devanagari shloka + clear Roman transliteration (or crisp 1-line consulting hook if consulting mode)\n"
            "- meaning_text: 1-2 sentence crystal clear plain meaning\n"
            "- business_lesson: Practical business lesson connected to sales, leadership, or client trust\n"
            "- one_action: 1 concrete action business owners can do TODAY\n"
            f"- spoken_script: Complete ready-to-read camera script (~{word_goal} words) blending Verse/Hook -> Meaning -> Business Lesson -> One Action naturally.\n"
            "- caption_instagram: Ready Instagram Reels caption with hashtags\n"
            "- caption_youtube: Ready YouTube Shorts description with #Shorts\n"
            "- caption_linkedin: Ready LinkedIn founder post with thoughtful question"
        )
        try:
            oai = AsyncOpenAI(api_key=api_key, timeout=20.0)
            resp = await oai.chat.completions.create(
                model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                temperature=0.72,
                response_format={"type": "json_object"},
                messages=[{"role": "user", "content": prompt}],
            )
            parsed = json.loads(str(resp.choices[0].message.content or "").strip())
            if isinstance(parsed, dict) and str(parsed.get("spoken_script") or "").strip():
                ref_val = (
                    "Consulting"
                    if mode == "consulting"
                    else str(parsed.get("shloka_ref") or (explicit_shloka or {}).get("ref") or "BG 2.47").strip()[:30]
                )
                theme_val = str(parsed.get("theme_title") or parsed.get("title") or "Business Wisdom").strip()[:110]
                title_full = theme_val if mode == "consulting" else f"{ref_val} · {theme_val}"
                ai_id = (
                    ""
                    if mode == "consulting"
                    else re.sub(r"[^a-z0-9]+", "_", ref_val.lower()).strip("_")[:32] or "bg_ai"
                )
                ai_result = {
                    "title": title_full[:140],
                    "shloka_id": ai_id,
                    "shloka_ref": ref_val,
                    "verse_text": str(parsed.get("verse_text") or "").strip()[:400],
                    "meaning_text": str(parsed.get("meaning_text") or "").strip()[:500],
                    "business_lesson": str(parsed.get("business_lesson") or "").strip()[:700],
                    "one_action": str(parsed.get("one_action") or "").strip()[:400],
                    "spoken_script": str(parsed.get("spoken_script") or "").strip()[:1800],
                    "captions": {
                        "instagram": str(parsed.get("caption_instagram") or "").strip()[:2000],
                        "youtube": str(parsed.get("caption_youtube") or "").strip()[:2000],
                        "linkedin": str(parsed.get("caption_linkedin") or "").strip()[:2000],
                    },
                    "ai_mode": "ai",
                }
        except Exception as exc:
            _LOG.debug("Daily video AI generation fell back offline safely: %s", exc)

    if ai_result is not None:
        base = ai_result
    else:
        fallback_shloka: dict[str, Any] | None = None
        if mode == "gita":
            if explicit_shloka:
                fallback_shloka = explicit_shloka
            elif chapter_filter:
                ch_pool = [s for s in GITA_SHLOKA_BANK if int(s.get("chapter") or 0) == chapter_filter]
                fallback_shloka = ch_pool[0] if ch_pool else _pick_fresh_shloka("auto", recent_logs)
            else:
                fallback_shloka = _pick_fresh_shloka("auto", recent_logs)
        base = _deterministic_video_content(
            video_mode=mode,
            shloka=fallback_shloka,
            custom_topic=custom_topic,
            organization_name=organization_name,
            user_name=user_name,
            industry_label=industry_label,
            tone=clean_tone,
            target_seconds=secs,
        )

    now_iso = _utc_now().isoformat()
    rep_id = str(replace_video_id or "").strip()
    existing = store.daily_video_logs.find_one({"company_id": cid, "video_id": rep_id}) if rep_id else None
    video_id = rep_id if existing else f"vid_{uuid.uuid4().hex[:10]}"
    metrics = compute_video_metrics(base["spoken_script"], secs)
    doc = {
        "company_id": cid,
        "video_id": video_id,
        "date_ist": clean_date,
        "video_mode": mode,
        "shloka_id": base["shloka_id"],
        "shloka_ref": base["shloka_ref"],
        "title": base["title"],
        "verse_text": base["verse_text"],
        "meaning_text": base["meaning_text"],
        "business_lesson": base["business_lesson"],
        "one_action": base["one_action"],
        "spoken_script": base["spoken_script"],
        "captions": base["captions"],
        "tone": clean_tone,
        "target_seconds": secs,
        "word_count": metrics["word_count"],
        "estimated_seconds": metrics["estimated_seconds"],
        "pacing_status": metrics["pacing_status"],
        "status": "drafted",
        "platforms": _normalize_platforms((existing or {}).get("platforms")),
        "notes": str((existing or {}).get("notes") or ""),
        "ai_mode": base["ai_mode"],
        "triggered_by": triggered_by,
        "created_at": str((existing or {}).get("created_at") or now_iso),
        "updated_at": now_iso,
    }
    store.daily_video_logs.update_one({"company_id": cid, "video_id": video_id}, {"$set": doc}, upsert=True)
    doc.pop("_id", None)
    await _emit_prog(progress_cb, "done", 100, f"Ready & saved to Daily Video Tracker ({doc['shloka_ref']}).")
    return doc


def create_video_log(company_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    """Create a manual entry (Gita or Consulting replacement) in Daily Video Tracker."""
    cid = int(company_id)
    mode = str(payload.get("video_mode") or "consulting").strip().lower()
    if mode not in VALID_VIDEO_MODES:
        mode = "consulting"
    status = str(payload.get("status") or "drafted").strip().lower()
    if status not in VALID_VIDEO_STATUSES:
        raise ValueError("Invalid video status.")
    title = str(payload.get("title") or "").strip()[:140]
    if not title:
        raise ValueError("Video title or topic is required.")
    date_ist = _validate_date_ist(payload.get("date_ist"))
    target_sec = int(payload.get("target_seconds") or 45)
    spoken = str(payload.get("spoken_script") or "").strip()[:1800]
    metrics = compute_video_metrics(spoken, target_sec)
    platforms = _normalize_platforms(payload.get("platforms"))
    if any(v["posted"] for v in platforms.values()) and status == "drafted":
        status = "posted"

    now_iso = _utc_now().isoformat()
    video_id = f"vid_{uuid.uuid4().hex[:10]}"
    doc = {
        "company_id": cid,
        "video_id": video_id,
        "date_ist": date_ist,
        "video_mode": mode,
        "shloka_id": str(payload.get("shloka_id") or "")[:30],
        "shloka_ref": str(payload.get("shloka_ref") or ("Consulting" if mode == "consulting" else "Gita"))[:40],
        "title": title,
        "verse_text": str(payload.get("verse_text") or "")[:400],
        "meaning_text": str(payload.get("meaning_text") or "")[:500],
        "business_lesson": str(payload.get("business_lesson") or "")[:700],
        "one_action": str(payload.get("one_action") or "")[:400],
        "spoken_script": spoken,
        "captions": {
            "instagram": str((payload.get("captions") or {}).get("instagram") or "")[:2000],
            "youtube": str((payload.get("captions") or {}).get("youtube") or "")[:2000],
            "linkedin": str((payload.get("captions") or {}).get("linkedin") or "")[:2000],
        },
        "tone": str(payload.get("tone") or "warm_hinglish")[:32],
        "target_seconds": metrics["target_seconds"],
        "word_count": metrics["word_count"],
        "estimated_seconds": metrics["estimated_seconds"],
        "pacing_status": metrics["pacing_status"],
        "status": status,
        "platforms": platforms,
        "notes": str(payload.get("notes") or "")[:500],
        "ai_mode": "manual",
        "triggered_by": "manual",
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    store.daily_video_logs.update_one({"company_id": cid, "video_id": video_id}, {"$set": doc}, upsert=True)
    doc.pop("_id", None)
    return doc


def update_video_log(company_id: int, video_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    """Update status, IG/YT/LI checkboxes/URLs, script, or mode on an existing Daily Video Tracker entry."""
    cid = int(company_id)
    vid = str(video_id or "").strip()
    existing = store.daily_video_logs.find_one({"company_id": cid, "video_id": vid})
    if not existing:
        raise ValueError("Daily video entry not found.")

    upd: dict[str, Any] = {"updated_at": _utc_now().isoformat()}
    if "title" in patch and patch["title"] is not None:
        title = str(patch["title"]).strip()[:140]
        if not title:
            raise ValueError("Video title cannot be empty.")
        upd["title"] = title
    if "video_mode" in patch and patch["video_mode"] is not None:
        vm = str(patch["video_mode"]).strip().lower()
        if vm not in VALID_VIDEO_MODES:
            raise ValueError("video_mode must be 'gita' or 'consulting'.")
        upd["video_mode"] = vm
        if vm == "consulting" and str(existing.get("shloka_ref") or "").startswith("BG "):
            upd["shloka_ref"] = "Consulting"
    if "date_ist" in patch and patch["date_ist"] is not None:
        upd["date_ist"] = _validate_date_ist(patch["date_ist"])
    for txt_k, max_len in (
        ("verse_text", 400),
        ("meaning_text", 500),
        ("business_lesson", 700),
        ("one_action", 400),
        ("notes", 500),
    ):
        if txt_k in patch and patch[txt_k] is not None:
            upd[txt_k] = str(patch[txt_k]).strip()[:max_len]
    if "spoken_script" in patch and patch["spoken_script"] is not None:
        spoken = str(patch["spoken_script"]).strip()[:1800]
        target_sec = int(patch.get("target_seconds") or existing.get("target_seconds") or 45)
        m = compute_video_metrics(spoken, target_sec)
        upd["spoken_script"] = spoken
        upd["word_count"] = m["word_count"]
        upd["estimated_seconds"] = m["estimated_seconds"]
        upd["pacing_status"] = m["pacing_status"]
        upd["target_seconds"] = m["target_seconds"]
    if "captions" in patch and isinstance(patch["captions"], dict):
        cur_caps = existing.get("captions") if isinstance(existing.get("captions"), dict) else {}
        upd["captions"] = {
            "instagram": str(patch["captions"].get("instagram", cur_caps.get("instagram", "")) or "")[:2000],
            "youtube": str(patch["captions"].get("youtube", cur_caps.get("youtube", "")) or "")[:2000],
            "linkedin": str(patch["captions"].get("linkedin", cur_caps.get("linkedin", "")) or "")[:2000],
        }

    platforms = _normalize_platforms(existing.get("platforms"))
    if "platforms" in patch and isinstance(patch["platforms"], dict):
        for p in VALID_PLATFORMS:
            if p in patch["platforms"] and isinstance(patch["platforms"][p], dict):
                item = patch["platforms"][p]
                if "posted" in item:
                    platforms[p]["posted"] = bool(item["posted"])
                if "url" in item:
                    platforms[p]["url"] = _sanitize_post_url(item["url"])
        upd["platforms"] = platforms

    explicit_status = str(patch.get("status") or "").strip().lower() if patch.get("status") is not None else ""
    if explicit_status:
        if explicit_status not in VALID_VIDEO_STATUSES:
            raise ValueError("Invalid video status.")
        upd["status"] = explicit_status
    elif "platforms" in patch:
        any_posted = any(v["posted"] for v in platforms.values())
        cur_status = str(existing.get("status") or "drafted")
        if any_posted and cur_status in {"drafted", "recorded", "edited"}:
            upd["status"] = "posted"
        elif not any_posted and cur_status == "posted":
            upd["status"] = "recorded"

    store.daily_video_logs.update_one({"company_id": cid, "video_id": vid}, {"$set": upd})
    fresh = store.daily_video_logs.find_one({"company_id": cid, "video_id": vid}) or {**existing, **upd}
    return _clean_doc(fresh)


def get_video_log_by_id(company_id: int, video_id: str) -> dict[str, Any] | None:
    doc = store.daily_video_logs.find_one({"company_id": int(company_id), "video_id": str(video_id)})
    return _clean_doc(doc) if doc else None


def delete_video_log(company_id: int, video_id: str) -> bool:
    deleted = _delete_tenant_doc(store.daily_video_logs, {"company_id": int(company_id), "video_id": str(video_id)})
    if deleted:
        from app.services.daily_video_renderer import remove_rendered_video_file

        remove_rendered_video_file(int(company_id), str(video_id))
    return deleted


def compute_video_tracker_stats(company_id: int, logs: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Compute streak, weekly consistency, platform counts, and Gita vs Consulting ratio."""
    cid = int(company_id)
    if logs is None:
        logs = [_clean_doc(d) for d in store.daily_video_logs.find({"company_id": cid})]

    today_str = _today_ist()
    today_dt = datetime.strptime(today_str, "%Y-%m-%d").date()
    week_ago_dt = today_dt - timedelta(days=6)

    posted_dates: set[str] = set()
    this_week_posted = 0
    posted_total = 0
    gita_count = 0
    consulting_count = 0
    ig_cnt = 0
    yt_cnt = 0
    li_cnt = 0
    today_done = False

    for entry in logs:
        mode = str(entry.get("video_mode") or "gita")
        if mode == "consulting":
            consulting_count += 1
        else:
            gita_count += 1

        plats = _normalize_platforms(entry.get("platforms"))
        if plats["instagram"]["posted"]:
            ig_cnt += 1
        if plats["youtube"]["posted"]:
            yt_cnt += 1
        if plats["linkedin"]["posted"]:
            li_cnt += 1

        d_str = str(entry.get("date_ist") or "").strip()
        is_posted = str(entry.get("status") or "") == "posted" or any(v["posted"] for v in plats.values())
        if d_str == today_str:
            today_done = True
        if is_posted:
            posted_total += 1
            if d_str:
                posted_dates.add(d_str)
                try:
                    d_obj = datetime.strptime(d_str, "%Y-%m-%d").date()
                    if week_ago_dt <= d_obj <= today_dt:
                        this_week_posted += 1
                except ValueError:
                    pass

    # Streak allows today not yet posted if yesterday was posted (so streak stays intact at 8 AM).
    streak = 0
    cursor = today_dt if today_str in posted_dates else (today_dt - timedelta(days=1))
    while cursor.strftime("%Y-%m-%d") in posted_dates:
        streak += 1
        cursor -= timedelta(days=1)

    return {
        "total_videos": len(logs),
        "posted_count": posted_total,
        "this_week_posted": this_week_posted,
        "gita_count": gita_count,
        "consulting_count": consulting_count,
        "instagram_count": ig_cnt,
        "youtube_count": yt_cnt,
        "linkedin_count": li_cnt,
        "current_streak_days": streak,
        "today_done": today_done,
        "today_ist": today_str,
    }


def list_video_logs(company_id: int) -> list[dict[str, Any]]:
    logs = [_clean_doc(d) for d in store.daily_video_logs.find({"company_id": int(company_id)})]
    logs.sort(key=lambda d: (str(d.get("date_ist") or ""), str(d.get("created_at") or "")), reverse=True)
    return logs


async def bootstrap_video_workspace(
    *,
    company_id: int,
    organization_name: str,
    user_name: str,
    crm_token: str | None = None,
) -> dict[str, Any]:
    """Load settings, shloka bank, consulting topics, tracker logs & consistency KPIs."""
    cid = int(company_id)
    logs = list_video_logs(cid)
    stats = compute_video_tracker_stats(cid, logs)
    cfg = get_video_settings(cid)

    ws = store.workspaces.find_one({"company_id": cid}) or {}
    ref_cfg = ws.get("referral_settings") if isinstance(ws.get("referral_settings"), dict) else {}
    industry = str(ref_cfg.get("industry_profile") or ws.get("industry_profile") or "").strip()
    if not industry and crm_token:
        try:
            inferred = await infer_company_referral_profile(
                company_id=cid,
                organization_name=organization_name,
                crm_token=crm_token,
            )
            industry = str(inferred.get("industry_label") or "").strip()
        except Exception as exc:
            _LOG.debug("Video workspace industry inference skipped: %s", exc)

    shloka_library = list(AI_GITA_CHAPTER_FILTERS) + [
        {
            "shloka_id": s["shloka_id"],
            "ref": s["ref"],
            "theme": s["theme"],
            "chapter": s["chapter"],
            "verse": s["verse"],
        }
        for s in GITA_SHLOKA_BANK
    ]
    resolved_ind = industry or f"{organization_name} Business"
    return {
        "logs": logs[:100],
        "stats": stats,
        "settings": cfg,
        "shloka_library": shloka_library,
        "next_fresh_shloka": {
            "shloka_id": "auto",
            "ref": "AI Auto-Select (700 Shlokas)",
            "theme": f"Tailored daily for {resolved_ind}",
        },
        "consulting_topics": [
            f"Why quality beats discounts in {resolved_ind}",
            f"3 costly mistakes {resolved_ind} buyers make before ordering",
            f"Real client win at {organization_name} this week & key takeaway",
            *CONSULTING_TOPICS[:4],
        ],
        "tones": VALID_VIDEO_TONES,
        "org_context": {
            "company_name": organization_name,
            "user_name": user_name,
            "industry": resolved_ind,
        },
    }


def format_video_share_message(entry: dict[str, Any], organization_name: str = "Our Company") -> tuple[str, str]:
    """Build clean WhatsApp/Email subject and body carrying script + IG/YT/LI captions."""
    ref = str(entry.get("shloka_ref") or "Daily Video")
    title = str(entry.get("title") or "Daily Business Wisdom")
    date_ist = str(entry.get("date_ist") or _today_ist())
    caps = entry.get("captions") if isinstance(entry.get("captions"), dict) else {}
    subj = f"Today's 60s Video Script ({ref} · {date_ist}) — {organization_name}"
    body = (
        f"🎥 DAILY VIDEO STUDIO — {organization_name}\n"
        f"Date: {date_ist} | Theme: {title}\n"
        "----------------------------------------\n"
        f"1. VERSE / HOOK:\n{entry.get('verse_text') or ''}\n\n"
        f"2. MEANING:\n{entry.get('meaning_text') or ''}\n\n"
        f"3. BUSINESS LESSON:\n{entry.get('business_lesson') or ''}\n\n"
        f"4. ONE ACTION TODAY:\n{entry.get('one_action') or ''}\n\n"
        "🎙️ READY TO RECORD SCRIPT (30–60s):\n"
        f"{entry.get('spoken_script') or ''}\n\n"
        "📱 INSTAGRAM / YOUTUBE / LINKEDIN CAPTION:\n"
        f"{caps.get('instagram') or caps.get('linkedin') or ''}"
    ).strip()
    return subj, body


def _safe_excel_val(value: Any) -> str:
    txt = str(value or "")
    if txt and txt[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{txt}"
    return txt


def append_video_tracker_worksheet(wb: Workbook, company_id: int) -> None:
    """Append the 'Daily Video Tracker' sheet to an existing openpyxl Workbook."""
    navy_fill = PatternFill(start_color="00388B", end_color="00388B", fill_type="solid")
    head_font = Font(bold=True, color="FFFFFF", size=11)
    ws = wb.create_sheet("Daily Video Tracker")
    headers = [
        "Date (IST)",
        "Type",
        "Ref / Theme",
        "Title / Topic",
        "Status",
        "Instagram Posted",
        "YouTube Posted",
        "LinkedIn Posted",
        "Words / Est. Sec",
        "One Action",
        "Notes",
    ]
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = navy_fill
        cell.font = head_font
        cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.freeze_panes = "A2"

    for row in list_video_logs(int(company_id)):
        plats = _normalize_platforms(row.get("platforms"))
        ws.append(
            [
                _safe_excel_val(row.get("date_ist")),
                _safe_excel_val(str(row.get("video_mode") or "gita").upper()),
                _safe_excel_val(row.get("shloka_ref")),
                _safe_excel_val(row.get("title")),
                _safe_excel_val(str(row.get("status") or "drafted").upper()),
                "YES" if plats["instagram"]["posted"] else "NO",
                "YES" if plats["youtube"]["posted"] else "NO",
                "YES" if plats["linkedin"]["posted"] else "NO",
                f"{int(row.get('word_count') or 0)}w (~{int(row.get('estimated_seconds') or 0)}s)",
                _safe_excel_val(row.get("one_action")),
                _safe_excel_val(row.get("notes")),
            ]
        )


def export_daily_video_workbook_xlsx(company_id: int) -> bytes:
    """Export standalone Excel workbook for Daily Video Tracker."""
    wb = Workbook()
    # Remove blank default sheet after creating Daily Video Tracker cleanly
    default_ws = wb.active
    append_video_tracker_worksheet(wb, int(company_id))
    if default_ws is not None and len(wb.sheetnames) > 1:
        wb.remove(default_ws)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


async def run_daily_video_morning_tick() -> int:
    """24x7 morning worker: auto-drafts today's Bhagavad Gita video and delivers if enabled."""
    generated = 0
    now_ist = _ist_now()
    today_str = now_ist.strftime("%Y-%m-%d")

    for ws in list(store.workspaces.find({})):
        cid = ws.get("company_id")
        if cid is None:
            continue
        cid_int = int(cid)
        cfg = get_video_settings(cid_int)
        if not cfg.get("auto_generate_daily", True):
            continue
        if cfg.get("last_auto_date_ist") == today_str:
            continue

        target_mins = int(cfg.get("morning_hour_ist", 7)) * 60 + int(cfg.get("morning_minute_ist", 30))
        now_mins = now_ist.hour * 60 + now_ist.minute
        if now_mins < target_mins:
            continue

        already_today = store.daily_video_logs.find_one({"company_id": cid_int, "date_ist": today_str})
        if already_today:
            store.video_settings.update_one({"company_id": cid_int}, {"$set": {"last_auto_date_ist": today_str}})
            continue

        org_name = str(ws.get("company_name") or f"Org {cid_int}")
        try:
            entry = await generate_daily_video_script(
                company_id=cid_int,
                organization_name=org_name,
                user_name=str(cfg.get("recipient_name") or "Founder"),
                video_mode="gita",
                shloka_id="auto",
                tone=str(cfg.get("default_tone") or "warm_hinglish"),
                target_seconds=int(cfg.get("default_duration") or 45),
                date_ist=today_str,
                triggered_by="auto_morning",
            )
            store.video_settings.update_one({"company_id": cid_int}, {"$set": {"last_auto_date_ist": today_str}})
            generated += 1

            if not bool(ws.get("emergency_stop")):
                from app.connectors.crm_client import mint_service_crm_token
                from app.services.inbox_delivery import stream_appointment_share_delivery

                sched_crm_tok = await mint_service_crm_token(cid_int) or ""
                if not sched_crm_tok:
                    continue
                subj, body_txt = format_video_share_message(entry, org_name)
                if cfg.get("auto_send_whatsapp") and cfg.get("recipient_phone"):
                    async for _ev in stream_appointment_share_delivery(
                        channel="whatsapp",
                        recipient=str(cfg["recipient_phone"]),
                        recipient_name=str(cfg.get("recipient_name") or "Founder"),
                        subject="",
                        body_text=body_txt,
                        appointment_id=f"vid_{entry['video_id']}",
                        mode="invite",
                        emergency_stop=False,
                        crm_token=sched_crm_tok,
                    ):
                        pass
                if cfg.get("auto_send_email") and cfg.get("recipient_email"):
                    async for _ev in stream_appointment_share_delivery(
                        channel="email",
                        recipient=str(cfg["recipient_email"]),
                        recipient_name=str(cfg.get("recipient_name") or "Founder"),
                        subject=subj,
                        body_text=body_txt,
                        appointment_id=f"vid_{entry['video_id']}",
                        mode="invite",
                        emergency_stop=False,
                        crm_token=sched_crm_tok,
                    ):
                        pass
        except Exception as exc:
            _LOG.debug("Daily video morning scheduler skipped company %s: %s", cid_int, exc)
    return generated
