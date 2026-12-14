"""30-Second Weekly Presentation API Routes (Tenant-Scoped, SSE Stream, Neural Rehearsal & CRM Share)."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.core.security import (
    enforce_wesal_run_quota,
    extract_bearer_token,
    is_emergency_stop_active,
    require_crm_entitled_context,
)
from app.services.inbox_delivery import build_delivery_error, stream_appointment_share_delivery
from app.services.pitch_engine import (
    bootstrap_pitch_workspace,
    delete_pitch_item,
    delete_pitch_profile,
    generate_weekly_pitch,
    get_pitch_by_id,
    update_pitch_item,
    upsert_pitch_profile,
)
from app.services.voice_engine import synthesize_voice_tts

router = APIRouter(prefix="/api/v1/crm/pitch", tags=["30-Sec Presentation"])

_VALID_TTS_VOICES = {"coral", "alloy", "sage", "verse", "ash", "ballad", "echo", "shimmer"}


class PitchProfileIn(BaseModel):
    member_id: str = Field(default="", max_length=40)
    member_name: str = Field(..., min_length=1, max_length=100)
    company_name: str = Field(default="", max_length=120)
    profession: str = Field(..., min_length=2, max_length=160)
    specialty: str = Field(default="", max_length=260)
    ideal_referral: str = Field(default="", max_length=240)
    city_region: str = Field(default="", max_length=80)


class PitchGenerateIn(BaseModel):
    member_id: str = Field(default="default", max_length=40)
    member_name: str = Field(default="", max_length=100)
    company_name: str = Field(default="", max_length=120)
    profession: str = Field(default="", max_length=160)
    weekly_ask: str = Field(default="", max_length=320)
    recent_win: str = Field(default="", max_length=260)
    specialty: str = Field(default="", max_length=260)
    angle: str = Field(default="auto", max_length=32)
    tone: str = Field(default="crisp_english", max_length=32)
    target_seconds: int = Field(default=30, ge=20, le=60)


class PitchUpdateIn(BaseModel):
    script_text: str | None = Field(default=None, max_length=1800)
    weekly_ask: str | None = Field(default=None, max_length=320)
    is_favorite: bool | None = None


class PitchSpeakIn(BaseModel):
    text: str = Field(default="", max_length=1800)
    voice: str = Field(default="coral", max_length=24)


class PitchShareIn(BaseModel):
    channel: str = Field(default="whatsapp", max_length=24)
    recipient: str = Field(..., min_length=3, max_length=160)
    recipient_name: str = Field(default="Partner", max_length=120)
    subject: str = Field(default="", max_length=200)
    body: str = Field(default="", max_length=2000)


@router.get("/workspace")
async def get_pitch_workspace_endpoint(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    crm_tok = str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request) or ""
    data = await bootstrap_pitch_workspace(
        company_id=cid,
        organization_name=str(account.get("company_name") or "Our Company"),
        user_name=str(account.get("name") or "Workspace User"),
        crm_token=crm_tok,
    )
    return {"status": "ok", **data}


@router.post("/profiles")
async def upsert_pitch_profile_endpoint(body: PitchProfileIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    try:
        prof = upsert_pitch_profile(
            cid,
            {
                **body.model_dump(),
                "company_name": body.company_name or str(account.get("company_name") or "Our Company"),
            },
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", "profile": prof}


@router.delete("/profiles/{member_id}")
async def delete_pitch_profile_endpoint(member_id: str, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    try:
        deleted = delete_pitch_profile(cid, member_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Presenter profile not found.")
    return {"status": "ok", "deleted": True}


@router.post("/generate")
async def generate_pitch_endpoint(body: PitchGenerateIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    enforce_wesal_run_quota(account, action="pitch_generate", metadata={"angle": body.angle})
    cid = int(account["company_id"])
    crm_tok = str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request) or ""
    try:
        pitch = await generate_weekly_pitch(
            company_id=cid,
            organization_name=str(account.get("company_name") or "Our Company"),
            user_name=str(account.get("name") or "Workspace User"),
            member_id=body.member_id,
            profession=body.profession,
            member_name=body.member_name,
            company_name=body.company_name,
            weekly_ask=body.weekly_ask,
            recent_win=body.recent_win,
            specialty=body.specialty,
            angle=body.angle,
            tone=body.tone,
            target_seconds=body.target_seconds,
            crm_token=crm_tok,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", "pitch": pitch}


@router.post("/generate-stream")
async def generate_pitch_stream_endpoint(body: PitchGenerateIn, request: Request):
    account = require_crm_entitled_context(request, verify_live=False)
    enforce_wesal_run_quota(account, action="pitch_generate", metadata={"angle": body.angle})
    cid = int(account["company_id"])
    crm_tok = str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request) or ""

    async def event_stream():
        q: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

        async def _progress(step: str, pct: int, lbl: str) -> None:
            await q.put({"type": "progress", "step": step, "progress": pct, "label": lbl})

        async def _worker() -> None:
            try:
                pitch = await generate_weekly_pitch(
                    company_id=cid,
                    organization_name=str(account.get("company_name") or "Our Company"),
                    user_name=str(account.get("name") or "Workspace User"),
                    member_id=body.member_id,
                    profession=body.profession,
                    member_name=body.member_name,
                    company_name=body.company_name,
                    weekly_ask=body.weekly_ask,
                    recent_win=body.recent_win,
                    specialty=body.specialty,
                    angle=body.angle,
                    tone=body.tone,
                    target_seconds=body.target_seconds,
                    crm_token=crm_tok,
                    progress_cb=_progress,
                )
                await q.put({"type": "done", "progress": 100, "step": "done", "pitch": pitch})
            except Exception as exc:
                await q.put({"type": "error", "message": str(exc) or "Could not generate 30-second pitch."})
            finally:
                await q.put(None)

        task = asyncio.create_task(_worker())
        try:
            while True:
                ev = await q.get()
                if ev is None:
                    break
                yield f"data: {json.dumps(ev)}\n\n"
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.patch("/{pitch_id}")
async def update_pitch_endpoint(pitch_id: str, body: PitchUpdateIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    try:
        pitch = update_pitch_item(cid, pitch_id, body.model_dump(exclude_unset=True))
    except ValueError as exc:
        code = 422 if "empty" in str(exc).lower() else 404
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    return {"status": "ok", "pitch": pitch}


@router.delete("/{pitch_id}")
async def delete_pitch_endpoint(pitch_id: str, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    if not delete_pitch_item(cid, pitch_id):
        raise HTTPException(status_code=404, detail="Pitch record not found.")
    return {"status": "ok", "deleted": True}


@router.post("/{pitch_id}/speak")
async def speak_pitch_endpoint(pitch_id: str, body: PitchSpeakIn, request: Request) -> Response:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    doc = get_pitch_by_id(cid, pitch_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Pitch record not found.")
    spoken = (body.text or doc.get("script_text") or "").strip()
    voice = body.voice.strip().lower() if body.voice.strip().lower() in _VALID_TTS_VOICES else "coral"
    mp3 = await synthesize_voice_tts(text=spoken, voice=voice, require_openai_key=False)
    return Response(content=mp3, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@router.post("/{pitch_id}/share-stream")
async def share_pitch_stream_endpoint(pitch_id: str, body: PitchShareIn, request: Request):
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    org_name = str(account.get("company_name") or "Our Team")
    doc = get_pitch_by_id(cid, pitch_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Pitch record not found.")

    crm_token = str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request) or ""
    estop = is_emergency_stop_active(request, cid)
    ch = "email" if str(body.channel or "").strip().lower() in {"email", "gmail"} else "whatsapp"
    subj = (body.subject or f"This Week's 30-Sec Pitch ({doc.get('week_label')}) — {org_name}").strip()
    msg_txt = (body.body or doc.get("script_text") or "").strip()

    async def event_stream():
        try:
            async for ev in stream_appointment_share_delivery(
                channel=ch,
                recipient=body.recipient,
                recipient_name=body.recipient_name,
                subject=subj,
                body_text=msg_txt,
                appointment_id=f"pitch_{pitch_id}",
                mode="invite",
                emergency_stop=estop,
                crm_token=crm_token,
            ):
                yield f"data: {json.dumps(ev)}\n\n"
        except Exception as exc:
            err_ev = build_delivery_error(
                error_code="unexpected_stream_error",
                title="Pitch Share Interrupted",
                message="Could not deliver your pitch. Please retry.",
                detail=str(exc),
                channel=ch,
                retryable=True,
                step="dispatch",
                progress=80,
            )
            yield f"data: {json.dumps(err_ev)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
