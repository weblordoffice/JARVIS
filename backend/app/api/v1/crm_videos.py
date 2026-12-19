"""Daily Bhagavad Gita & Consulting Video Studio API Routes (Tenant-Scoped, SSE, TTS & Daily Tracker)."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.core.security import (
    enforce_wesal_run_quota,
    extract_bearer_token,
    is_emergency_stop_active,
    require_crm_entitled_context,
)
from app.services.daily_video_engine import (
    bootstrap_video_workspace,
    compute_video_tracker_stats,
    create_video_log,
    delete_video_log,
    export_daily_video_workbook_xlsx,
    format_video_share_message,
    generate_daily_video_script,
    get_video_log_by_id,
    get_video_settings,
    is_video_mp4_render_enabled,
    save_video_settings,
    update_video_log,
)
from app.services.daily_video_renderer import (
    get_rendered_video_path,
    render_daily_video_mp4,
)
from app.services.inbox_delivery import build_delivery_error, stream_appointment_share_delivery
from app.services.voice_engine import synthesize_realtime_human_audio

router = APIRouter(prefix="/api/v1/crm/videos", tags=["Daily Gita Videos"])

_VALID_TTS_VOICES = {"coral", "alloy", "sage", "verse", "ash", "ballad", "echo", "shimmer"}


def _require_mp4_render_enabled() -> None:
    if not is_video_mp4_render_enabled():
        raise HTTPException(
            status_code=403,
            detail="Automated HD Video (.mp4) creation is Coming Soon.",
        )


class VideoGenerateIn(BaseModel):
    video_mode: str = Field(default="gita", max_length=20)
    shloka_id: str = Field(default="auto", max_length=32)
    custom_topic: str = Field(default="", max_length=280)
    tone: str = Field(default="warm_hinglish", max_length=32)
    target_seconds: int = Field(default=45, ge=30, le=60)
    date_ist: str = Field(default="", max_length=16)
    replace_video_id: str = Field(default="", max_length=40)


class VideoCreateIn(BaseModel):
    video_mode: str = Field(default="consulting", max_length=20)
    date_ist: str = Field(default="", max_length=16)
    shloka_id: str = Field(default="", max_length=32)
    shloka_ref: str = Field(default="", max_length=40)
    title: str = Field(..., min_length=2, max_length=140)
    verse_text: str = Field(default="", max_length=400)
    meaning_text: str = Field(default="", max_length=500)
    business_lesson: str = Field(default="", max_length=700)
    one_action: str = Field(default="", max_length=400)
    spoken_script: str = Field(default="", max_length=1800)
    captions: dict[str, str] = Field(default_factory=dict)
    tone: str = Field(default="warm_hinglish", max_length=32)
    target_seconds: int = Field(default=45, ge=30, le=60)
    status: str = Field(default="drafted", max_length=20)
    platforms: dict[str, Any] = Field(default_factory=dict)
    notes: str = Field(default="", max_length=500)


class VideoUpdateIn(BaseModel):
    title: str | None = Field(default=None, max_length=140)
    video_mode: str | None = Field(default=None, max_length=20)
    date_ist: str | None = Field(default=None, max_length=16)
    verse_text: str | None = Field(default=None, max_length=400)
    meaning_text: str | None = Field(default=None, max_length=500)
    business_lesson: str | None = Field(default=None, max_length=700)
    one_action: str | None = Field(default=None, max_length=400)
    spoken_script: str | None = Field(default=None, max_length=1800)
    target_seconds: int | None = Field(default=None, ge=30, le=60)
    captions: dict[str, str] | None = None
    status: str | None = Field(default=None, max_length=20)
    platforms: dict[str, Any] | None = None
    notes: str | None = Field(default=None, max_length=500)


class VideoSpeakIn(BaseModel):
    text: str = Field(default="", max_length=1800)
    voice: str = Field(default="coral", max_length=24)


class VideoShareIn(BaseModel):
    channel: str = Field(default="whatsapp", max_length=24)
    recipient: str = Field(..., min_length=3, max_length=160)
    recipient_name: str = Field(default="Business Owner", max_length=100)
    subject: str = Field(default="", max_length=200)
    body: str = Field(default="", max_length=3500)


class VideoSettingsIn(BaseModel):
    auto_generate_daily: bool = True
    morning_hour_ist: int = Field(default=7, ge=0, le=23)
    morning_minute_ist: int = Field(default=30, ge=0, le=59)
    default_tone: str = Field(default="warm_hinglish", max_length=32)
    default_duration: int = Field(default=45, ge=30, le=60)
    auto_send_whatsapp: bool = False
    recipient_phone: str = Field(default="", max_length=30)
    recipient_name: str = Field(default="Business Owner", max_length=100)
    auto_send_email: bool = False
    recipient_email: str = Field(default="", max_length=160)


class VideoRenderIn(BaseModel):
    aspect_format: str = Field(default="portrait", max_length=20)
    theme: str = Field(default="auto", max_length=32)
    voice: str = Field(default="coral", max_length=24)


@router.get("/workspace")
async def get_video_workspace_endpoint(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    crm_tok = str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request) or ""
    data = await bootstrap_video_workspace(
        company_id=cid,
        organization_name=str(account.get("company_name") or "Our Company"),
        user_name=str(account.get("name") or "Business Owner"),
        crm_token=crm_tok,
    )
    return {"status": "ok", "mp4_render_coming_soon": not is_video_mp4_render_enabled(), **data}


@router.post("/generate")
async def generate_daily_video_endpoint(body: VideoGenerateIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    enforce_wesal_run_quota(account, action="daily_video_script", metadata={"mode": body.video_mode})
    cid = int(account["company_id"])
    crm_tok = str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request) or ""
    try:
        entry = await generate_daily_video_script(
            company_id=cid,
            organization_name=str(account.get("company_name") or "Our Company"),
            user_name=str(account.get("name") or "Business Owner"),
            crm_token=crm_tok,
            video_mode=body.video_mode,
            shloka_id=body.shloka_id,
            custom_topic=body.custom_topic,
            tone=body.tone,
            target_seconds=body.target_seconds,
            date_ist=body.date_ist,
            replace_video_id=body.replace_video_id,
            triggered_by="manual",
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", "video": entry, "stats": compute_video_tracker_stats(cid)}


@router.post("/generate-stream")
async def generate_daily_video_stream_endpoint(body: VideoGenerateIn, request: Request):
    account = require_crm_entitled_context(request, verify_live=False)
    enforce_wesal_run_quota(account, action="daily_video_script", metadata={"mode": body.video_mode})
    cid = int(account["company_id"])
    crm_tok = str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request) or ""

    async def event_stream():
        q: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

        async def _progress(step: str, progress: int, label: str) -> None:
            await q.put({"type": "progress", "step": step, "progress": progress, "label": label})

        async def _worker() -> None:
            try:
                entry = await generate_daily_video_script(
                    company_id=cid,
                    organization_name=str(account.get("company_name") or "Our Company"),
                    user_name=str(account.get("name") or "Business Owner"),
                    crm_token=crm_tok,
                    video_mode=body.video_mode,
                    shloka_id=body.shloka_id,
                    custom_topic=body.custom_topic,
                    tone=body.tone,
                    target_seconds=body.target_seconds,
                    date_ist=body.date_ist,
                    replace_video_id=body.replace_video_id,
                    triggered_by="manual",
                    progress_cb=_progress,
                )
                await q.put(
                    {
                        "type": "done",
                        "progress": 100,
                        "step": "done",
                        "video": entry,
                        "stats": compute_video_tracker_stats(cid),
                    }
                )
            except ValueError as exc:
                await q.put({"type": "error", "message": str(exc)})
            except Exception as exc:
                await q.put({"type": "error", "message": str(exc) or "Could not generate daily video script."})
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


@router.post("/entries")
async def create_video_entry_endpoint(body: VideoCreateIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    try:
        entry = create_video_log(cid, body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", "video": entry, "stats": compute_video_tracker_stats(cid)}


@router.patch("/entries/{video_id}")
async def update_video_entry_endpoint(video_id: str, body: VideoUpdateIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    try:
        entry = update_video_log(cid, video_id, body.model_dump(exclude_unset=True))
    except ValueError as exc:
        msg = str(exc)
        code = 404 if "not found" in msg.lower() else 422
        raise HTTPException(status_code=code, detail=msg) from exc
    return {"status": "ok", "video": entry, "stats": compute_video_tracker_stats(cid)}


@router.delete("/entries/{video_id}")
async def delete_video_entry_endpoint(video_id: str, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    if not delete_video_log(cid, video_id):
        raise HTTPException(status_code=404, detail="Daily video entry not found.")
    return {"status": "ok", "deleted": True, "stats": compute_video_tracker_stats(cid)}


@router.post("/speak")
async def speak_daily_video_endpoint(body: VideoSpeakIn, request: Request) -> Response:
    require_crm_entitled_context(request, verify_live=False)
    text = str(body.text or "").strip()
    if len(text) < 5:
        raise HTTPException(status_code=422, detail="Please generate or enter a script first to preview audio.")
    voice = str(body.voice or "coral").strip().lower()
    if voice not in _VALID_TTS_VOICES:
        voice = "coral"
    audio_res = await synthesize_realtime_human_audio(text=text[:1800], voice=voice)
    audio_bytes = audio_res.get("bytes") or b""
    if not audio_bytes:
        raise HTTPException(
            status_code=503, detail="Human voice preview is currently unavailable; using browser voice instead."
        )
    media_type = "audio/wav" if audio_res.get("ext") == "wav" else "audio/mpeg"
    return Response(
        content=audio_bytes,
        media_type=media_type,
        headers={
            "Cache-Control": "no-store",
            "X-Wesal-Voice-Provider": str(audio_res.get("provider") or ""),
            "X-Wesal-Voice-Notice": str(audio_res.get("notice") or "")[:200],
        },
    )


@router.post("/{video_id}/render-mp4")
async def render_daily_video_mp4_endpoint(video_id: str, body: VideoRenderIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    _require_mp4_render_enabled()
    cid = int(account["company_id"])
    org_name = str(account.get("company_name") or "Our Company")
    try:
        meta = await render_daily_video_mp4(
            company_id=cid,
            video_id=video_id,
            organization_name=org_name,
            voice=body.voice,
            aspect_format=body.aspect_format,
            theme=body.theme,
        )
    except ValueError as exc:
        msg = str(exc)
        raise HTTPException(status_code=404 if "not found" in msg.lower() else 422, detail=msg) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {"status": "ok", "rendered_video": meta, "video": get_video_log_by_id(cid, video_id)}


@router.post("/{video_id}/render-mp4-stream")
async def render_daily_video_mp4_stream_endpoint(video_id: str, body: VideoRenderIn, request: Request):
    account = require_crm_entitled_context(request, verify_live=False)
    _require_mp4_render_enabled()
    cid = int(account["company_id"])
    org_name = str(account.get("company_name") or "Our Company")
    if not get_video_log_by_id(cid, video_id):
        raise HTTPException(status_code=404, detail="Daily video entry not found.")

    async def event_stream():
        q: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

        async def _prog(step: str, progress: int, label: str) -> None:
            await q.put({"type": "progress", "step": step, "progress": progress, "label": label})

        async def _worker() -> None:
            try:
                meta = await render_daily_video_mp4(
                    company_id=cid,
                    video_id=video_id,
                    organization_name=org_name,
                    voice=body.voice,
                    aspect_format=body.aspect_format,
                    theme=body.theme,
                    progress_cb=_prog,
                )
                await q.put(
                    {
                        "type": "done",
                        "progress": 100,
                        "step": "done",
                        "rendered_video": meta,
                        "video": get_video_log_by_id(cid, video_id),
                    }
                )
            except Exception as exc:
                await q.put({"type": "error", "message": str(exc) or "Could not render MP4 video."})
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


@router.get("/{video_id}/media")
async def get_daily_video_media_endpoint(video_id: str, request: Request, download: int = 0) -> FileResponse:
    account = require_crm_entitled_context(request, verify_live=False)
    _require_mp4_render_enabled()
    cid = int(account["company_id"])
    entry = get_video_log_by_id(cid, video_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Daily video entry not found.")
    try:
        mp4_path = get_rendered_video_path(cid, video_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not mp4_path.is_file():
        raise HTTPException(status_code=404, detail="MP4 video not rendered yet. Click Generate HD Video first.")
    date_part = str(entry.get("date_ist") or "daily").strip()
    ref_part = str(entry.get("shloka_ref") or "video").strip().lower().replace(" ", "-").replace(".", "")
    dl_name = f"wesal-{date_part}-{ref_part}.mp4"
    disp = f'attachment; filename="{dl_name}"' if download else f'inline; filename="{dl_name}"'
    return FileResponse(
        path=str(mp4_path),
        media_type="video/mp4",
        headers={"Content-Disposition": disp, "Cache-Control": "no-store"},
    )


@router.post("/{video_id}/share-stream")
async def share_daily_video_stream_endpoint(video_id: str, body: VideoShareIn, request: Request):
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    org_name = str(account.get("company_name") or "Our Company")
    entry = get_video_log_by_id(cid, video_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Daily video entry not found.")

    crm_token = str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request) or ""
    estop = is_emergency_stop_active(request, cid)
    ch = "email" if str(body.channel or "").strip().lower() in {"email", "gmail"} else "whatsapp"
    def_subj, def_body = format_video_share_message(entry, org_name)
    subj = (body.subject or def_subj).strip()
    msg_txt = (body.body or def_body).strip()

    async def event_stream():
        try:
            async for ev in stream_appointment_share_delivery(
                channel=ch,
                recipient=body.recipient,
                recipient_name=body.recipient_name,
                subject=subj,
                body_text=msg_txt,
                appointment_id=f"vid_{video_id}",
                mode="invite",
                emergency_stop=estop,
                crm_token=crm_token,
            ):
                yield f"data: {json.dumps(ev)}\n\n"
        except Exception as exc:
            err_ev = build_delivery_error(
                error_code="unexpected_stream_error",
                title="Video Share Failed",
                step="dispatch",
                message=str(exc) or "Failed to send daily video script.",
                detail="Check your connected WhatsApp/Email settings and retry.",
            )
            yield f"data: {json.dumps(err_ev)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/settings")
async def get_video_settings_endpoint(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    return {"status": "ok", "settings": get_video_settings(int(account["company_id"]))}


@router.post("/settings")
async def save_video_settings_endpoint(body: VideoSettingsIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    try:
        cfg = save_video_settings(int(account["company_id"]), body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", "settings": cfg}


@router.get("/export-xlsx")
async def export_daily_video_xlsx_endpoint(request: Request) -> Response:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    xlsx_bytes = export_daily_video_workbook_xlsx(cid)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="wesal-daily-video-tracker.xlsx"',
            "Cache-Control": "no-store",
        },
    )
