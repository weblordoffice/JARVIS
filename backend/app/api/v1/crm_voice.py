"""Human-Grade Live Voice Assistant API Routes (Full 96 CRM Tools, SSE Stream, Neural TTS & Whisper)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.core.security import extract_bearer_token, require_crm_entitled_context
from app.services.voice_engine import (
    MAX_AUDIO_BYTES,
    clear_voice_memory,
    create_realtime_voice_session,
    execute_voice_ask,
    stream_voice_ask_events,
    synthesize_voice_tts,
    transcribe_voice_audio,
)

router = APIRouter(prefix="/api/v1/crm/voice", tags=["CRM Siri-Grade Voice Assistant"])


class VoiceAskIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=1000)
    language: str = Field("auto", max_length=20)


class VoiceTtsIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=2600)
    voice: str = Field("coral", max_length=24)


class VoiceRealtimeIn(BaseModel):
    voice: str = Field("coral", max_length=24)
    language: str = Field("auto", max_length=20)


@router.post("/realtime-session")
async def voice_realtime_session_endpoint(body: VoiceRealtimeIn, request: Request) -> dict[str, Any]:
    """Mint an ephemeral OpenAI Realtime WebRTC token for true ChatGPT-Voice speech-to-speech calls."""
    account = require_crm_entitled_context(request, verify_live=False)
    org_name = str(account.get("company_name") or "").strip()
    user_name = str(account.get("name") or "").strip()
    res = await create_realtime_voice_session(
        voice=body.voice,
        language=body.language,
        organization_name=org_name,
        user_name=user_name,
    )
    return {"status": "ok", **res}


@router.post("/ask")
async def voice_ask_endpoint(body: VoiceAskIn, request: Request) -> dict[str, Any]:
    """Normalize Hinglish/English voice command and execute across all 96 CRM Copilot tools."""
    account = require_crm_entitled_context(request, verify_live=False)
    token = extract_bearer_token(request)
    res = await execute_voice_ask(
        query_text=body.text,
        bearer_token=token,
        language=body.language,
        organization_name=str(account.get("company_name") or "").strip(),
    )
    return {"status": "ok", **res}


@router.post("/stream")
async def voice_stream_endpoint(body: VoiceAskIn, request: Request) -> StreamingResponse:
    """Stream human bridging narration, live tool status, and spoken CRM answer over SSE."""
    account = require_crm_entitled_context(request, verify_live=False)
    token = extract_bearer_token(request)
    return StreamingResponse(
        stream_voice_ask_events(
            query_text=body.text,
            bearer_token=token,
            language=body.language,
            organization_name=str(account.get("company_name") or "").strip(),
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/tts")
async def voice_tts_endpoint(body: VoiceTtsIn, request: Request) -> Response:
    """Synthesize warm neural MP3 speech for the assistant reply when OpenAI TTS is configured."""
    require_crm_entitled_context(request, verify_live=False)
    mp3_bytes = await synthesize_voice_tts(text=body.text, voice=body.voice)
    return Response(content=mp3_bytes, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@router.post("/reset")
async def voice_reset_endpoint(request: Request) -> dict[str, str]:
    """Clear conversational voice memory for a fresh topic."""
    require_crm_entitled_context(request, verify_live=False)
    token = extract_bearer_token(request)
    clear_voice_memory(token)
    return {"status": "ok"}


@router.post("/transcribe")
async def voice_transcribe_endpoint(
    request: Request,
    language: str = Form("auto"),
    file: UploadFile = File(...),
) -> dict[str, Any]:
    """Transcribe fallback audio recording cleanly via Whisper when browser speech API is unavailable."""
    require_crm_entitled_context(request, verify_live=False)
    audio_bytes = await file.read(MAX_AUDIO_BYTES + 1)
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio recording is too large (max 10 MB).")
    res = await transcribe_voice_audio(
        audio_bytes=audio_bytes,
        filename=file.filename or "voice.webm",
        language=language,
    )
    return {"status": "ok", **res}
