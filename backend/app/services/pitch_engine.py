"""30-Second Weekly Presentation Engine: Auto-Profile Sync, Fresh Zero-Repeat AI Pitching & Pacing."""

from __future__ import annotations

import json
import logging
import os
import re
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

try:
    from openai import AsyncOpenAI
except ImportError:  # pragma: no cover
    AsyncOpenAI = None  # type: ignore[assignment]

from app.core.db import store
from app.services.referral_intelligence import infer_company_referral_profile

_LOG = logging.getLogger(__name__)

VALID_PITCH_ANGLES = (
    "referral_hook",
    "client_win",
    "problem_solver",
    "myth_buster",
    "urgent_offer",
    "authority_proof",
)

ANGLE_LABELS = {
    "auto": "Auto-Rotate Fresh Angle",
    "referral_hook": "Specific Referral Ask",
    "client_win": "Recent Client Win Story",
    "problem_solver": "Problem -> Solution Hook",
    "myth_buster": "Industry Myth Buster",
    "urgent_offer": "Limited Offer / Audit",
    "authority_proof": "Trust & ROI Numbers",
}

VALID_PITCH_TONES = {
    "crisp_english": "Crisp Business English",
    "warm_hinglish": "Warm Indian English / Hinglish",
    "hindi": "Natural Hindi Business Pitch",
    "bni_energetic": "High-Energy Networking / BNI Style",
}


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _current_week_label(now: datetime | None = None) -> str:
    dt = now or _utc_now()
    iso_cal = dt.isocalendar()
    return f"Week {iso_cal.week} · {dt.strftime('%b %Y')}"


def compute_pitch_metrics(script_text: str, target_seconds: int = 30) -> dict[str, Any]:
    """Compute spoken word count & speaking duration (~2.5 words/sec for natural delivery)."""
    clean = str(script_text or "").strip()
    words = [w for w in re.split(r"\s+", clean) if w]
    wc = len(words)
    target = max(15, min(60, int(target_seconds or 30)))
    est_sec = round(wc / 2.5) if wc else 0
    low_ok = max(10, target - 5)
    high_ok = target + 3
    if wc == 0:
        status = "Empty"
        color = "slate"
    elif est_sec < low_ok:
        status = f"Too Short (~{est_sec}s · add ~{max(5, int((low_ok - est_sec) * 2.5))} words)"
        color = "warning"
    elif est_sec > high_ok:
        status = f"Slightly Long (~{est_sec}s · trim ~{max(4, int((est_sec - target) * 2.5))} words)"
        color = "warning"
    else:
        status = f"Spot On (~{est_sec}s for {target}s slot)"
        color = "success"
    return {
        "word_count": wc,
        "estimated_seconds": est_sec,
        "target_seconds": target,
        "pacing_status": status,
        "pacing_color": color,
    }


def _clean_profile_doc(doc: dict[str, Any]) -> dict[str, Any]:
    out = dict(doc)
    out.pop("_id", None)
    return out


def _clean_pitch_doc(doc: dict[str, Any]) -> dict[str, Any]:
    out = dict(doc)
    out.pop("_id", None)
    return out


async def _ensure_default_profile(
    *,
    company_id: int,
    organization_name: str,
    user_name: str,
    crm_token: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Auto-seed default presenter profile from organization + CRM referral intelligence."""
    cid = int(company_id)
    inferred: dict[str, Any] = {}
    ws = store.workspaces.find_one({"company_id": cid}) or {}
    ref_cfg = ws.get("referral_settings") if isinstance(ws.get("referral_settings"), dict) else {}
    saved_prof = str(ref_cfg.get("industry_profile") or ws.get("industry_profile") or "").strip()
    saved_deals = str(ref_cfg.get("target_deals") or ws.get("target_deals") or "").strip()

    existing = store.pitch_profiles.find_one({"company_id": cid, "member_id": "default"})
    if existing:
        if (not saved_prof or not saved_deals) and crm_token:
            try:
                inferred = await infer_company_referral_profile(
                    company_id=cid,
                    organization_name=organization_name,
                    crm_token=crm_token,
                )
            except Exception as exc:
                _LOG.debug("Optional pitch context inference skipped: %s", exc)
        return _clean_profile_doc(existing), {
            "industry": saved_prof or str(inferred.get("industry_label") or ""),
            "target_deals": saved_deals or str(inferred.get("target_deals_summary") or ""),
            "suggested_asks": list(inferred.get("sample_asks") or []),
        }

    if not (saved_prof and saved_deals):
        try:
            inferred = await infer_company_referral_profile(
                company_id=cid,
                organization_name=organization_name,
                crm_token=crm_token,
            )
        except Exception as exc:
            _LOG.debug("Initial pitch industry inference skipped: %s", exc)
            inferred = {}

    prof_label = saved_prof or str(inferred.get("industry_label") or f"{organization_name} Specialist").strip()
    ideal_ref = (
        saved_deals
        or str(
            inferred.get("target_deals_summary")
            or f"Decision-makers and businesses looking for reliable {prof_label} solutions"
        ).strip()
    )

    now_iso = _utc_now().isoformat()
    default_doc = {
        "company_id": cid,
        "member_id": "default",
        "member_name": str(user_name or "Workspace Owner").strip()[:100],
        "company_name": str(organization_name or "Our Company").strip()[:120],
        "profession": prof_label[:160],
        "specialty": f"Helping clients with high-reliability, transparent {prof_label} delivery & support.",
        "ideal_referral": ideal_ref[:220],
        "city_region": "India",
        "is_default": True,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    store.pitch_profiles.update_one({"company_id": cid, "member_id": "default"}, {"$set": default_doc}, upsert=True)
    return _clean_profile_doc(default_doc), {
        "industry": prof_label,
        "target_deals": ideal_ref,
        "suggested_asks": list(inferred.get("sample_asks") or []),
    }


async def bootstrap_pitch_workspace(
    *,
    company_id: int,
    organization_name: str,
    user_name: str,
    crm_token: str | None = None,
) -> dict[str, Any]:
    """Load tenant-scoped presenter profiles, pitch archive, and suggested weekly asks."""
    cid = int(company_id)
    _, org_ctx = await _ensure_default_profile(
        company_id=cid,
        organization_name=organization_name,
        user_name=user_name,
        crm_token=crm_token,
    )
    profiles = [_clean_profile_doc(p) for p in store.pitch_profiles.find({"company_id": cid})]
    profiles.sort(key=lambda p: (0 if p.get("is_default") else 1, str(p.get("member_name") or "")))

    history = [_clean_pitch_doc(h) for h in store.pitch_history.find({"company_id": cid})]
    history.sort(key=lambda h: str(h.get("created_at") or ""), reverse=True)

    return {
        "profiles": profiles,
        "history": history[:40],
        "org_context": org_ctx,
        "angles": ANGLE_LABELS,
        "tones": VALID_PITCH_TONES,
        "current_week": _current_week_label(),
    }


def upsert_pitch_profile(company_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    """Create or update a member/presenter profile cleanly within one organization."""
    cid = int(company_id)
    mid = re.sub(r"[^a-zA-Z0-9_-]+", "", str(payload.get("member_id") or "").strip())[:40]
    if not mid:
        mid = f"mbr_{uuid.uuid4().hex[:8]}"

    existing = store.pitch_profiles.find_one({"company_id": cid, "member_id": mid})
    now_iso = _utc_now().isoformat()
    doc = {
        "company_id": cid,
        "member_id": mid,
        "member_name": str(payload.get("member_name") or "").strip()[:100] or "Team Member",
        "company_name": str(payload.get("company_name") or "").strip()[:120] or "Our Company",
        "profession": str(payload.get("profession") or "").strip()[:160],
        "specialty": str(payload.get("specialty") or "").strip()[:260],
        "ideal_referral": str(payload.get("ideal_referral") or "").strip()[:240],
        "city_region": str(payload.get("city_region") or "").strip()[:80],
        "is_default": bool((existing or {}).get("is_default", mid == "default")),
        "created_at": str((existing or {}).get("created_at") or now_iso),
        "updated_at": now_iso,
    }
    if not doc["profession"]:
        raise ValueError("Profession / Business description is required.")
    store.pitch_profiles.update_one({"company_id": cid, "member_id": mid}, {"$set": doc}, upsert=True)
    return _clean_profile_doc(doc)


def _delete_tenant_doc(collection: Any, filt: dict[str, Any]) -> bool:
    if hasattr(collection, "delete_one"):
        res = collection.delete_one(filt)
        return bool(getattr(res, "deleted_count", 0))
    deleted = collection.delete_many(filt)
    return bool(deleted if isinstance(deleted, int) else getattr(deleted, "deleted_count", 0))


def delete_pitch_profile(company_id: int, member_id: str) -> bool:
    cid = int(company_id)
    mid = str(member_id or "").strip()
    if mid == "default":
        raise ValueError("Cannot delete the primary organization presenter profile.")
    return _delete_tenant_doc(store.pitch_profiles, {"company_id": cid, "member_id": mid})


def _pick_fresh_angle(requested_angle: str, recent_pitches: list[dict[str, Any]]) -> str:
    req = str(requested_angle or "auto").strip().lower()
    if req in VALID_PITCH_ANGLES:
        return req
    recent_angles = [str(p.get("angle") or "") for p in recent_pitches[:5]]
    for cand in VALID_PITCH_ANGLES:
        if cand not in recent_angles[:3]:
            return cand
    for cand in VALID_PITCH_ANGLES:
        if cand != (recent_angles[0] if recent_angles else ""):
            return cand
    return "referral_hook"


def _deterministic_pitch(
    *,
    member_name: str,
    company_name: str,
    profession: str,
    weekly_ask: str,
    specialty: str,
    ideal_referral: str,
    recent_win: str,
    angle: str,
    tone: str,
    target_seconds: int,
) -> dict[str, str]:
    """Generate a high-craft fallback 30-sec pitch calibrated by angle and tone."""
    m_name = member_name or "Team"
    c_name = company_name or "Our Company"
    prof = profession or "Business Solutions"
    ask = weekly_ask or ideal_referral or f"business owners looking for trusted {prof}"
    spec = specialty or f"fast, zero-surprise {prof} delivery"
    win = recent_win or f"just helped a client cut turnaround time by 30% with our {prof} setup"

    if tone == "warm_hinglish":
        openers = {
            "client_win": f"Good morning everyone! Main {m_name} hoon, {c_name} se. Last week hi hamne {win}.",
            "problem_solver": f"Namaste team! Aksar businesses ko {prof} me delays aur hidden costs face karne padte hain — {c_name} me hum exact wahi solve karte hain.",
            "myth_buster": f"Hello everyone! Log sochte hain quality {prof} mehenga hota hai, jabki {c_name} me sahi planning se clients ka cost aur time dono bachta hai.",
            "urgent_offer": f"Good morning friends! Main {m_name}, {c_name} se — is hafte ham {ask} ke liye ek free quick evaluation de rahe hain.",
            "authority_proof": f"Namaste everyone! {m_name} here from {c_name} — hamari specialty hai {spec}.",
        }
        hook = openers.get(
            angle, f"Good morning everyone! Main {m_name} hoon {c_name} se — hum specialize karte hain {prof} me."
        )
        value = f"Hamari core strength hai {spec}, taaki client ko mile reliable results aur peace of mind."
        ask_line = (
            f"Is week meri specific ask hai: {ask}. Agar aapke network me koi aisa hai, toh please connect karaiye!"
        )
        memory = f"Yaad rakhiye: {m_name}, {c_name} — aapka trusted {prof} partner. Thank you!"
    elif tone == "hindi":
        hook = f"Namaskar sabhi ko! Main {m_name}, {c_name} se hoon aur hamara kaam hai {prof}."
        value = f"Is saptah humne {win}, kyunki hamari pehchan hai {spec}."
        ask_line = f"Is hafte mera vishesh anurodh hai: {ask} — kripya aise logon se mera parichay karayein."
        memory = f"Main {m_name}, {c_name} se — vishwas aur samay par kaam ki guarantee. Dhanyavaad!"
    else:
        openers_en = {
            "client_win": f"Good morning! I'm {m_name} with {c_name}. Just recently we {win}.",
            "problem_solver": f"Have you noticed how many companies struggle with delays in {prof}? I'm {m_name} from {c_name}, and we fix that bottleneck cleanly.",
            "myth_buster": f"Most people think upgrading {prof} takes months of downtime — at {c_name}, our team proves it can be fast and predictable.",
            "urgent_offer": f"Good morning! I'm {m_name} from {c_name}. This week we're offering a complimentary 15-minute diagnostic for {ask}.",
            "authority_proof": f"Hi everyone, {m_name} from {c_name}. Businesses trust our {prof} team because we guarantee {spec}.",
        }
        hook = openers_en.get(angle, f"Good morning everyone! I'm {m_name} from {c_name}, specializing in {prof}.")
        value = (
            f"What makes us different is {spec}."
            if angle != "client_win"
            else f"By focusing on {spec}, our clients see measurable ROI fast."
        )
        ask_line = f"My specific ask this week is an introduction to {ask}."
        memory = f"Remember: {m_name} at {c_name} — making {prof} effortless for your referrals!"

    script = f"{hook} {value} {ask_line} {memory}"
    if target_seconds >= 45:
        script += " Any warm introduction you pass this week gets a 24-hour priority response from my desk."
    return {
        "script_text": re.sub(r"\s+", " ", script).strip(),
        "hook_line": hook,
        "value_line": value,
        "ask_line": ask_line,
        "memory_hook": memory,
        "generation_mode": "deterministic",
    }


async def _emit_pitch_progress(
    cb: Callable[[str, int, str], Awaitable[None]] | None,
    step: str,
    progress: int,
    label: str,
) -> None:
    if cb is not None:
        await cb(step, progress, label)


async def generate_weekly_pitch(
    *,
    company_id: int,
    organization_name: str,
    user_name: str,
    member_id: str = "default",
    profession: str = "",
    member_name: str = "",
    company_name: str = "",
    weekly_ask: str = "",
    recent_win: str = "",
    specialty: str = "",
    angle: str = "auto",
    tone: str = "crisp_english",
    target_seconds: int = 30,
    crm_token: str | None = None,
    progress_cb: Callable[[str, int, str], Awaitable[None]] | None = None,
) -> dict[str, Any]:
    """Generate a fresh, non-repetitive 30-second pitch and archive it for the organization."""
    cid = int(company_id)
    await _emit_pitch_progress(progress_cb, "context", 18, "Loading member profession & CRM organization context...")
    await _ensure_default_profile(
        company_id=cid,
        organization_name=organization_name,
        user_name=user_name,
        crm_token=crm_token,
    )

    clean_mid = re.sub(r"[^a-zA-Z0-9_-]+", "", str(member_id or "default").strip()) or "default"
    prof_doc = store.pitch_profiles.find_one({"company_id": cid, "member_id": clean_mid}) or {}

    eff_prof = str(profession or prof_doc.get("profession") or "").strip()[:160]
    if not eff_prof:
        raise ValueError("Please enter the member's profession or business before generating a pitch.")
    eff_ask = str(weekly_ask or prof_doc.get("ideal_referral") or "").strip()[:320]
    if not eff_ask:
        raise ValueError("Please enter this week's specific ask (target client, offer, or referral request).")

    eff_member = str(member_name or prof_doc.get("member_name") or user_name or "Workspace Member").strip()[:100]
    eff_company = str(company_name or prof_doc.get("company_name") or organization_name or "Our Company").strip()[:120]
    eff_spec = str(specialty or prof_doc.get("specialty") or "").strip()[:260]
    eff_win = str(recent_win or "").strip()[:260]
    eff_tone = tone if tone in VALID_PITCH_TONES else "crisp_english"
    eff_sec = max(20, min(60, int(target_seconds or 30)))

    await _emit_pitch_progress(progress_cb, "freshness", 42, "Checking recent weekly pitches to avoid repeating...")
    history = [dict(h) for h in store.pitch_history.find({"company_id": cid, "member_id": clean_mid})]
    history.sort(key=lambda h: str(h.get("created_at") or ""), reverse=True)
    chosen_angle = _pick_fresh_angle(angle, history)
    prev_snippets = [str(h.get("hook_line") or h.get("script_text") or "")[:120] for h in history[:4]]

    target_words = max(45, min(145, round(eff_sec * 2.5)))
    await _emit_pitch_progress(
        progress_cb,
        "ai_write",
        68,
        f"Writing fresh {eff_sec}s pitch ({ANGLE_LABELS.get(chosen_angle, chosen_angle)})...",
    )

    result = _deterministic_pitch(
        member_name=eff_member,
        company_name=eff_company,
        profession=eff_prof,
        weekly_ask=eff_ask,
        specialty=eff_spec,
        ideal_referral=str(prof_doc.get("ideal_referral") or ""),
        recent_win=eff_win,
        angle=chosen_angle,
        tone=eff_tone,
        target_seconds=eff_sec,
    )

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if AsyncOpenAI is not None and api_key:
        prev_block = "\n".join(f"- {s}" for s in prev_snippets) if prev_snippets else "None yet"
        tone_desc = VALID_PITCH_TONES[eff_tone]
        angle_desc = ANGLE_LABELS.get(chosen_angle, chosen_angle)
        prompt = (
            "You are an elite BNI & B2B presentation coach writing a spoken weekly 30-second info-mercial.\n"
            f"Presenter: {eff_member} from {eff_company}\n"
            f"Profession / Business: {eff_prof}\n"
            f"Core Strength / Specialty: {eff_spec or 'High quality & reliable service'}\n"
            f"This Week's Specific Ask: {eff_ask}\n"
            f"Recent Win / Highlight (if any): {eff_win or 'None specified'}\n"
            f"Required Creative Angle: {angle_desc}\n"
            f"Tone & Language: {tone_desc}\n"
            f"Target Speaking Duration: {eff_sec} seconds (STRICTLY aim for {target_words - 6} to {target_words + 6} words total so it reads naturally in {eff_sec}s!)\n"
            f"Previous week openings (DO NOT repeat these hooks or phrasing):\n{prev_block}\n\n"
            "Return STRICT JSON with keys:\n"
            "- script_text: Complete spoken script ready to read aloud seamlessly\n"
            "- hook_line: The opening attention hook sentence\n"
            "- value_line: What we do & concrete value/win sentence\n"
            "- ask_line: Clear specific this-week referral ask sentence\n"
            "- memory_hook: Memorable 1-line sign-off with presenter name & company"
        )
        try:
            oai = AsyncOpenAI(api_key=api_key, timeout=16.0)
            resp = await oai.chat.completions.create(
                model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                temperature=0.65,
                response_format={"type": "json_object"},
                messages=[{"role": "user", "content": prompt}],
            )
            parsed = json.loads(str(resp.choices[0].message.content or "").strip())
            if isinstance(parsed, dict) and str(parsed.get("script_text") or "").strip():
                result = {
                    "script_text": str(parsed.get("script_text") or "").strip()[:1500],
                    "hook_line": str(parsed.get("hook_line") or "").strip()[:300],
                    "value_line": str(parsed.get("value_line") or "").strip()[:350],
                    "ask_line": str(parsed.get("ask_line") or "").strip()[:350],
                    "memory_hook": str(parsed.get("memory_hook") or "").strip()[:240],
                    "generation_mode": "ai",
                }
        except Exception as exc:
            _LOG.debug("AI 30-sec pitch generation used deterministic fallback: %s", exc)

    await _emit_pitch_progress(progress_cb, "timing", 92, "Checking word count, speaking pace & saving to archive...")
    metrics = compute_pitch_metrics(result["script_text"], eff_sec)
    now_iso = _utc_now().isoformat()
    pitch_id = f"pit_{uuid.uuid4().hex[:10]}"
    week_lbl = _current_week_label()

    doc = {
        "company_id": cid,
        "pitch_id": pitch_id,
        "member_id": clean_mid,
        "member_name": eff_member,
        "company_name": eff_company,
        "profession": eff_prof,
        "weekly_ask": eff_ask,
        "recent_win": eff_win,
        "specialty": eff_spec,
        "angle": chosen_angle,
        "angle_label": ANGLE_LABELS.get(chosen_angle, chosen_angle),
        "tone": eff_tone,
        "tone_label": VALID_PITCH_TONES[eff_tone],
        "week_label": week_lbl,
        "is_favorite": False,
        **result,
        **metrics,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    store.pitch_history.update_one({"company_id": cid, "pitch_id": pitch_id}, {"$set": doc}, upsert=True)
    doc.pop("_id", None)
    await _emit_pitch_progress(
        progress_cb, "done", 100, f"Fresh {eff_sec}s pitch ready ({metrics['word_count']} words)!"
    )
    return doc


def update_pitch_item(company_id: int, pitch_id: str, updates: dict[str, Any]) -> dict[str, Any]:
    cid = int(company_id)
    doc = store.pitch_history.find_one({"company_id": cid, "pitch_id": str(pitch_id)})
    if not doc:
        raise ValueError("Pitch record not found.")

    merged = dict(doc)
    merged.pop("_id", None)
    if "script_text" in updates and updates["script_text"] is not None:
        clean_s = str(updates["script_text"]).strip()[:1800]
        if not clean_s:
            raise ValueError("Pitch script cannot be empty.")
        merged["script_text"] = clean_s
        merged.update(compute_pitch_metrics(clean_s, int(merged.get("target_seconds") or 30)))
    if "is_favorite" in updates and updates["is_favorite"] is not None:
        merged["is_favorite"] = bool(updates["is_favorite"])
    if "weekly_ask" in updates and updates["weekly_ask"] is not None:
        merged["weekly_ask"] = str(updates["weekly_ask"]).strip()[:320]
    merged["updated_at"] = _utc_now().isoformat()
    store.pitch_history.update_one({"company_id": cid, "pitch_id": str(pitch_id)}, {"$set": merged})
    return _clean_pitch_doc(merged)


def delete_pitch_item(company_id: int, pitch_id: str) -> bool:
    cid = int(company_id)
    return _delete_tenant_doc(store.pitch_history, {"company_id": cid, "pitch_id": str(pitch_id)})


def get_pitch_by_id(company_id: int, pitch_id: str) -> dict[str, Any] | None:
    doc = store.pitch_history.find_one({"company_id": int(company_id), "pitch_id": str(pitch_id)})
    return _clean_pitch_doc(doc) if doc else None
