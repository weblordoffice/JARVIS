import asyncio
import hashlib
import inspect
import json
import logging
import os
import re
import secrets
import time
from collections import deque
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Lock
from typing import Any
from urllib.parse import parse_qs, quote, urlparse

from app.api.v1.connections import router as connections_router
from app.api.v1.crm_appointments import public_router as crm_appointments_public_router
from app.api.v1.crm_appointments import router as crm_appointments_router
from app.api.v1.crm_autonomy_day8 import router as crm_autonomy_day8_router
from app.api.v1.crm_cases import router as crm_cases_router
from app.api.v1.crm_copilot import router as crm_copilot_router
from app.api.v1.crm_day13_14 import router as crm_day13_14_router
from app.api.v1.crm_followups import router as crm_followups_router
from app.api.v1.crm_operations_day7 import router as crm_operations_day7_router
from app.api.v1.crm_pitch import router as crm_pitch_router
from app.api.v1.crm_read import router as crm_read_router
from app.api.v1.crm_reports import router as crm_reports_router
from app.api.v1.crm_templates import router as crm_templates_router
from app.api.v1.crm_videos import router as crm_videos_router
from app.api.v1.crm_voice import router as crm_voice_router
from app.api.v1.internal_workspaces import router as internal_workspaces_router
from app.api.v1.webhooks import router as webhooks_router
from app.connectors.crm_client import CrmApiClient, CrmClientError, trigger_crm_outbox_dispatch
from app.core.config import get_settings, validate_production_config
from app.core.db import store
from app.core.security import (
    enforce_wesal_run_quota,
    extract_bearer_token,
    is_emergency_stop_active,
    require_crm_entitled_context,
    set_company_emergency_stop,
)
from app.core.utils import is_admin_or_manager
from app.repositories.connections import connection_repo
from app.services.appointments import (
    create_or_update_appointment,
    prepare_inbox_meeting_suggestion,
    run_appointment_reminder_sweep_for_company,
)
from app.services.crm_auth import authenticate_with_crm, get_crm_token_for_session, get_session_account
from app.services.crm_copilot_store import copilot_store
from app.services.crm_guardrail import (
    build_crm_domain_guardrail_prompt,
    build_wesal_identity_text,
    check_crm_guardrail,
)
from app.services.crm_reader import try_answer_crm_copilot_query, try_answer_crm_read_query
from app.services.doc_extractor import extract_from_pdf_bytes
from app.services.email_sync import create_crm_lead_from_email, fetch_and_prepare_synced_emails
from app.services.inbox_ai import (
    _sanitize_draft_signature,
    classify_inbox_message,
    get_cached_identity,
    resolve_crm_identity,
    stream_realtime_reply_draft,
)
from app.services.inbox_delivery import (
    build_delivery_error,
    stream_inbox_reply_delivery,
    stream_referral_outreach_delivery,
)
from app.services.referral_sync import (
    INDUSTRY_PRESETS,
    apply_referral_result_to_inbox_item,
    infer_company_referral_profile,
    normalize_referral_settings,
    process_referral_message,
    send_referral_reply_via_crm,
)
from app.services.voice_intents import detect_voice_style, normalize_hinglish_voice_command
from app.services.whatsapp_followup import mark_followup_replied_by_phone
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pymongo import MongoClient
from pymongo.errors import PyMongoError

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

load_dotenv(Path(__file__).parent / ".env")
get_settings.cache_clear()

app = FastAPI(title="Wesal.ai — CRM Business Process Agent")
app.state.emergency_stop = False
_APP_LOG = logging.getLogger("wesal.app")


@app.exception_handler(CrmClientError)
async def _crm_client_error_handler(_request: Request, exc: CrmClientError) -> JSONResponse:
    status = exc.status_code if 400 <= int(exc.status_code or 0) < 600 else 503
    return JSONResponse(
        status_code=status,
        content={
            "detail": str(exc.detail or "CRM service could not complete this request."),
            "error_code": "crm_error",
        },
    )


@app.exception_handler(RequestValidationError)
async def _validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    errs = exc.errors()
    first = errs[0] if errs else {}
    field = ".".join(str(p) for p in (first.get("loc") or []) if p != "body")
    msg = str(first.get("msg") or "Please check the entered fields and try again.")
    detail = f"{field}: {msg}" if field else msg
    return JSONResponse(status_code=422, content={"detail": detail, "error_code": "validation_error"})


@app.exception_handler(PyMongoError)
async def _db_error_handler(_request: Request, exc: PyMongoError) -> JSONResponse:
    _APP_LOG.exception("Database operation failed: %s", exc)
    return JSONResponse(
        status_code=503,
        content={
            "detail": "Workspace storage is temporarily unavailable. Please try again in a moment.",
            "error_code": "storage_unavailable",
        },
    )


@app.exception_handler(Exception)
async def _unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    _APP_LOG.exception("Unhandled server exception: %s", exc)
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Something unexpected happened while processing your request. Please try again.",
            "error_code": "internal_error",
        },
    )


app.include_router(internal_workspaces_router)
app.include_router(connections_router)
app.include_router(crm_read_router)
app.include_router(crm_copilot_router)
app.include_router(crm_cases_router)
app.include_router(crm_operations_day7_router)
app.include_router(crm_autonomy_day8_router)
app.include_router(crm_templates_router)
app.include_router(crm_day13_14_router)
app.include_router(crm_followups_router)
app.include_router(crm_appointments_router)
app.include_router(crm_appointments_public_router)
app.include_router(crm_pitch_router)
app.include_router(crm_reports_router)
app.include_router(crm_videos_router)
app.include_router(crm_voice_router)
app.include_router(webhooks_router)

_runtime_settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=_runtime_settings.allowed_origins or ["*"],
    allow_credentials=bool(_runtime_settings.allowed_origins),
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Accept",
        "X-Company-Id",
        "X-Request-Id",
        "X-Internal-API-Key",
    ],
)

if _runtime_settings.trusted_hosts:
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=_runtime_settings.trusted_hosts)

try:
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

    app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=os.getenv("PROXY_TRUSTED_HOSTS", "*"))
except ImportError:
    pass

_RATE_LOCK = Lock()
_RATE_BUCKETS: dict[str, deque[float]] = {}
_RATE_LIMITED_PATHS = (
    "/api/account/login",
    "/api/account/register",
    "/api/v1/auth/sso-exchange",
    "/api/public/book/",
)


@app.middleware("http")
async def _security_headers_and_rate_limit(request: Request, call_next: Callable):
    path = request.url.path or ""
    is_rate_path = any(path.startswith(prefix) for prefix in _RATE_LIMITED_PATHS)
    is_public_book_get = request.method == "GET" and path.startswith("/api/public/book/")
    if not os.getenv("PYTEST_CURRENT_TEST") and ((request.method == "POST" and is_rate_path) or is_public_book_get):
        client_ip = (request.client.host if request.client else "") or "unknown"
        bucket_key = f"{request.method}:{client_ip}:{path.split('?')[0]}"
        limit_per_min = (
            max(30, int(os.getenv("RATE_LIMIT_PUBLIC_GET_PER_MIN", "80")))
            if is_public_book_get
            else max(10, int(os.getenv("RATE_LIMIT_AUTH_PER_MIN", "40")))
        )
        now_mono = time.monotonic()
        with _RATE_LOCK:
            if len(_RATE_BUCKETS) > 2000:
                stale_keys = [k for k, dq in _RATE_BUCKETS.items() if not dq or (now_mono - dq[-1]) > 60.0]
                for k in stale_keys:
                    del _RATE_BUCKETS[k]
            q = _RATE_BUCKETS.setdefault(bucket_key, deque())
            while q and (now_mono - q[0]) > 60.0:
                q.popleft()
            if len(q) >= limit_per_min:
                return JSONResponse(
                    status_code=429,
                    headers={"Retry-After": "60"},
                    content={"detail": "Too many requests. Please wait a minute and try again."},
                )
            q.append(now_mono)

    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(self), geolocation=()")
    if request.headers.get("x-forwarded-proto", "").lower() == "https" or get_settings().is_production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


BASE = Path(__file__).parent
LAYOUT_PATH = BASE / "static" / "layout.html"
PAGES_DIR = BASE / "pages"
LOGIN_ART = BASE / "static" / "login-art.jpg"
STATE_PATH = BASE / "data" / "state.json"
MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://127.0.0.1:27017")
MONGODB_DB = os.getenv("MONGODB_DB", "jarvis")
STARTED = datetime.now()
LOG_LIMIT = 100
INBOX_LIMIT = 100
CHANNELS = {"gmail", "whatsapp", "notification"}
ROLES = {"business", "operational", "blocked"}
REPLY_MODES = {"approval", "auto", "both"}
LEAD_STATUSES = ("new", "interested", "followup", "negotiation", "converted", "lost")
_SENSITIVE = re.compile(
    r"\b(otp|password|aadhaar|aadhar|cvv|pan card|account number|payment|discount|"
    r"refund|invoice|legal|lawyer|court|contract|gst|upi|price|quote|kitna|cost|fees)\b",
    re.IGNORECASE,
)
_ENQUIRY = re.compile(
    r"\b(enquiry|inquiry|interested|website|service|product|quote|price|demo|"
    r"meeting|project|business|client|app|software|pricing|invoice|quotation|proposal)\b",
    re.IGNORECASE,
)

DEFAULT_SETTINGS = {
    "name": "Wesal.ai",
    "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
    "reply_mode": "approval",
    "emergency_stop": False,
    "system_prompt": (
        "You are Wesal.ai, a dedicated CRM business assistant connected exclusively to this organization's CRM workflows. "
        "Only answer questions related to the organization's CRM data (leads, quotations, PIs, orders, approvals, tasks, and customer replies). "
        "Politely refuse unrelated topics such as coding scripts, trivia, sports, weather, or other organizations' data. "
        "Reply only to approved customers after human review, and match the user's language."
    ),
}

_lock = Lock()
_log: deque[dict] = deque(maxlen=LOG_LIMIT)
_contacts: list[dict] = []
_inbox: deque[dict] = deque(maxlen=INBOX_LIMIT)
_audit: deque[dict] = deque(maxlen=50)
_next_id = 1
_next_contact_id = 1
_next_inbox_id = 1
_handled = 0
_settings = dict(DEFAULT_SETTINGS)
_account: dict | None = None
_projects: list[dict] = []
_tasks: list[dict] = []
_meetings: list[dict] = []
_documents: list[dict] = []
_next_work_id = 1


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class SettingsIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    model: str = Field(min_length=1, max_length=80)
    system_prompt: str = Field(min_length=1, max_length=2000)


class ContactIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    handle: str = Field(min_length=1, max_length=120)
    channel: str
    role: str
    auto_reply: bool = False
    vip: bool = False
    reply_days: int | None = Field(default=None, ge=0, le=30)


class ControlIn(BaseModel):
    reply_mode: str
    emergency_stop: bool


class InboxIn(BaseModel):
    channel: str
    sender: str = Field(min_length=1, max_length=80)
    handle: str = Field(default="", max_length=120)
    body: str = Field(min_length=1, max_length=4000)


class AllowIn(BaseModel):
    role: str = "business"
    auto_reply: bool = False


class DraftGenerateIn(BaseModel):
    tone: str = "professional"
    instruction: str = Field(default="", max_length=400)
    allow_sender: bool = False


class LeadIn(BaseModel):
    status: str


class StopIn(BaseModel):
    on: bool = True


class ProjectIn(BaseModel):
    client: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=120)
    budget: str = Field(default="", max_length=40)
    deadline: str = Field(default="", max_length=40)
    note: str = Field(default="", max_length=500)


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    client: str = Field(default="", max_length=80)
    due: str = Field(default="", max_length=40)


class MeetingIn(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    client: str = Field(default="", max_length=80)
    when: str = Field(min_length=1, max_length=40)


class DocumentIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    kind: str = Field(default="note", max_length=20)
    text: str = Field(min_length=1, max_length=8000)


class AccountIn(BaseModel):
    email: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=5, max_length=80)
    name: str = Field(default="", max_length=80)


def _mongo_host() -> str:
    parsed = urlparse(MONGODB_URI)
    if not parsed.hostname:
        return "mongodb"
    return f"{parsed.hostname}:{parsed.port}" if parsed.port else parsed.hostname


def _database_status() -> dict:
    return {"ok": True, "engine": "mongodb", "name": MONGODB_DB, "host": _mongo_host()}


def _snapshot() -> dict:
    return {
        "next_id": _next_id,
        "next_contact_id": _next_contact_id,
        "next_inbox_id": _next_inbox_id,
        "handled": _handled,
        "next_work_id": _next_work_id,
        "settings": _settings,
        "projects": list(_projects),
        "tasks": list(_tasks),
        "meetings": list(_meetings),
        "documents": list(_documents),
        "messages": list(_log),
        "contacts": list(_contacts),
        "inbox": list(_inbox),
        "audit": list(_audit),
        "account": _account,
        "email_automation": dict(getattr(app.state, "email_automation_prefs", {}) or {}),
        "referral_settings": dict(getattr(app.state, "referral_settings_by_company", {}) or {}),
    }


def _apply_saved(saved: dict) -> None:
    global _next_id, _next_contact_id, _next_inbox_id, _handled, _settings, _account, _next_work_id
    _settings = {**DEFAULT_SETTINGS, **saved.get("settings", {})}
    app.state.emergency_stop = bool(_settings.get("emergency_stop", False))
    saved_email_auto = saved.get("email_automation")
    if isinstance(saved_email_auto, dict):
        app.state.email_automation_prefs = {str(k): dict(v) for k, v in saved_email_auto.items() if isinstance(v, dict)}
    saved_referrals = saved.get("referral_settings")
    if isinstance(saved_referrals, dict):
        app.state.referral_settings_by_company = {
            str(k): dict(v) for k, v in saved_referrals.items() if isinstance(v, dict)
        }
    _next_id = int(saved.get("next_id", 1))
    _next_contact_id = int(saved.get("next_contact_id", 1))
    _next_inbox_id = int(saved.get("next_inbox_id", 1))
    _handled = int(saved.get("handled", 0))
    _next_work_id = int(saved.get("next_work_id", 1))
    _contacts[:] = list(saved.get("contacts", []))
    _projects[:] = list(saved.get("projects", []))
    _tasks[:] = list(saved.get("tasks", []))
    _meetings[:] = list(saved.get("meetings", []))
    _documents[:] = list(saved.get("documents", []))
    _log.clear()
    for entry in reversed(saved.get("messages", [])[:LOG_LIMIT]):
        _log.appendleft(entry)
    _inbox.clear()
    for entry in reversed(saved.get("inbox", [])[:INBOX_LIMIT]):
        _inbox.appendleft(entry)
    _audit.clear()
    for entry in reversed(saved.get("audit", [])[:50]):
        _audit.appendleft(entry)
    saved_account = saved.get("account")
    _account = dict(saved_account) if isinstance(saved_account, dict) else None


class _MemoryStateCol:
    def __init__(self) -> None:
        self._doc: dict[str, Any] | None = None

    def find_one(self, _filt: dict[str, Any]) -> dict[str, Any] | None:
        return dict(self._doc) if isinstance(self._doc, dict) else None

    def replace_one(self, _filt: dict[str, Any], doc: dict[str, Any], upsert: bool = False) -> None:
        self._doc = dict(doc)


def _connect_mongo():
    client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=3000)
    try:
        client.admin.command("ping")
    except PyMongoError as exc:
        if get_settings().require_mongodb:
            raise SystemExit(f"MongoDB is not reachable at {_mongo_host()}. Start MongoDB, or set MONGODB_URI.") from exc
        return _MemoryStateCol()
    return client[MONGODB_DB]["state"]


_state_col = _connect_mongo()


def _load_state() -> None:
    saved = _state_col.find_one({"_id": "app"})
    if saved is None and STATE_PATH.exists():
        try:
            saved = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            saved = None
        if saved:
            _apply_saved(saved)
            _save_state()
            return
    if saved:
        _apply_saved(saved)


def _save_state() -> None:
    payload = _snapshot()
    payload["_id"] = "app"
    _state_col.replace_one({"_id": "app"}, payload, upsert=True)


def _clean_channel(channel: str) -> str:
    value = channel.strip().lower()
    if value not in CHANNELS:
        raise HTTPException(status_code=400, detail="Channel must be gmail, whatsapp, or notification.")
    return value


def _clean_role(role: str) -> str:
    value = role.strip().lower()
    if value not in ROLES:
        raise HTTPException(status_code=400, detail="Role must be business or operational.")
    return value


def _normalize(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\u0900-\u097F\s']", "", text.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _local_command(text: str) -> str | None:
    asked = _normalize(text)
    hindi = bool(re.search(r"[\u0900-\u097F]", text)) or any(
        word in asked.split() for word in ("samay", "baja", "tarikh", "madad", "namaste", "haal")
    )
    now = datetime.now()

    if asked in {"hi", "hello", "hey", "namaste", "good morning", "good evening"}:
        name = _settings["name"]
        return f"Namaste. {name} online hai." if hindi else f"Hello. {name} is online."

    if asked in {
        "time",
        "what time",
        "what time is it",
        "whats the time",
        "samay",
        "kitna baja",
        "kitna baja hai",
        "time kya hai",
    }:
        clock = now.strftime("%I:%M %p")
        return f"Abhi samay {clock} hai." if hindi else f"The time is {clock}."

    if asked in {"date", "what is the date", "whats the date", "tarikh", "aaj ki tarikh"}:
        today = now.strftime("%A, %d %B %Y")
        return f"Aaj {today} hai." if hindi else f"Today is {today}."

    if asked in {"help", "madad", "what can you do"}:
        if hindi:
            return "Main sirf unhi ko reply karta hoon jinhe aap business list mein rakhte ho. Operational contacts ko chhod deta hoon."
        return "I reply only to people on your business list. Operational contacts are skipped."

    if asked in {"status", "uptime", "haal"}:
        elapsed = int((now - STARTED).total_seconds())
        hours, rest = divmod(elapsed, 3600)
        minutes, seconds = divmod(rest, 60)
        clock = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        if hindi:
            return f"Online hoon. Uptime {clock}. Messages handled: {_handled}."
        return f"Online. Uptime {clock}. Messages handled: {_handled}."

    return None


def _complete(text: str, *, with_history: bool, system_extra: str = "") -> str:
    if OpenAI is None:
        raise RuntimeError("OpenAI package is not installed")
    with _lock:
        history = list(_log)[:8] if with_history else []
        settings = dict(_settings)
    history.reverse()
    sys_msg = settings["system_prompt"]
    if system_extra:
        sys_msg = f"{sys_msg}\n\n{system_extra}"
    messages = [{"role": "system", "content": sys_msg}]
    for item in history:
        messages.append({"role": "user", "content": item["text"]})
        messages.append({"role": "assistant", "content": item["reply"]})
    messages.append({"role": "user", "content": text})
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    response = client.chat.completions.create(
        model=settings["model"],
        messages=messages,
        max_completion_tokens=300,
    )
    content = (response.choices[0].message.content or "").strip()
    if not content:
        raise RuntimeError("empty reply")
    return content


def _local_draft(sender: str, body: str) -> str:
    first = sender.strip().split()[0] if sender.strip() else "there"
    unsure = _SENSITIVE.search(body) or re.search(r"\b(kab|when|date|time)\b", body.lower())
    if re.search(r"[\u0900-\u097F]", body):
        if unsure:
            return f"Namaste {first}, message mil gaya. Exact detail confirm karke hi jawab dunga. Main andaza nahi lagaunga."
        return f"Namaste {first}, aapka message mil gaya. Main isko dekh kar jaldi aapko update karunga."
    if unsure:
        return (
            f"Hello {first}, I have your message. I will confirm the exact detail before answering. I will not guess."
        )
    return f"Hello {first}, thank you for writing. I have your message and will come back with the next step shortly."


def _draft_reply(
    sender: str,
    body: str,
    channel: str,
    *,
    sender_user: str = "",
    organization_name: str = "",
) -> tuple[str, str]:
    sig_line = (
        f"Sign off as {sender_user} from {organization_name}."
        if (sender_user and organization_name)
        else (f"Sign off on behalf of {organization_name or sender_user or 'our Sales Team'}.")
    )
    prompt = (
        f"Write a short professional reply to this {channel} message from {sender}. "
        "Use the same language as the message. Do not mention operational staff or Wesal.ai. "
        f"{sig_line}\n\n{body}"
    )
    if os.getenv("OPENAI_API_KEY"):
        try:
            raw = _complete(prompt, with_history=False)
            return _sanitize_draft_signature(raw, sender_user, organization_name), "ai"
        except Exception:
            return _sanitize_draft_signature(_local_draft(sender, body), sender_user, organization_name), "local"
    return _sanitize_draft_signature(_local_draft(sender, body), sender_user, organization_name), "local"


def _reply(text: str, *, organization_name: str = "") -> tuple[str, str]:
    command = _local_command(text)
    if command:
        return command, "local"
    if re.match(
        r"^\s*(?:who\s+are\s+you|what\s+is\s+your\s+name|(?:bhai\s+)?tum\s+k(?:on|aun)\s+ho|aap\s+k(?:on|aun)\s+h(?:o|ain)|introduce\s+yourself)\s*[?!.]*\s*$",
        text.strip(),
        re.IGNORECASE,
    ):
        return (
            build_wesal_identity_text(organization_name, style=detect_voice_style(text, "auto"), voice_mode=False),
            "local",
        )
    guard = check_crm_guardrail(text, organization_name=organization_name, style=detect_voice_style(text, "auto"))
    if guard is not None:
        return guard["reply"], "guardrail"
    if os.getenv("OPENAI_API_KEY"):
        try:
            extra = build_crm_domain_guardrail_prompt(organization_name, voice_mode=False)
            return _complete(text, with_history=True, system_extra=extra), "ai"
        except Exception:
            return (
                "I could not reach the AI service. Ask for your organization's CRM leads, quotations, approvals, or tasks.",
                "local",
            )
    return (
        "Local mode is on. I only handle CRM workflows, approved customer replies, and workspace status.",
        "local",
    )


def _record_unlocked(text: str, reply: str, source: str) -> None:
    global _next_id, _handled
    _log.appendleft(
        {
            "id": _next_id,
            "text": text,
            "reply": reply,
            "source": source,
            "time": datetime.now().isoformat(),
        }
    )
    _next_id += 1
    _handled += 1


def _record(text: str, reply: str, source: str) -> None:
    with _lock:
        _record_unlocked(text, reply, source)
        _save_state()


def _find_contact_unlocked(
    contacts_list: list[dict],
    sender: str,
    handle: str,
    channel: str,
    *,
    company_id: int = 0,
) -> dict | None:
    handle_key = (handle or "").strip().lower()
    name_key = (sender or "").strip().lower()
    scoped = _scoped_rows(contacts_list, company_id)
    for contact in scoped:
        if contact.get("channel") == channel and handle_key and str(contact.get("handle") or "").lower() == handle_key:
            return contact
    for contact in scoped:
        if contact.get("channel") == channel and name_key and str(contact.get("name") or "").lower() == name_key:
            return contact
    return None


def _find_contact(sender: str, handle: str, channel: str, *, company_id: int = 0) -> dict | None:
    with _lock:
        contacts = [dict(item) for item in _contacts]
    return _find_contact_unlocked(contacts, sender, handle, channel, company_id=company_id)


def _duplicate(channel: str, handle: str, body: str, *, company_id: int = 0) -> dict | None:
    handle_key = handle.strip().lower()
    for item in _scoped_rows(_inbox, company_id):
        if item["channel"] == channel and item["handle"].lower() == handle_key and item["body"] == body:
            return dict(item)
    return None


def _is_enquiry(body: str) -> bool:
    return bool(_ENQUIRY.search(body or ""))


def _summary_text(body: str) -> str:
    line = " ".join((body or "").split())
    return line if len(line) <= 160 else line[:157] + "..."


def _followup_draft(sender: str) -> str:
    first = sender.strip().split()[0] if sender.strip() else "there"
    return (
        f"Hello {first}, I am following up on your message. "
        "I will confirm the details before sharing a price, date, or commitment."
    )


def _priority(body: str, contact: dict | None) -> str:
    text = body.lower()
    if any(word in text for word in ("lottery", "you won", "crypto giveaway", "claim your prize")):
        return "spam"
    if _SENSITIVE.search(text):
        return "sensitive"
    if any(word in text for word in ("urgent", "asap", "jaldi", "turant")):
        return "urgent"
    if contact and contact.get("role") == "business":
        return "business"
    return "personal"


def _in_reply_window(contact: dict | None) -> bool:
    if not contact or contact.get("role") != "business" or not contact.get("auto_reply"):
        return False
    until = contact.get("reply_until")
    if not isinstance(until, str) or not until:
        return False
    try:
        end = datetime.fromisoformat(until)
    except ValueError:
        return False
    return datetime.now() < end


def _channel_spoken(channel: str) -> str:
    if channel == "whatsapp":
        return "WhatsApp"
    if channel == "gmail":
        return "Gmail"
    return "Alert"


def _speak_for(item: dict, contact: dict | None) -> str:
    channel = _channel_spoken(item.get("channel", ""))
    sender = item.get("sender") or "Koi"
    if contact is None and channel == "WhatsApp":
        return (
            f"Sir, naya WhatsApp message. {sender}. "
            "Sir, you have received a new WhatsApp message. "
            "Sir, a new business client has contacted you."
        )
    if contact is None and channel == "Gmail":
        return f"Sir, naya Gmail enquiry. {sender}. " "Sir, you have received a new Gmail enquiry."
    if contact is None:
        return f"Sir, naya alert. {sender}. Approval required."
    if item.get("status") == "skipped":
        return f"{sender} operational hai. Reply nahi diya. No reply was sent."
    if _phone_can_send(item, contact):
        return f"Sir, {sender} ko {channel} reply bhej raha hoon. " f"Sir, I am replying to {sender} on {channel}."
    if item.get("status") == "pending":
        return (
            f"Sir, {sender} ke {channel} message ka reply taiyar hai. "
            "Sir, I have prepared a reply. Please approve it."
        )
    return f"Sir, {channel} message. {sender}."


def _phone_can_send(item: dict, contact: dict | None) -> bool:
    return bool(
        contact
        and _in_reply_window(contact)
        and item.get("status") == "replied"
        and item.get("draft")
        and item.get("priority") != "sensitive"
        and not _settings.get("emergency_stop")
    )


def _queue_allowed(contact: dict) -> bool:
    if _settings.get("emergency_stop"):
        return False
    return _in_reply_window(contact)


def _decide(item: dict, contact: dict | None, draft: str, source: str) -> None:
    if item.get("priority") == "spam":
        item.update(
            decision="skip",
            status="skipped",
            draft="",
            draft_source="local",
            reason="Spam. No reply.",
        )
        return
    if contact is None:
        enquiry = _is_enquiry(item.get("body") or "")
        item.update(
            decision="hold",
            status="held",
            draft="",
            draft_source="local",
            reason=(
                "New business enquiry. Potential lead. Approval required."
                if enquiry
                else "Naya contact. List mein nahi, isliye reply nahi diya."
            ),
            lead_status="new" if enquiry else "",
        )
        return
    if contact["role"] in {"operational", "blocked"}:
        item.update(
            decision="skip",
            status="skipped",
            draft="",
            draft_source="local",
            reason=(
                "Operational contact. No reply." if contact["role"] == "operational" else "Blocked contact. No reply."
            ),
        )
        return
    if _settings.get("emergency_stop"):
        item.update(
            decision="hold",
            status="held",
            draft=draft,
            draft_source=source,
            reason="Emergency stop. No reply will be sent.",
        )
        return
    if item.get("priority") == "sensitive":
        if not item.get("lead_status") and _is_enquiry(item.get("body") or ""):
            item["lead_status"] = "negotiation"
        item.update(
            decision="reply",
            status="pending",
            draft=draft,
            draft_source=source,
            reason="Payment, price, discount, or legal detail. Approval required. No promise was sent.",
        )
        return
    lang = _language_name(item.get("body") or "")
    if lang not in {"hindi", "english"}:
        item.update(
            decision="reply",
            status="pending",
            draft=draft,
            draft_source=source,
            reason=f"{lang.capitalize()} message. Translation is not guessed. Approval required.",
        )
        return
    if not item.get("lead_status") and _is_enquiry(item.get("body") or ""):
        item["lead_status"] = "interested"
    queued = _queue_allowed(contact)
    item.update(
        decision="reply",
        status="replied" if queued else "pending",
        draft=draft,
        draft_source=source,
        reason=(
            "Aapke chune hue dinon tak reply queue hua."
            if queued and _in_reply_window(contact)
            else "Approved contact. Reply queued." if queued else "Approved contact. Waiting for your approval."
        ),
    )


def _mode() -> str:
    return "openai" if os.getenv("OPENAI_API_KEY") else "local"


def _other_reply(sender: str, body: str) -> str:
    first = sender.strip().split()[0] if sender.strip() else "there"
    hindi = bool(re.search(r"[\u0900-\u097F]", body))
    if hindi:
        return f"English meaning of the reply: Hello {first}, I have your message. I will confirm the detail before answering."
    return f"Jawab ka Hindi matlab: Namaste {first}, message mil gaya. Detail confirm karke hi jawab dunga."


def _language_name(body: str) -> str:
    scripts = (
        (r"[\u0900-\u097F]", "hindi"),
        (r"[\u0980-\u09FF]", "bengali"),
        (r"[\u0A00-\u0A7F]", "punjabi"),
        (r"[\u0A80-\u0AFF]", "gujarati"),
        (r"[\u0B80-\u0BFF]", "tamil"),
        (r"[\u0C00-\u0C7F]", "telugu"),
        (r"[\u0C80-\u0CFF]", "kannada"),
        (r"[\u0D00-\u0D7F]", "malayalam"),
        (r"[\u0600-\u06FF]", "arabic"),
        (r"[\u4E00-\u9FFF]", "chinese"),
        (r"[\u3040-\u30FF]", "japanese"),
        (r"[\u0400-\u04FF]", "cyrillic"),
    )
    for pattern, name in scripts:
        if re.search(pattern, body or ""):
            return name
    return "english"


def _scoped_rows(rows: Any, company_id: int = 0) -> list[dict]:
    cid = int(company_id or 0)
    return [row for row in rows if int(row.get("company_id") or 0) == cid]


def _get_company_inbox_rows(company_id: int) -> list[dict[str, Any]]:
    with _lock:
        return [dict(row) for row in _scoped_rows(_inbox, int(company_id or 0))]


app.state.get_company_inbox_rows = _get_company_inbox_rows
app.state.record_company_log = _record


def _scope_company_account(request: Request) -> tuple[int, dict | None]:
    raw_token = extract_bearer_token(request)
    if not raw_token:
        if not get_settings().allow_standalone_auth:
            raise HTTPException(status_code=401, detail="Authentication required.")
        return 0, None
    account = get_session_account(raw_token)
    if not account:
        if not get_settings().allow_standalone_auth:
            raise HTTPException(status_code=401, detail="Invalid or expired session.")
        return 0, None
    return int(account.get("company_id") or 0), account


def _require_crm_manager_if_scoped(request: Request) -> tuple[int, dict | None]:
    cid, account = _scope_company_account(request)
    if account and account.get("auth_mode") == "crm" and not is_admin_or_manager(account.get("role_name")):
        raise HTTPException(
            status_code=403,
            detail="Only Workspace Admins or Managers can change organization control settings.",
        )
    return cid, account


def _with_explain(
    item: dict,
    *,
    contacts_list: list[dict] | None = None,
    company_id: int = 0,
    thread_counts: dict[tuple[str, str], int] | None = None,
) -> dict:
    copy = dict(item)
    body = copy.get("body") or ""
    lang = _language_name(body)
    copy["lang"] = lang
    copy["summary"] = _summary_text(body)
    if not copy.get("lead_status") and copy.get("status") == "held" and _is_enquiry(body):
        copy["lead_status"] = "new"
    contact = (
        _find_contact_unlocked(
            contacts_list,
            str(copy.get("sender") or ""),
            str(copy.get("handle") or ""),
            str(copy.get("channel") or ""),
            company_id=int(copy.get("company_id") or company_id or 0),
        )
        if contacts_list is not None
        else None
    )
    copy.update(classify_inbox_message(copy, contact))
    cached_id = get_cached_identity(
        company_id,
        str(copy.get("handle") or ""),
        str(copy.get("sender") or ""),
        contact,
    )
    stored_id = copy.get("crm_identity") if isinstance(copy.get("crm_identity"), dict) else None
    if stored_id and stored_id.get("source") == "crm_lead":
        copy["crm_identity"] = stored_id
    else:
        copy["crm_identity"] = cached_id
    if thread_counts is not None:
        t_key = (str(copy.get("channel") or ""), str(copy.get("handle") or copy.get("sender") or "").strip().lower())
        copy["thread_count"] = thread_counts.get(t_key, 1)
    if lang not in {"hindi", "english"}:
        copy["explain"] = f"{lang.capitalize()} message. Translation is not guessed."
    elif copy.get("draft"):
        copy["explain"] = _other_reply(copy.get("sender") or "", body)
    elif lang == "hindi":
        copy["explain"] = "Hindi message. English meaning is not guessed."
    else:
        copy["explain"] = "English message. Hindi meaning appears when a draft exists."
    return copy


def _overview(company_id: int = 0, *, emergency_stop: bool | None = None) -> dict:
    with _lock:
        cid = int(company_id or 0)
        contacts_snap = _scoped_rows(_contacts, cid)
        inbox_snap = _scoped_rows(_inbox, cid)
        audit_snap = _scoped_rows(_audit, cid)
        projects_snap = _scoped_rows(_projects, cid)
        tasks_snap = _scoped_rows(_tasks, cid)
        meetings_snap = _scoped_rows(_meetings, cid)
        documents_snap = _scoped_rows(_documents, cid)
        thread_counts: dict[tuple[str, str], int] = {}
        for entry in inbox_snap:
            t_key = (
                str(entry.get("channel") or ""),
                str(entry.get("handle") or entry.get("sender") or "").strip().lower(),
            )
            thread_counts[t_key] = thread_counts.get(t_key, 0) + 1
        settings_snap = dict(_settings)
        if emergency_stop is not None:
            settings_snap["emergency_stop"] = bool(emergency_stop)
        elif cid > 0:
            settings_snap["emergency_stop"] = False
        return {
            "assistant": settings_snap["name"],
            "status": "online",
            "mode": _mode(),
            "started_at": STARTED.isoformat(),
            "uptime_seconds": int((datetime.now() - STARTED).total_seconds()),
            "handled": _handled if cid == 0 else len(inbox_snap),
            "settings": settings_snap,
            "messages": list(_log) if cid == 0 else [],
            "contacts": contacts_snap,
            "inbox": [
                _with_explain(
                    item,
                    contacts_list=contacts_snap,
                    company_id=cid,
                    thread_counts=thread_counts,
                )
                for item in inbox_snap
            ],
            "audit": audit_snap,
            "projects": projects_snap,
            "tasks": tasks_snap,
            "meetings": meetings_snap,
            "documents": documents_snap,
            "followups": _followups(company_id=cid),
            "report": _daily_report(company_id=cid),
            "synced_at": datetime.now().isoformat(),
            "database": _database_status(),
        }


_load_state()


@app.get("/healthz")
def healthz() -> dict[str, Any]:
    """Lightweight container/load-balancer liveness probe."""
    uptime = max(0, int((datetime.now() - STARTED).total_seconds()))
    return {"status": "ok", "service": "wesal-ai", "uptime_seconds": uptime}


@app.get("/readyz")
def readyz():
    """Production readiness probe checking MongoDB connectivity and environment configuration."""
    from app.services.crm_cache import crm_read_cache

    settings = get_settings()
    db_health = store.ping_health()
    prod_warnings = (
        validate_production_config(settings.model_copy(update={"strict_prod_checks": False}))
        if settings.is_production
        else []
    )
    ready = bool(db_health.get("ok")) or not settings.require_mongodb
    status_code = 200 if ready else 503
    return JSONResponse(
        status_code=status_code,
        content={
            "ready": ready,
            "env": settings.app_env,
            "database": db_health,
            "crm_cache": crm_read_cache.stats(),
            "ai_configured": bool(os.getenv("OPENAI_API_KEY", "").strip()),
            "warnings": prod_warnings,
        },
    )


@app.get("/api/v1/health")
def api_v1_health() -> dict[str, Any]:
    """Compatibility health endpoint queried by CRM service diagnostics."""
    db_health = store.ping_health()
    return {
        "status": "ok",
        "service": "wesal-ai",
        "env": get_settings().app_env,
        "database_ok": bool(db_health.get("ok")),
    }


@app.get("/")
def home(request: Request):
    sso_token = request.query_params.get("sso_token", "").strip()
    accept = request.headers.get("accept", "").lower()
    if sso_token:
        return RedirectResponse(url=f"/admin?sso_token={quote(sso_token, safe='')}", status_code=302)
    if "text/html" in accept and "application/json" not in accept.split(",")[0]:
        return RedirectResponse(url="/admin", status_code=302)
    with _lock:
        name = _settings["name"]
    return {
        "assistant": name,
        "status": "online",
        "mode": _mode(),
        "message": f"Hello. {name} is ready.",
        "time": datetime.now().isoformat(),
    }


def _set_control(reply_mode: str | None = None, emergency_stop: bool | None = None) -> None:
    with _lock:
        if reply_mode is not None:
            if reply_mode not in REPLY_MODES:
                raise HTTPException(status_code=400, detail="Reply mode must be approval, auto, or both.")
            _settings["reply_mode"] = reply_mode
        if emergency_stop is not None:
            _settings["emergency_stop"] = emergency_stop
            app.state.emergency_stop = bool(emergency_stop)
        _save_state()


def _summary() -> str:
    with _lock:
        waiting = [
            item
            for item in _inbox
            if item.get("status") == "pending" and item.get("priority", "business") in {"business", "urgent"}
        ]
    if not waiting:
        return "Koi naya business message approval ka wait nahi kar raha."
    lines = [f"{item['channel']}: {item['sender']} — {item['body'][:90]}" for item in waiting[:6]]
    return "Approval mein business messages:\n" + "\n".join(lines)


def _apply_control_order(text: str) -> str | None:
    asked = _normalize(text)
    if any(phrase in asked for phrase in ("emergency stop", "stop all replies", "sab band", "sab reply band")):
        _set_control(emergency_stop=True)
        return "Emergency stop on. Kisi ko reply nahi jayega."
    if any(phrase in asked for phrase in ("resume replies", "emergency off", "replies chalu", "stop hatao")):
        _set_control(emergency_stop=False)
        return "Emergency stop off. Approved replies phir se approval mode par hain."
    if any(phrase in asked for phrase in ("dono mode", "both modes", "manual aur automatic")):
        _set_control(reply_mode="both")
        return "Dono modes on. VIP ya auto contacts queue honge. Baaki approval ka wait karenge."
    if any(
        phrase in asked
        for phrase in (
            "automatic replies band",
            "auto replies band",
            "automatic reply band",
            "auto band",
            "automatic replies off",
            "auto replies off",
        )
    ):
        _set_control(reply_mode="approval")
        return "Automatic replies band. Har reply pehle aapki approval ka wait karega."
    if any(phrase in asked for phrase in ("sirf approved", "automatic reply", "auto reply")):
        _set_control(reply_mode="auto")
        return "Sirf approved business contacts ko automatic reply hoga. Baaki ko kuch nahi jayega."
    if any(phrase in asked for phrase in ("pehle meri approval", "meri approval", "approval mode")):
        _set_control(reply_mode="approval")
        return "Ab har reply pehle aapki approval ka wait karega."
    return None


def _apply_order(text: str) -> str | None:
    ctrl = _apply_control_order(text)
    if ctrl:
        return ctrl
    asked = _normalize(text)
    if any(phrase in asked for phrase in ("pending email", "pending emails", "pending gmail")):
        return _pending_emails()
    if any(phrase in asked for phrase in ("approved contacts", "approved contact", "reply list", "contact list")):
        return _contact_list()
    named = _named_reply(asked)
    if named:
        return named
    if any(phrase in asked for phrase in ("aaj ki report", "daily report", "business report", "aaj ka report")):
        return _report_text()
    if any(phrase in asked for phrase in ("tasks dikhao", "task list", "mere tasks")):
        return _task_text()
    if any(phrase in asked for phrase in ("meetings dikhao", "meeting list", "aaj ki meeting")):
        return _meeting_text()
    if any(phrase in asked for phrase in ("follow up", "followup", "purane clients")):
        return _followup_text()
    if any(
        phrase in asked
        for phrase in ("summary", "naye business", "business emails", "business messages", "daily briefing", "briefing")
    ):
        return _briefing()
    return None


def _read_document(text: str) -> dict:
    amounts = re.findall(
        r"(?:₹|rs\.?|inr|\$|€)\s?\d[\d,]*(?:\.\d{1,2})?|\b\d[\d,]*\s?(?:rupees|rs)\b",
        text,
        flags=re.IGNORECASE,
    )
    dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b", text)
    return {
        "summary": _summary_text(text),
        "amounts": amounts[:8],
        "dates": dates[:8],
        "note": "Sirf woh amount aur date jo text mein likhe hain. Jo likha nahi, woh guess nahi kiya.",
    }


def _stamp_work(item: dict, *, company_id: int = 0) -> dict:
    global _next_work_id
    item["id"] = _next_work_id
    item["company_id"] = int(company_id or 0)
    item["time"] = datetime.now().isoformat(timespec="seconds")
    _next_work_id += 1
    return item


def _followups(company_id: int = 0) -> list[dict]:
    now = datetime.now()
    rows = []
    scoped_inbox = _scoped_rows(_inbox, company_id)
    for contact in _scoped_rows(_contacts, company_id):
        if contact.get("role") != "business":
            continue
        handle = (contact.get("handle") or "").lower()
        channel = contact.get("channel")
        latest = next(
            (
                item
                for item in scoped_inbox
                if item.get("channel") == channel and (item.get("handle") or "").lower() == handle
            ),
            None,
        )
        if latest is None:
            continue
        try:
            when = datetime.fromisoformat(latest.get("time") or "")
        except ValueError:
            continue
        days = (now - when).days
        if days < 2:
            continue
        rows.append(
            {
                "client": contact.get("name") or "",
                "channel": channel,
                "days": days,
                "draft": _followup_draft(contact.get("name") or ""),
            }
        )
    return rows[:12]


def _daily_report(company_id: int = 0) -> dict:
    today = datetime.now().date().isoformat()
    scoped_inbox = _scoped_rows(_inbox, company_id)
    scoped_tasks = _scoped_rows(_tasks, company_id)
    scoped_meetings = _scoped_rows(_meetings, company_id)
    scoped_projects = _scoped_rows(_projects, company_id)
    scoped_documents = _scoped_rows(_documents, company_id)
    new_clients = [
        item for item in scoped_inbox if item.get("status") == "held" and str(item.get("time") or "").startswith(today)
    ]
    pending = [item for item in scoped_inbox if item.get("status") == "pending"]
    completed = [
        item
        for item in scoped_inbox
        if item.get("status") == "replied" and str(item.get("time") or "").startswith(today)
    ]
    open_tasks = [task for task in scoped_tasks if not task.get("done")]
    soon = []
    now = datetime.now()
    for meeting in scoped_meetings:
        try:
            when = datetime.fromisoformat(meeting.get("when") or "")
        except ValueError:
            continue
        if now <= when <= now + timedelta(days=7):
            soon.append(meeting)
    lines = [
        f"Naye clients aaj: {len(new_clients)}.",
        f"Pending replies: {len(pending)}.",
        f"Aaj complete hue replies: {len(completed)}.",
        f"Open tasks: {len(open_tasks)}.",
        f"Aane wali meetings, 7 din: {len(soon)}.",
        f"Projects: {len(scoped_projects)}. Documents: {len(scoped_documents)}.",
    ]
    return {
        "new_clients": len(new_clients),
        "pending_replies": len(pending),
        "completed": len(completed),
        "open_tasks": len(open_tasks),
        "meetings_soon": len(soon),
        "projects": len(scoped_projects),
        "documents": len(scoped_documents),
        "lines": lines,
    }


def _report_text() -> str:
    with _lock:
        lines = _daily_report()["lines"]
    return "Daily business report:\n" + "\n".join(lines)


def _task_text() -> str:
    with _lock:
        open_tasks = [task for task in _tasks if not task.get("done")]
    if not open_tasks:
        return "Koi open task nahi. Task tab banta hai jab aap use likhte ho."
    return "Open tasks:\n" + "\n".join(
        f"- {task.get('title')} ({task.get('client') or 'no client'})" for task in open_tasks[:8]
    )


def _meeting_text() -> str:
    with _lock:
        rows = list(_meetings)
    if not rows:
        return "Koi meeting save nahi hai."
    return "Meetings:\n" + "\n".join(f"- {item.get('title')} · {item.get('when')}" for item in rows[:8])


def _followup_text() -> str:
    with _lock:
        rows = _followups()
    if not rows:
        return (
            "Koi purana client follow-up nahi. Do din se chup contact par suggestion aayega. Abhi kuch bheja nahi gaya."
        )
    lines = [f"- {item['client']}: {item['days']} din. {item['draft']}" for item in rows[:6]]
    return "Follow-up suggestions. Abhi kuch send nahi hua:\n" + "\n".join(lines)


def _briefing() -> str:
    with _lock:
        items = list(_inbox)
    business = [item for item in items if item.get("priority") in {"business", "urgent", "sensitive"}]
    pending = [item for item in items if item.get("status") == "pending"]
    spam = [item for item in items if item.get("priority") == "spam"]
    lines = [
        f"Aaj desk par {len(items)} messages hain.",
        f"Business {len(business)}. Pending approval {len(pending)}. Spam {len(spam)}.",
    ]
    lines.extend(f"- {item['sender']}: {item['body'][:80]}" for item in pending[:5])
    if not pending:
        lines.append("Koi pending reply nahi.")
    return "\n".join(lines)


def _pending_emails() -> str:
    with _lock:
        items = [item for item in _inbox if item.get("channel") == "gmail" and item.get("status") == "pending"]
    if not items:
        return "Koi pending email nahi."
    lines = [f"{item['sender']}: {item['body'][:80]}" for item in items[:6]]
    return "Pending emails:\n" + "\n".join(lines)


def _contact_list() -> str:
    with _lock:
        names = [contact["name"] for contact in _contacts if contact.get("role") == "business"]
    if not names:
        return "Approved contact list khali hai."
    return "Approved contacts: " + ", ".join(names)


def _named_reply(asked: str) -> str | None:
    if " ko " not in asked or ("reply" not in asked and "jawab" not in asked):
        return None
    name = asked.split(" ko ", 1)[0].replace("jarvis", "").replace("please", "").strip()
    if not name or len(name) > 40:
        return None
    with _lock:
        matches = [item for item in _inbox if name in item.get("sender", "").lower()]
    if not matches:
        return f"{name.title()} ka koi message desk par nahi hai. Main andaza laga kar jawab nahi likhunga."
    item = matches[0]
    if not item.get("draft"):
        return f"{item['sender']} approved list par nahi. Unhe reply nahi likha jayega."
    return f"{item['sender']} ke liye draft, abhi bheja nahi:\n{item['draft']}"


def _remember(item: dict) -> None:
    _audit.appendleft(
        {
            "company_id": int(item.get("company_id") or 0),
            "sender": item.get("sender", ""),
            "channel": item.get("channel", ""),
            "body": (item.get("body") or "")[:160],
            "draft": (item.get("draft") or "")[:200],
            "time": datetime.now().isoformat(),
        }
    )


@app.post("/message")
async def receive_message(data: Message, request: Request):
    text = data.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Message is empty.")
    cid, account = _scope_company_account(request)
    if cid == 0:
        ctrl = _apply_control_order(text)
        if ctrl:
            _record(text, ctrl, "local")
            return {"received": text, "reply": ctrl, "source": "local"}
    elif is_admin_or_manager((account or {}).get("role_name")):
        asked = _normalize(text)
        if any(p in asked for p in ("emergency stop", "stop all replies", "sab band", "sab reply band")):
            set_company_emergency_stop(request, cid, True)
            return {"received": text, "reply": "Emergency stop on for your organization.", "source": "local"}
        if any(p in asked for p in ("resume replies", "emergency off", "replies chalu", "stop hatao")):
            set_company_emergency_stop(request, cid, False)
            return {"received": text, "reply": "Emergency stop off for your organization.", "source": "local"}
    org_name = str((account or {}).get("company_name") or "").strip()
    guard = check_crm_guardrail(text, organization_name=org_name, style=detect_voice_style(text, "auto"))
    if guard is not None:
        return {
            "received": text,
            "reply": guard["reply"],
            "source": "guardrail",
            "guardrail_blocked": True,
        }
    voice_norm = normalize_hinglish_voice_command(text)
    effective_text = voice_norm["normalized_query"] if voice_norm.get("rewritten") else text
    if cid > 0 and account and account.get("auth_mode") == "crm":
        enforce_wesal_run_quota(account, action="command_desk_message", metadata={"channel": "desk"})
    bearer_token = extract_bearer_token(request)
    crm_copilot_ans = await try_answer_crm_copilot_query(effective_text, bearer_token)
    if crm_copilot_ans is not None:
        global _handled
        with _lock:
            _handled += 1
        return {
            "received": text,
            "normalized_query": voice_norm["normalized_query"],
            "voice_intent": voice_norm["matched_intent"],
            "reply": crm_copilot_ans["reply"],
            "source": crm_copilot_ans["source"],
            "auth_expired": bool(crm_copilot_ans.get("auth_expired")),
            "citations": crm_copilot_ans.get("citations", []),
            "payload": crm_copilot_ans.get("payload", {}),
            "turn": crm_copilot_ans.get("turn"),
        }
    crm_ans = await try_answer_crm_read_query(effective_text, bearer_token)
    if crm_ans is not None:
        _record(text, crm_ans["reply"], crm_ans["source"])
        return {
            "received": text,
            "normalized_query": voice_norm["normalized_query"],
            "voice_intent": voice_norm["matched_intent"],
            "reply": crm_ans["reply"],
            "source": crm_ans["source"],
            "citations": crm_ans.get("citations", []),
        }
    order = _apply_order(text)
    if order:
        _record(text, order, "local")
        return {"received": text, "reply": order, "source": "local"}
    reply, source = _reply(text, organization_name=org_name)
    _record(text, reply, source)
    return {
        "received": text,
        "normalized_query": voice_norm["normalized_query"],
        "voice_intent": voice_norm["matched_intent"],
        "reply": reply,
        "source": source,
    }


@app.post("/api/control")
def update_control(body: ControlIn, request: Request):
    cid, _ = _require_crm_manager_if_scoped(request)
    if cid > 0:
        set_company_emergency_stop(request, cid, bool(body.emergency_stop))
        return {
            "reply_mode": body.reply_mode if body.reply_mode in REPLY_MODES else _settings["reply_mode"],
            "emergency_stop": bool(body.emergency_stop),
        }
    _set_control(reply_mode=body.reply_mode, emergency_stop=body.emergency_stop)
    with _lock:
        return {
            "reply_mode": _settings["reply_mode"],
            "emergency_stop": _settings["emergency_stop"],
        }


ADMIN_PAGES = {
    "inbox",
    "followups",
    "appointments",
    "pitch",
    "videos",
    "cases",
    "approval",
    "monitoring",
    "exceptions",
    "channels",
    "rules",
    "brain",
    "security",
    "health",
    "people",
    "leads",
    "work",
    "desk",
    "guide",
    "profile",
    "reports",
    "stop",
}

LEGACY_PAGE_REDIRECTS = {
    "devices": "/admin/channels",
    "gmail": "/admin/inbox",
    "whatsapp": "/admin/inbox",
    "alerts": "/admin/inbox",
}


def _public_base_url(request: Request) -> str:
    cfg = get_settings()
    env_url = str(cfg.wesal_public_url or "").strip().rstrip("/")
    if env_url:
        return env_url
    fwd_host = str(request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
    trusted = {h.strip().lower() for h in (cfg.trusted_hosts or "").split(",") if h.strip()}
    if fwd_host and fwd_host.split(":", 1)[0].lower() in trusted:
        fwd_proto = str(request.headers.get("x-forwarded-proto") or "https").split(",")[0].strip().lower()
        proto = "https" if fwd_proto == "https" else "http"
        return f"{proto}://{fwd_host}".rstrip("/")
    return str(request.base_url).rstrip("/")


def _admin_html(page: str) -> HTMLResponse:
    cfg = get_settings()
    env_payload = {
        "crmBaseUrl": str(cfg.crm_base_url or "").rstrip("/") + "/",
        "wesalPublicUrl": str(cfg.wesal_public_url or "").rstrip("/"),
    }
    env_script = f"<script>window.WESAL_ENV = {json.dumps(env_payload)};</script>"
    layout = LAYOUT_PATH.read_text(encoding="utf-8")
    fragment = (PAGES_DIR / page / "page.html").read_text(encoding="utf-8")
    rendered = layout.replace("<!--ENV-->", env_script).replace("<!--PAGE-->", fragment)
    return HTMLResponse(rendered)


@app.get("/admin")
def admin_panel():
    return _admin_html("home")


@app.get("/admin/{page}")
def admin_section(page: str):
    if page.lower() in {"register", "signup", "create-account"}:
        raise HTTPException(
            status_code=403,
            detail="Account creation is disabled. Wesal.ai can only be accessed via your Wesal CRM account.",
        )
    if page in LEGACY_PAGE_REDIRECTS:
        return RedirectResponse(LEGACY_PAGE_REDIRECTS[page], status_code=307)
    if page not in ADMIN_PAGES:
        raise HTTPException(status_code=404, detail="Page not found.")
    return _admin_html(page)


app.mount("/assets", StaticFiles(directory=BASE / "static"), name="assets")


@app.get("/login-art.jpg")
def login_art():
    return FileResponse(LOGIN_ART)


@app.get("/admin.")
def admin_panel_with_dot():
    return RedirectResponse("/admin")


@app.get("/api/admin/overview")
def admin_overview(request: Request):
    cid, _ = _scope_company_account(request)
    estop = is_emergency_stop_active(request, cid)
    return _overview(company_id=cid, emergency_stop=estop)


def _map_copilot_turn_to_log_entry(turn: dict, seq_num: int) -> dict:
    payload = turn.get("payload") if isinstance(turn.get("payload"), dict) else {}
    raw_reply = str(payload.get("answer") or payload.get("message") or "").strip()
    clean_reply = re.sub(r"<[^>]+>", "", raw_reply).strip() or "Response ready."
    blocks = payload.get("response_blocks") if isinstance(payload.get("response_blocks"), list) else []
    card_types = [str(b.get("renderer_type")) for b in blocks if isinstance(b, dict) and b.get("renderer_type")]
    if not card_types and payload.get("renderer_type"):
        card_types = [str(payload["renderer_type"])]
    is_err = bool(payload.get("auth_expired") or payload.get("success") is False)
    return {
        "id": seq_num,
        "turn_id": turn.get("turn_id", ""),
        "text": str(turn.get("query") or ""),
        "reply": clean_reply,
        "source": "crm_copilot_error" if is_err else "crm_copilot",
        "card_types": card_types,
        "confirm_status": str(turn.get("confirm_status") or ""),
        "time": str(turn.get("created_at") or ""),
    }


def _classify_log_source(source: str) -> str:
    s = str(source or "").lower()
    if "error" in s:
        return "errors"
    if s in {"crm_copilot", "crm_api"}:
        return "crm"
    return "local"


@app.get("/api/admin/activity-log")
def get_paginated_activity_log(
    request: Request,
    page: int = 1,
    page_size: int = 10,
    source: str = "all",
    q: str = "",
):
    safe_size = max(1, min(int(page_size or 10), 50))
    bearer_token = extract_bearer_token(request)
    account = get_session_account(bearer_token) if bearer_token else None

    entries: list[dict] = []
    if account and account.get("auth_mode") == "crm" and account.get("company_id") and account.get("crm_user_id"):
        turns = copilot_store.list_turns(
            company_id=int(account["company_id"]),
            crm_user_id=int(account["crm_user_id"]),
            limit=100,
        )
        # Order newest-first for Activity Log while numbering cleanly
        total_turns = len(turns)
        for idx, turn in enumerate(reversed(turns)):
            entries.append(_map_copilot_turn_to_log_entry(turn, total_turns - idx))
    else:
        with _lock:
            for item in _log:
                entries.append(
                    {
                        "id": item.get("id", 0),
                        "text": str(item.get("text") or ""),
                        "reply": str(item.get("reply") or ""),
                        "source": str(item.get("source") or "local"),
                        "card_types": [],
                        "confirm_status": "",
                        "time": str(item.get("time") or ""),
                    }
                )

    counts = {"all": len(entries), "crm": 0, "local": 0, "errors": 0}
    for row in entries:
        bucket = _classify_log_source(row["source"])
        counts[bucket] += 1

    src_filter = (source or "all").strip().lower()
    filtered = [row for row in entries if src_filter == "all" or _classify_log_source(row["source"]) == src_filter]

    query = (q or "").strip().lower()
    if query:
        filtered = [
            row
            for row in filtered
            if query in row["text"].lower()
            or query in row["reply"].lower()
            or any(query in ct.lower() for ct in row.get("card_types", []))
        ]

    total = len(filtered)
    total_pages = max(1, (total + safe_size - 1) // safe_size)
    current_page = max(1, min(int(page or 1), total_pages))
    start = (current_page - 1) * safe_size
    page_items = filtered[start : start + safe_size]

    return {
        "items": page_items,
        "total": total,
        "page": current_page,
        "page_size": safe_size,
        "total_pages": total_pages,
        "counts": counts,
    }


@app.put("/api/admin/settings")
def update_settings(body: SettingsIn, request: Request):
    cid, _ = _require_crm_manager_if_scoped(request)
    name = body.name.strip()
    model = body.model.strip()
    prompt = body.system_prompt.strip()
    if not name or not model or not prompt:
        raise HTTPException(status_code=400, detail="Name, model, and system prompt are required.")
    if cid > 0:
        return {"name": name, "model": model, "system_prompt": prompt, "company_id": cid}
    with _lock:
        _settings.update({"name": name, "model": model, "system_prompt": prompt})
        _save_state()
        saved = dict(_settings)
    return saved


@app.delete("/api/admin/log")
def clear_log(request: Request):
    bearer_token = extract_bearer_token(request)
    account = get_session_account(bearer_token) if bearer_token else None
    if account and account.get("auth_mode") == "crm" and account.get("company_id") and account.get("crm_user_id"):
        deleted = copilot_store.clear_turns(
            company_id=int(account["company_id"]),
            crm_user_id=int(account["crm_user_id"]),
        )
        return {"cleared": True, "deleted": deleted}
    with _lock:
        _log.clear()
        _save_state()
    return {"cleared": True}


@app.delete("/api/admin/audit")
def clear_audit(request: Request):
    cid, _ = _require_crm_manager_if_scoped(request)
    with _lock:
        kept = deque((a for a in _audit if int(a.get("company_id") or 0) != cid), maxlen=50)
        _audit.clear()
        _audit.extend(kept)
        _save_state()
    return {"cleared": True}


def _upsert_contact_for_company(body: ContactIn, cid: int) -> dict:
    global _next_contact_id
    channel = _clean_channel(body.channel)
    role = _clean_role(body.role)
    name = body.name.strip()
    handle = body.handle.strip()
    auto_reply = bool(body.auto_reply) and role == "business"
    vip = bool(body.vip) and role == "business"
    reply_until = None
    if body.reply_days is not None:
        if body.reply_days > 0 and role == "business":
            auto_reply = True
            reply_until = (datetime.now() + timedelta(days=body.reply_days)).isoformat(timespec="seconds")
        else:
            auto_reply = False
            reply_until = None
    with _lock:
        for contact in _contacts:
            if (
                int(contact.get("company_id") or 0) == cid
                and contact["channel"] == channel
                and contact["handle"].lower() == handle.lower()
            ):
                contact["name"] = name
                contact["role"] = role
                contact["auto_reply"] = auto_reply
                contact["vip"] = vip
                if body.reply_days is not None:
                    contact["reply_until"] = reply_until
                _save_state()
                return dict(contact)
        contact = {
            "id": _next_contact_id,
            "company_id": cid,
            "name": name,
            "handle": handle,
            "channel": channel,
            "role": role,
            "auto_reply": auto_reply,
            "vip": vip,
            "reply_until": reply_until,
        }
        _next_contact_id += 1
        _contacts.append(contact)
        _save_state()
        return dict(contact)


@app.post("/api/contacts")
def add_contact(body: ContactIn, request: Request):
    cid = _scope_company_account(request)[0]
    return _upsert_contact_for_company(body, cid)


@app.delete("/api/contacts/{contact_id}")
def delete_contact(contact_id: int, request: Request):
    cid, _ = _scope_company_account(request)
    with _lock:
        kept = [
            contact
            for contact in _contacts
            if not (contact["id"] == contact_id and int(contact.get("company_id") or 0) == cid)
        ]
        if len(kept) == len(_contacts):
            raise HTTPException(status_code=404, detail="Contact not found.")
        _contacts[:] = kept
        _save_state()
    return {"deleted": True}


@app.post("/api/inbox")
async def ingest_message(body: InboxIn, request: Request):
    global _next_inbox_id
    cid, crm_token = _session_crm_ctx(request)
    _, _, user_name, org_name = _session_user_ctx(request)
    channel = _clean_channel(body.channel)
    sender = body.sender.strip()
    handle = body.handle.strip() or sender
    text = body.body.strip()
    contact = _find_contact(sender, handle, channel, company_id=cid)

    ref_res: dict[str, Any] = {"is_referral": False}
    if (
        cid > 0
        and channel in {"whatsapp", "gmail", "email"}
        and (not contact or contact.get("role") not in {"operational", "blocked"})
    ):
        ref_cfg = await _ensure_company_referral_settings(cid, organization_name=org_name, crm_token=crm_token)
        ref_res = await process_referral_message(
            company_id=cid,
            crm_token=crm_token,
            channel=channel,
            sender_name=sender,
            sender_handle=handle,
            subject="",
            body=text,
            sender_user=user_name or "Sales Team",
            organization_name=org_name or "Our Company",
            referral_settings=ref_cfg,
            emergency_stop=is_emergency_stop_active(request, cid),
            create_lead_fn=create_crm_lead_from_email,
        )

    draft, source = ("", "local")
    if not ref_res.get("is_referral") and contact and contact["role"] == "business":
        draft, source = _draft_reply(sender, text, channel)

    meeting_sug: dict[str, Any] | None = None
    if (
        cid > 0
        and not ref_res.get("is_referral")
        and (not contact or contact.get("role") not in {"operational", "blocked"})
    ):
        is_phone_handle = bool(re.match(r"^[\d\s+\-().]{7,}$", handle))
        meeting_sug = await prepare_inbox_meeting_suggestion(
            company_id=cid,
            organization_name=org_name or "Our Company",
            base_url=_public_base_url(request),
            sender_name=sender,
            sender_email="" if is_phone_handle else handle,
            sender_phone=handle if is_phone_handle else "",
            subject="",
            body=text,
            client=CrmApiClient(crm_token=crm_token, company_id=cid) if crm_token else None,
        )

    with _lock:
        existing = _duplicate(channel, handle, text, company_id=cid)
        if existing:
            return existing
        item = {
            "id": _next_inbox_id,
            "company_id": cid,
            "channel": channel,
            "sender": sender,
            "handle": handle,
            "body": text,
            "priority": _priority(text, contact),
            "time": datetime.now().isoformat(),
        }
        if meeting_sug and meeting_sug.get("wants_meeting"):
            item["meeting_suggestion"] = meeting_sug
            item["category"] = "appointment"
        _next_inbox_id += 1
        if ref_res.get("is_referral"):
            apply_referral_result_to_inbox_item(
                item,
                ref_res,
                organization_name=org_name or "Our Company",
                from_spam=False,
            )
            hit = (ref_res.get("referral_meta") or {}).get("partner_increment")
            if isinstance(hit, dict):
                _increment_referral_partner_stats_unlocked(cid, [hit])
            if item.get("status") == "replied":
                _record_unlocked(
                    f"[referral-{channel}] Auto-thanked {sender} & logged {len(ref_res.get('created_leads') or [])} referral lead(s)",
                    str(item.get("draft") or ""),
                    "referral_auto_thank_you",
                )
        else:
            _decide(item, contact, draft, source)
            if item["status"] == "replied":
                _record_unlocked(
                    f"[{channel}] {sender}: {text}",
                    item["draft"],
                    item["draft_source"],
                )
                _remember(item)
        _inbox.appendleft(item)
        _save_state()
        result = dict(item)
        result["speak"] = _speak_for(item, contact)
        result["send_reply"] = item.get("draft") or "" if _phone_can_send(item, contact) else ""
    if cid > 0 and channel == "whatsapp":
        mark_followup_replied_by_phone(cid, handle, text)
    return result


class EmailSyncIn(BaseModel):
    limit: int = Field(default=15, ge=1, le=25)
    trigger: str = Field(default="manual", max_length=24)


class EmailAutomationIn(BaseModel):
    enabled: bool = True
    auto_create_leads: bool = True
    interval_seconds: int = Field(default=120, ge=30, le=3600)


class InboxCreateLeadIn(BaseModel):
    name: str | None = Field(default=None, max_length=100)
    company: str | None = Field(default=None, max_length=120)
    mobile: str | None = Field(default=None, max_length=20)
    email: str | None = Field(default=None, max_length=120)
    city: str | None = Field(default=None, max_length=100)
    lead_value: str | None = Field(default=None, max_length=40)
    requirement: str | None = Field(default=None, max_length=1500)


class InboxBookAppointmentIn(BaseModel):
    title: str = Field(default="1-2-1 Business Discussion", min_length=1, max_length=160)
    attendee_name: str = Field(default="", max_length=120)
    attendee_company: str = Field(default="", max_length=120)
    attendee_email: str = Field(default="", max_length=160)
    attendee_phone: str = Field(default="", max_length=40)
    attendee_timezone: str = Field(default="Asia/Kolkata", max_length=64)
    meeting_type: str = Field(default="1-2-1", max_length=32)
    start_utc: str = Field(..., min_length=10, max_length=64)
    duration_minutes: int = Field(default=30, ge=15, le=240)
    note: str = Field(default="", max_length=800)
    auto_send_confirmation: bool = True


_EMAIL_SYNC_ACTIVE_COMPANIES: set[int] = set()
_EMAIL_SYNC_LIVE_STATUS: dict[int, dict[str, Any]] = {}


def _get_email_live_status(company_id: int) -> dict[str, Any]:
    cid = int(company_id or 0)
    cur = _EMAIL_SYNC_LIVE_STATUS.get(cid)
    if isinstance(cur, dict):
        return dict(cur)
    pref = _get_email_auto_pref(cid)
    last_summary = str(pref.get("last_summary") or "").strip()
    return {
        "stage": "complete" if last_summary else "idle",
        "percent": 100 if last_summary else 0,
        "label": "Gmail Ready" if not last_summary else "Inbox Up to Date",
        "detail": last_summary or "Waiting for next 24x7 Gmail check or manual sync.",
        "active": cid in _EMAIL_SYNC_ACTIVE_COMPANIES,
        "trigger": "background" if pref.get("enabled", True) else "manual",
        "account_email": "",
        "connected": True,
        "reconnect_required": False,
        "connect_url": "",
        "fetched_count": 0,
        "synced_count": 0,
        "skipped_count": 0,
        "drafted_count": 0,
        "leads_created_count": 0,
        "total_candidates": 0,
        "processed_count": 0,
        "last_synced_at": str(pref.get("last_synced_at") or ""),
        "updated_at": str(pref.get("last_synced_at") or ""),
    }


def _set_email_live_status(company_id: int, updates: dict[str, Any]) -> dict[str, Any]:
    cid = int(company_id or 0)
    base = _get_email_live_status(cid)
    merged = {**base, **updates, "updated_at": datetime.now().isoformat()}
    _EMAIL_SYNC_LIVE_STATUS[cid] = merged
    return dict(merged)


def _email_prefs_map() -> dict[str, dict[str, Any]]:
    prefs = getattr(app.state, "email_automation_prefs", None)
    if not isinstance(prefs, dict):
        prefs = {}
        app.state.email_automation_prefs = prefs
    return prefs


def _get_email_auto_pref(company_id: int) -> dict[str, Any]:
    prefs = _email_prefs_map()
    key = str(int(company_id or 0))
    entry = prefs.get(key) if isinstance(prefs.get(key), dict) else prefs.get(int(company_id or 0))
    defaults = {
        "enabled": True,
        "auto_create_leads": True,
        "interval_seconds": 120,
        "last_synced_at": "",
        "last_summary": "",
        "last_polled_ts": 0.0,
        "backoff_until_ts": 0.0,
    }
    if isinstance(entry, dict):
        return {**defaults, **entry}
    return defaults


def _save_email_auto_pref(company_id: int, updates: dict[str, Any], *, persist: bool = False) -> dict[str, Any]:
    prefs = _email_prefs_map()
    key = str(int(company_id or 0))
    merged = {**_get_email_auto_pref(company_id), **updates}
    prefs[key] = merged
    if persist:
        with _lock:
            _save_state()
    return dict(merged)


@app.get("/api/inbox/email-automation")
def get_email_automation_status(request: Request) -> dict[str, Any]:
    cid, crm_token = _session_crm_ctx(request)
    pref = _get_email_auto_pref(cid)
    return {
        "status": "ok",
        "crm_linked": bool(crm_token),
        "background_worker": True,
        "sync_live": _get_email_live_status(cid),
        **pref,
    }


@app.post("/api/inbox/email-automation")
def save_email_automation_status(body: EmailAutomationIn, request: Request) -> dict[str, Any]:
    cid, crm_token = _session_crm_ctx(request)
    saved = _save_email_auto_pref(
        cid,
        {
            "enabled": bool(body.enabled),
            "auto_create_leads": bool(body.auto_create_leads),
            "interval_seconds": int(body.interval_seconds),
            "backoff_until_ts": 0.0,
        },
        persist=True,
    )
    return {
        "status": "ok",
        "crm_linked": bool(crm_token),
        "background_worker": True,
        "sync_live": _get_email_live_status(cid),
        **saved,
    }


async def _execute_company_email_sync(
    *,
    company_id: int,
    crm_token: str | None,
    sender_user: str,
    organization_name: str,
    limit: int = 15,
    emergency_stop: bool = False,
    trigger: str = "auto",
    base_url: str = "",
    on_progress: Callable[[dict[str, Any]], Any] | None = None,
) -> dict[str, Any]:
    """Thread-safe, idempotent email sync + AI lead qualification/creation + pre-drafting for one company."""
    global _next_inbox_id
    cid = int(company_id or 0)
    if cid in _EMAIL_SYNC_ACTIVE_COMPANIES:
        pref_now = _get_email_auto_pref(cid)
        live_now = _get_email_live_status(cid)
        return {
            "status": "ok",
            "connected": True,
            "reconnect_required": False,
            "connect_url": "",
            "account_email": str(live_now.get("account_email") or ""),
            "fetched_count": 0,
            "synced_count": 0,
            "skipped_count": 0,
            "drafted_count": 0,
            "leads_created_count": 0,
            "error": "",
            "automation": pref_now,
            "live_status": live_now,
            "items": [],
        }

    _EMAIL_SYNC_ACTIVE_COMPANIES.add(cid)

    async def _push_stage(payload: dict[str, Any]) -> None:
        live = _set_email_live_status(cid, {"trigger": trigger, **payload})
        if on_progress is not None:
            try:
                res = on_progress(live)
                if inspect.isawaitable(res):
                    await res
            except Exception as exc:
                _APP_LOG.debug("Email sync stream callback skipped: %s", exc)

    try:
        pref = _get_email_auto_pref(cid)
        auto_create_leads = bool(pref.get("auto_create_leads", True))
        await _push_stage(
            {
                "stage": "connecting",
                "percent": 10,
                "label": "Starting Email Sync",
                "detail": "Preparing CRM mailbox sync & checking existing Inbox items...",
                "active": True,
                "fetched_count": 0,
                "synced_count": 0,
                "skipped_count": 0,
                "drafted_count": 0,
                "leads_created_count": 0,
                "total_candidates": 0,
                "processed_count": 0,
            }
        )

        with _lock:
            scoped_inbox = _scoped_rows(_inbox, cid)
            existing_keys: set[str] = set()
            for it in scoped_inbox:
                ext_id = str(it.get("external_message_id") or "").strip().lower()
                if ext_id:
                    existing_keys.add(ext_id)
                h_low = str(it.get("handle") or "").strip().lower()
                s_low = str(it.get("subject") or "").strip().lower()
                b_low = str(it.get("body") or "").strip()[:60].lower()
                if h_low and b_low:
                    existing_keys.add(f"{h_low}|{s_low[:60]}|{b_low}")
            contacts_by_handle = {
                str(c.get("handle") or "").strip().lower(): dict(c)
                for c in _scoped_rows(_contacts, cid)
                if c.get("channel") in {"gmail", "email"} and c.get("handle")
            }

        sync_cfg = await _ensure_company_referral_settings(
            cid,
            organization_name=organization_name,
            crm_token=crm_token,
        )
        sync_res = await fetch_and_prepare_synced_emails(
            company_id=cid,
            crm_token=crm_token,
            sender_user=sender_user or "Sales Team",
            organization_name=organization_name or "Our Company",
            existing_keys=existing_keys,
            contacts_by_handle=contacts_by_handle,
            limit=limit,
            auto_create_leads=auto_create_leads,
            emergency_stop=emergency_stop,
            referral_settings=sync_cfg,
            base_url=base_url,
            on_progress=_push_stage,
        )

        added_items: list[dict[str, Any]] = []
        if sync_res.get("ok") and sync_res.get("prepared_items"):
            with _lock:
                live_ext_ids = {
                    str(x.get("external_message_id") or "").strip().lower()
                    for x in _scoped_rows(_inbox, cid)
                    if x.get("external_message_id")
                }
                for new_item in reversed(sync_res["prepared_items"]):
                    ext_id = str(new_item.get("external_message_id") or "").strip().lower()
                    if ext_id and ext_id in live_ext_ids:
                        continue
                    new_item["id"] = _next_inbox_id
                    _next_inbox_id += 1
                    _inbox.appendleft(new_item)
                    if ext_id:
                        live_ext_ids.add(ext_id)
                    added_items.append(_with_explain(dict(new_item), contacts_list=_contacts, company_id=cid))
                if sync_res.get("partner_hits"):
                    _increment_referral_partner_stats_unlocked(cid, sync_res.get("partner_hits") or [])
                if added_items:
                    leads_n = int(sync_res.get("leads_created_count") or 0)
                    refs_n = int(sync_res.get("referrals_count") or 0)
                    ty_n = int(sync_res.get("thank_you_auto_sent_count") or 0)
                    bk_n = int(sync_res.get("bookings_synced_count") or 0)
                    lead_note = f" Auto-created {leads_n} CRM lead(s)." if leads_n > 0 else ""
                    ref_note = f" Detected {refs_n} referral(s), auto-thanked {ty_n}." if refs_n > 0 else ""
                    bk_note = f" Synced {bk_n} 1-2-1 booking(s) to Calendar tracker." if bk_n > 0 else ""
                    _record_unlocked(
                        f"[gmail-sync] Synced {len(added_items)} incoming email(s)",
                        f"AI reply drafts prepared for {sync_res.get('drafted_count', 0)} email(s).{lead_note}{ref_note}{bk_note}",
                        "ai",
                    )
                _save_state()

        now_ts = time.time()
        synced_at_iso = datetime.now().isoformat()
        needs_backoff = (not sync_res.get("connected")) or bool(sync_res.get("reconnect_required"))
        summary_txt = str(sync_res.get("error") or "")
        if not summary_txt:
            if added_items:
                leads_cnt = int(sync_res.get("leads_created_count") or 0)
                spam_cnt = int(sync_res.get("spam_rescued_count") or 0)
                refs_cnt = int(sync_res.get("referrals_count") or 0)
                ty_cnt = int(sync_res.get("thank_you_auto_sent_count") or 0)
                bk_cnt = int(sync_res.get("bookings_synced_count") or 0)
                lead_part = f" · {leads_cnt} CRM lead(s) auto-created" if leads_cnt > 0 else ""
                ref_part = f" · {refs_cnt} referral(s)" if refs_cnt > 0 else ""
                ty_part = f" · {ty_cnt} auto-thanked" if ty_cnt > 0 else ""
                bk_part = f" · {bk_cnt} booking(s) synced" if bk_cnt > 0 else ""
                spam_part = f" · {spam_cnt} rescued from Spam" if spam_cnt > 0 else ""
                summary_txt = (
                    f"Added {len(added_items)} email(s) · {sync_res.get('drafted_count', 0)} drafted"
                    f"{lead_part}{bk_part}{ref_part}{ty_part}{spam_part}"
                )
            else:
                summary_txt = "Inbox & Spam up to date (no new customer emails)"

        cur_pref = _save_email_auto_pref(
            cid,
            {
                "last_synced_at": synced_at_iso,
                "last_polled_ts": now_ts,
                "backoff_until_ts": now_ts + 300.0 if needs_backoff else 0.0,
                "last_summary": summary_txt,
            },
            persist=bool(added_items),
        )

        final_stage = (
            "warning" if (not sync_res.get("ok") or needs_backoff or bool(sync_res.get("error"))) else "complete"
        )
        if final_stage == "warning":
            final_label = (
                "Gmail Permission Needed"
                if sync_res.get("reconnect_required")
                else ("Email Not Connected" if not sync_res.get("connected") else "Gmail Sync Notice")
            )
        elif added_items:
            final_label = f"Synced {len(added_items)} New Email(s)"
        else:
            final_label = "Inbox & Spam Up to Date"

        live_final = _set_email_live_status(
            cid,
            {
                "stage": final_stage,
                "percent": 100,
                "label": final_label,
                "detail": summary_txt,
                "active": False,
                "trigger": trigger,
                "connected": bool(sync_res.get("connected")),
                "reconnect_required": bool(sync_res.get("reconnect_required")),
                "connect_url": str(sync_res.get("connect_url") or ""),
                "account_email": str(sync_res.get("account_email") or ""),
                "fetched_count": int(sync_res.get("fetched_count") or 0),
                "synced_count": len(added_items),
                "skipped_count": int(sync_res.get("skipped_count") or 0),
                "drafted_count": int(sync_res.get("drafted_count") or 0),
                "leads_created_count": int(sync_res.get("leads_created_count") or 0),
                "spam_rescued_count": int(sync_res.get("spam_rescued_count") or 0),
                "referrals_count": int(sync_res.get("referrals_count") or 0),
                "thank_you_auto_sent_count": int(sync_res.get("thank_you_auto_sent_count") or 0),
                "bookings_synced_count": int(sync_res.get("bookings_synced_count") or 0),
                "last_synced_at": synced_at_iso,
            },
        )
        if on_progress is not None:
            try:
                res = on_progress(live_final)
                if inspect.isawaitable(res):
                    await res
            except Exception as exc:
                _APP_LOG.debug("Final email progress emit skipped: %s", exc)

        return {
            "status": "ok" if sync_res.get("ok") else "warning",
            "connected": bool(sync_res.get("connected")),
            "reconnect_required": bool(sync_res.get("reconnect_required")),
            "connect_url": str(sync_res.get("connect_url") or ""),
            "account_email": str(sync_res.get("account_email") or ""),
            "fetched_count": int(sync_res.get("fetched_count") or 0),
            "synced_count": len(added_items),
            "skipped_count": int(sync_res.get("skipped_count") or 0),
            "drafted_count": int(sync_res.get("drafted_count") or 0),
            "leads_created_count": int(sync_res.get("leads_created_count") or 0),
            "spam_rescued_count": int(sync_res.get("spam_rescued_count") or 0),
            "referrals_count": int(sync_res.get("referrals_count") or 0),
            "thank_you_auto_sent_count": int(sync_res.get("thank_you_auto_sent_count") or 0),
            "bookings_synced_count": int(sync_res.get("bookings_synced_count") or 0),
            "error": str(sync_res.get("error") or ""),
            "automation": cur_pref,
            "live_status": live_final,
            "items": added_items,
        }
    finally:
        _EMAIL_SYNC_ACTIVE_COMPANIES.discard(cid)


@app.post("/api/inbox/sync-email")
async def sync_email_inbox(request: Request, body: EmailSyncIn | None = None) -> dict[str, Any]:
    """Fetch unread Gmail/IMAP emails from CRM, qualify leads with AI, auto-create genuine leads, and pre-draft 1-tap replies."""
    cid, crm_token = _session_crm_ctx(request)
    _, _, user_name, company_name = _session_user_ctx(request)
    limit = int(body.limit) if body else 15
    trigger = (body.trigger if body and body.trigger else "manual").strip() or "manual"
    emergency_stop = is_emergency_stop_active(request, cid)
    return await _execute_company_email_sync(
        company_id=cid,
        crm_token=crm_token,
        sender_user=user_name or "Sales Team",
        organization_name=company_name or "Our Company",
        limit=limit,
        emergency_stop=emergency_stop,
        trigger=trigger,
        base_url=_public_base_url(request),
    )


@app.post("/api/inbox/sync-email/stream")
async def sync_email_inbox_stream(request: Request, body: EmailSyncIn | None = None) -> StreamingResponse:
    """Stream real-time Gmail sync stages (connect -> fetch -> filter -> AI leads -> AI drafts) via SSE."""
    cid, crm_token = _session_crm_ctx(request)
    _, _, user_name, company_name = _session_user_ctx(request)
    limit = int(body.limit) if body else 15
    trigger = (body.trigger if body and body.trigger else "manual").strip() or "manual"
    emergency_stop = is_emergency_stop_active(request, cid)
    req_base = _public_base_url(request)

    async def event_stream():
        queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

        async def _push(status_obj: dict[str, Any]) -> None:
            await queue.put({"type": "progress", "status": status_obj})

        async def _runner() -> None:
            try:
                res = await _execute_company_email_sync(
                    company_id=cid,
                    crm_token=crm_token,
                    sender_user=user_name or "Sales Team",
                    organization_name=company_name or "Our Company",
                    limit=limit,
                    emergency_stop=emergency_stop,
                    trigger=trigger,
                    base_url=req_base,
                    on_progress=_push,
                )
                await queue.put({"type": "done", "result": res})
            except Exception as exc:
                await queue.put({"type": "error", "error": str(exc)})
            finally:
                await queue.put(None)

        task = asyncio.create_task(_runner())
        try:
            while True:
                ev = await queue.get()
                if ev is None:
                    break
                yield f"data: {json.dumps(ev, default=str)}\n\n"
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/inbox/{item_id}/create-lead")
async def create_crm_lead_from_inbox_item(
    item_id: int,
    request: Request,
    body: InboxCreateLeadIn | None = None,
) -> dict[str, Any]:
    """Create a CRM Lead from an AI Inbox customer enquiry (using AI-extracted details or user overrides)."""
    cid, crm_token = _session_crm_ctx(request)
    has_bearer = bool(extract_bearer_token(request))
    if not crm_token or cid <= 0:
        raise HTTPException(status_code=403, detail="Sign in via CRM workspace to create CRM leads.")
    if is_emergency_stop_active(request, cid):
        raise HTTPException(
            status_code=403,
            detail="Emergency stop is active. Turn off Emergency Stop before creating CRM leads.",
        )

    with _lock:
        item = _inbox_item(item_id, company_id=cid, strict_bearer=has_bearer)
        if item is None:
            raise HTTPException(status_code=404, detail="Message not found.")
        snap = dict(item)

    existing_id = snap.get("crm_identity") if isinstance(snap.get("crm_identity"), dict) else {}
    if existing_id.get("source") == "crm_lead" and existing_id.get("lead_id"):
        return {"status": "ok", "already_linked": True, "item": snap}

    ai_meta = snap.get("ai_lead_analysis") if isinstance(snap.get("ai_lead_analysis"), dict) else {}
    ai_ext = ai_meta.get("extracted") if isinstance(ai_meta.get("extracted"), dict) else {}
    merged_ext = {
        "name": (body.name if body and body.name is not None else ai_ext.get("name") or snap.get("sender") or ""),
        "company": (body.company if body and body.company is not None else ai_ext.get("company") or ""),
        "mobile": (body.mobile if body and body.mobile is not None else ai_ext.get("mobile") or ""),
        "email": (body.email if body and body.email is not None else ai_ext.get("email") or snap.get("handle") or ""),
        "city": (body.city if body and body.city is not None else ai_ext.get("city") or ""),
        "lead_value": (body.lead_value if body and body.lead_value is not None else ai_ext.get("lead_value") or ""),
        "requirement": (
            body.requirement
            if body and body.requirement is not None
            else ai_ext.get("requirement") or snap.get("body") or ""
        ),
    }

    res = await create_crm_lead_from_email(
        company_id=cid,
        crm_token=crm_token,
        sender_name=str(snap.get("sender") or "Customer"),
        sender_email=str(snap.get("handle") or ""),
        subject=str(snap.get("subject") or ""),
        body=str(snap.get("body") or ""),
        extracted=merged_ext,
        source_label="AI Inbox",
        auto_created=False,
    )
    if not res.get("ok"):
        raise HTTPException(status_code=422, detail=str(res.get("error") or "Could not create CRM lead."))

    new_identity = res["crm_identity"]
    with _lock:
        live = _inbox_item(item_id, company_id=cid, strict_bearer=has_bearer)
        if live is None:
            raise HTTPException(status_code=404, detail="Message not found.")
        live["crm_identity"] = new_identity
        live["lead_status"] = "new"
        if live.get("status") != "skipped":
            live["decision"] = "reply"
            if live.get("status") == "held":
                live["status"] = "pending"
        ai_info = live.get("ai_lead_analysis") if isinstance(live.get("ai_lead_analysis"), dict) else {}
        ai_info["lead_id"] = new_identity.get("lead_id")
        ai_info["lead_code"] = new_identity.get("lead_code")
        live["ai_lead_analysis"] = ai_info
        _record_unlocked(
            f"[inbox-lead] Created CRM Lead {new_identity.get('lead_code')} for {new_identity.get('name')}",
            f"Linked to AI Inbox message #{item_id}.",
            "crm",
        )
        _save_state()
        updated = _with_explain(dict(live), contacts_list=_contacts, company_id=cid)
    return {"status": "ok", "already_linked": False, "item": updated}


@app.post("/api/inbox/{item_id}/book-appointment")
async def book_appointment_from_inbox_item(
    item_id: int,
    body: InboxBookAppointmentIn,
    request: Request,
) -> dict[str, Any]:
    """Book a 1-2-1 appointment (with auto CRM lead link, GCal Meet & confirmation) right from an AI Inbox message."""
    cid, crm_token = _session_crm_ctx(request)
    has_bearer = bool(extract_bearer_token(request))
    if cid <= 0:
        raise HTTPException(status_code=403, detail="Sign in via CRM workspace to book appointments.")
    emergency_stop = is_emergency_stop_active(request, cid)
    with _lock:
        item = _inbox_item(item_id, company_id=cid, strict_bearer=has_bearer)
        if item is None:
            raise HTTPException(status_code=404, detail="Message not found.")
        snap = dict(item)

    crm_id = snap.get("crm_identity") if isinstance(snap.get("crm_identity"), dict) else {}
    ai_ext = (
        ((snap.get("ai_lead_analysis") or {}).get("extracted") or {})
        if isinstance(snap.get("ai_lead_analysis"), dict)
        else {}
    )
    handle = str(snap.get("handle") or "").strip()
    is_email = "@" in handle
    att_name = (
        body.attendee_name or str(crm_id.get("name") or ai_ext.get("name") or snap.get("sender") or "Guest")
    ).strip()
    att_company = (body.attendee_company or str(crm_id.get("company") or ai_ext.get("company") or "")).strip()
    att_email = (
        body.attendee_email or str(crm_id.get("email") or ai_ext.get("email") or (handle if is_email else ""))
    ).strip()
    att_phone = (
        body.attendee_phone or str(crm_id.get("phone") or ai_ext.get("mobile") or ("" if is_email else handle))
    ).strip()

    client = CrmApiClient(crm_token=crm_token, company_id=cid) if crm_token else None
    try:
        appt = await create_or_update_appointment(
            company_id=cid,
            payload={
                "source": "ai_inbox",
                "meeting_type": body.meeting_type or "1-2-1",
                "title": body.title.strip(),
                "attendee_name": att_name,
                "attendee_company": att_company,
                "attendee_email": att_email,
                "attendee_phone": att_phone,
                "attendee_timezone": body.attendee_timezone or "Asia/Kolkata",
                "start_utc": body.start_utc,
                "duration_minutes": body.duration_minutes,
                "lead_id": crm_id.get("lead_id"),
                "lead_code": crm_id.get("lead_code") or "",
                "note": (body.note or f"Booked directly from AI Inbox #{item_id}").strip(),
            },
            client=client,
            prevent_overlap=True,
            auto_send_confirmation=bool(body.auto_send_confirmation and crm_token),
            emergency_stop=emergency_stop,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    with _lock:
        live = _inbox_item(item_id, company_id=cid, strict_bearer=has_bearer)
        if live is None:
            raise HTTPException(status_code=404, detail="Message not found.")
        cur_sug = dict(live.get("meeting_suggestion") or {})
        cur_sug.update(
            {
                "wants_meeting": True,
                "meeting_type": appt.get("meeting_type") or body.meeting_type or "1-2-1",
                "suggested_title": appt.get("title") or body.title,
                "booked": True,
                "booked_appointment_id": appt.get("appointment_id") or "",
                "booked_ref": appt.get("booking_ref") or "",
                "booked_meeting_url": appt.get("meeting_url") or "",
                "booked_display_time": appt.get("host_display_time") or "",
            }
        )
        live["meeting_suggestion"] = cur_sug
        live["category"] = "appointment"
        if appt.get("lead_id") and not (live.get("crm_identity") or {}).get("lead_id"):
            live["crm_identity"] = {
                **(live.get("crm_identity") or {}),
                "matched": True,
                "source": "crm_lead",
                "lead_id": appt.get("lead_id"),
                "lead_code": appt.get("lead_code") or f"LD-{int(appt['lead_id']):04d}",
                "badge": f"CRM {appt.get('lead_code') or ('LD-' + str(appt['lead_id']))}",
            }
        _record_unlocked(
            f"[inbox-booking] Booked {appt.get('booking_ref')} ({appt.get('host_display_time')}) for {att_name}",
            appt.get("meeting_url") or "Confirmed in Appointments Tracker.",
            "appointment",
        )
        _save_state()
        updated = _with_explain(dict(live), contacts_list=_contacts, company_id=cid)
    return {"status": "ok", "appointment": appt, "item": updated}


def _referral_settings_map() -> dict[str, dict[str, Any]]:
    store_map = getattr(app.state, "referral_settings_by_company", None)
    if not isinstance(store_map, dict):
        store_map = {}
        app.state.referral_settings_by_company = store_map
    return store_map


def _get_company_referral_settings(company_id: int) -> dict[str, Any]:
    key = str(int(company_id or 0))
    raw = _referral_settings_map().get(key)
    return normalize_referral_settings(raw)


async def _ensure_company_referral_settings(
    company_id: int,
    *,
    organization_name: str = "",
    crm_token: str | None = None,
    force_detect: bool = False,
) -> dict[str, Any]:
    """Auto-infer & persist organization's industry + target deals profile once if not manually overridden."""
    cid = int(company_id or 0)
    key = str(cid)
    existing_raw = _referral_settings_map().get(key)
    existing_norm = normalize_referral_settings(existing_raw)

    if not force_detect:
        if isinstance(existing_raw, dict) and (
            existing_raw.get("manual_override") or existing_raw.get("auto_configured")
        ):
            return existing_norm
        if cid <= 0 and isinstance(existing_raw, dict):
            return existing_norm

    with _lock:
        scoped_inbox = _scoped_rows(_inbox, cid)
    inferred = await infer_company_referral_profile(
        company_id=cid,
        organization_name=organization_name,
        crm_token=crm_token,
        inbox_rows=scoped_inbox,
    )
    merged = normalize_referral_settings(
        {
            **(existing_raw if isinstance(existing_raw, dict) else existing_norm),
            **inferred,
            "manual_override": False,
        },
        preserve_stats_from=existing_norm,
    )
    with _lock:
        _referral_settings_map()[key] = merged
        _save_state()
    return merged


def _increment_referral_partner_stats_unlocked(company_id: int, hits: list[dict[str, Any]]) -> None:
    if not hits:
        return
    key = str(int(company_id or 0))
    cfg = _get_company_referral_settings(company_id)
    partners = cfg.get("partner_emails") or []
    changed = False
    now_iso = datetime.now().isoformat()
    for hit in hits:
        em = str(hit.get("email") or "").strip().lower()
        if not em:
            continue
        for p in partners:
            if str(p.get("email") or "").strip().lower() == em:
                p["referrals_count"] = int(p.get("referrals_count") or 0) + 1
                p["leads_created_count"] = int(p.get("leads_created_count") or 0) + int(hit.get("leads_delta") or 0)
                p["last_referral_at"] = now_iso
                changed = True
                break
    if changed:
        _referral_settings_map()[key] = cfg


class ReferralPartnerIn(BaseModel):
    email: str = Field(min_length=3, max_length=120)
    name: str = Field(default="", max_length=80)
    group_tag: str = Field(default="Partner Referral", max_length=50)
    referrals_count: int = 0
    leads_created_count: int = 0
    last_referral_at: str = ""


class ReferralSettingsIn(BaseModel):
    enabled: bool = True
    scan_all_emails: bool = True
    auto_create_referral_leads: bool = True
    auto_send_thank_you: bool = True
    auto_draft_client_outreach: bool = True
    industry_key: str = Field(default="software_it", max_length=40)
    industry_label: str = Field(default="", max_length=100)
    target_deal_types: list[str] = Field(default_factory=list)
    work_description: str = Field(default="", max_length=800)
    partner_emails: list[ReferralPartnerIn] = Field(default_factory=list)


class ReferralLeadOverrideIn(BaseModel):
    prospect_index: int = Field(default=0, ge=0, le=10)
    name: str | None = Field(default=None, max_length=100)
    company: str | None = Field(default=None, max_length=120)
    mobile: str | None = Field(default=None, max_length=20)
    email: str | None = Field(default=None, max_length=120)
    city: str | None = Field(default=None, max_length=100)
    lead_value: str | None = Field(default=None, max_length=40)
    requirement: str | None = Field(default=None, max_length=1500)


class ReferralOutreachIn(BaseModel):
    prospect_index: int = Field(default=0, ge=0, le=10)
    channel: str = Field(default="email", max_length=20)
    recipient: str | None = Field(default=None, max_length=120)
    subject: str | None = Field(default=None, max_length=250)
    body: str | None = Field(default=None, max_length=2500)


@app.get("/api/inbox/referral-settings")
async def get_referral_settings_endpoint(request: Request) -> dict[str, Any]:
    cid, crm_token = _session_crm_ctx(request)
    _, _, _, org_name = _session_user_ctx(request)
    cfg = await _ensure_company_referral_settings(cid, organization_name=org_name, crm_token=crm_token)
    return {
        "status": "ok",
        "crm_linked": bool(crm_token),
        "settings": cfg,
        "presets": INDUSTRY_PRESETS,
    }


@app.post("/api/inbox/referral-settings/auto-detect")
async def autodetect_referral_settings_endpoint(request: Request) -> dict[str, Any]:
    cid, crm_token = _require_crm_manager_if_scoped(request)
    del crm_token
    _, crm_tok, _, org_name = _session_user_ctx(request)
    cfg = await _ensure_company_referral_settings(
        cid,
        organization_name=org_name,
        crm_token=crm_tok,
        force_detect=True,
    )
    return {
        "status": "ok",
        "settings": cfg,
        "presets": INDUSTRY_PRESETS,
    }


@app.post("/api/inbox/referral-settings")
def save_referral_settings_endpoint(body: ReferralSettingsIn, request: Request) -> dict[str, Any]:
    cid, account = _require_crm_manager_if_scoped(request)
    del account
    existing = _get_company_referral_settings(cid)
    raw_in = body.model_dump()
    raw_in["manual_override"] = True
    raw_in["auto_configured"] = bool(existing.get("auto_configured", False))
    raw_in["inferred_source"] = str(existing.get("inferred_source") or "")
    raw_in["inferred_summary"] = str(existing.get("inferred_summary") or "")
    cleaned = normalize_referral_settings(raw_in, preserve_stats_from=existing)
    with _lock:
        _referral_settings_map()[str(int(cid or 0))] = cleaned
        _record_unlocked(
            f"[referral-settings] Updated Referral profile ({cleaned['industry_label']})",
            f"Saved {len(cleaned['partner_emails'])} partner email(s); Scan All={cleaned['scan_all_emails']}; Auto Thank-You={cleaned['auto_send_thank_you']}.",
            "crm",
        )
        _save_state()
    return {"status": "ok", "settings": cleaned, "presets": INDUSTRY_PRESETS}


@app.post("/api/inbox/{item_id}/create-referral-lead")
async def create_referral_lead_endpoint(
    item_id: int,
    request: Request,
    body: ReferralLeadOverrideIn | None = None,
) -> dict[str, Any]:
    """Create a CRM Lead for a specific referred prospect inside an AI Inbox referral item."""
    cid, crm_token = _session_crm_ctx(request)
    has_bearer = bool(extract_bearer_token(request))
    if not crm_token or cid <= 0:
        raise HTTPException(status_code=403, detail="Sign in via CRM workspace to create referral CRM leads.")
    if is_emergency_stop_active(request, cid):
        raise HTTPException(
            status_code=403,
            detail="Emergency stop is active. Turn off Emergency Stop before creating CRM leads.",
        )

    with _lock:
        item = _inbox_item(item_id, company_id=cid, strict_bearer=has_bearer)
        if item is None:
            raise HTTPException(status_code=404, detail="Message not found.")
        snap = dict(item)

    ref_meta = snap.get("referral_meta") if isinstance(snap.get("referral_meta"), dict) else {}
    prospects = list(ref_meta.get("referred_prospects") or [])
    p_idx = int(body.prospect_index) if body else 0
    prospect = dict(prospects[p_idx]) if 0 <= p_idx < len(prospects) else {}
    if prospect.get("lead_id") and prospect.get("lead_code"):
        return {"status": "ok", "already_linked": True, "item": snap}

    referrer = ref_meta.get("referrer") if isinstance(ref_meta.get("referrer"), dict) else {}
    ref_name = str(referrer.get("name") or snap.get("sender") or "Referral Partner")
    ref_group = str(referrer.get("group_tag") or "Partner Referral")

    merged = {
        "name": (body.name if body and body.name is not None else prospect.get("name") or "Referred Client"),
        "company": (body.company if body and body.company is not None else prospect.get("company") or ""),
        "mobile": (body.mobile if body and body.mobile is not None else prospect.get("mobile") or ""),
        "email": (body.email if body and body.email is not None else prospect.get("email") or ""),
        "city": (body.city if body and body.city is not None else prospect.get("city") or ""),
        "lead_value": (body.lead_value if body and body.lead_value is not None else prospect.get("lead_value") or ""),
        "requirement": (
            f"Referred by {ref_name} ({snap.get('handle')}, {ref_group}). "
            + (
                body.requirement
                if body and body.requirement is not None
                else str(prospect.get("requirement") or snap.get("body") or "")
            )
        ),
    }

    res = await create_crm_lead_from_email(
        company_id=cid,
        crm_token=crm_token,
        sender_name=str(merged["name"]),
        sender_email=str(merged["email"]),
        subject=str(snap.get("subject") or ""),
        body=str(merged["requirement"]),
        extracted=merged,
        source_label=ref_group[:100] or "Partner Referral",
        auto_created=False,
    )
    if not res.get("ok"):
        raise HTTPException(status_code=422, detail=str(res.get("error") or "Could not create referral CRM lead."))

    new_id = res["crm_identity"]
    with _lock:
        live = _inbox_item(item_id, company_id=cid, strict_bearer=has_bearer)
        if live is None:
            raise HTTPException(status_code=404, detail="Message not found.")
        live_meta = live.setdefault("referral_meta", {})
        live_prospects = list(live_meta.get("referred_prospects") or [])
        if 0 <= p_idx < len(live_prospects):
            live_prospects[p_idx].update(
                {
                    "name": merged["name"],
                    "company": merged["company"],
                    "mobile": merged["mobile"],
                    "email": merged["email"],
                    "lead_id": new_id.get("lead_id"),
                    "lead_code": new_id.get("lead_code"),
                }
            )
            live_meta["referred_prospects"] = live_prospects
        created_list = list(live_meta.get("created_leads") or [])
        created_list.append(new_id)
        live_meta["created_leads"] = created_list
        outreach_list = list(live_meta.get("outreach_drafts") or [])
        if 0 <= p_idx < len(outreach_list):
            outreach_list[p_idx].update(
                {
                    "lead_id": new_id.get("lead_id"),
                    "lead_code": new_id.get("lead_code"),
                    "email": merged["email"],
                    "mobile": merged["mobile"],
                    "name": merged["name"],
                }
            )
            live_meta["outreach_drafts"] = outreach_list
        live["lead_status"] = "new"
        if live.get("referral_status") != "thank_you_sent":
            live["referral_status"] = "leads_created"
            live_meta["referral_status"] = "leads_created"
        if isinstance(live.get("crm_identity"), dict) and not live["crm_identity"].get("lead_code"):
            live["crm_identity"]["lead_id"] = new_id.get("lead_id")
            live["crm_identity"]["lead_code"] = new_id.get("lead_code")
            live["crm_identity"]["badge"] = f"Referral · {ref_group} · {new_id.get('lead_code')}"
        _record_unlocked(
            f"[referral-lead] Created CRM Lead {new_id.get('lead_code')} for {merged['name']} (via {ref_name})",
            f"Linked to AI Inbox referral #{item_id}.",
            "crm",
        )
        _save_state()
        updated = _with_explain(dict(live), contacts_list=_contacts, company_id=cid)
    return {"status": "ok", "already_linked": False, "item": updated}


def _record_referral_outreach_delivery_unlocked(
    *,
    item_id: int,
    company_id: int,
    has_bearer: bool,
    prospect_index: int,
    outreach: dict[str, Any],
    recipient: str,
    subject: str,
    msg_body: str,
    deliv: dict[str, Any],
    req_channel: str,
    user_name: str,
    org_name: str,
) -> dict[str, Any] | None:
    live = _inbox_item(item_id, company_id=company_id, strict_bearer=has_bearer)
    if live is None:
        return None
    now_iso = datetime.now().isoformat()
    live_meta = live.setdefault("referral_meta", {})
    live_outreach = list(live_meta.get("outreach_drafts") or [])
    crm_ch = str(deliv.get("crm_channel") or req_channel or "email")
    entry = {
        "prospect_index": prospect_index,
        "name": str(outreach.get("name") or "Referred Client"),
        "email": recipient if "@" in recipient else str(outreach.get("email") or ""),
        "mobile": recipient if "@" not in recipient else str(outreach.get("mobile") or ""),
        "lead_id": outreach.get("lead_id"),
        "lead_code": outreach.get("lead_code") or "",
        "subject": subject,
        "draft": msg_body,
        "sent": True,
        "sent_at": now_iso,
        "sent_channel": crm_ch,
        "sent_by": user_name or "Sales Team",
        "from_account": str(deliv.get("from_account") or ""),
        "provider_message_id": str(deliv.get("provider_message_id") or ""),
    }
    if 0 <= prospect_index < len(live_outreach):
        live_outreach[prospect_index] = {**live_outreach[prospect_index], **entry}
    else:
        live_outreach.append(entry)
    live_meta["outreach_drafts"] = live_outreach
    _append_sent_history_unlocked(
        live,
        body_text=f"[Client Intro to {entry['name']} · {recipient}]\n{msg_body}",
        crm_channel=crm_ch,
        sent_by=user_name or "Sales Team",
        organization=org_name,
        from_account=str(deliv.get("from_account") or ""),
        provider_message_id=str(deliv.get("provider_message_id") or ""),
        source="referral_outreach",
    )
    _record_unlocked(
        f"[referral-outreach] Sent {crm_ch} intro to {entry['name']} ({recipient})",
        msg_body,
        "referral_outreach",
    )
    _save_state()
    c_snap = _scoped_rows(_contacts, int(live.get("company_id") or company_id or 0))
    return _with_explain(dict(live), contacts_list=c_snap, company_id=company_id)


@app.post("/api/inbox/{item_id}/send-referral-outreach")
async def send_referral_outreach_endpoint(
    item_id: int,
    body: ReferralOutreachIn,
    request: Request,
) -> dict[str, Any]:
    """Send 1-tap intro Email or WhatsApp message to a referred client and preserve delivery history."""
    cid, crm_token = _session_crm_ctx(request)
    _, _, user_name, org_name = _session_user_ctx(request)
    has_bearer = bool(extract_bearer_token(request))
    if not crm_token or cid <= 0:
        raise HTTPException(status_code=403, detail="Sign in via CRM workspace to contact referred clients.")
    if is_emergency_stop_active(request, cid):
        raise HTTPException(status_code=409, detail="Emergency stop is active. Turn off Emergency Stop before sending.")

    with _lock:
        item = _inbox_item(item_id, company_id=cid, strict_bearer=has_bearer)
        if item is None:
            raise HTTPException(status_code=404, detail="Message not found.")
        snap = dict(item)

    ref_meta = snap.get("referral_meta") if isinstance(snap.get("referral_meta"), dict) else {}
    outreach_list = list(ref_meta.get("outreach_drafts") or [])
    p_idx = int(body.prospect_index)
    outreach = dict(outreach_list[p_idx]) if 0 <= p_idx < len(outreach_list) else {}

    ch = (body.channel or "email").strip().lower()
    if ch not in {"email", "gmail", "whatsapp"}:
        ch = "email"
    recipient = (
        body.recipient.strip()
        if body.recipient
        else (
            str(outreach.get("email") or "").strip()
            if ch in {"email", "gmail"}
            else str(outreach.get("mobile") or "").strip()
        )
    )
    msg_body = (body.body.strip() if body.body else str(outreach.get("draft") or "")).strip()
    subj = (
        body.subject.strip()
        if body.subject
        else str(outreach.get("subject") or f"Connecting with you — {org_name or 'Introduction'}")
    )
    if not recipient or not msg_body:
        raise HTTPException(status_code=422, detail="Referred client recipient contact and message body are required.")

    deliv = await send_referral_reply_via_crm(
        crm_token=crm_token,
        company_id=cid,
        channel="email" if ch in {"email", "gmail"} else "whatsapp",
        recipient_handle=recipient,
        recipient_name=str(outreach.get("name") or "Referred Client"),
        subject=subj,
        body_text=msg_body,
        lead_id=outreach.get("lead_id"),
        case_id=f"referral_outreach_{item_id}_{p_idx}",
        idempotency_key=f"wesal_ref_out_{item_id}_{p_idx}_{int(time.time() // 2)}",
    )
    if not deliv.get("ok"):
        raise HTTPException(status_code=502, detail=str(deliv.get("error") or "Could not deliver client intro."))

    with _lock:
        updated = _record_referral_outreach_delivery_unlocked(
            item_id=item_id,
            company_id=cid,
            has_bearer=has_bearer,
            prospect_index=p_idx,
            outreach=outreach,
            recipient=recipient,
            subject=subj,
            msg_body=msg_body,
            deliv=deliv,
            req_channel=ch,
            user_name=user_name or "Sales Team",
            org_name=org_name or "",
        )
        if updated is None:
            raise HTTPException(status_code=404, detail="Message not found.")
    return {"status": "ok", "delivery": deliv, "item": updated}


@app.post("/api/inbox/{item_id}/send-referral-outreach-stream")
async def send_referral_outreach_stream_endpoint(
    item_id: int,
    body: ReferralOutreachIn,
    request: Request,
):
    """Stream real-time CRM channel verification & dispatch progress for referred client Email/WhatsApp outreach."""
    cid, crm_token = _session_crm_ctx(request)
    _, _, user_name, org_name = _session_user_ctx(request)
    has_bearer = bool(extract_bearer_token(request))
    with _lock:
        item = _inbox_item(item_id, company_id=cid, strict_bearer=has_bearer)
        if item is None:
            raise HTTPException(status_code=404, detail="Message not found.")
        contacts_snap = _scoped_rows(_contacts, int(item.get("company_id") or cid or 0))
        snapshot = _with_explain(dict(item), contacts_list=contacts_snap, company_id=cid)
        emergency_stop = is_emergency_stop_active(request, cid)

    ref_meta = snapshot.get("referral_meta") if isinstance(snapshot.get("referral_meta"), dict) else {}
    outreach_list = list(ref_meta.get("outreach_drafts") or [])
    p_idx = int(body.prospect_index)
    outreach = dict(outreach_list[p_idx]) if 0 <= p_idx < len(outreach_list) else {}

    ch = (body.channel or outreach.get("preferred_channel") or "email").strip().lower()
    if ch not in {"email", "gmail", "whatsapp"}:
        ch = "email"
    recipient = (
        body.recipient.strip()
        if body.recipient
        else (
            str(outreach.get("email") or "").strip()
            if ch in {"email", "gmail"}
            else str(outreach.get("mobile") or "").strip()
        )
    )
    msg_body = (body.body.strip() if body.body else str(outreach.get("draft") or "")).strip()
    subj = (
        body.subject.strip()
        if body.subject
        else str(outreach.get("subject") or f"Connecting with you — {org_name or 'Introduction'}")
    )

    if msg_body and len(msg_body) <= 2000:
        with _lock:
            live = _inbox_item(item_id, company_id=cid, strict_bearer=has_bearer)
            if live is not None:
                live_meta = live.setdefault("referral_meta", {})
                live_outreach = list(live_meta.get("outreach_drafts") or [])
                if 0 <= p_idx < len(live_outreach):
                    live_outreach[p_idx] = {**live_outreach[p_idx], "draft": msg_body, "subject": subj}
                    live_meta["outreach_drafts"] = live_outreach
                    _save_state()

    def _on_delivered(delivery_info: dict) -> dict:
        with _lock:
            updated = _record_referral_outreach_delivery_unlocked(
                item_id=item_id,
                company_id=cid,
                has_bearer=has_bearer,
                prospect_index=p_idx,
                outreach=outreach,
                recipient=recipient,
                subject=subj,
                msg_body=str(delivery_info.get("draft") or msg_body),
                deliv=delivery_info,
                req_channel=ch,
                user_name=user_name or "Sales Team",
                org_name=org_name or "",
            )
            return updated or snapshot

    async def event_stream():
        try:
            async for ev in stream_referral_outreach_delivery(
                item=snapshot,
                prospect_index=p_idx,
                channel=ch,
                recipient=recipient,
                recipient_name=str(outreach.get("name") or "Referred Client"),
                subject=subj,
                body_text=msg_body,
                lead_id=outreach.get("lead_id"),
                emergency_stop=emergency_stop,
                crm_token=crm_token,
                on_success=_on_delivered,
            ):
                yield f"data: {json.dumps(ev)}\n\n"
        except Exception as exc:
            err_ev = build_delivery_error(
                error_code="unexpected_stream_error",
                title="Message Delivery Interrupted",
                message="An unexpected error interrupted sending. Your draft is safe; please retry.",
                detail=str(exc),
                channel="whatsapp" if ch == "whatsapp" else "gmail",
                retryable=True,
                step="dispatch",
                progress=80,
            )
            yield f"data: {json.dumps(err_ev)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _is_company_stopped_bg(company_id: int) -> bool:
    cid = int(company_id or 0)
    per_company = getattr(app.state, "company_emergency_stops", None)
    if cid > 0 and isinstance(per_company, dict) and cid in per_company:
        return bool(per_company[cid])
    return bool(getattr(app.state, "emergency_stop", False))


async def run_background_email_poll_cycle(*, force: bool = False) -> dict[str, Any]:
    """24x7 organization-scoped background worker: polls active CRM sessions for unread Gmail/IMAP emails."""
    now_dt = datetime.now(UTC)
    now_ts = time.time()
    sessions = list(store.workspace_sessions.find({"auth_mode": "crm", "revoked_at": None}))
    latest_by_company: dict[int, dict[str, Any]] = {}
    for sess in sessions:
        cid = int(sess.get("company_id") or 0)
        crm_tok = str(sess.get("crm_token") or "").strip()
        if cid <= 0 or not crm_tok:
            continue
        exp = sess.get("expires_at")
        if isinstance(exp, datetime):
            exp_cmp = exp if exp.tzinfo is not None else exp.replace(tzinfo=UTC)
            if exp_cmp <= now_dt:
                continue
        prev = latest_by_company.get(cid)
        cur_created = sess.get("created_at")
        prev_created = prev.get("created_at") if prev else None
        if prev is None or (cur_created and prev_created and str(cur_created) >= str(prev_created)):
            latest_by_company[cid] = sess

    checked_companies = 0
    synced_total = 0
    leads_total = 0
    for cid, sess in latest_by_company.items():
        conn = connection_repo.get_by_company(cid)
        if conn and conn.get("connection_status") == "paused":
            continue
        if _is_company_stopped_bg(cid):
            continue
        pref = _get_email_auto_pref(cid)
        if not pref.get("enabled", True):
            continue
        if not force:
            interval = max(60, int(pref.get("interval_seconds") or 120))
            last_ts = float(pref.get("last_polled_ts") or 0.0)
            backoff_ts = float(pref.get("backoff_until_ts") or 0.0)
            if now_ts < backoff_ts or (now_ts - last_ts) < interval:
                continue

        checked_companies += 1
        try:
            res = await _execute_company_email_sync(
                company_id=cid,
                crm_token=str(sess.get("crm_token") or ""),
                sender_user=str(sess.get("name") or "Sales Team"),
                organization_name=str(sess.get("company_name") or "Our Company"),
                limit=15,
                emergency_stop=False,
                trigger="background",
            )
            synced_total += int(res.get("synced_count") or 0)
            leads_total += int(res.get("leads_created_count") or 0)
        except Exception as exc:
            _APP_LOG.debug("Background email poll failed for company %s: %s", cid, exc)

    return {
        "checked_companies": checked_companies,
        "synced_count": synced_total,
        "leads_created_count": leads_total,
    }


async def run_background_reminder_poll_cycle() -> dict[str, Any]:
    """24x7 organization-scoped background worker: sends scheduled AI WhatsApp + Email meeting reminders."""
    now_dt = datetime.now(UTC)
    sessions = list(store.workspace_sessions.find({"auth_mode": "crm", "revoked_at": None}))
    latest_by_company: dict[int, dict[str, Any]] = {}
    for sess in sessions:
        cid = int(sess.get("company_id") or 0)
        crm_tok = str(sess.get("crm_token") or "").strip()
        if cid <= 0 or not crm_tok:
            continue
        exp = sess.get("expires_at")
        if isinstance(exp, datetime):
            exp_cmp = exp if exp.tzinfo is not None else exp.replace(tzinfo=UTC)
            if exp_cmp <= now_dt:
                continue
        prev = latest_by_company.get(cid)
        cur_created = sess.get("created_at")
        prev_created = prev.get("created_at") if prev else None
        if prev is None or (cur_created and prev_created and str(cur_created) >= str(prev_created)):
            latest_by_company[cid] = sess

    checked_companies = 0
    sent_total = 0
    for cid, sess in latest_by_company.items():
        conn = connection_repo.get_by_company(cid)
        if conn and conn.get("connection_status") == "paused":
            continue
        if _is_company_stopped_bg(cid):
            continue
        checked_companies += 1

        def _bg_log(title_str: str, body_str: str, kind_str: str) -> None:
            with _lock:
                _record_unlocked(title_str, body_str, kind_str)
                _save_state()

        try:
            res = await run_appointment_reminder_sweep_for_company(
                company_id=cid,
                crm_token=str(sess.get("crm_token") or ""),
                organization_name=str(sess.get("company_name") or "Our Team"),
                sender_name=str(sess.get("name") or sess.get("company_name") or "Team"),
                emergency_stop=False,
                log_fn=_bg_log,
            )
            sent_total += int(res.get("sent") or 0)
        except Exception as exc:
            _APP_LOG.debug("Background reminder sweep failed for company %s: %s", cid, exc)

    return {"checked_companies": checked_companies, "reminders_sent": sent_total}


_BG_EMAIL_TASK: asyncio.Task[Any] | None = None
_BG_REMINDER_TASK: asyncio.Task[Any] | None = None
_WORKER_LOCK_ID = f"{os.getpid()}_{secrets.token_hex(4)}"


async def _background_email_polling_loop() -> None:
    await asyncio.sleep(5)
    while True:
        try:
            if store.try_acquire_scheduler_lock("bg_email_poller", _WORKER_LOCK_ID, ttl_seconds=35):
                await run_background_email_poll_cycle()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            _APP_LOG.debug("Background email poll iteration error: %s", exc)
        await asyncio.sleep(30)


async def _background_reminder_polling_loop() -> None:
    await asyncio.sleep(8)
    while True:
        try:
            if store.try_acquire_scheduler_lock("bg_reminder_cron", _WORKER_LOCK_ID, ttl_seconds=50):
                await run_background_reminder_poll_cycle()
                from app.services.daily_video_engine import run_daily_video_morning_tick
                from app.services.referral_reporting import run_sunday_weekly_reports_tick

                await run_sunday_weekly_reports_tick(inbox_getter=_get_company_inbox_rows)
                await run_daily_video_morning_tick()
                await trigger_crm_outbox_dispatch(limit=25)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            _APP_LOG.debug("Background reminder sweep iteration error: %s", exc)
        await asyncio.sleep(45)


@asynccontextmanager
async def _email_poller_lifespan(_app: FastAPI):
    global _BG_EMAIL_TASK, _BG_REMINDER_TASK
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    if not os.getenv("PYTEST_CURRENT_TEST"):
        warnings = validate_production_config(settings)
        for warn in warnings:
            _APP_LOG.warning("Production config warning: %s", warn)
    if (
        settings.enable_background_scheduler
        and not os.getenv("PYTEST_CURRENT_TEST")
        and not os.getenv("DISABLE_BG_EMAIL_SYNC")
    ):
        if _BG_EMAIL_TASK is None or _BG_EMAIL_TASK.done():
            _BG_EMAIL_TASK = asyncio.create_task(_background_email_polling_loop())
        if _BG_REMINDER_TASK is None or _BG_REMINDER_TASK.done():
            _BG_REMINDER_TASK = asyncio.create_task(_background_reminder_polling_loop())
    try:
        yield
    finally:
        for t in (_BG_EMAIL_TASK, _BG_REMINDER_TASK):
            if t is not None and not t.done():
                t.cancel()
                try:
                    await t
                except asyncio.CancelledError:
                    pass
        _BG_EMAIL_TASK = None
        _BG_REMINDER_TASK = None


app.router.lifespan_context = _email_poller_lifespan


def _inbox_item(item_id: int, *, company_id: int = 0, strict_bearer: bool = False) -> dict | None:
    cid = int(company_id or 0)
    for item in _inbox:
        if item["id"] == item_id:
            item_cid = int(item.get("company_id") or 0)
            if item_cid > 0 and item_cid != cid:
                return None
            if strict_bearer and cid > 0 and item_cid != cid:
                return None
            return item
    return None


def _append_sent_history_unlocked(
    item: dict,
    *,
    body_text: str,
    crm_channel: str = "",
    sent_by: str = "",
    organization: str = "",
    from_account: str = "",
    provider_message_id: str = "",
    source: str = "local",
) -> dict:
    history = item.setdefault("sent_history", [])
    entry = {
        "id": f"sent_{item.get('id')}_{len(history) + 1}_{int(datetime.now().timestamp())}",
        "direction": "outbound",
        "body": body_text,
        "channel": str(item.get("channel") or crm_channel or "whatsapp"),
        "crm_channel": crm_channel or str(item.get("channel") or "whatsapp"),
        "sent_by": sent_by or "Sales Team",
        "organization": organization or "",
        "from_account": from_account or "",
        "provider_message_id": provider_message_id or "",
        "sent_at": datetime.now().isoformat(),
        "source": source or "local",
    }
    history.append(entry)
    return entry


@app.post("/api/inbox/{item_id}/send")
async def send_inbox_reply(item_id: int, request: Request):
    raw = (await request.body()).decode()
    edited = ""
    if raw.strip():
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {}
        if isinstance(payload, dict):
            edited = str(payload.get("draft") or "").strip()
    if len(edited) > 2000:
        raise HTTPException(status_code=400, detail="Reply is too long.")
    cid, _, user_name, company_name = _session_user_ctx(request)
    has_bearer = bool(extract_bearer_token(request))
    with _lock:
        item = _inbox_item(item_id, company_id=cid, strict_bearer=has_bearer)
        if item is None:
            raise HTTPException(status_code=404, detail="Message not found.")
        if is_emergency_stop_active(request, cid):
            raise HTTPException(status_code=409, detail="Emergency stop is on. No reply will be sent.")
        if item["decision"] != "reply":
            raise HTTPException(
                status_code=409,
                detail="JARVIS will not message this person. They are not on your reply list.",
            )
        if edited:
            item["draft"] = edited
            item["draft_source"] = "local"
        if not item.get("draft"):
            raise HTTPException(status_code=409, detail="Write a reply before approving.")
        item["status"] = "replied"
        item["reason"] = "Approved by you. Reply queued."
        _append_sent_history_unlocked(
            item,
            body_text=str(item["draft"]),
            crm_channel="email" if item.get("channel") == "gmail" else str(item.get("channel") or "whatsapp"),
            sent_by=user_name or "Team Member",
            organization=company_name,
            source=str(item.get("draft_source") or "local"),
        )
        _record_unlocked(
            f"[{item['channel']}] {item['sender']}: {item['body']}",
            item["draft"],
            item.get("draft_source") or "local",
        )
        _remember(item)
        _save_state()
        return dict(item)


@app.post("/api/inbox/{item_id}/send-stream")
async def send_inbox_reply_stream(item_id: int, request: Request):
    raw = (await request.body()).decode()
    edited = ""
    if raw.strip():
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {}
        if isinstance(payload, dict):
            edited = str(payload.get("draft") or "").strip()

    cid, crm_token = _session_crm_ctx(request)
    _, _, user_name, company_name = _session_user_ctx(request)
    has_bearer = bool(extract_bearer_token(request))
    with _lock:
        item = _inbox_item(item_id, company_id=cid, strict_bearer=has_bearer)
        if item is None:
            raise HTTPException(status_code=404, detail="Message not found.")
        contacts_snap = _scoped_rows(_contacts, int(item.get("company_id") or cid or 0))
        snapshot = _with_explain(dict(item), contacts_list=contacts_snap, company_id=cid)
        emergency_stop = is_emergency_stop_active(request, cid)
        draft_text = edited or str(item.get("draft") or "").strip()
        if edited and len(edited) <= 2000:
            item["draft"] = edited
            _save_state()

    def _on_delivered(delivery_info: dict) -> dict:
        crm_ch = str(delivery_info.get("crm_channel") or "whatsapp")
        ch_lbl = "WhatsApp" if crm_ch == "whatsapp" else "Gmail / Email"
        with _lock:
            live_item = _inbox_item(item_id, company_id=cid, strict_bearer=has_bearer)
            c_snap = list(_contacts)
            if live_item is not None:
                sent_body = str(delivery_info.get("draft") or live_item.get("draft") or "")
                live_item["draft"] = sent_body
                live_item["status"] = "replied"
                live_item["delivery_channel"] = crm_ch
                live_item["provider_message_id"] = str(delivery_info.get("provider_message_id") or "")
                live_item["delivered_from"] = str(delivery_info.get("from_account") or "")
                live_item["delivered_at"] = datetime.now().isoformat()
                live_item["reason"] = f"Sent via CRM {ch_lbl}."
                _append_sent_history_unlocked(
                    live_item,
                    body_text=sent_body,
                    crm_channel=crm_ch,
                    sent_by=user_name or "Team Member",
                    organization=company_name,
                    from_account=str(delivery_info.get("from_account") or ""),
                    provider_message_id=str(delivery_info.get("provider_message_id") or ""),
                    source=str(live_item.get("draft_source") or "ai"),
                )
                _record_unlocked(
                    f"[{live_item['channel']}] {live_item['sender']}: {live_item['body']}",
                    sent_body,
                    live_item.get("draft_source") or "local",
                )
                _remember(live_item)
                _save_state()
                return _with_explain(live_item, contacts_list=c_snap, company_id=cid)
            return snapshot

    async def event_stream():
        try:
            async for ev in stream_inbox_reply_delivery(
                item=snapshot,
                draft_text=draft_text,
                emergency_stop=emergency_stop,
                crm_token=crm_token,
                on_success=_on_delivered,
            ):
                yield f"data: {json.dumps(ev)}\n\n"
        except Exception as exc:
            err_ev = build_delivery_error(
                error_code="unexpected_stream_error",
                title="Message Delivery Interrupted",
                message="An unexpected error interrupted sending. Your draft is safe; please retry.",
                detail=str(exc),
                channel=str(snapshot.get("channel") or ""),
                retryable=True,
                step="dispatch",
                progress=80,
            )
            yield f"data: {json.dumps(err_ev)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/inbox/{item_id}/skip")
def skip_inbox(item_id: int, request: Request):
    cid, _ = _scope_company_account(request)
    has_bearer = bool(extract_bearer_token(request))
    with _lock:
        item = _inbox_item(item_id, company_id=cid, strict_bearer=has_bearer)
        if item is None:
            raise HTTPException(status_code=404, detail="Message not found.")
        if item["status"] == "replied":
            raise HTTPException(status_code=409, detail="This reply is already queued.")
        item["decision"] = "skip"
        item["status"] = "skipped"
        item["draft"] = ""
        item["reason"] = "Held. JARVIS will not reply."
        _save_state()
        return dict(item)


@app.post("/api/inbox/{item_id}/allow")
def allow_sender(item_id: int, body: AllowIn, request: Request):
    role = _clean_role(body.role)
    cid, _, user_name, company_name = _session_user_ctx(request)
    has_bearer = bool(extract_bearer_token(request))
    with _lock:
        item = _inbox_item(item_id, company_id=cid, strict_bearer=has_bearer)
        if item is None:
            raise HTTPException(status_code=404, detail="Message not found.")
        snapshot = dict(item)
    item_cid = int(snapshot.get("company_id") or cid or 0)
    contact = _upsert_contact_for_company(
        ContactIn(
            name=snapshot["sender"],
            handle=snapshot["handle"],
            channel=snapshot["channel"],
            role=role,
            auto_reply=body.auto_reply,
        ),
        item_cid,
    )
    draft, source = ("", "local")
    if contact["role"] == "business":
        draft, source = _draft_reply(
            snapshot["sender"],
            snapshot["body"],
            snapshot["channel"],
            sender_user=user_name,
            organization_name=company_name,
        )
    with _lock:
        item = _inbox_item(item_id, company_id=cid, strict_bearer=has_bearer)
        if item is None:
            raise HTTPException(status_code=404, detail="Message not found.")
        _decide(item, contact, draft, source)
        if item["status"] == "replied":
            _record_unlocked(
                f"[{item['channel']}] {item['sender']}: {item['body']}",
                item["draft"],
                item["draft_source"],
            )
            _remember(item)
        _save_state()
        return dict(item)


def _session_user_ctx(request: Request) -> tuple[int, str | None, str, str]:
    raw_token = extract_bearer_token(request)
    if not raw_token:
        if not get_settings().allow_standalone_auth:
            raise HTTPException(status_code=401, detail="Authentication required.")
        return 0, None, "", ""
    account = get_session_account(raw_token) or {}
    if not account and not get_settings().allow_standalone_auth:
        raise HTTPException(status_code=401, detail="Invalid or expired session.")
    cid = int(account.get("company_id") or 0)
    crm_token = get_crm_token_for_session(raw_token) if cid > 0 else None
    user_name = str(account.get("name") or "").strip()
    company_name = str(account.get("company_name") or "").strip()
    return cid, crm_token, user_name, company_name


def _session_crm_ctx(request: Request) -> tuple[int, str | None]:
    cid, crm_token, _, _ = _session_user_ctx(request)
    return cid, crm_token


def _build_conversation_timeline(
    *,
    thread: list[dict],
    crm_messages: list[dict] | None = None,
    handle_key: str = "",
) -> list[dict]:
    timeline: list[dict] = []
    seen_outbound: set[str] = set()
    for entry in thread:
        timeline.append(
            {
                "direction": "inbound",
                "id": entry.get("id"),
                "sender": entry.get("sender") or "Customer",
                "body": entry.get("body") or "",
                "time": entry.get("time") or "",
                "status": entry.get("status") or "",
                "channel": entry.get("channel") or "whatsapp",
            }
        )
        sent_list = entry.get("sent_history") if isinstance(entry.get("sent_history"), list) else []
        if not sent_list and entry.get("status") == "replied" and entry.get("draft"):
            sent_list = [
                {
                    "direction": "outbound",
                    "body": entry.get("draft") or "",
                    "sent_by": "Team Member",
                    "organization": "",
                    "crm_channel": entry.get("delivery_channel") or entry.get("channel") or "whatsapp",
                    "from_account": entry.get("delivered_from") or "",
                    "provider_message_id": entry.get("provider_message_id") or "",
                    "sent_at": entry.get("delivered_at") or entry.get("time") or "",
                }
            ]
        for s in sent_list:
            sig = str(s.get("provider_message_id") or "") or f"{s.get('body','')}|{s.get('sent_at','')}"
            if sig:
                seen_outbound.add(sig)
            timeline.append(
                {
                    "direction": "outbound",
                    "sender": s.get("sent_by") or "Team Member",
                    "organization": s.get("organization") or "",
                    "body": s.get("body") or "",
                    "time": s.get("sent_at") or "",
                    "crm_channel": s.get("crm_channel") or entry.get("channel") or "whatsapp",
                    "from_account": s.get("from_account") or "",
                    "provider_message_id": s.get("provider_message_id") or "",
                }
            )
    for cm in crm_messages or []:
        rec = str(cm.get("recipient") or "").strip().lower()
        if handle_key and rec != handle_key and handle_key not in rec:
            continue
        pid = str(cm.get("provider_message_id") or cm.get("message_id") or "")
        sig = pid or f"{cm.get('body','')}|{cm.get('created_at','')}"
        if sig in seen_outbound:
            continue
        seen_outbound.add(sig)
        timeline.append(
            {
                "direction": str(cm.get("direction") or "outbound"),
                "sender": cm.get("recipient_name") or "CRM Dispatch",
                "organization": "",
                "body": cm.get("body") or "",
                "time": cm.get("created_at") or "",
                "crm_channel": cm.get("channel") or "whatsapp",
                "provider_message_id": pid,
                "delivery_status": cm.get("delivery_status") or "",
            }
        )
    timeline.sort(key=lambda r: str(r.get("time") or ""))
    return timeline


@app.get("/api/inbox/{item_id}/context")
async def get_inbox_item_context(item_id: int, request: Request):
    cid, crm_token = _session_crm_ctx(request)
    has_bearer = bool(extract_bearer_token(request))
    with _lock:
        item = _inbox_item(item_id, company_id=cid, strict_bearer=has_bearer)
        if item is None:
            raise HTTPException(status_code=404, detail="Message not found.")
        snapshot = dict(item)
        item_cid = int(snapshot.get("company_id") or cid or 0)
        contacts_snap = _scoped_rows(_contacts, item_cid)
        handle_key = str(snapshot.get("handle") or snapshot.get("sender") or "").strip().lower()
        thread = [
            dict(entry)
            for entry in _scoped_rows(_inbox, int(snapshot.get("company_id") or 0))
            if entry.get("channel") == snapshot.get("channel")
            and str(entry.get("handle") or entry.get("sender") or "").strip().lower() == handle_key
        ]
    thread.sort(key=lambda r: str(r.get("time") or ""))
    contact = _find_contact_unlocked(
        contacts_snap,
        str(snapshot.get("sender") or ""),
        str(snapshot.get("handle") or ""),
        str(snapshot.get("channel") or ""),
        company_id=item_cid,
    )
    identity = await resolve_crm_identity(
        company_id=cid,
        crm_token=crm_token,
        sender=str(snapshot.get("sender") or ""),
        handle=str(snapshot.get("handle") or ""),
        contact=contact,
    )
    crm_msgs: list[dict] = []
    if cid > 0 and crm_token:
        try:
            m_res = await CrmApiClient(crm_token=crm_token, company_id=cid).list_messages(limit=30)
            crm_msgs = list((m_res.get("data") or {}).get("items") or [])
        except Exception:
            crm_msgs = []
    timeline = _build_conversation_timeline(thread=thread, crm_messages=crm_msgs, handle_key=handle_key)
    with _lock:
        live_item = _inbox_item(item_id, company_id=cid, strict_bearer=has_bearer)
        if live_item is not None and identity.get("source") == "crm_lead":
            live_item["crm_identity"] = identity
            _save_state()
        enriched = _with_explain(
            live_item or snapshot,
            contacts_list=contacts_snap,
            company_id=cid,
        )
        enriched["crm_identity"] = identity
    return {"status": "ok", "item": enriched, "identity": identity, "thread": thread, "timeline": timeline}


@app.post("/api/inbox/{item_id}/generate-draft")
async def generate_realtime_inbox_draft(item_id: int, body: DraftGenerateIn, request: Request):
    raw_tok = extract_bearer_token(request)
    account = get_session_account(raw_tok) if raw_tok else None
    if account and account.get("auth_mode") == "crm":
        account = require_crm_entitled_context(request, verify_live=False)
        enforce_wesal_run_quota(account, action="inbox_draft", metadata={"item_id": item_id})
    cid, crm_token = _session_crm_ctx(request)
    _, _, user_name, company_name = _session_user_ctx(request)
    has_bearer = bool(extract_bearer_token(request))
    with _lock:
        item = _inbox_item(item_id, company_id=cid, strict_bearer=has_bearer)
        if item is None:
            raise HTTPException(status_code=404, detail="Message not found.")
        snapshot = dict(item)
        item_cid = int(snapshot.get("company_id") or cid or 0)
        contacts_snap = _scoped_rows(_contacts, item_cid)
        sys_prompt = str(_settings.get("system_prompt") or "")
        model_name = str(_settings.get("model") or "gpt-4o-mini")

    contact = _find_contact_unlocked(
        contacts_snap,
        str(snapshot.get("sender") or ""),
        str(snapshot.get("handle") or ""),
        str(snapshot.get("channel") or ""),
        company_id=item_cid,
    )
    if body.allow_sender and (not contact or contact.get("role") != "business"):
        contact = _upsert_contact_for_company(
            ContactIn(
                name=str(snapshot.get("sender") or "Customer"),
                handle=str(snapshot.get("handle") or snapshot.get("sender") or ""),
                channel=str(snapshot.get("channel") or "whatsapp"),
                role="business",
                auto_reply=False,
            ),
            item_cid,
        )
        with _lock:
            contacts_snap = _scoped_rows(_contacts, item_cid)

    identity = await resolve_crm_identity(
        company_id=cid,
        crm_token=crm_token,
        sender=str(snapshot.get("sender") or ""),
        handle=str(snapshot.get("handle") or ""),
        contact=contact,
    )
    classification = classify_inbox_message(snapshot, contact)

    async def event_stream():
        init_payload = {
            "type": "identity",
            "identity": identity,
            "classification": classification,
        }
        yield f"data: {json.dumps(init_payload)}\n\n"
        final_draft = ""
        final_source = "local"
        async for ev in stream_realtime_reply_draft(
            item=snapshot,
            identity=identity,
            classification=classification,
            tone=body.tone,
            instruction=body.instruction,
            system_prompt=sys_prompt,
            model_name=model_name,
            sender_user=user_name,
            organization_name=company_name,
        ):
            if ev.get("type") == "done":
                final_draft = str(ev.get("draft") or "").strip()
                final_source = str(ev.get("source") or "local")
                break
            yield f"data: {json.dumps(ev)}\n\n"

        with _lock:
            live_item = _inbox_item(item_id, company_id=cid, strict_bearer=has_bearer)
            if live_item is not None and final_draft:
                live_item["draft"] = final_draft
                live_item["draft_source"] = final_source
                if contact and contact.get("role") == "business" and live_item.get("status") == "held":
                    live_item["decision"] = "reply"
                    live_item["status"] = "pending"
                    live_item["reason"] = "AI reply prepared with CRM context. Review and Approve before sending."
                if identity.get("source") == "crm_lead":
                    live_item["crm_identity"] = identity
                _save_state()
                saved_copy = _with_explain(live_item, contacts_list=contacts_snap, company_id=cid)
            else:
                saved_copy = _with_explain(snapshot, contacts_list=contacts_snap, company_id=cid)
        done_payload = {
            "type": "done",
            "draft": final_draft,
            "source": final_source,
            "item": saved_copy,
        }
        yield f"data: {json.dumps(done_payload)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/leads")
def list_leads(request: Request):
    cid, _ = _scope_company_account(request)
    with _lock:
        contacts_snap = _scoped_rows(_contacts, cid)
        shown = [_with_explain(item, contacts_list=contacts_snap, company_id=cid) for item in _scoped_rows(_inbox, cid)]
    return {"leads": [item for item in shown if item.get("lead_status")]}


@app.post("/api/inbox/{item_id}/lead")
def set_lead(item_id: int, body: LeadIn, request: Request):
    cid, _ = _scope_company_account(request)
    has_bearer = bool(extract_bearer_token(request))
    status = body.status.strip().lower()
    if status not in LEAD_STATUSES:
        raise HTTPException(status_code=400, detail="Lead status is not one of the six pipeline stages.")
    with _lock:
        item = _inbox_item(item_id, company_id=cid, strict_bearer=has_bearer)
        if item is None:
            raise HTTPException(status_code=404, detail="Message not found.")
        item["lead_status"] = status
        if status == "followup":
            item["followup"] = _followup_draft(item.get("sender") or "")
        _save_state()
        contacts_snap = _scoped_rows(_contacts, cid)
        return _with_explain(item, contacts_list=contacts_snap, company_id=cid)


@app.post("/api/emergency-stop")
def emergency_stop(body: StopIn, request: Request):
    cid, _ = _require_crm_manager_if_scoped(request)
    if cid > 0:
        set_company_emergency_stop(request, cid, bool(body.on))
        return {"emergency_stop": bool(body.on), "company_id": cid}
    _set_control(emergency_stop=body.on)
    return {"emergency_stop": body.on}


@app.post("/api/projects")
def add_project(body: ProjectIn, request: Request):
    cid, _ = _scope_company_account(request)
    with _lock:
        project = _stamp_work(
            {
                "client": body.client.strip(),
                "name": body.name.strip(),
                "budget": body.budget.strip(),
                "deadline": body.deadline.strip(),
                "note": body.note.strip(),
            },
            company_id=cid,
        )
        _projects.append(project)
        _save_state()
        return dict(project)


@app.delete("/api/projects/{item_id}")
def delete_project(item_id: int, request: Request):
    cid, _ = _scope_company_account(request)
    return _delete_work(_projects, item_id, company_id=cid)


@app.post("/api/tasks")
def add_task(body: TaskIn, request: Request):
    cid, _ = _scope_company_account(request)
    with _lock:
        task = _stamp_work(
            {
                "title": body.title.strip(),
                "client": body.client.strip(),
                "due": body.due.strip(),
                "done": False,
            },
            company_id=cid,
        )
        _tasks.append(task)
        _save_state()
        return dict(task)


@app.post("/api/tasks/{item_id}/done")
def finish_task(item_id: int, request: Request):
    cid, _ = _scope_company_account(request)
    with _lock:
        for task in _tasks:
            if task["id"] == item_id and int(task.get("company_id") or 0) == cid:
                task["done"] = True
                _save_state()
                return dict(task)
    raise HTTPException(status_code=404, detail="Task not found.")


@app.delete("/api/tasks/{item_id}")
def delete_task(item_id: int, request: Request):
    cid, _ = _scope_company_account(request)
    return _delete_work(_tasks, item_id, company_id=cid)


@app.post("/api/meetings")
def add_meeting(body: MeetingIn, request: Request):
    cid, _ = _scope_company_account(request)
    when = body.when.strip()
    try:
        datetime.fromisoformat(when)
    except ValueError as err:
        raise HTTPException(status_code=400, detail="Meeting time must be a real date and time.") from err
    with _lock:
        meeting = _stamp_work(
            {
                "title": body.title.strip(),
                "client": body.client.strip(),
                "when": when,
            },
            company_id=cid,
        )
        _meetings.append(meeting)
        _save_state()
        return dict(meeting)


@app.delete("/api/meetings/{item_id}")
def delete_meeting(item_id: int, request: Request):
    cid, _ = _scope_company_account(request)
    return _delete_work(_meetings, item_id, company_id=cid)


def _save_parsed_document(
    *,
    title: str,
    kind: str,
    text: str,
    company_id: int,
    filename: str = "",
) -> dict:
    clean_kind = (kind or "note").strip().lower()
    if clean_kind not in {"note", "invoice", "project", "pdf"}:
        clean_kind = "note"
    clean_text = (text or "").strip()
    found = _read_document(clean_text)
    with _lock:
        payload = {
            "title": (title or filename or "Uploaded Document").strip()[:120],
            "kind": clean_kind,
            "text": clean_text[:12000],
            "summary": found["summary"],
            "amounts": found["amounts"],
            "dates": found["dates"],
            "note": found["note"],
        }
        if filename:
            payload["filename"] = filename[:160]
        document = _stamp_work(payload, company_id=company_id)
        _documents.append(document)
        _save_state()
        return dict(document)


@app.post("/api/documents")
def add_document(body: DocumentIn, request: Request):
    cid, _ = _scope_company_account(request)
    return _save_parsed_document(
        title=body.title,
        kind=body.kind,
        text=body.text,
        company_id=cid,
    )


@app.post("/api/documents/upload")
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(""),
    kind: str = Form("invoice"),
    text: str = Form(""),
):
    cid, _ = _scope_company_account(request)
    filename = Path(file.filename or "document").name
    ext = Path(filename).suffix.lower()
    allowed_exts = {".pdf", ".txt", ".csv", ".md", ".json", ".log"}
    if ext not in allowed_exts:
        raise HTTPException(
            status_code=422,
            detail="Please upload a PDF, TXT, CSV, MD, JSON, or LOG document.",
        )
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=422, detail="Uploaded file is empty.")
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Uploaded document exceeds the 10 MB limit.")

    extracted_text = ""
    if ext == ".pdf":
        parsed_pdf = extract_from_pdf_bytes(raw)
        extracted_text = (parsed_pdf.raw_text or "").strip()
        if not extracted_text and not (text or "").strip():
            raise HTTPException(
                status_code=422,
                detail="This PDF appears to be scanned (no selectable text). Please upload a text PDF or paste key PO text below.",
            )
    else:
        extracted_text = raw.decode("utf-8", errors="replace").strip()

    extra_note = (text or "").strip()
    combined_text = "\n\n".join(part for part in (extracted_text, extra_note) if part).strip()
    if not combined_text:
        raise HTTPException(status_code=422, detail="No readable text was found inside this document.")

    clean_title = (title or "").strip() or Path(filename).stem.replace("_", " ").replace("-", " ").strip() or filename
    chosen_kind = "pdf" if ext == ".pdf" and kind == "note" else kind
    return _save_parsed_document(
        title=clean_title,
        kind=chosen_kind,
        text=combined_text,
        company_id=cid,
        filename=filename,
    )


@app.delete("/api/documents/{item_id}")
def delete_document(item_id: int, request: Request):
    cid, _ = _scope_company_account(request)
    return _delete_work(_documents, item_id, company_id=cid)


def _delete_work(bucket: list[dict], item_id: int, *, company_id: int = 0) -> dict:
    cid = int(company_id or 0)
    with _lock:
        kept = [item for item in bucket if not (item.get("id") == item_id and int(item.get("company_id") or 0) == cid)]
        if len(kept) == len(bucket):
            raise HTTPException(status_code=404, detail="Item not found.")
        bucket[:] = kept
        _save_state()
    return {"deleted": True}


def _page(title: str, body: str) -> HTMLResponse:
    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <link rel="icon" type="image/png" href="/assets/img/favicon.png">
  <style>
    body {{ margin: 0; background: #F8FAFC; color: #0F172A; font: 15px/1.6 'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
    main {{ max-width: 720px; margin: 36px auto; padding: 32px 28px; background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 16px; box-shadow: 0 12px 32px -8px rgba(0, 56, 139, 0.08); }}
    a {{ color: #0284C7; font-weight: 600; text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    h1 {{ font-size: 26px; margin: 0 0 10px; color: #00388B; }}
    h2 {{ font-size: 17px; margin: 24px 0 8px; color: #0F172A; }}
    p, li {{ color: #334155; }}
    .muted {{ color: #64748B; font-size: 13px; }}
    form {{ margin-top: 20px; display: grid; gap: 12px; max-width: 380px; }}
    input, button {{ font: inherit; border-radius: 8px; padding: 11px 14px; }}
    input {{ border: 1.5px solid #CBD5E1; background: #FFFFFF; color: #0F172A; }}
    button {{ border: 0; background: #EF4444; color: #FFFFFF; font-weight: 700; cursor: pointer; }}
  </style>
</head>
<body><main>{body}</main></body>
</html>"""
    return HTMLResponse(html)


def _wipe_account() -> None:
    global _next_id, _next_contact_id, _next_inbox_id, _handled, _settings, _account, _next_work_id
    _log.clear()
    _contacts.clear()
    _inbox.clear()
    _audit.clear()
    _projects.clear()
    _tasks.clear()
    _meetings.clear()
    _documents.clear()
    _next_work_id = 1
    _next_id = 1
    _next_contact_id = 1
    _next_inbox_id = 1
    _handled = 0
    _settings = dict(DEFAULT_SETTINGS)
    app.state.emergency_stop = False
    _account = None
    _save_state()


def _clean_email(email: str) -> str:
    value = email.strip().lower()
    domain = value.split("@")[-1] if "@" in value else ""
    if "@" not in value or "." not in domain or " " in value:
        raise HTTPException(status_code=400, detail="Email sahi nahi hai.")
    return value


def _hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000).hex()


def _public_account() -> dict:
    if _account is None:
        raise HTTPException(status_code=401, detail="Sign in required.")
    return {"email": _account["email"], "name": _account["name"]}


@app.post("/api/account/register")
def register_account(_body: AccountIn | None = None):
    raise HTTPException(
        status_code=403,
        detail=(
            "Account creation is disabled across production and local Wesal.ai access. "
            "Please sign in using your authorized Wesal CRM account."
        ),
    )


@app.get("/register", response_class=HTMLResponse)
@app.get("/signup", response_class=HTMLResponse)
@app.get("/create-account", response_class=HTMLResponse)
def blocked_signup_pages():
    raise HTTPException(
        status_code=403,
        detail="Account creation is disabled. Wesal.ai can only be accessed via your Wesal CRM account.",
    )


@app.post("/api/account/login")
def login_account(body: AccountIn):
    email = _clean_email(body.email)
    allow_local = get_settings().allow_standalone_auth
    try:
        crm_session = authenticate_with_crm(email, body.password)
    except HTTPException as exc:
        if allow_local:
            with _lock:
                if _account is not None and _account["email"] == email:
                    digest = _hash_password(body.password, _account["salt"])
                    if secrets.compare_digest(digest, _account["password_hash"]):
                        _account["token"] = secrets.token_urlsafe(32)
                        _save_state()
                        return {
                            "token": _account["token"],
                            "email": email,
                            "name": _account["name"],
                            "auth_mode": "standalone",
                        }
        raise exc

    if crm_session is not None:
        return crm_session

    if not allow_local:
        raise HTTPException(
            status_code=503,
            detail="CRM identity service is unavailable. Please sign in directly via CRM.",
        )

    with _lock:
        if _account is None or _account["email"] != email:
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        digest = _hash_password(body.password, _account["salt"])
        if not secrets.compare_digest(digest, _account["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        _account["token"] = secrets.token_urlsafe(32)
        _save_state()
        return {"token": _account["token"], "email": email, "name": _account["name"], "auth_mode": "standalone"}


@app.get("/api/account/me")
def account_me(request: Request):
    token = extract_bearer_token(request)
    if token:
        crm_account = get_session_account(token)
        if crm_account is not None:
            return crm_account
    with _lock:
        if (
            _account is None
            or not token
            or len(token) != len(_account["token"])
            or not secrets.compare_digest(token, _account["token"])
        ):
            raise HTTPException(status_code=401, detail="Sign in required.")
        return _public_account()


@app.get("/privacy", response_class=HTMLResponse)
def privacy_policy():
    return _page(
        "Wesal.ai Privacy Policy",
        """
        <p class="muted">Last updated 7 December 2026</p>
        <h1>Privacy Policy</h1>
        <p>Wesal.ai is a CRM-connected business process agent running in your workspace. Your account, workspace permissions, and records remain isolated per tenant company.</p>
        <h2>Data handled</h2>
        <ul>
          <li>Approved business contacts, channels, and reply policy windows.</li>
          <li>Business messages, extracted document evidence, drafts, and approval decisions.</li>
          <li>Audit log, assistant settings, reply mode, and emergency-stop control.</li>
          <li>Your login email, display name, and salted PBKDF2 password hash. Plaintext passwords are never stored.</li>
        </ul>
        <h2>CRM Channel Integrations</h2>
        <p>Gmail OAuth and WhatsApp Business Cloud connectors are managed cleanly through the CRM Integrations Hub. Outbound commercial replies remain approval-gated unless policy-enabled.</p>
        <h2>Optional AI Model</h2>
        <p>When an OpenAI API key is configured, draft synthesis calls the configured model securely. Without an API key, Wesal.ai falls back to deterministic local templates.</p>
        <h2>Delete workspace data</h2>
        <p>Visit <a href="/delete-account">delete account</a> to remove local contacts, inbox logs, drafts, and settings, or return to <a href="/admin">Wesal.ai Workspace</a>.</p>
        """,
    )


@app.get("/delete-account", response_class=HTMLResponse)
def delete_account_page():
    return _page(
        "Delete Wesal.ai Workspace Data",
        """
        <h1>Delete workspace data</h1>
        <p>This deletes local Wesal.ai workspace credentials, contacts, messages, drafts, and logs on this instance.</p>
        <p>CRM records in external Gmail, WhatsApp, or CRM databases are unaffected. You can create a fresh workspace login anytime.</p>
        <form method="post" action="/api/account/delete">
          <label for="confirm">Type DELETE to confirm</label>
          <input id="confirm" name="confirm" autocomplete="off" required>
          <button type="submit">Delete workspace data</button>
        </form>
        <p class="muted"><a href="/privacy">Privacy Policy</a> &middot; <a href="/admin">Back to Dashboard</a></p>
        """,
    )


@app.post("/api/account/delete", response_class=HTMLResponse)
async def delete_account(request: Request):
    if not get_settings().allow_standalone_auth:
        raise HTTPException(
            status_code=403,
            detail="Global instance wipe is disabled. Manage your workspace through Wesal CRM.",
        )
    raw_token = extract_bearer_token(request)
    if _account is not None and (not raw_token or not get_session_account(raw_token)):
        raise HTTPException(status_code=401, detail="Sign in as workspace owner to delete workspace data.")
    raw = (await request.body()).decode()
    confirm = parse_qs(raw).get("confirm", [""])[0]
    if confirm.strip().upper() != "DELETE":
        raise HTTPException(status_code=400, detail="Type DELETE to confirm.")
    with _lock:
        _wipe_account()
    return _page(
        "Wesal.ai Workspace Data Deleted",
        """
        <h1>Data deleted</h1>
        <p>Local workspace login, contacts, inbox messages, drafts, and logs have been removed. Default approval mode is restored.</p>
        <p><a href="/admin">Return to Sign In</a> &middot; <a href="/privacy">Privacy Policy</a></p>
        """,
    )
