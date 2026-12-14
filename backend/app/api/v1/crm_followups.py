"""Feature #2 Router: WhatsApp Business Follow-Up Today Tracker Sheet, Meta Templates & Progress Send."""

from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.connectors.crm_client import CrmApiClient
from app.core.security import (
    enforce_wesal_run_quota,
    extract_bearer_token,
    is_emergency_stop_active,
    require_crm_entitled_context,
)
from app.core.utils import role_tier
from app.services.inbox_delivery import build_delivery_error, stream_followup_whatsapp_delivery
from app.services.whatsapp_followup import (
    build_today_followup_sheet,
    export_followup_sheet_csv,
    export_followup_sheet_xlsx,
    generate_ai_followup_draft,
    record_followup_sent_success,
    upsert_followup_entry_state,
    upsert_followup_settings,
)

router = APIRouter(prefix="/api/v1/crm/followups", tags=["WhatsApp Follow-Ups Sheet"])


class FollowupSettingsIn(BaseModel):
    stale_quote_days: int = Field(default=2, ge=0, le=30)
    default_template_name: str = Field(default="", max_length=80)
    preferred_language: str = Field(default="auto", max_length=20)
    daily_limit: int = Field(default=50, ge=1, le=200)
    auto_prepare_morning: bool = True
    include_new_leads: bool = True


class FollowupEntryPatchIn(BaseModel):
    status: str | None = Field(default=None, max_length=24)
    next_followup_date: str | None = Field(default=None, max_length=24)
    snooze_until: str | None = Field(default=None, max_length=24)
    note: str | None = Field(default=None, max_length=500)
    selected_template: str | None = Field(default=None, max_length=80)
    draft_body: str | None = Field(default=None, max_length=2000)


class FollowupDraftIn(BaseModel):
    tone: str = Field(default="polite_english", max_length=40)
    lead_name: str = Field(default="", max_length=120)
    company: str = Field(default="", max_length=120)
    reason_today: str = Field(default="", max_length=300)
    quote_number: str = Field(default="", max_length=80)
    stage: str = Field(default="", max_length=60)


class FollowupSendStreamIn(BaseModel):
    recipient: str = Field(..., min_length=5, max_length=40)
    recipient_name: str = Field(default="Customer", max_length=120)
    lead_id: int | None = None
    quote_id: int | None = None
    body: str = Field(default="", max_length=2000)
    template_name: str = Field(default="", max_length=80)
    template_language: str = Field(default="en_US", max_length=20)
    template_params: list[str] = Field(default_factory=list, max_length=10)


def _client_and_inbox(account: dict[str, Any], request: Request) -> tuple[CrmApiClient | None, list[dict[str, Any]]]:
    cid = int(account.get("company_id") or 0)
    crm_token = str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request) or ""
    client = (
        CrmApiClient(
            crm_token=crm_token,
            company_id=cid,
            request_id=request.headers.get("x-request-id") or None,
        )
        if crm_token
        else None
    )
    getter = getattr(request.app.state, "get_company_inbox_rows", None)
    rows = getter(cid) if callable(getter) else []
    return client, rows


@router.get("/sheet")
async def get_followup_sheet_endpoint(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    client, inbox_rows = _client_and_inbox(account, request)
    org_name = str(account.get("company_name") or "Our Team")
    sheet = await build_today_followup_sheet(
        company_id=cid,
        client=client,
        inbox_rows=inbox_rows,
        organization_name=org_name,
    )
    return {"status": "ok", **sheet}


@router.put("/settings")
def update_followup_settings_endpoint(body: FollowupSettingsIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    if role_tier(account) == "member":
        raise HTTPException(
            status_code=403,
            detail="Only Managers or Workspace Admins can change company follow-up settings.",
        )
    cid = int(account["company_id"])
    actor = str(account.get("name") or account.get("email") or "Manager")
    saved = upsert_followup_settings(cid, body.model_dump(), actor_name=actor)
    return {"status": "ok", "settings": saved}


@router.get("/export")
async def export_followup_sheet_endpoint(request: Request, format: str = "xlsx") -> Response:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    client, inbox_rows = _client_and_inbox(account, request)
    org_name = str(account.get("company_name") or "Our Team")
    sheet = await build_today_followup_sheet(
        company_id=cid,
        client=client,
        inbox_rows=inbox_rows,
        organization_name=org_name,
    )
    stamp = datetime.now().strftime("%Y-%m-%d")
    if format.strip().lower() == "csv":
        csv_bytes = export_followup_sheet_csv(sheet)
        fname = f"wesal-whatsapp-followups-{stamp}.csv"
        return Response(
            content=csv_bytes,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{fname}"',
                "X-Content-Type-Options": "nosniff",
            },
        )
    xlsx_bytes = export_followup_sheet_xlsx(sheet, organization_name=org_name)
    fname = f"wesal-whatsapp-followups-{stamp}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{fname}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.patch("/{followup_key}")
def patch_followup_entry_endpoint(followup_key: str, body: FollowupEntryPatchIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    updates: dict[str, Any] = {}
    if body.status is not None:
        st = body.status.strip().lower()
        if st not in {"due", "sent", "replied", "snoozed", "done"}:
            raise HTTPException(status_code=422, detail="Invalid follow-up status.")
        updates["status"] = st
        if st == "done":
            updates["done_date"] = date.today().isoformat()
        elif st == "due":
            updates["done_date"] = ""
            updates["snooze_until"] = ""
    if body.next_followup_date is not None:
        updates["next_followup_date"] = body.next_followup_date.strip()[:24]
    if body.snooze_until is not None:
        updates["snooze_until"] = body.snooze_until.strip()[:24]
        if updates["snooze_until"]:
            updates["next_followup_date"] = updates["snooze_until"]
    if body.note is not None:
        updates["note"] = body.note.strip()[:500]
    if body.selected_template is not None:
        updates["selected_template"] = body.selected_template.strip()[:80]
    if body.draft_body is not None:
        updates["draft_body"] = body.draft_body.strip()[:2000]
    saved = upsert_followup_entry_state(cid, followup_key, updates)
    return {"status": "ok", "entry": saved}


@router.post("/{followup_key}/draft")
async def generate_followup_draft_endpoint(
    followup_key: str,
    body: FollowupDraftIn,
    request: Request,
) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    enforce_wesal_run_quota(account, action="followup_draft", metadata={"followup_key": followup_key})
    cid = int(account["company_id"])
    sender_user = str(account.get("name") or "Sales Team")
    org_name = str(account.get("company_name") or "Our Team")
    res = await generate_ai_followup_draft(
        lead_name=body.lead_name,
        company=body.company,
        reason_today=body.reason_today,
        quote_number=body.quote_number,
        stage=body.stage,
        tone=body.tone,
        sender_user=sender_user,
        organization_name=org_name,
    )
    upsert_followup_entry_state(cid, followup_key, {"draft_body": res["draft"]})
    return {"status": "ok", **res}


@router.post("/{followup_key}/send-stream")
async def send_followup_whatsapp_stream_endpoint(
    followup_key: str,
    body: FollowupSendStreamIn,
    request: Request,
):
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    crm_token = str(getattr(request.state, "crm_token_cache", "") or "") or extract_bearer_token(request) or ""
    actor = str(account.get("name") or account.get("email") or "Sales Team")
    estop = is_emergency_stop_active(request, cid)

    if body.body.strip():
        upsert_followup_entry_state(
            cid,
            followup_key,
            {
                "draft_body": body.body.strip(),
                "selected_template": body.template_name.strip(),
            },
        )

    def _on_delivered(delivery_info: dict[str, Any]) -> dict[str, Any]:
        updated_entry = record_followup_sent_success(
            company_id=cid,
            followup_key=followup_key,
            lead_id=body.lead_id,
            recipient=body.recipient,
            body_text=str(delivery_info.get("draft") or body.body),
            template_name=body.template_name.strip(),
            delivery_info=delivery_info,
            actor_name=actor,
        )
        recorder = getattr(request.app.state, "record_company_log", None)
        if callable(recorder):
            recorder(
                f"[whatsapp-followup] {body.recipient_name} ({body.recipient})",
                str(delivery_info.get("draft") or body.body),
                "whatsapp_template" if body.template_name.strip() else "whatsapp_followup",
            )
        return updated_entry

    async def event_stream():
        try:
            async for ev in stream_followup_whatsapp_delivery(
                followup_key=followup_key,
                recipient=body.recipient,
                recipient_name=body.recipient_name,
                body_text=body.body,
                template_name=body.template_name,
                template_language=body.template_language,
                template_params=body.template_params,
                lead_id=body.lead_id,
                quote_id=body.quote_id,
                emergency_stop=estop,
                crm_token=crm_token,
                on_success=_on_delivered,
            ):
                yield f"data: {json.dumps(ev)}\n\n"
        except Exception as exc:
            err_ev = build_delivery_error(
                error_code="unexpected_stream_error",
                title="WhatsApp Follow-Up Interrupted",
                message="An unexpected error interrupted sending. Your draft is safe; please retry.",
                detail=str(exc),
                channel="whatsapp",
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
