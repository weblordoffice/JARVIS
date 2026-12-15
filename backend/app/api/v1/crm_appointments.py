"""Feature #3 Router: Appointments & 1-2-1s Tracker, Booking Link, Calendly & Google Calendar Sync."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.connectors.crm_client import CrmApiClient, CrmClientError
from app.core.config import get_settings
from app.core.db import store
from app.core.security import (
    enforce_wesal_run_quota,
    extract_bearer_token,
    is_emergency_stop_active,
    require_crm_entitled_context,
)
from app.core.utils import role_tier
from app.services.appointments import (
    build_appointments_tracker,
    build_booking_invite_draft,
    consume_booking_invite,
    create_booking_invite_token,
    create_or_update_appointment,
    export_appointments_csv,
    export_appointments_xlsx,
    generate_ai_appointment_reminder,
    get_ai_best_slot_picks,
    get_available_slots_live,
    get_booking_settings,
    ingest_calendly_webhook,
    public_safe_settings,
    recommend_leads_for_booking,
    record_appointment_reminder_sent,
    resolve_booking_invite,
    resolve_company_by_booking_slug,
    run_appointment_reminder_sweep_for_company,
    save_company_crm_bridge,
    sync_external_calendars,
    upsert_booking_settings,
    upsert_reminder_settings,
    verify_calendly_signature,
)
from app.services.inbox_delivery import build_delivery_error, stream_appointment_share_delivery
from app.services.mom_engine import (
    MAX_MOM_UPLOAD_BYTES,
    create_or_update_mom_from_input,
    get_mom_by_id,
    get_mom_for_appointment,
    list_company_moms,
    push_mom_action_items_to_crm,
    record_mom_sent,
    update_mom_fields,
)
from app.services.sla_monitor import _parse_hhmm, _parse_iso_dt, _resolve_tz, get_sla_policy

_LOG = logging.getLogger(__name__)
_STATIC_DIR = Path(__file__).resolve().parents[3] / "static"

router = APIRouter(prefix="/api/v1/crm/appointments", tags=["Appointments & 1-2-1s"])
public_router = APIRouter(tags=["Public Booking Page"])


class AppointmentCreateIn(BaseModel):
    title: str = Field(default="1-2-1 Business Discussion", min_length=1, max_length=160)
    attendee_name: str = Field(..., min_length=1, max_length=120)
    attendee_company: str = Field(default="", max_length=120)
    attendee_email: str = Field(default="", max_length=160)
    attendee_phone: str = Field(default="", max_length=40)
    attendee_timezone: str = Field(default="Asia/Kolkata", max_length=64)
    meeting_type: str = Field(default="1-2-1", max_length=32)
    source: str = Field(default="manual", max_length=32)
    start_utc: str = Field(..., min_length=10, max_length=64)
    duration_minutes: int = Field(default=30, ge=15, le=240)
    meeting_url: str = Field(default="", max_length=400)
    lead_id: int | None = None
    note: str = Field(default="", max_length=800)


class AppointmentPatchIn(BaseModel):
    title: str | None = Field(default=None, max_length=160)
    attendee_name: str | None = Field(default=None, max_length=120)
    attendee_company: str | None = Field(default=None, max_length=120)
    attendee_phone: str | None = Field(default=None, max_length=40)
    attendee_email: str | None = Field(default=None, max_length=160)
    status: str | None = Field(default=None, max_length=32)
    meeting_type: str | None = Field(default=None, max_length=32)
    start_utc: str | None = Field(default=None, max_length=64)
    end_utc: str | None = Field(default=None, max_length=64)
    duration_minutes: int | None = Field(default=None, ge=15, le=240)
    meeting_url: str | None = Field(default=None, max_length=400)
    note: str | None = Field(default=None, max_length=800)
    notify_channel: str = Field(default="auto", max_length=24)


class BookingSettingsIn(BaseModel):
    default_provider: str = Field(default="wesal", max_length=32)
    booking_slug: str = Field(default="", max_length=48)
    calendly_url: str = Field(default="", max_length=400)
    calendly_pat: str = Field(default="", max_length=500)
    calendly_signing_key: str = Field(default="", max_length=300)
    clear_calendly_pat: bool = False
    google_schedule_url: str = Field(default="", max_length=400)
    google_ics_url: str = Field(default="", max_length=400)
    default_duration_mins: int = Field(default=30, ge=15, le=120)
    buffer_mins: int = Field(default=10, ge=0, le=60)
    meeting_title_default: str = Field(default="1-2-1 Business Discussion", max_length=120)
    auto_create_lead: bool = False
    auto_log_crm_meeting: bool = True
    auto_move_stage_meeting: bool = False


class BookingShareStreamIn(BaseModel):
    channel: str = Field(default="whatsapp", max_length=20)
    recipient: str = Field(..., min_length=3, max_length=160)
    recipient_name: str = Field(default="Customer", max_length=120)
    subject: str = Field(default="", max_length=180)
    body: str = Field(default="", max_length=2000)
    lead_id: int | None = None
    appointment_id: str = Field(default="booking", max_length=64)
    mode: str = Field(default="invite", max_length=20)


class AppointmentReminderIn(BaseModel):
    channel: str = Field(default="auto", max_length=20)


class ReminderSettingsIn(BaseModel):
    reminders_enabled: bool = True
    reminder_offsets_mins: list[int] = Field(default_factory=lambda: [1440, 60])
    reminder_channels: list[str] = Field(default_factory=lambda: ["whatsapp", "email"])
    reminder_ai_enabled: bool = True
    reminder_tone: str = Field(default="warm_professional", max_length=32)
    reminder_include_meet_link: bool = True
    reminder_dual_timezone: bool = True


class PublicBookingSubmitIn(BaseModel):
    attendee_name: str = Field(..., min_length=2, max_length=120)
    attendee_company: str = Field(default="", max_length=120)
    attendee_email: str = Field(default="", max_length=160)
    attendee_phone: str = Field(..., min_length=7, max_length=40)
    attendee_timezone: str = Field(default="Asia/Kolkata", max_length=64)
    meeting_type: str = Field(default="1-2-1", max_length=32)
    start_utc: str = Field(..., min_length=10, max_length=64)
    note: str = Field(default="", max_length=500)
    invite_token: str = Field(default="", max_length=32)


class BookingInviteTokenIn(BaseModel):
    lead_id: int | None = None
    attendee_name: str = Field(default="", max_length=120)
    attendee_phone: str = Field(default="", max_length=40)
    attendee_email: str = Field(default="", max_length=160)
    attendee_company: str = Field(default="", max_length=120)
    meeting_type: str = Field(default="1-2-1", max_length=32)


def _client_for_account(account: dict[str, Any], request: Request) -> CrmApiClient | None:
    cid = int(account.get("company_id") or 0)
    crm_token = str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request) or ""
    if not crm_token:
        return None
    save_company_crm_bridge(cid, crm_token)
    return CrmApiClient(
        crm_token=crm_token,
        company_id=cid,
        request_id=request.headers.get("x-request-id") or None,
    )


def _base_url(request: Request) -> str:
    env_url = str(get_settings().wesal_public_url or "").strip().rstrip("/")
    if env_url:
        return env_url
    fwd_host = str(request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
    if fwd_host:
        fwd_proto = str(request.headers.get("x-forwarded-proto") or "https").split(",")[0].strip()
        return f"{fwd_proto}://{fwd_host}".rstrip("/")
    return str(request.base_url).rstrip("/")


@router.get("/tracker")
async def get_appointments_tracker_endpoint(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    org_name = str(account.get("company_name") or "Our Team")
    client = _client_for_account(account, request)
    tracker = await build_appointments_tracker(
        company_id=cid,
        organization_name=org_name,
        base_url=_base_url(request),
        client=client,
    )
    return {"status": "ok", **tracker}


@router.get("/slots")
async def get_authenticated_slots_endpoint(
    request: Request,
    date_iso: str = "",
    customer_tz: str = "Asia/Kolkata",
) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    client = _client_for_account(account, request)
    target_date = (date_iso or "").strip()[:10] or date.today().isoformat()
    try:
        res = await get_available_slots_live(
            company_id=cid,
            date_iso=target_date,
            customer_tz=customer_tz,
            client=client,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "ok", **res}


@router.get("/slots/ai-best")
async def get_authenticated_ai_best_slots_endpoint(
    request: Request,
    days_ahead: int = 5,
    count: int = 3,
    customer_tz: str = "Asia/Kolkata",
) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    client = _client_for_account(account, request)
    res = await get_ai_best_slot_picks(
        company_id=cid,
        days_ahead=max(1, min(14, int(days_ahead))),
        limit=max(1, min(6, int(count))),
        customer_tz=customer_tz,
        client=client,
    )
    return {"status": "ok", **res}


@router.get("/recommended-leads")
async def get_recommended_leads_endpoint(
    request: Request,
    q: str = "",
    filter_by: str = "all",
    page: int = 1,
    page_size: int = 8,
) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    client = _client_for_account(account, request)
    rec = await recommend_leads_for_booking(
        company_id=cid,
        client=client,
        q=q,
        filter_by=filter_by,
        page=page,
        page_size=page_size,
    )
    return {"status": "ok", **rec}


@router.post("/invite-token")
def create_invite_token_endpoint(body: BookingInviteTokenIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    org_name = str(account.get("company_name") or "Our Team")
    safe_cfg = public_safe_settings(
        get_booking_settings(cid, organization_name=org_name),
        base_url=_base_url(request),
    )
    tok = create_booking_invite_token(
        company_id=cid,
        lead_id=body.lead_id,
        attendee_name=body.attendee_name,
        attendee_phone=body.attendee_phone,
        attendee_email=body.attendee_email,
        attendee_company=body.attendee_company,
        meeting_type=body.meeting_type,
    )
    base_link = str(safe_cfg.get("active_booking_url") or safe_cfg["wesal_booking_url"])
    if safe_cfg.get("default_provider", "wesal") == "wesal" or "/book/" in base_link:
        sep = "&" if "?" in base_link else "?"
        booking_url = f"{base_link}{sep}inv={tok}" if tok else base_link
    else:
        booking_url = base_link
    return {"status": "ok", "invite_token": tok, "booking_url": booking_url}


@router.post("")
async def create_appointment_endpoint(body: AppointmentCreateIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    client = _client_for_account(account, request)
    try:
        appt = await create_or_update_appointment(
            company_id=cid,
            payload=body.model_dump(),
            client=client,
            prevent_overlap=False,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", "appointment": appt}


@router.put("/settings")
def update_booking_settings_endpoint(body: BookingSettingsIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    if role_tier(account) == "member":
        raise HTTPException(
            status_code=403,
            detail="Only Managers or Workspace Admins can configure company booking links and calendar sync.",
        )
    cid = int(account["company_id"])
    save_company_crm_bridge(
        cid, str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request)
    )
    actor = str(account.get("name") or account.get("email") or "Manager")
    org_name = str(account.get("company_name") or "Our Team")
    try:
        saved = upsert_booking_settings(
            cid,
            body.model_dump(),
            actor_name=actor,
            organization_name=org_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", "settings": public_safe_settings(saved, base_url=_base_url(request))}


@router.put("/reminders/settings")
def update_reminder_settings_endpoint(body: ReminderSettingsIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    if role_tier(account) == "member":
        raise HTTPException(
            status_code=403,
            detail="Only Managers or Workspace Admins can configure automated meeting reminders.",
        )
    cid = int(account["company_id"])
    save_company_crm_bridge(
        cid, str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request)
    )
    actor = str(account.get("name") or account.get("email") or "Manager")
    org_name = str(account.get("company_name") or "Our Team")
    saved = upsert_reminder_settings(
        cid,
        body.model_dump(),
        actor_name=actor,
        organization_name=org_name,
    )
    return {"status": "ok", "reminder_settings": saved}


@router.post("/reminders/run-now")
async def run_reminders_now_endpoint(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    crm_token = str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request) or ""
    org_name = str(account.get("company_name") or "Our Team")
    sender_name = str(account.get("name") or org_name)
    estop = is_emergency_stop_active(request, cid)
    recorder = getattr(request.app.state, "record_company_log", None)
    res = await run_appointment_reminder_sweep_for_company(
        company_id=cid,
        crm_token=crm_token,
        organization_name=org_name,
        sender_name=sender_name,
        emergency_stop=estop,
        log_fn=recorder if callable(recorder) else None,
    )
    return {"status": "ok", **res}


@router.post("/sync")
async def sync_calendars_endpoint(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    org_name = str(account.get("company_name") or "Our Team")
    client = _client_for_account(account, request)
    res = await sync_external_calendars(company_id=cid, client=client, organization_name=org_name)
    return {"status": "ok", **res}


@router.get("/export")
async def export_appointments_endpoint(request: Request, format: str = "xlsx") -> Response:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    org_name = str(account.get("company_name") or "Our Team")
    tracker = await build_appointments_tracker(
        company_id=cid,
        organization_name=org_name,
        base_url=_base_url(request),
        client=None,
    )
    stamp = datetime.now(UTC).strftime("%Y-%m-%d")
    if format.strip().lower() == "csv":
        csv_bytes = export_appointments_csv(tracker)
        return Response(
            content=csv_bytes,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="wesal-appointments-{stamp}.csv"',
                "X-Content-Type-Options": "nosniff",
            },
        )
    xlsx_bytes = export_appointments_xlsx(tracker, organization_name=org_name)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="wesal-appointments-{stamp}.xlsx"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/{appointment_id}/ai-reminder")
async def generate_ai_reminder_endpoint(
    appointment_id: str,
    body: AppointmentReminderIn,
    request: Request,
) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    org_name = str(account.get("company_name") or "Our Team")
    sender_name = str(account.get("name") or org_name)
    doc = store.appointments.find_one({"company_id": cid, "appointment_id": appointment_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Appointment not found.")

    att_phone = str(doc.get("attendee_phone") or "").strip()
    att_email = str(doc.get("attendee_email") or "").strip()
    req_ch = str(body.channel or "auto").strip().lower()
    if req_ch in {"email", "gmail"}:
        ch = "email"
    elif req_ch == "whatsapp":
        ch = "whatsapp"
    else:
        ch = "whatsapp" if (len("".join(c for c in att_phone if c.isdigit())) >= 7 or not att_email) else "email"

    recipient = att_email if ch == "email" else (att_phone or att_email)
    cfg = public_safe_settings(get_booking_settings(cid, organization_name=org_name), base_url=_base_url(request))
    rebook_url = str(cfg.get("active_booking_url") or "")
    tok = create_booking_invite_token(
        company_id=cid,
        lead_id=int(doc["lead_id"]) if doc.get("lead_id") else None,
        attendee_name=str(doc.get("attendee_name") or ""),
        attendee_phone=att_phone,
        attendee_email=att_email,
        attendee_company=str(doc.get("attendee_company") or ""),
        meeting_type=str(doc.get("meeting_type") or "1-2-1"),
    )
    if tok and rebook_url and "?" not in rebook_url:
        rebook_url = f"{rebook_url}?inv={tok}"

    draft = await generate_ai_appointment_reminder(
        appt=doc,
        channel=ch,
        organization_name=org_name,
        sender_name=sender_name,
        rebook_url=rebook_url,
    )
    return {
        "status": "ok",
        "appointment_id": appointment_id,
        "booking_ref": str(doc.get("booking_ref") or ""),
        "channel": ch,
        "recipient": recipient,
        "recipient_name": str(doc.get("attendee_name") or "Customer"),
        "lead_id": doc.get("lead_id"),
        "subject": draft["subject"],
        "body": draft["body"],
        "source": draft["source"],
    }


@router.post("/share-link-stream")
async def share_booking_link_stream_endpoint(body: BookingShareStreamIn, request: Request):
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    org_name = str(account.get("company_name") or "Our Team")
    sender_name = str(account.get("name") or org_name)
    cfg = public_safe_settings(get_booking_settings(cid, organization_name=org_name), base_url=_base_url(request))
    crm_token = str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request) or ""
    estop = is_emergency_stop_active(request, cid)
    share_mode = "reminder" if str(body.mode or "").strip().lower() == "reminder" else "invite"

    final_subject = (body.subject or "").strip()
    final_body = (body.body or "").strip()
    appt_doc = (
        store.appointments.find_one({"company_id": cid, "appointment_id": body.appointment_id})
        if body.appointment_id
        else None
    )
    eff_lead_id = body.lead_id if body.lead_id is not None else ((appt_doc or {}).get("lead_id"))
    if share_mode == "reminder":
        if appt_doc and not final_body:
            ai_rem = await generate_ai_appointment_reminder(
                appt=appt_doc,
                channel=body.channel,
                organization_name=org_name,
                sender_name=sender_name,
                rebook_url=str(cfg.get("active_booking_url") or ""),
            )
            final_body = ai_rem["body"]
            if not final_subject:
                final_subject = ai_rem["subject"]
        if not final_subject:
            final_subject = f"Reminder: Upcoming 1-2-1 Discussion — {org_name}"
    else:
        if not final_body:
            final_body = build_booking_invite_draft(
                recipient_name=body.recipient_name,
                booking_url=cfg["active_booking_url"],
                organization_name=org_name,
                duration_mins=cfg["default_duration_mins"],
                meeting_title=cfg["meeting_title_default"],
            )
        if not final_subject:
            final_subject = f"1-2-1 Booking Link — {org_name}"

    def _on_sent(delivery_info: dict[str, Any]) -> dict[str, Any]:
        updated_appt = None
        if share_mode == "reminder":
            updated_appt = record_appointment_reminder_sent(
                company_id=cid,
                appointment_id=body.appointment_id,
                channel=body.channel,
            )
        recorder = getattr(request.app.state, "record_company_log", None)
        if callable(recorder):
            tag = "booking-reminder" if share_mode == "reminder" else "booking-invite"
            kind = "appointment_reminder" if share_mode == "reminder" else "appointment_invite"
            recorder(
                f"[{tag}:{body.channel}] {body.recipient_name} ({body.recipient})",
                str(delivery_info.get("draft") or final_body),
                kind,
            )
        return {
            "appointment_id": body.appointment_id,
            "shared": share_mode == "invite",
            "reminded": share_mode == "reminder",
            "reminder_count": (updated_appt or {}).get("reminder_count") if updated_appt else None,
        }

    async def event_stream():
        try:
            async for ev in stream_appointment_share_delivery(
                channel=body.channel,
                recipient=body.recipient,
                recipient_name=body.recipient_name,
                subject=final_subject,
                body_text=final_body,
                lead_id=eff_lead_id,
                appointment_id=body.appointment_id,
                mode=share_mode,
                emergency_stop=estop,
                crm_token=crm_token,
                on_success=_on_sent,
            ):
                yield f"data: {json.dumps(ev)}\n\n"
        except Exception as exc:
            err_title = (
                "AI Reminder Delivery Interrupted"
                if share_mode == "reminder"
                else "Booking Invite Delivery Interrupted"
            )
            err_ev = build_delivery_error(
                error_code="unexpected_stream_error",
                title=err_title,
                message="An unexpected error interrupted sending. Please retry.",
                detail=str(exc),
                channel=body.channel,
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


@router.post("/webhook/calendly/{webhook_token}")
async def calendly_webhook_endpoint(webhook_token: str, request: Request) -> dict[str, Any]:
    tok = str(webhook_token or "").strip()
    if len(tok) < 12:
        raise HTTPException(status_code=404, detail="Webhook endpoint not found.")
    cfg = store.booking_settings.find_one({"calendly_webhook_token": tok})
    if not cfg:
        raise HTTPException(status_code=404, detail="Invalid booking webhook token.")

    raw_bytes = await request.body()
    sig_hdr = request.headers.get("calendly-webhook-signature") or ""
    if not verify_calendly_signature(str(cfg.get("calendly_signing_key") or ""), sig_hdr, raw_bytes):
        raise HTTPException(status_code=401, detail="Invalid Calendly webhook signature.")

    try:
        payload = json.loads(raw_bytes.decode("utf-8") or "{}")
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON payload.") from exc

    appt = await ingest_calendly_webhook(company_id=int(cfg["company_id"]), payload=payload)
    return {"status": "ok", "appointment_id": appt["appointment_id"], "booking_ref": appt["booking_ref"]}


@router.patch("/{appointment_id}")
async def patch_appointment_endpoint(
    appointment_id: str,
    body: AppointmentPatchIn,
    request: Request,
) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    existing = store.appointments.find_one({"company_id": cid, "appointment_id": appointment_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Appointment not found.")

    patch_fields = body.model_dump(exclude_none=True)
    notify_channel = str(patch_fields.pop("notify_channel", "auto") or "auto").strip().lower()
    if notify_channel not in {"auto", "whatsapp", "email", "both", "none"}:
        raise HTTPException(status_code=422, detail="Invalid notify_channel.")

    if "status" in patch_fields:
        st = str(patch_fields["status"]).strip().lower()
        if st not in {"confirmed", "completed", "rescheduled", "no_show", "cancelled"}:
            raise HTTPException(status_code=422, detail="Invalid appointment status.")
        patch_fields["status"] = st

    merged_payload = {
        **existing,
        **patch_fields,
        "appointment_id": appointment_id,
    }
    client = _client_for_account(account, request)
    try:
        updated = await create_or_update_appointment(
            company_id=cid,
            payload=merged_payload,
            client=client,
            notify_channel=notify_channel,
            sync_external_on_update=True,
            emergency_stop=is_emergency_stop_active(request, cid),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "status": "ok",
        "appointment": updated,
        "gcal_synced": bool(updated.get("last_update_gcal_synced")),
        "notification_sent_via": list(updated.get("last_update_notified_via") or []),
    }


@router.post("/{appointment_id}/create-lead")
async def create_lead_from_appointment_endpoint(appointment_id: str, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    appt = store.appointments.find_one({"company_id": cid, "appointment_id": appointment_id})
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found.")
    if appt.get("lead_id"):
        return {"status": "ok", "already_linked": True, "lead_id": appt["lead_id"], "lead_code": appt.get("lead_code")}

    client = _client_for_account(account, request)
    if client is None:
        raise HTTPException(status_code=401, detail="CRM workspace session required to create leads.")

    try:
        res = await client.create_lead(
            {
                "name": appt.get("attendee_name") or "1-2-1 Contact",
                "company": appt.get("attendee_company") or "",
                "email": appt.get("attendee_email") or "",
                "mobile": appt.get("attendee_phone") or "",
                "status": "Meeting",
                "source": str(appt.get("source") or "Booking Link").replace("_", " ").title(),
            },
            idempotency_key=f"wesal_apt_btn_lead_{cid}_{appointment_id}",
        )
        lead_obj = (res.get("data") or {}).get("lead") or res.get("data") or {}
        lid = int(lead_obj.get("id") or 0)
        lcode = str(lead_obj.get("lead_code") or (f"LD-{lid:04d}" if lid else ""))
        if lid:
            store.appointments.update_one(
                {"company_id": cid, "appointment_id": appointment_id},
                {"$set": {"lead_id": lid, "lead_code": lcode}},
            )
            await client.create_activity(
                {
                    "lead_id": lid,
                    "activity_type": "meeting",
                    "title": f"1-2-1 Linked ({appt.get('booking_ref') or 'Booking'}): {appt.get('title') or 'Meeting'}",
                    "description": f"Linked 1-2-1 Booking ({appt.get('booking_ref')}): {appt.get('title')}",
                    "external_ref": f"wesal_apt_btn_{cid}_{appointment_id}",
                    "origin": "wesal",
                },
                idempotency_key=f"wesal_apt_btn_act_{cid}_{appointment_id}",
            )
        return {"status": "ok", "lead_id": lid, "lead_code": lcode}
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


# ---------- Zero-Cost Minutes of Meeting (MoM) Endpoints ----------


class MomUpdateIn(BaseModel):
    discussion: str | None = Field(default=None, max_length=2500)
    give: str | None = Field(default=None, max_length=1500)
    ask: str | None = Field(default=None, max_length=1500)
    action_items: list[dict[str, Any]] | None = None
    next_date: str | None = Field(default=None, max_length=64)
    next_date_label: str | None = Field(default=None, max_length=120)
    whatsapp_message: str | None = Field(default=None, max_length=2000)
    email_subject: str | None = Field(default=None, max_length=200)
    email_body: str | None = Field(default=None, max_length=4000)
    regenerate_messages: bool = False


class MomSendIn(BaseModel):
    channel: str = Field(default="both", max_length=24)  # whatsapp | email | both
    recipient_phone: str = Field(default="", max_length=40)
    recipient_email: str = Field(default="", max_length=160)
    recipient_name: str = Field(default="", max_length=120)
    whatsapp_message: str = Field(default="", max_length=2000)
    email_subject: str = Field(default="", max_length=200)
    email_body: str = Field(default="", max_length=4000)


@router.get("/moms")
async def list_moms_endpoint(request: Request, limit: int = 40) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    return {"status": "ok", "moms": list_company_moms(cid, limit=limit)}


async def _read_mom_upload_and_lead(
    file: UploadFile | None,
    lead_id: str,
) -> tuple[bytes | None, str, str, int | None]:
    file_bytes: bytes | None = None
    file_name = ""
    file_ct = ""
    if file is not None and (file.filename or "").strip():
        file_name = str(file.filename or "").strip()
        file_ct = str(file.content_type or "")
        file_bytes = await file.read(MAX_MOM_UPLOAD_BYTES + 1)
        if len(file_bytes) > MAX_MOM_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Uploaded file exceeds 10 MB limit.")
    try:
        parsed_lead_id = int(lead_id) if str(lead_id or "").strip().isdigit() else None
    except ValueError:
        parsed_lead_id = None
    return file_bytes, file_name, file_ct, parsed_lead_id


@router.post("/mom/generate")
async def generate_mom_endpoint(
    request: Request,
    raw_notes: str = Form(default=""),
    appointment_id: str = Form(default=""),
    lead_id: str = Form(default=""),
    title: str = Form(default=""),
    attendee_name: str = Form(default=""),
    attendee_company: str = Form(default=""),
    attendee_phone: str = Form(default=""),
    attendee_email: str = Form(default=""),
    input_mode: str = Form(default="paste"),
    auto_convert_lead: bool = Form(default=True),
    force_create_lead: bool = Form(default=False),
    push_tasks: bool = Form(default=False),
    mark_completed: bool = Form(default=True),
    file: UploadFile | None = File(default=None),
) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    enforce_wesal_run_quota(account, action="mom_generate", metadata={"input_mode": input_mode})
    cid = int(account["company_id"])
    org_name = str(account.get("company_name") or "Our Team")
    client = _client_for_account(account, request)
    file_bytes, file_name, file_ct, parsed_lead_id = await _read_mom_upload_and_lead(file, lead_id)

    try:
        mom = await create_or_update_mom_from_input(
            company_id=cid,
            organization_name=org_name,
            raw_notes=raw_notes,
            file_name=file_name,
            file_bytes=file_bytes,
            file_content_type=file_ct,
            appointment_id=appointment_id,
            lead_id=parsed_lead_id,
            title=title,
            attendee_name=attendee_name,
            attendee_company=attendee_company,
            attendee_phone=attendee_phone,
            attendee_email=attendee_email,
            input_mode=input_mode,
            auto_convert_lead=auto_convert_lead,
            force_create_lead=force_create_lead,
            push_tasks=push_tasks,
            mark_completed=mark_completed,
            client=client,
        )
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", "mom": mom}


@router.post("/mom/generate-stream")
async def generate_mom_stream_endpoint(
    request: Request,
    raw_notes: str = Form(default=""),
    appointment_id: str = Form(default=""),
    lead_id: str = Form(default=""),
    title: str = Form(default=""),
    attendee_name: str = Form(default=""),
    attendee_company: str = Form(default=""),
    attendee_phone: str = Form(default=""),
    attendee_email: str = Form(default=""),
    input_mode: str = Form(default="paste"),
    auto_convert_lead: bool = Form(default=True),
    force_create_lead: bool = Form(default=False),
    push_tasks: bool = Form(default=False),
    mark_completed: bool = Form(default=True),
    file: UploadFile | None = File(default=None),
):
    account = require_crm_entitled_context(request, verify_live=False)
    enforce_wesal_run_quota(account, action="mom_generate", metadata={"input_mode": input_mode})
    cid = int(account["company_id"])
    org_name = str(account.get("company_name") or "Our Team")
    client = _client_for_account(account, request)
    file_bytes, file_name, file_ct, parsed_lead_id = await _read_mom_upload_and_lead(file, lead_id)

    async def event_stream():
        q: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

        async def _progress(step: str, pct: int, lbl: str) -> None:
            await q.put({"type": "progress", "step": step, "progress": pct, "label": lbl})

        async def _worker() -> None:
            try:
                mom = await create_or_update_mom_from_input(
                    company_id=cid,
                    organization_name=org_name,
                    raw_notes=raw_notes,
                    file_name=file_name,
                    file_bytes=file_bytes,
                    file_content_type=file_ct,
                    appointment_id=appointment_id,
                    lead_id=parsed_lead_id,
                    title=title,
                    attendee_name=attendee_name,
                    attendee_company=attendee_company,
                    attendee_phone=attendee_phone,
                    attendee_email=attendee_email,
                    input_mode=input_mode,
                    auto_convert_lead=auto_convert_lead,
                    force_create_lead=force_create_lead,
                    push_tasks=push_tasks,
                    mark_completed=mark_completed,
                    client=client,
                    progress_cb=_progress,
                )
                await q.put({"type": "done", "progress": 100, "step": "done", "mom": mom})
            except Exception:
                _LOG.exception("MoM generation failed")
                await q.put({"type": "error", "message": "Could not format Minutes of Meeting. Please check your transcript or file and try again."})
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


@router.get("/{appointment_id}/mom")
async def get_appointment_mom_endpoint(appointment_id: str, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    mom = get_mom_for_appointment(cid, appointment_id)
    return {"status": "ok", "mom": mom}


@router.patch("/mom/{mom_id}")
async def update_mom_endpoint(mom_id: str, body: MomUpdateIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    org_name = str(account.get("company_name") or "Our Team")
    client = _client_for_account(account, request)
    try:
        mom = await update_mom_fields(
            company_id=cid,
            mom_id=mom_id,
            organization_name=org_name,
            updates=body.model_dump(exclude_unset=True),
            client=client,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"status": "ok", "mom": mom}


@router.post("/mom/{mom_id}/push-tasks")
async def push_mom_tasks_endpoint(mom_id: str, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    client = _client_for_account(account, request)
    try:
        res = await push_mom_action_items_to_crm(company_id=cid, mom_id=mom_id, client=client)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", **res}


@router.post("/mom/{mom_id}/send-stream")
async def send_mom_stream_endpoint(mom_id: str, body: MomSendIn, request: Request):
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    org_name = str(account.get("company_name") or "Our Team")
    mom = get_mom_by_id(cid, mom_id)
    if not mom:
        raise HTTPException(status_code=404, detail="Minutes of Meeting record not found.")

    crm_token = str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request) or ""
    estop = is_emergency_stop_active(request, cid)
    ch_req = str(body.channel or "both").strip().lower()
    if ch_req == "both":
        channels = ["whatsapp", "email"]
    elif ch_req in {"email", "gmail"}:
        channels = ["email"]
    else:
        channels = ["whatsapp"]

    rec_name = (body.recipient_name or mom.get("attendee_name") or "Customer").strip()
    phone = (body.recipient_phone or mom.get("attendee_phone") or "").strip()
    email = (body.recipient_email or mom.get("attendee_email") or "").strip()
    contact_patch: dict[str, Any] = {}
    if phone and phone != str(mom.get("attendee_phone") or "").strip():
        contact_patch["attendee_phone"] = phone[:40]
    if email and email != str(mom.get("attendee_email") or "").strip():
        contact_patch["attendee_email"] = email[:160]
    if contact_patch:
        store.meeting_minutes.update_one({"company_id": cid, "mom_id": mom_id}, {"$set": contact_patch})
        if mom.get("appointment_id"):
            store.appointments.update_one(
                {"company_id": cid, "appointment_id": str(mom["appointment_id"])},
                {"$set": contact_patch},
            )
    wa_body = (body.whatsapp_message or mom.get("whatsapp_message") or "").strip()
    em_subj = (body.email_subject or mom.get("email_subject") or f"Minutes of Meeting — {org_name}").strip()
    em_body = (body.email_body or mom.get("email_body") or wa_body).strip()
    eff_lead_id = mom.get("lead_id")
    appt_id = str(mom.get("appointment_id") or mom_id)

    async def event_stream():
        sent_ok: list[str] = []
        last_mom = mom
        for idx, ch_name in enumerate(channels):
            is_em = ch_name == "email"
            recipient = email if is_em else phone
            draft_txt = em_body if is_em else wa_body
            failed_this = False

            def _mark_ch(
                _info: dict[str, Any],
                c: str = ch_name,
                rec_target: str = recipient,
                txt_snap: str = draft_txt,
            ) -> dict[str, Any]:
                nonlocal last_mom
                updated = record_mom_sent(cid, mom_id, c)
                if updated:
                    last_mom = updated
                sent_ok.append(c)
                recorder = getattr(request.app.state, "record_company_log", None)
                if callable(recorder):
                    recorder(
                        f"[mom-sent:{c}] {rec_name} ({rec_target})",
                        txt_snap[:400],
                        "meeting_minutes",
                    )
                return {"mom_id": mom_id, "channel": c, "sent_channels": sent_ok}

            try:
                async for ev in stream_appointment_share_delivery(
                    channel=ch_name,
                    recipient=recipient,
                    recipient_name=rec_name,
                    subject=em_subj,
                    body_text=draft_txt,
                    lead_id=eff_lead_id,
                    appointment_id=f"mom_{appt_id}_{idx}",
                    mode="reminder",
                    emergency_stop=estop,
                    crm_token=crm_token,
                    on_success=_mark_ch,
                ):
                    if ev.get("type") == "error":
                        failed_this = True
                        yield f"data: {json.dumps(ev)}\n\n"
                        break
                    # When sending BOTH channels, emit intermediate progress after first channel
                    if len(channels) > 1 and idx == 0 and ev.get("type") == "done":
                        inter = {
                            "type": "progress",
                            "step": "whatsapp_done",
                            "progress": 60,
                            "label": "WhatsApp MoM sent · now dispatching Email / Gmail...",
                            "channel": ch_name,
                        }
                        yield f"data: {json.dumps(inter)}\n\n"
                        continue
                    if ev.get("type") == "done":
                        ev["mom"] = last_mom
                        ev["sent_channels"] = sent_ok
                    yield f"data: {json.dumps(ev)}\n\n"
            except Exception as exc:
                err_ev = build_delivery_error(
                    error_code="unexpected_stream_error",
                    title="MoM Delivery Interrupted",
                    message="Unexpected error while sending Minutes of Meeting. Please retry.",
                    detail=str(exc),
                    channel=ch_name,
                    retryable=True,
                    step="dispatch",
                    progress=80,
                )
                yield f"data: {json.dumps(err_ev)}\n\n"
                return
            if failed_this:
                return

    return StreamingResponse(event_stream(), media_type="text/event-stream")


# ---------- Public Zero-Config Booking Page Endpoints ----------


@public_router.get("/book/{company_slug}")
def public_booking_page(company_slug: str) -> HTMLResponse:
    cfg = resolve_company_by_booking_slug(company_slug)
    if not cfg:
        return HTMLResponse(
            "<html><body style='font-family:Inter,sans-serif;padding:48px;text-align:center;'>"
            "<h2>Booking Link Not Found</h2><p>Please ask your contact for an updated booking link.</p>"
            "</body></html>",
            status_code=404,
        )
    html_path = _STATIC_DIR / "book.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


@public_router.get("/api/public/book/{company_slug}/config")
async def public_booking_config(company_slug: str, inv: str = "") -> dict[str, Any]:
    cfg = resolve_company_by_booking_slug(company_slug)
    if not cfg:
        raise HTTPException(status_code=404, detail="Booking calendar not found.")
    cid = int(cfg["company_id"])
    sla = get_sla_policy(cid)
    today_dt = datetime.now(UTC).date()
    holidays = {str(h).strip()[:10] for h in (sla.get("holidays") or [])}
    work_days = {int(d) for d in (sla.get("working_days") or [0, 1, 2, 3, 4, 5])}

    days: list[dict[str, Any]] = []
    for offset in range(14):
        d = today_dt + timedelta(days=offset)
        iso = d.isoformat()
        is_open = (d.weekday() in work_days) and (iso not in holidays)
        days.append(
            {
                "date_iso": iso,
                "label": d.strftime("%a, %d %b"),
                "is_open": is_open,
            }
        )

    gcal_connected = bool(cfg.get("gcal_connected", False))
    sync_tok = str(cfg.get("crm_sync_token") or "").strip()
    if sync_tok and (not gcal_connected or not cfg.get("organization_logo_url")):
        try:
            ch = await CrmApiClient(crm_token=sync_tok, company_id=cid).get_channel_status()
            dch = (ch.get("data") or {}) if isinstance(ch, dict) else {}
            gc = dch.get("google_calendar") or {}
            if isinstance(gc, dict) and gc.get("connected"):
                gcal_connected = True
            org_m = dch.get("organization") or {}
            if isinstance(org_m, dict) and org_m:
                org_patch: dict[str, Any] = {}
                for sk, dk in (
                    ("company_name", "organization_name"),
                    ("tagline", "organization_tagline"),
                    ("logo_url", "organization_logo_url"),
                    ("website", "organization_website"),
                ):
                    val = str(org_m.get(sk) or "").strip()
                    if val and val != str(cfg.get(dk) or ""):
                        cfg[dk] = val
                        org_patch[dk] = val
                if org_patch:
                    store.booking_settings.update_one({"company_id": cid}, {"$set": org_patch}, upsert=True)
        except Exception as exc:
            _LOG.debug("Public config CRM metadata check skipped: %s", exc)

    start_hhmm = str(sla.get("work_start_hhmm") or "09:30")
    end_hhmm = str(sla.get("work_end_hhmm") or "18:30")
    prefill = resolve_booking_invite(cid, inv)
    prefill_public = (
        {
            "personalized": True,
            "attendee_name": prefill.get("attendee_name", ""),
            "attendee_phone": prefill.get("attendee_phone", ""),
            "attendee_email": prefill.get("attendee_email", ""),
            "attendee_company": prefill.get("attendee_company", ""),
            "meeting_type": prefill.get("meeting_type", "1-2-1"),
        }
        if prefill.get("personalized")
        else {"personalized": False}
    )

    return {
        "organization_name": str(cfg.get("organization_name") or f"Workspace {cid}"),
        "organization_tagline": str(cfg.get("organization_tagline") or ""),
        "organization_logo_url": str(cfg.get("organization_logo_url") or ""),
        "organization_website": str(cfg.get("organization_website") or ""),
        "booking_slug": str(cfg.get("booking_slug")),
        "duration_mins": int(cfg.get("default_duration_mins") or 30),
        "buffer_mins": int(cfg.get("buffer_mins") or 10),
        "meeting_title_default": str(cfg.get("meeting_title_default") or "1-2-1 Business Discussion"),
        "host_timezone": str(sla.get("timezone") or "Asia/Kolkata"),
        "working_hours_label": f"{start_hhmm} – {end_hhmm}",
        "google_calendar_connected": gcal_connected,
        "google_schedule_url": str(cfg.get("google_schedule_url") or ""),
        "prefill": prefill_public,
        "upcoming_days": days,
    }


def _sanitize_public_slots_payload(res: dict[str, Any]) -> dict[str, Any]:
    """Strip internal busy-count telemetry from unauthenticated public slot responses."""
    out = dict(res)
    out.pop("day_busy_count", None)
    out.pop("busy_blocked_count", None)
    insight = str(out.get("day_insight") or "")
    if "Calendar has " in insight and "scheduled event(s)" in insight:
        parts = insight.split("·", 1)
        out["day_insight"] = parts[1].strip().capitalize() if len(parts) > 1 else "Available 1-2-1 slots"
    return out


def _validate_public_date_window(target_day: date) -> None:
    today = date.today()
    if target_day < today - timedelta(days=1) or target_day > today + timedelta(days=60):
        raise HTTPException(
            status_code=422,
            detail="Please choose a date within the next 60 days.",
        )


def _is_on_host_schedule_grid(cid: int, start_dt: datetime) -> bool:
    """Return True if start_dt aligns with a working-day schedule grid slot in host timezone."""
    from datetime import time as dt_time

    cfg = get_booking_settings(cid)
    sla = get_sla_policy(cid)
    host_tz = _resolve_tz(str(sla.get("timezone") or "Asia/Kolkata"))
    work_days = {int(d) for d in (sla.get("working_days") or [0, 1, 2, 3, 4, 5])}
    holidays = {str(h).strip()[:10] for h in (sla.get("holidays") or [])}
    local_start = start_dt.astimezone(host_tz)
    target_day = local_start.date()
    if target_day.isoformat() in holidays or target_day.weekday() not in work_days:
        return False
    start_tm = _parse_hhmm(str(sla.get("work_start_hhmm") or "09:30"), dt_time(9, 30))
    end_tm = _parse_hhmm(str(sla.get("work_end_hhmm") or "18:30"), dt_time(18, 30))
    dur_mins = max(15, int(cfg.get("default_duration_mins") or 30))
    buf_mins = max(0, int(cfg.get("buffer_mins") or 0))
    cursor = datetime.combine(target_day, start_tm, tzinfo=host_tz)
    day_end = datetime.combine(target_day, end_tm, tzinfo=host_tz)
    req_utc = start_dt.astimezone(UTC)
    if req_utc < datetime.now(UTC) + timedelta(minutes=14):
        return False
    while cursor + timedelta(minutes=dur_mins) <= day_end:
        if cursor.astimezone(UTC) == req_utc:
            return True
        cursor += timedelta(minutes=dur_mins + buf_mins)
    return False


@public_router.get("/api/public/book/{company_slug}/slots")
async def public_booking_slots(
    company_slug: str,
    date_iso: str = "",
    customer_tz: str = "",
) -> dict[str, Any]:
    cfg = resolve_company_by_booking_slug(company_slug)
    if not cfg:
        raise HTTPException(status_code=404, detail="Booking calendar not found.")
    target = date_iso.strip() or date.today().isoformat()
    try:
        parsed_day = date.fromisoformat(target[:10])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid date format (expected YYYY-MM-DD).") from exc
    _validate_public_date_window(parsed_day)
    try:
        res = await get_available_slots_live(
            int(cfg["company_id"]),
            parsed_day.isoformat(),
            customer_tz=customer_tz.strip(),
        )
        return _sanitize_public_slots_payload(res)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@public_router.get("/api/public/book/{company_slug}/ai-picks")
async def public_booking_ai_picks(
    company_slug: str,
    customer_tz: str = "",
) -> dict[str, Any]:
    cfg = resolve_company_by_booking_slug(company_slug)
    if not cfg:
        raise HTTPException(status_code=404, detail="Booking calendar not found.")
    res = await get_ai_best_slot_picks(
        int(cfg["company_id"]),
        customer_tz=customer_tz.strip(),
    )
    out = dict(res)
    sanitized_picks: list[dict[str, Any]] = []
    for p in out.get("picks") or []:
        p_copy = dict(p)
        p_copy.pop("day_busy_count", None)
        sanitized_picks.append(p_copy)
    out["picks"] = sanitized_picks
    return out


@public_router.post("/api/public/book/{company_slug}")
async def public_booking_submit(company_slug: str, body: PublicBookingSubmitIn, request: Request) -> dict[str, Any]:
    cfg = resolve_company_by_booking_slug(company_slug)
    if not cfg:
        raise HTTPException(status_code=404, detail="Booking calendar not found.")
    cid = int(cfg["company_id"])

    start_dt = _parse_iso_dt(body.start_utc)
    if not start_dt:
        raise HTTPException(status_code=422, detail="Please choose a valid appointment start date and time.")

    sla = get_sla_policy(cid)
    host_tz = _resolve_tz(str(sla.get("timezone") or "Asia/Kolkata"))
    slot_day = start_dt.astimezone(host_tz).date()
    _validate_public_date_window(slot_day)

    live_day = await get_available_slots_live(cid, slot_day.isoformat(), customer_tz=body.attendee_timezone)
    req_iso = start_dt.astimezone(UTC).isoformat()
    open_starts = {str(s.get("start_utc") or "") for s in (live_day.get("slots") or [])}
    if req_iso not in open_starts:
        if live_day.get("closed_reason") or not _is_on_host_schedule_grid(cid, start_dt):
            raise HTTPException(status_code=422, detail="Selected slot is outside available booking hours.")
        raise HTTPException(status_code=409, detail="That time slot was just booked. Please select another slot.")

    estop = is_emergency_stop_active(request, cid)
    inv_data = resolve_booking_invite(cid, body.invite_token)
    try:
        appt = await create_or_update_appointment(
            company_id=cid,
            payload={
                "source": "wesal_link",
                "meeting_type": body.meeting_type or "1-2-1",
                "title": f"1-2-1 with {body.attendee_name.strip()}",
                "attendee_name": body.attendee_name,
                "attendee_company": body.attendee_company,
                "attendee_email": body.attendee_email,
                "attendee_phone": body.attendee_phone,
                "attendee_timezone": body.attendee_timezone,
                "start_utc": body.start_utc,
                "duration_minutes": int(cfg.get("default_duration_mins") or 30),
                "lead_id": inv_data.get("lead_id"),
                "is_public_unverified": not bool(inv_data.get("lead_id")),
                "status": "confirmed",
                "note": body.note,
            },
            client=None,
            prevent_overlap=True,
            auto_send_confirmation=True,
            emergency_stop=estop,
        )
    except ValueError as exc:
        msg = str(exc)
        code = 409 if "just booked" in msg.lower() else 422
        raise HTTPException(status_code=code, detail=msg) from exc

    if body.invite_token and inv_data.get("personalized"):
        consume_booking_invite(cid, body.invite_token)

    return {
        "status": "ok",
        "booking_ref": appt["booking_ref"],
        "appointment": {
            "booking_ref": appt["booking_ref"],
            "title": appt["title"],
            "start_utc": appt["start_utc"],
            "end_utc": appt["end_utc"],
            "host_display_time": appt["host_display_time"],
            "host_timezone": appt["host_timezone"],
            "attendee_display_time": appt.get("attendee_display_time") or appt["host_display_time"],
            "attendee_timezone": appt["attendee_timezone"],
            "is_international": bool(appt.get("is_international", False)),
            "dual_display_time": appt.get("dual_display_time") or appt["host_display_time"],
            "duration_minutes": appt["duration_minutes"],
            "meeting_url": appt.get("meeting_url") or "",
            "confirmation_sent_via": appt.get("confirmation_sent_via") or [],
        },
    }
