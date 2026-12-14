"""Day 12 Endpoints: Company Reusable Message Templates & Hinglish Voice Intent Helper."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.security import require_crm_entitled_context
from app.core.utils import role_tier
from app.services.message_templates import (
    list_company_templates,
    render_template_text,
    upsert_company_template,
)
from app.services.voice_intents import normalize_hinglish_voice_command

router = APIRouter(prefix="/api/v1/crm", tags=["CRM Templates & Hinglish Helpers"])


class TemplateUpsertIn(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    category: str | None = Field(default=None, max_length=40)
    channel: str | None = Field(default=None, max_length=20)
    body: str = Field(..., min_length=1, max_length=3000)


class TemplateApplyIn(BaseModel):
    customer_name: str = Field("", max_length=120)
    quote_number: str = Field("", max_length=80)
    po_number: str = Field("", max_length=80)
    amount: str = Field("", max_length=80)
    differences: str = Field("", max_length=1000)


class VoiceNormalizeIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=500)


@router.get("/templates")
def list_templates_endpoint(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    tier = role_tier(account)
    return {
        "status": "ok",
        "templates": list_company_templates(cid),
        "can_edit": tier in {"admin", "manager"},
    }


@router.put("/templates/{template_key}")
def save_template_endpoint(template_key: str, body: TemplateUpsertIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    tier = role_tier(account)
    if tier == "member":
        raise HTTPException(
            status_code=403,
            detail="Only Managers or Workspace Admins can edit shared company templates.",
        )
    actor = str(account.get("name") or account.get("email") or "Admin")
    try:
        saved = upsert_company_template(
            company_id=cid,
            template_key=template_key,
            actor_name=actor,
            title=body.title,
            category=body.category,
            channel=body.channel,
            body=body.body,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", "template": saved, "templates": list_company_templates(cid)}


@router.post("/templates/{template_key}/apply")
def apply_template_endpoint(template_key: str, body: TemplateApplyIn, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    templates = list_company_templates(cid)
    tpl = next((t for t in templates if t.get("template_key") == template_key), None)
    if not tpl:
        raise HTTPException(status_code=404, detail="Template not found.")
    rendered = render_template_text(
        str(tpl.get("body") or ""),
        {
            "customer_name": body.customer_name,
            "quote_number": body.quote_number,
            "po_number": body.po_number,
            "amount": body.amount,
            "differences": body.differences,
            "sender_name": str(account.get("name") or "Sales Team"),
            "company_name": str(account.get("company_name") or ""),
        },
    )
    return {"status": "ok", "template": tpl, "rendered_body": rendered}


@router.post("/voice/normalize")
def normalize_voice_endpoint(body: VoiceNormalizeIn, request: Request) -> dict[str, Any]:
    require_crm_entitled_context(request, verify_live=False)
    return {"status": "ok", **normalize_hinglish_voice_command(body.text)}
