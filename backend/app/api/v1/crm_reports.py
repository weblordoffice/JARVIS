"""Referral & Training Tracking + Automated Sunday Executive Reports API Routes."""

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
from app.services.referral_reporting import (
    compute_weekly_tracking_sheet,
    create_referral_entry,
    create_training_record,
    delete_referral_entry,
    delete_sunday_report,
    delete_training_record,
    export_tracking_workbook_xlsx,
    generate_sunday_weekly_report,
    get_report_settings,
    get_sunday_report_by_id,
    save_report_settings,
    update_referral_entry,
    update_training_record,
)

router = APIRouter(prefix="/api/v1/crm/reports", tags=["Referral, Training & Sunday Reports"])


def _request_inbox_rows(request: Request, company_id: int) -> list[dict[str, Any]] | None:
    fn = getattr(request.app.state, "get_company_inbox_rows", None)
    if callable(fn):
        try:
            rows = fn(int(company_id))
            if isinstance(rows, list):
                return rows
        except Exception:
            return None
    return None


class ReferralEntryIn(BaseModel):
    direction: str = Field(default="given", max_length=20)
    member_id: str = Field(default="default", max_length=40)
    member_name: str = Field(default="", max_length=100)
    partner_name: str = Field(default="", max_length=100)
    partner_handle: str = Field(default="", max_length=120)
    group_tag: str = Field(default="BNI / Partner", max_length=50)
    prospect_name: str = Field(default="", max_length=100)
    prospect_company: str = Field(default="", max_length=120)
    deal_value: float = Field(default=0.0, ge=0.0, le=1_000_000_000)
    stage: str = Field(default="pending", max_length=24)
    lead_code: str = Field(default="", max_length=30)
    notes: str = Field(default="", max_length=320)


class ReferralUpdateIn(BaseModel):
    direction: str | None = Field(default=None, max_length=20)
    member_id: str | None = Field(default=None, max_length=40)
    member_name: str | None = Field(default=None, max_length=100)
    partner_name: str | None = Field(default=None, max_length=100)
    partner_handle: str | None = Field(default=None, max_length=120)
    group_tag: str | None = Field(default=None, max_length=50)
    prospect_name: str | None = Field(default=None, max_length=100)
    prospect_company: str | None = Field(default=None, max_length=120)
    stage: str | None = Field(default=None, max_length=24)
    deal_value: float | None = Field(default=None, ge=0.0, le=1_000_000_000)
    lead_code: str | None = Field(default=None, max_length=30)
    notes: str | None = Field(default=None, max_length=320)


class TrainingRecordIn(BaseModel):
    title: str = Field(..., min_length=2, max_length=160)
    category: str = Field(default="MSP / Networking", max_length=60)
    trainer_name: str = Field(default="Chapter / Org Lead", max_length=100)
    scheduled_date: str = Field(default="", max_length=20)
    duration_mins: int = Field(default=60, ge=15, le=480)
    member_id: str = Field(default="default", max_length=40)
    member_name: str = Field(default="", max_length=100)
    attendance_status: str = Field(default="attended", max_length=20)
    credits_earned: int | None = Field(default=None, ge=0, le=20)
    notes: str = Field(default="", max_length=300)


class TrainingUpdateIn(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=160)
    category: str | None = Field(default=None, max_length=60)
    trainer_name: str | None = Field(default=None, max_length=100)
    scheduled_date: str | None = Field(default=None, max_length=20)
    duration_mins: int | None = Field(default=None, ge=15, le=480)
    member_id: str | None = Field(default=None, max_length=40)
    member_name: str | None = Field(default=None, max_length=100)
    attendance_status: str | None = Field(default=None, max_length=20)
    notes: str | None = Field(default=None, max_length=300)


class ReportSettingsIn(BaseModel):
    sunday_auto_enabled: bool = True
    sunday_hour_local: int = Field(default=20, ge=6, le=23)
    inactivity_days_threshold: int = Field(default=14, ge=3, le=90)
    auto_send_manager_whatsapp: bool = False
    auto_send_manager_email: bool = False
    manager_name: str = Field(default="", max_length=100)
    manager_phone: str = Field(default="", max_length=40)
    manager_email: str = Field(default="", max_length=160)


class ReportShareIn(BaseModel):
    channel: str = Field(default="whatsapp", max_length=24)
    recipient: str = Field(..., min_length=3, max_length=160)
    recipient_name: str = Field(default="Manager", max_length=120)
    subject: str = Field(default="", max_length=200)
    body: str = Field(default="", max_length=4000)


@router.get("/workspace")
async def get_reports_workspace_endpoint(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    crm_tok = str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request) or ""
    data = await compute_weekly_tracking_sheet(
        company_id=cid,
        organization_name=str(account.get("company_name") or "Our Organization"),
        crm_token=crm_tok,
        inbox_rows=_request_inbox_rows(request, cid),
    )
    return {"status": "ok", **data}


@router.post("/referrals")
async def create_referral_endpoint(body: ReferralEntryIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    try:
        entry = create_referral_entry(
            cid,
            {**body.model_dump(), "member_name": body.member_name or str(account.get("name") or "Workspace User")},
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", "referral": entry}


@router.patch("/referrals/{ref_id}")
async def update_referral_endpoint(ref_id: str, body: ReferralUpdateIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    try:
        entry = update_referral_entry(cid, ref_id, body.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"status": "ok", "referral": entry}


@router.delete("/referrals/{ref_id}")
async def delete_referral_endpoint(ref_id: str, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    if not delete_referral_entry(cid, ref_id):
        raise HTTPException(status_code=404, detail="Referral entry not found.")
    return {"status": "ok", "deleted": True}


@router.post("/trainings")
async def create_training_endpoint(body: TrainingRecordIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    try:
        rec = create_training_record(
            cid,
            {**body.model_dump(), "member_name": body.member_name or str(account.get("name") or "Workspace User")},
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", "training": rec}


@router.patch("/trainings/{training_id}")
async def update_training_endpoint(training_id: str, body: TrainingUpdateIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    try:
        rec = update_training_record(cid, training_id, body.model_dump(exclude_unset=True))
    except ValueError as exc:
        code = 422 if "must be" in str(exc).lower() else 404
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    return {"status": "ok", "training": rec}


@router.delete("/trainings/{training_id}")
async def delete_training_endpoint(training_id: str, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    if not delete_training_record(cid, training_id):
        raise HTTPException(status_code=404, detail="Training record not found.")
    return {"status": "ok", "deleted": True}


@router.get("/settings")
async def get_report_settings_endpoint(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    return {"status": "ok", "settings": get_report_settings(int(account["company_id"]))}


@router.post("/settings")
async def save_report_settings_endpoint(body: ReportSettingsIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    if body.auto_send_manager_whatsapp and not body.manager_phone.strip():
        raise HTTPException(
            status_code=422,
            detail="Please enter a Manager WhatsApp number before enabling automatic Sunday WhatsApp delivery.",
        )
    if body.auto_send_manager_email and not body.manager_email.strip():
        raise HTTPException(
            status_code=422,
            detail="Please enter a Manager Email address before enabling automatic Sunday Email delivery.",
        )
    return {"status": "ok", "settings": save_report_settings(int(account["company_id"]), body.model_dump())}


@router.post("/sunday-summary/generate")
async def generate_sunday_summary_endpoint(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    enforce_wesal_run_quota(account, action="sunday_summary")
    cid = int(account["company_id"])
    crm_tok = str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request) or ""
    rep = await generate_sunday_weekly_report(
        company_id=cid,
        organization_name=str(account.get("company_name") or "Our Organization"),
        crm_token=crm_tok,
        inbox_rows=_request_inbox_rows(request, cid),
        triggered_by="manual",
    )
    return {"status": "ok", "report": rep}


@router.post("/sunday-summary/generate-stream")
async def generate_sunday_summary_stream_endpoint(request: Request):
    account = require_crm_entitled_context(request, verify_live=False)
    enforce_wesal_run_quota(account, action="sunday_summary")
    cid = int(account["company_id"])
    crm_tok = str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request) or ""
    inb = _request_inbox_rows(request, cid)

    async def event_stream():
        q: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

        async def _progress(step: str, progress: int, label: str) -> None:
            await q.put({"type": "progress", "step": step, "progress": progress, "label": label})

        async def _worker() -> None:
            try:
                rep = await generate_sunday_weekly_report(
                    company_id=cid,
                    organization_name=str(account.get("company_name") or "Our Organization"),
                    crm_token=crm_tok,
                    inbox_rows=inb,
                    triggered_by="manual",
                    progress_cb=_progress,
                )
                await q.put({"type": "done", "progress": 100, "step": "done", "report": rep})
            except Exception as exc:
                await q.put({"type": "error", "message": str(exc) or "Could not generate Sunday summary."})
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


@router.post("/sunday-summary/{report_id}/share-stream")
async def share_sunday_report_stream_endpoint(report_id: str, body: ReportShareIn, request: Request):
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    org_name = str(account.get("company_name") or "Our Organization")
    rep = get_sunday_report_by_id(cid, report_id)
    if not rep:
        raise HTTPException(status_code=404, detail="Sunday report not found.")

    crm_token = str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request) or ""
    estop = is_emergency_stop_active(request, cid)
    ch = "email" if str(body.channel or "").strip().lower() in {"email", "gmail"} else "whatsapp"
    subj = (body.subject or f"Sunday Weekly Executive Summary ({rep.get('week_label')}) — {org_name}").strip()
    msg_txt = (body.body or rep.get("summary_text") or "").strip()

    async def event_stream():
        try:
            async for ev in stream_appointment_share_delivery(
                channel=ch,
                recipient=body.recipient,
                recipient_name=body.recipient_name,
                subject=subj,
                body_text=msg_txt,
                appointment_id=f"wrep_{report_id}",
                mode="invite",
                emergency_stop=estop,
                crm_token=crm_token,
            ):
                yield f"data: {json.dumps(ev)}\n\n"
        except Exception as exc:
            err_ev = build_delivery_error(
                error_code="unexpected_stream_error",
                title="Report Share Failed",
                step="dispatch",
                message=str(exc) or "Failed to share Sunday summary.",
                detail="Check your connected channel settings and retry.",
            )
            yield f"data: {json.dumps(err_ev)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.delete("/sunday-summary/{report_id}")
async def delete_sunday_report_endpoint(report_id: str, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    if not delete_sunday_report(cid, report_id):
        raise HTTPException(status_code=404, detail="Sunday report not found.")
    return {"status": "ok", "deleted": True}


@router.get("/export-xlsx")
async def export_tracking_xlsx_endpoint(request: Request) -> Response:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    crm_tok = str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request) or ""
    xlsx_bytes = await export_tracking_workbook_xlsx(
        company_id=cid,
        organization_name=str(account.get("company_name") or "Organization"),
        crm_token=crm_tok,
        inbox_rows=_request_inbox_rows(request, cid),
    )
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="wesal-referrals-training-sunday-report.xlsx"',
            "Cache-Control": "no-store",
        },
    )
