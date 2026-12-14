"""Human-Grade Conversational Voice Assistant Engine:
- Hinglish + English natural dialogue, live tool narration, multi-turn memory
- Reuses all 96 CRM Management Copilot tools safely
- Optional OpenAI Neural TTS + GPT spoken dialogue polish with zero-key local fallbacks
"""

from __future__ import annotations

import io
import json
import logging
import os
import re
from collections import deque
from collections.abc import AsyncIterator
from typing import Any

import httpx
from fastapi import HTTPException

from app.connectors.crm_client import CrmClientError
from app.services.crm_auth import get_session_account
from app.services.crm_guardrail import (
    build_crm_domain_guardrail_prompt,
    build_wesal_identity_text,
    check_crm_guardrail,
    is_out_of_scope_query,
    resolve_org_display_name,
)
from app.services.crm_reader import try_answer_crm_copilot_query, try_answer_crm_read_query
from app.services.voice_intents import (
    build_human_tool_ack,
    classify_tool_domain,
    detect_voice_style,
    is_followup_utterance,
    normalize_hinglish_voice_command,
)

try:
    from openai import AsyncOpenAI
except ImportError:  # pragma: no cover
    AsyncOpenAI = None

MAX_AUDIO_BYTES = 10 * 1024 * 1024
logger = logging.getLogger(__name__)
MAX_VOICE_TURNS = 6
ALLOWED_TTS_VOICES = {"alloy", "ash", "coral", "echo", "fable", "nova", "onyx", "sage", "shimmer"}

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_MD_TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-+:?\s*\|)+\s*$")
_MD_DECOR_RE = re.compile(r"[`*_#>~]+")

_GREETING_RE = re.compile(
    r"^\s*(hi|hii+|hello|hey|namaste|namaskar|assalam|good\s+(?:morning|afternoon|evening)|"
    r"kya\s+haal(?:\s+hai)?|kaise\s+ho|how\s+are\s+you|sun+o|excuse\s+me)\s*[!?.]*\s*$",
    re.IGNORECASE,
)
_CAPABILITY_RE = re.compile(
    r"^\s*(who\s+are\s+you|what\s+can\s+you\s+do|tum\s+kaun\s+ho|kya\s+kya\s+kar\s+sakte\s+ho|"
    r"help\s+me|kya\s+help\s+karoge)\s*[!?.]*\s*$",
    re.IGNORECASE,
)
_THANKS_RE = re.compile(
    r"^\s*(thank(?:s|\s+you)|shukriya|dhanyavaad|ok\s+thanks|great\s+thanks|bahut\s+badhiya|nice|perfect)\s*[!?.]*\s*$",
    re.IGNORECASE,
)

# Per-(company_id, crm_user_id) short-term conversational voice memory
_VOICE_MEMORY: dict[tuple[int, int], deque[dict[str, str]]] = {}


def _actor_memory_key(bearer_token: str) -> tuple[int, int] | None:
    account = get_session_account(bearer_token) if bearer_token else None
    if not account:
        return None
    cid = int(account.get("company_id") or 0)
    uid = int(account.get("crm_user_id") or account.get("user_id") or 0)
    if cid <= 0 and uid <= 0:
        return None
    return (cid, uid)


def clear_voice_memory(bearer_token: str) -> None:
    key = _actor_memory_key(bearer_token)
    if key and key in _VOICE_MEMORY:
        _VOICE_MEMORY.pop(key, None)


def _get_recent_turns(bearer_token: str) -> list[dict[str, str]]:
    key = _actor_memory_key(bearer_token)
    if not key or key not in _VOICE_MEMORY:
        return []
    return list(_VOICE_MEMORY[key])


def _append_voice_turn(bearer_token: str, *, user_text: str, assistant_summary: str, domain: str) -> None:
    key = _actor_memory_key(bearer_token)
    if not key:
        return
    bucket = _VOICE_MEMORY.setdefault(key, deque(maxlen=MAX_VOICE_TURNS))
    bucket.append(
        {
            "user": str(user_text or "")[:240],
            "assistant": str(assistant_summary or "")[:300],
            "domain": str(domain or "general"),
        }
    )


def _payload_needs_confirmation(payload: dict[str, Any] | None) -> bool:
    if not isinstance(payload, dict):
        return False
    if (
        payload.get("confirmation_required")
        or payload.get("requires_confirmation")
        or payload.get("confirmation_token")
    ):
        return True
    blocks = payload.get("response_blocks")
    if isinstance(blocks, list):
        for blk in blocks:
            if isinstance(blk, dict) and str(blk.get("renderer_type") or "").lower() in {
                "confirmation",
                "action_confirm",
                "copilot_confirm",
            }:
                return True
    return False


def _clean_text_fragment(raw_text: str, *, include_tables: bool = False) -> str:
    text = str(raw_text or "")
    text = _HTML_TAG_RE.sub(" ", text)
    text = _MD_LINK_RE.sub(r"\1", text)

    clean_lines: list[str] = []
    for line in text.splitlines():
        if _MD_TABLE_SEP_RE.match(line):
            continue
        if "|" in line and line.strip().startswith("|"):
            if not include_tables:
                continue
            cells = [_MD_DECOR_RE.sub("", c).strip() for c in line.strip().strip("|").split("|")]
            cells = [c for c in cells if c]
            if cells:
                clean_lines.append(", ".join(cells) + ".")
            continue
        stripped = _MD_DECOR_RE.sub("", line).strip()
        if stripped:
            clean_lines.append(stripped)

    return re.sub(r"\s+", " ", " ".join(clean_lines)).strip()


def build_spoken_summary(raw_text: str, payload: dict[str, Any] | None = None, *, max_chars: int = 340) -> str:
    """Turn Markdown/HTML CRM answers into clean spoken sentences without raw syntax."""
    joined = _clean_text_fragment(raw_text, include_tables=False)
    if not joined:
        joined = "Your CRM request is ready on screen."

    if len(joined) > max_chars:
        cut = joined[:max_chars]
        last_stop = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
        joined = cut[: last_stop + 1] if last_stop > 120 else cut.rstrip() + "..."

    if _payload_needs_confirmation(payload) and "confirm" not in joined.lower():
        joined = f"{joined} Please review and confirm on your screen."
    return joined


def _extract_full_voice_text(raw_text: str, payload: dict[str, Any] | None = None, *, max_chars: int = 2400) -> str:
    """Gather the complete CRM answer + structured block details for full spoken playback."""
    parts: list[str] = []
    main_clean = _clean_text_fragment(raw_text, include_tables=True)
    if main_clean:
        parts.append(main_clean)

    if isinstance(payload, dict):
        answer = _clean_text_fragment(str(payload.get("answer") or ""), include_tables=True)
        if answer and answer not in main_clean and main_clean not in answer:
            parts.append(answer)

        blocks = payload.get("response_blocks")
        if isinstance(blocks, list):
            for blk in blocks:
                if not isinstance(blk, dict):
                    continue
                btype = str(blk.get("type") or "").lower()
                if btype == "narrative":
                    md = _clean_text_fragment(str(blk.get("markdown") or ""), include_tables=True)
                    if md and md not in parts and md not in main_clean:
                        parts.append(md)
                elif btype == "callout":
                    title = _clean_text_fragment(str(blk.get("title") or ""))
                    summary = _clean_text_fragment(str(blk.get("summary") or ""))
                    bullets = [
                        _clean_text_fragment(str(b)) for b in (blk.get("bullets") or []) if _clean_text_fragment(str(b))
                    ]
                    callout_line = ". ".join([x for x in [title, summary, *bullets[:6]] if x])
                    if callout_line and callout_line not in parts:
                        parts.append(callout_line)
                elif btype == "widget" and isinstance(blk.get("data"), dict):
                    wdata = blk["data"]
                    wsum = _clean_text_fragment(str(wdata.get("summary") or wdata.get("headline") or ""))
                    if wsum and wsum not in parts:
                        parts.append(wsum)
                    rows = wdata.get("rows") or wdata.get("items") or wdata.get("leads") or []
                    if isinstance(rows, list):
                        for row in rows[:8]:
                            if isinstance(row, dict):
                                vals = [
                                    f"{str(k).replace('_', ' ')}: {v}"
                                    for k, v in list(row.items())[:4]
                                    if v not in (None, "", [])
                                ]
                                if vals:
                                    parts.append(", ".join(vals) + ".")

    combined = re.sub(r"\s+", " ", " ".join(parts)).strip()
    if not combined:
        combined = "Your CRM request is ready."
    if len(combined) > max_chars:
        cut = combined[:max_chars]
        last_stop = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
        combined = cut[: last_stop + 1] if last_stop > 300 else cut.rstrip() + "."
    if _payload_needs_confirmation(payload) and "confirm" not in combined.lower():
        combined = f"{combined} Please review and confirm on your screen."
    return combined


def build_mirror_summary(
    raw_text: str, payload: dict[str, Any] | None = None, *, title: str = "CRM Update"
) -> dict[str, Any]:
    """Extract only 2-4 crisp highlight facts for the slim Voice Mirror UI card."""
    highlights: list[dict[str, str]] = []
    seen_labels: set[str] = set()

    def _add_hi(lbl: str, val: Any) -> None:
        l_clean = str(lbl or "").replace("_", " ").strip().title()[:26]
        v_clean = str(val if val is not None else "").strip()[:48]
        if not l_clean or not v_clean or l_clean.lower() in seen_labels or len(highlights) >= 4:
            return
        seen_labels.add(l_clean.lower())
        highlights.append({"label": l_clean, "value": v_clean})

    if isinstance(payload, dict):
        pdata = payload.get("data")
        if isinstance(pdata, dict):
            for k, v in pdata.items():
                if isinstance(v, (str, int, float)) and str(k).lower() not in {"success", "status_code", "html"}:
                    _add_hi(str(k), v)
        blocks = payload.get("response_blocks")
        if isinstance(blocks, list):
            for blk in blocks:
                if isinstance(blk, dict) and blk.get("type") == "widget" and isinstance(blk.get("data"), dict):
                    for k, v in blk["data"].items():
                        if isinstance(v, (str, int, float)) and str(k).lower() not in {"success", "renderer_type"}:
                            _add_hi(str(k), v)

    has_rich = bool(
        isinstance(payload, dict)
        and (payload.get("response_blocks") or payload.get("renderer_type") or len(str(raw_text or "")) > 160)
    )
    return {"title": title, "highlights": highlights, "has_full_report": has_rich}


async def humanize_spoken_reply(
    raw_text: str,
    *,
    style: str = "english",
    user_text: str = "",
    payload: dict[str, Any] | None = None,
) -> str:
    """Rewrite the complete CRM reply into natural, warm, full-length human dialogue."""
    full_source = _extract_full_voice_text(raw_text, payload, max_chars=2400)
    needs_conf = _payload_needs_confirmation(payload)

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if AsyncOpenAI is not None and api_key and len(full_source) > 15:
        try:
            client = AsyncOpenAI(api_key=api_key, timeout=6.5)
            lang_guide = (
                "Respond in warm, completely natural Hinglish (Roman Hindi mixed naturally with clear business English words like leads, approval, PI, invoice, pending) just like a smart Indian colleague speaking on a phone call."
                if style == "hinglish"
                else "Respond in warm, natural, conversational English like a helpful executive colleague talking directly on a call."
            )
            conf_rule = (
                " Always end by asking them to tap Confirm on their screen before finalizing."
                if needs_conf
                else " End naturally like a helpful person (e.g., asking if they want action on any item)."
            )
            resp = await client.chat.completions.create(
                model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                temperature=0.35,
                max_tokens=650,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            f"You are Wesal, a friendly, articulate human CRM colleague speaking live on voice. {lang_guide} "
                            "Convert the FULL CRM data below into natural spoken speech. Do NOT shorten, skip items, or summarize away important records — "
                            "read out ALL key counts, customer names, amounts, statuses, and action items smoothly in conversational sentences. "
                            "No markdown, no asterisks, no bullet symbols, no pipe characters." + conf_rule
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"User asked: {user_text}\nComplete CRM response:\n{full_source}",
                    },
                ],
            )
            polished = str(resp.choices[0].message.content or "").strip() if resp.choices else ""
            polished = _MD_DECOR_RE.sub("", _HTML_TAG_RE.sub(" ", polished)).strip()
            if polished:
                if needs_conf and "confirm" not in polished.lower():
                    polished = f"{polished} Please confirm on your screen."
                return polished
        except Exception as exc:
            logger.debug("Optional voice speech polish skipped: %s", exc)

    if style == "hinglish":
        lowered = full_source.lower()
        if not any(lowered.startswith(prefix) for prefix in ("ji ", "haan", "bilkul", "dekho", "theek")):
            full_source = f"Ji bilkul — {full_source}"
        if needs_conf and "confirm" not in full_source.lower():
            full_source = f"{full_source} Please screen par Confirm tap karke approve kar dijiye."
        return full_source

    return full_source


def maybe_handle_human_chitchat(
    text: str,
    *,
    style: str = "english",
    organization_name: str = "",
) -> dict[str, Any] | None:
    """Answer warm greetings/smalltalk immediately with strong organization-grounded Wesal Voice identity."""
    raw = str(text or "").strip()
    if not raw:
        return None
    org = resolve_org_display_name(organization_name)
    if _GREETING_RE.match(raw):
        spoken = (
            f"Namaste! Main bilkul badhiya hoon — {org} ka Wesal Voice CRM Assistant. Bataiye, aaj {org} ke CRM me leads, quotations, ya pending approvals me kya check karoon?"
            if style == "hinglish"
            else f"Hey there! Doing great — I'm Wesal Voice, the CRM assistant for {org}. What would you like me to check or prepare in your CRM today?"
        )
        return {"intent": "chitchat_greeting", "reply": spoken, "spoken_reply": spoken}

    if _CAPABILITY_RE.match(raw):
        spoken = build_wesal_identity_text(org, style=style, voice_mode=True)
        return {"intent": "chitchat_help", "reply": spoken, "spoken_reply": spoken}

    if _THANKS_RE.match(raw):
        spoken = (
            "Bilkul, koi baat nahi! CRM me kuch aur check karna ho to bas bol dijiye."
            if style == "hinglish"
            else "You're very welcome! Let me know whenever you want to check anything else in your CRM."
        )
        return {"intent": "chitchat_thanks", "reply": spoken, "spoken_reply": spoken}

    return None


def _build_copilot_query_with_memory(
    effective_query: str,
    raw_text: str,
    bearer_token: str,
) -> tuple[str, bool]:
    """Attach prior conversational turn context if the user spoke a follow-up reference."""
    turns = _get_recent_turns(bearer_token)
    if turns and is_followup_utterance(raw_text):
        last = turns[-1]
        stitched = (
            f"Follow-up context from previous turn (User previously asked: '{last['user']}', "
            f"Assistant answered: '{last['assistant']}'). Current request: {effective_query}"
        )
        return stitched, True
    return effective_query, False


def _resolve_org_from_token(bearer_token: str, organization_name: str = "") -> str:
    clean = str(organization_name or "").strip()
    if clean:
        return clean
    acct = get_session_account(bearer_token) if bearer_token else None
    if isinstance(acct, dict):
        return str(acct.get("company_name") or "").strip()
    return ""


async def execute_voice_ask(
    *,
    query_text: str,
    bearer_token: str,
    language: str = "auto",
    organization_name: str = "",
) -> dict[str, Any]:
    """Normalize Hinglish/English voice command, enforce CRM-only guardrails, and run across all 96 CRM tools."""
    text = str(query_text or "").strip()
    if not text:
        raise HTTPException(status_code=422, detail="Please say or type a command first.")

    org_name = _resolve_org_from_token(bearer_token, organization_name)
    style = detect_voice_style(text, language)
    chitchat = maybe_handle_human_chitchat(text, style=style, organization_name=org_name)
    if chitchat is not None:
        _append_voice_turn(bearer_token, user_text=text, assistant_summary=chitchat["spoken_reply"], domain="chitchat")
        return {
            "raw_text": text,
            "normalized_query": text,
            "matched_intent": chitchat["intent"],
            "rewritten": False,
            "style": style,
            "spoken_ack": "",
            "tool_steps": [],
            "follow_up_used": False,
            "ui_action": None,
            "reply": chitchat["reply"],
            "spoken_reply": chitchat["spoken_reply"],
            "source": "voice_chitchat",
            "auth_expired": False,
            "needs_confirmation": False,
            "payload": {},
            "turn": None,
        }

    guard = check_crm_guardrail(text, organization_name=org_name, style=style, voice_mode=True)
    if guard is not None:
        return {
            "raw_text": text,
            "normalized_query": text,
            "matched_intent": "guardrail_out_of_scope",
            "rewritten": False,
            "style": style,
            "spoken_ack": "",
            "tool_steps": ["CRM Guardrail"],
            "follow_up_used": False,
            "ui_action": None,
            "reply": guard["reply"],
            "spoken_reply": guard["reply"],
            "source": "voice_guardrail",
            "guardrail_blocked": True,
            "auth_expired": False,
            "needs_confirmation": False,
            "payload": {},
            "turn": None,
        }

    norm = normalize_hinglish_voice_command(text)
    ui_action = norm.get("ui_action")
    if isinstance(ui_action, dict) and ui_action.get("type") == "navigate":
        label = str(ui_action.get("label") or "Opening page")
        spoken = f"Ji bilkul, {label} khol raha hoon." if style == "hinglish" else f"Sure, {label} right away."
        return {
            "raw_text": text,
            "normalized_query": norm["normalized_query"],
            "matched_intent": norm["matched_intent"],
            "rewritten": True,
            "style": style,
            "spoken_ack": "",
            "tool_steps": [label],
            "follow_up_used": False,
            "ui_action": ui_action,
            "reply": label,
            "spoken_reply": spoken,
            "source": "voice_nav",
            "auth_expired": False,
            "needs_confirmation": False,
            "payload": {},
            "turn": None,
        }

    effective = str(norm["normalized_query"] if norm.get("rewritten") else text)
    query_for_copilot, follow_up_used = _build_copilot_query_with_memory(effective, text, bearer_token)
    domain, tool_label = classify_tool_domain(text, norm.get("matched_intent"))
    ack_info = build_human_tool_ack(text, style=style, matched_intent=norm.get("matched_intent"))

    try:
        copilot_res = await try_answer_crm_copilot_query(query_for_copilot, bearer_token)
    except CrmClientError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"CRM Copilot is temporarily unavailable ({exc}). Please try again shortly.",
        ) from exc

    if copilot_res is not None:
        payload = copilot_res.get("payload") if isinstance(copilot_res.get("payload"), dict) else {}
        reply = str(copilot_res.get("reply") or "CRM Copilot response ready.")
        spoken_reply = await humanize_spoken_reply(reply, style=style, user_text=text, payload=payload)
        _append_voice_turn(bearer_token, user_text=text, assistant_summary=spoken_reply, domain=domain)
        return {
            "raw_text": text,
            "normalized_query": norm["normalized_query"],
            "matched_intent": norm.get("matched_intent"),
            "rewritten": bool(norm.get("rewritten")),
            "style": style,
            "spoken_ack": ack_info["spoken_ack"],
            "tool_steps": [tool_label, "CRM Management Copilot"],
            "follow_up_used": follow_up_used,
            "ui_action": None,
            "reply": reply,
            "spoken_reply": spoken_reply,
            "mirror_summary": build_mirror_summary(reply, payload, title=tool_label),
            "source": str(copilot_res.get("source") or "crm_copilot"),
            "auth_expired": bool(copilot_res.get("auth_expired")),
            "needs_confirmation": _payload_needs_confirmation(payload),
            "payload": payload,
            "turn": copilot_res.get("turn"),
        }

    try:
        read_res = await try_answer_crm_read_query(query_for_copilot, bearer_token)
    except CrmClientError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"CRM data service is temporarily unavailable ({exc}). Please try again shortly.",
        ) from exc

    if read_res is not None:
        reply = str(read_res.get("reply") or "")
        spoken_reply = await humanize_spoken_reply(reply, style=style, user_text=text)
        _append_voice_turn(bearer_token, user_text=text, assistant_summary=spoken_reply, domain=domain)
        return {
            "raw_text": text,
            "normalized_query": norm["normalized_query"],
            "matched_intent": norm.get("matched_intent"),
            "rewritten": bool(norm.get("rewritten")),
            "style": style,
            "spoken_ack": ack_info["spoken_ack"],
            "tool_steps": [tool_label],
            "follow_up_used": follow_up_used,
            "ui_action": None,
            "reply": reply,
            "spoken_reply": spoken_reply,
            "mirror_summary": build_mirror_summary(reply, None, title=tool_label),
            "source": str(read_res.get("source") or "crm_read"),
            "auth_expired": False,
            "needs_confirmation": False,
            "payload": {},
            "turn": None,
        }

    raise HTTPException(
        status_code=503,
        detail="Could not reach CRM Copilot for this session. Please check your CRM connection.",
    )


def _sse_line(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def stream_voice_ask_events(
    *,
    query_text: str,
    bearer_token: str,
    language: str = "auto",
    organization_name: str = "",
) -> AsyncIterator[str]:
    """Stream human bridging acknowledgement, live tool status, and final voice result via SSE."""
    text = str(query_text or "").strip()
    if not text:
        yield _sse_line("error", {"detail": "Please say or type a command first.", "status_code": 422})
        return

    org_name = _resolve_org_from_token(bearer_token, organization_name)
    style = detect_voice_style(text, language)
    chitchat = maybe_handle_human_chitchat(text, style=style, organization_name=org_name)
    off_topic, _ = is_out_of_scope_query(text)
    norm = normalize_hinglish_voice_command(text)
    ui_action = norm.get("ui_action")

    if chitchat is not None or off_topic or (isinstance(ui_action, dict) and ui_action.get("type") == "navigate"):
        yield _sse_line("ack", {"instant": True, "spoken_ack": "", "tool_label": "Responding...", "style": style})
    else:
        ack_info = build_human_tool_ack(text, style=style, matched_intent=norm.get("matched_intent"))
        yield _sse_line(
            "ack",
            {
                "instant": False,
                "spoken_ack": ack_info["spoken_ack"],
                "tool_label": ack_info["tool_label"],
                "domain": ack_info["domain"],
                "style": style,
            },
        )
        yield _sse_line("tool", {"label": ack_info["tool_label"], "status": "running"})

    try:
        res = await execute_voice_ask(
            query_text=text,
            bearer_token=bearer_token,
            language=language,
            organization_name=org_name,
        )
        yield _sse_line("result", {"status": "ok", **res})
    except HTTPException as exc:
        yield _sse_line("error", {"detail": str(exc.detail), "status_code": exc.status_code})
    except Exception:
        yield _sse_line("error", {"detail": "Voice assistant encountered an unexpected error.", "status_code": 500})


async def transcribe_voice_audio(
    *,
    audio_bytes: bytes,
    filename: str = "voice.webm",
    language: str = "auto",
) -> dict[str, Any]:
    """Transcribe uploaded microphone audio via Whisper when configured."""
    if not audio_bytes:
        raise HTTPException(status_code=422, detail="Recorded audio was empty. Please try speaking again.")
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio recording is too large (max 10 MB).")

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if AsyncOpenAI is None or not api_key:
        raise HTTPException(
            status_code=503,
            detail="Server speech transcription is not configured. Use Chrome/Edge browser mic or type below.",
        )

    lang_hint = None
    low_lang = (language or "auto").strip().lower()
    if low_lang.startswith("hi"):
        lang_hint = "hi"
    elif low_lang.startswith("en"):
        lang_hint = "en"

    buf = io.BytesIO(audio_bytes)
    buf.name = filename or "voice.webm"
    try:
        client = AsyncOpenAI(api_key=api_key, timeout=25.0)
        kwargs: dict[str, Any] = {"model": "whisper-1", "file": buf}
        if lang_hint:
            kwargs["language"] = lang_hint
        transcript = await client.audio.transcriptions.create(**kwargs)
        text = str(getattr(transcript, "text", "") or "").strip()
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="Could not transcribe audio right now. Please try speaking again or type your command.",
        ) from exc

    if not text:
        raise HTTPException(status_code=422, detail="No speech was heard in the recording.")
    return {"text": text, "source": "whisper"}


_EDGE_NEURAL_VOICE_MAP = {
    "coral": "en-IN-NeerjaExpressiveNeural",
    "alloy": "en-IN-PrabhatNeural",
    "sage": "en-US-AndrewMultilingualNeural",
    "verse": "en-US-AvaMultilingualNeural",
    "ash": "en-IN-PrabhatNeural",
    "ballad": "en-US-EmmaMultilingualNeural",
    "echo": "en-IN-PrabhatNeural",
    "shimmer": "en-IN-NeerjaExpressiveNeural",
    "nova": "en-IN-NeerjaExpressiveNeural",
}


async def _synthesize_edge_neural_tts(*, text: str, voice: str = "coral") -> bytes:
    """Synthesize warm human neural MP3 speech via Microsoft Azure Edge Neural voices (zero-credit fallback)."""
    try:
        import edge_tts  # type: ignore[import-untyped]
    except ImportError:
        return b""

    clean = str(text or "").strip()
    if not clean:
        return b""

    has_devanagari = any("\u0900" <= ch <= "\u097f" for ch in clean)
    if has_devanagari:
        edge_voice = "hi-IN-MadhurNeural" if voice in {"alloy", "sage", "ash", "echo"} else "hi-IN-SwaraNeural"
    else:
        edge_voice = _EDGE_NEURAL_VOICE_MAP.get(voice, "en-IN-NeerjaExpressiveNeural")

    comm = edge_tts.Communicate(clean, edge_voice, rate="-4%")
    buf = bytearray()
    async for chunk in comm.stream():
        if chunk.get("type") == "audio" and chunk.get("data"):
            buf.extend(chunk["data"])
    return bytes(buf)


def _pcm16_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = 24000) -> bytes:
    """Wrap raw mono 16-bit PCM chunks from OpenAI Realtime into a standard WAV container."""
    import io
    import wave

    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return out.getvalue()


async def _synthesize_openai_realtime_ws(*, text: str, voice: str = "coral") -> tuple[bytes, str]:
    """Synthesize natural speech via OpenAI Realtime WebSocket (same voice engine as Wesal Voice Assistant).

    Returns (wav_bytes, failure_reason). On failure, wav_bytes is b"" and failure_reason explains why.
    """
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return b"", "OPENAI_API_KEY not configured"
    try:
        import base64

        import websockets
    except ImportError as exc:
        return b"", f"websockets unavailable: {exc}"

    chosen_voice = voice.strip().lower() if voice else "coral"
    if chosen_voice not in _REALTIME_ALLOWED_VOICES:
        chosen_voice = "coral"
    model = os.getenv("OPENAI_REALTIME_MODEL", "gpt-realtime").strip() or "gpt-realtime"
    url = f"wss://api.openai.com/v1/realtime?model={model}"
    pcm_buf = bytearray()

    try:
        async with websockets.connect(
            url,
            additional_headers={
                "Authorization": f"Bearer {api_key}",
                "OpenAI-Beta": "realtime=v1",
            },
            open_timeout=10,
            close_timeout=5,
            max_size=8 * 1024 * 1024,
        ) as ws:
            await ws.send(
                json.dumps(
                    {
                        "type": "session.update",
                        "session": {
                            "type": "realtime",
                            "model": model,
                            "output_modalities": ["audio"],
                            "instructions": (
                                "You are an authentic, warm, inspiring Indian business mentor narrating a short reel. "
                                "Read the exact text provided by the user aloud verbatim, with natural human emotion, "
                                "clear Sanskrit/Hindi/English pronunciation, gentle pauses, and zero robotic stiffness. "
                                "Do not add commentary before or after."
                            ),
                            "audio": {
                                "output": {
                                    "voice": chosen_voice,
                                    "format": {"type": "audio/pcm", "rate": 24000},
                                }
                            },
                        },
                    }
                )
            )
            await ws.send(
                json.dumps(
                    {
                        "type": "response.create",
                        "response": {
                            "output_modalities": ["audio"],
                            "instructions": f"Read this aloud warmly and verbatim with natural human pacing:\n{text[:1500]}",
                        },
                    }
                )
            )
            import asyncio

            while True:
                raw = await asyncio.wait_for(ws.recv(), timeout=20.0)
                ev = json.loads(raw)
                ev_type = str(ev.get("type") or "")
                if ev_type in {"response.output_audio.delta", "response.audio.delta"}:
                    delta_b64 = str(ev.get("delta") or "")
                    if delta_b64:
                        pcm_buf.extend(base64.b64decode(delta_b64))
                elif ev_type in {"response.done", "response.output_audio.done", "response.audio.done"}:
                    if ev_type == "response.done":
                        status = str(((ev.get("response") or {}).get("status")) or "")
                        if status == "failed":
                            err = ((ev.get("response") or {}).get("status_details") or {}).get("error") or {}
                            return b"", str(err.get("message") or err.get("code") or "Realtime response failed")
                        break
                elif ev_type == "error":
                    err_obj = ev.get("error") if isinstance(ev.get("error"), dict) else {}
                    return b"", str(err_obj.get("message") or err_obj.get("code") or "OpenAI Realtime error")
    except Exception as exc:
        return b"", str(exc)

    if len(pcm_buf) < 400:
        return b"", "Realtime returned empty audio stream"
    return _pcm16_to_wav_bytes(bytes(pcm_buf), sample_rate=24000), ""


async def synthesize_realtime_human_audio(*, text: str, voice: str = "coral") -> dict[str, Any]:
    """Synthesize ultra-human narration: OpenAI Realtime -> gpt-4o-mini-tts -> warm Edge Neural fallback."""
    clean = str(text or "").strip()
    if not clean:
        return {"bytes": b"", "ext": "mp3", "provider": "none", "notice": "Empty text."}

    chosen_voice = voice.strip().lower() if voice else "coral"
    if chosen_voice not in _REALTIME_ALLOWED_VOICES:
        chosen_voice = "coral"
    snippet = clean[:1800]
    openai_err = ""

    # 1. Exact same OpenAI Realtime voice engine used by Wesal Voice Assistant
    rt_wav, rt_err = await _synthesize_openai_realtime_ws(text=snippet, voice=chosen_voice)
    if rt_wav:
        return {"bytes": rt_wav, "ext": "wav", "provider": "openai_realtime", "notice": ""}
    if rt_err:
        openai_err = rt_err

    # 2. OpenAI Expressive gpt-4o-mini-tts (skip older robotic tts-1)
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if AsyncOpenAI is not None and api_key:
        try:
            client = AsyncOpenAI(api_key=api_key, timeout=22.0)
            tts_voice = chosen_voice if chosen_voice in ALLOWED_TTS_VOICES else "coral"
            resp = await client.audio.speech.create(
                model="gpt-4o-mini-tts",
                voice=tts_voice,
                input=snippet,
                response_format="mp3",
                instructions=(
                    "Narrate warmly like an authentic human Indian business founder speaking to fellow entrepreneurs on Reels. "
                    "Natural cadence, gentle pauses after sentences, genuine warmth — never stiff or robotic."
                ),
            )
            content = getattr(resp, "content", None)
            if not content and hasattr(resp, "aread"):
                content = await resp.aread()
            if content:
                return {"bytes": bytes(content), "ext": "mp3", "provider": "openai_tts", "notice": ""}
        except Exception as exc:
            openai_err = str(exc) or openai_err

    # 3. Free warm Indian Neural fallback (Edge Neural) with transparent status note
    try:
        edge_bytes = await _synthesize_edge_neural_tts(text=snippet, voice=chosen_voice)
        if edge_bytes:
            low_err = openai_err.lower()
            if "credit" in low_err or "quota" in low_err or "429" in low_err or "billing" in low_err:
                note = "AI voice credits limit reached — using standard voice. Refill workspace AI credits for ultra-natural Wesal Realtime voice."
            elif api_key:
                note = "Using standard neural voice fallback."
            else:
                note = "Using standard neural voice."
            return {"bytes": edge_bytes, "ext": "mp3", "provider": "edge_neural", "notice": note}
    except Exception as exc:
        logger.debug("Edge Neural narration fallback failed: %s", exc)

    return {"bytes": b"", "ext": "mp3", "provider": "silent_fallback", "notice": "Offline silent video render."}


async def synthesize_voice_tts(*, text: str, voice: str = "coral", require_openai_key: bool = True) -> bytes:
    """Synthesize warm expressive human MP3 speech (OpenAI Neural TTS -> Azure Edge Neural fallback)."""
    clean = str(text or "").strip()
    if not clean:
        raise HTTPException(status_code=422, detail="Speech text is empty.")

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if require_openai_key and (AsyncOpenAI is None or not api_key):
        raise HTTPException(status_code=503, detail="Neural TTS requires OPENAI_API_KEY.")

    chosen_voice = voice.strip().lower() if voice else "coral"
    if chosen_voice not in ALLOWED_TTS_VOICES:
        chosen_voice = "coral"
    preferred_model = os.getenv("OPENAI_TTS_MODEL", "gpt-4o-mini-tts").strip() or "gpt-4o-mini-tts"
    snippet = clean[:2400]

    last_exc: Exception | None = None
    if AsyncOpenAI is not None and api_key:
        client = AsyncOpenAI(api_key=api_key, timeout=25.0)
        attempts: list[dict[str, Any]] = []
        if preferred_model == "gpt-4o-mini-tts":
            attempts.append(
                {
                    "model": "gpt-4o-mini-tts",
                    "voice": chosen_voice,
                    "input": snippet,
                    "response_format": "mp3",
                    "instructions": (
                        "Speak warmly and expressively like a helpful real human Indian business colleague talking on a live call. "
                        "Pronounce Hinglish and English naturally with clear human intonation, smooth pacing, and lively warmth."
                    ),
                }
            )
        attempts.append(
            {
                "model": "tts-1" if preferred_model == "gpt-4o-mini-tts" else preferred_model,
                "voice": (
                    chosen_voice if chosen_voice in {"alloy", "echo", "fable", "nova", "onyx", "shimmer"} else "nova"
                ),
                "input": snippet,
                "response_format": "mp3",
            }
        )

        for kwargs in attempts:
            try:
                audio_resp = await client.audio.speech.create(**kwargs)
                content = getattr(audio_resp, "content", None)
                if not content and hasattr(audio_resp, "aread"):
                    content = await audio_resp.aread()
                if content:
                    return bytes(content)
            except Exception as exc:
                last_exc = exc
                logger.debug("TTS attempt with model %s fell back: %s", kwargs.get("model"), exc)

    try:
        edge_bytes = await _synthesize_edge_neural_tts(text=snippet, voice=chosen_voice)
        if edge_bytes:
            return edge_bytes
    except Exception as exc:
        last_exc = exc
        logger.debug("Edge Neural TTS fallback failed: %s", exc)

    raise HTTPException(status_code=502, detail="Neural speech generation failed.") from last_exc


_REALTIME_ALLOWED_VOICES = {"alloy", "ash", "ballad", "coral", "echo", "sage", "shimmer", "verse", "marin", "cedar"}


def build_realtime_session_config(
    *,
    voice: str = "coral",
    language: str = "auto",
    organization_name: str = "",
    user_name: str = "",
) -> dict[str, Any]:
    """Build ChatGPT-Voice-equivalent OpenAI GA Realtime WebRTC session configuration with strict CRM guardrails."""
    chosen_voice = (voice or "coral").strip().lower()
    if chosen_voice not in _REALTIME_ALLOWED_VOICES:
        chosen_voice = "coral"
    model = os.getenv("OPENAI_REALTIME_MODEL", "gpt-realtime").strip() or "gpt-realtime"
    org = resolve_org_display_name(organization_name)
    user_note = f" You are currently speaking with {user_name}." if user_name else ""

    lang_pref = (
        "Match the user's exact language effortlessly — speak warm, natural Hinglish (Roman Hindi mixed with clean business English) whenever they speak Hindi or Hinglish, and crisp conversational English when they speak English."
        if language == "auto"
        else (
            "Speak warmly in natural conversational Hinglish / Hindi."
            if str(language).lower().startswith("hi")
            else "Speak warmly in crisp natural Indian/conversational English."
        )
    )

    guardrail_block = build_crm_domain_guardrail_prompt(org, voice_mode=True)
    instructions = (
        f"You are Wesal Voice, the dedicated, ultra-natural human CRM AI Assistant exclusively for organization '{org}'.{user_note} "
        f"{lang_pref} "
        "CRITICAL CONVERSATION RULES: "
        "1) Talk completely like a real human colleague — never robotic, never read bullet points, URLs, markdown, or raw IDs mechanically. "
        f"2) Whenever asked who you are, always state clearly that you are Wesal Voice, the dedicated CRM assistant for {org}. "
        f"3) Whenever you need to check {org}'s CRM data or prepare any action via `query_crm_copilot`, ALWAYS say a quick natural bridging phrase aloud right away "
        "(e.g. 'Haan ek second ruko, main aapka CRM check karke batata hoon...' or 'Sure, hold on a second, let me check your live CRM right now...') "
        "SO the user hears you responding immediately while the tool runs. "
        "4) After `query_crm_copilot` returns, read out the COMPLETE CRM result naturally — include all relevant customer names, counts, rupee amounts, and statuses clearly without inventing any unverified data. "
        "5) If `needs_confirmation` is true in the tool output, clearly ask the user to tap the Confirm button that just appeared on their screen.\n\n"
        f"{guardrail_block}"
    )

    return {
        "session": {
            "type": "realtime",
            "model": model,
            "instructions": instructions,
            "audio": {
                "input": {
                    "transcription": {"model": "gpt-4o-mini-transcribe"},
                    "turn_detection": {
                        "type": "server_vad",
                        "threshold": 0.5,
                        "prefix_padding_ms": 300,
                        "silence_duration_ms": 550,
                        "create_response": True,
                        "interrupt_response": True,
                    },
                },
                "output": {"voice": chosen_voice},
            },
            "tools": [
                {
                    "type": "function",
                    "name": "query_crm_copilot",
                    "description": (
                        "Execute any live read query or safe draft action across all 96 CRM Management Copilot tools "
                        "(leads, pipeline, hot leads, pending approvals, blocked POs, cases, quotations, proforma invoices, "
                        "overdue receivables, revenue forecast, orders, and dispatch)."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {
                                "type": "string",
                                "description": "Clear natural CRM question or command to run against live company data.",
                            }
                        },
                        "required": ["query"],
                    },
                },
                {
                    "type": "function",
                    "name": "navigate_crm_screen",
                    "description": "Navigate the Wesal workspace UI when the user asks to open a page/screen.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "screen": {
                                "type": "string",
                                "enum": [
                                    "home",
                                    "desk",
                                    "inbox",
                                    "cases",
                                    "approval",
                                    "reports",
                                    "monitoring",
                                    "rules",
                                    "exceptions",
                                ],
                            }
                        },
                        "required": ["screen"],
                    },
                },
            ],
        }
    }


async def create_realtime_voice_session(
    *,
    voice: str = "coral",
    language: str = "auto",
    organization_name: str = "",
    user_name: str = "",
) -> dict[str, Any]:
    """Mint a short-lived OpenAI GA Realtime WebRTC ephemeral token for true speech-to-speech voice."""
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(status_code=503, detail="Realtime speech engine requires OPENAI_API_KEY.")

    payload = build_realtime_session_config(
        voice=voice,
        language=language,
        organization_name=organization_name,
        user_name=user_name,
    )
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(
                "https://api.openai.com/v1/realtime/client_secrets",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Could not connect to OpenAI Realtime service.") from exc

    if resp.status_code != 200:
        logger.warning("OpenAI Realtime client_secrets failed (%s): %s", resp.status_code, resp.text[:200])
        raise HTTPException(status_code=502, detail="Realtime voice session setup failed.")

    data = resp.json()
    secret = str(data.get("value") or "").strip()
    if not secret:
        raise HTTPException(status_code=502, detail="Realtime voice token was missing from upstream response.")

    return {
        "client_secret": secret,
        "expires_at": data.get("expires_at"),
        "model": payload["session"]["model"],
        "voice": payload["session"]["audio"]["output"]["voice"],
        "calls_url": "https://api.openai.com/v1/realtime/calls",
    }
