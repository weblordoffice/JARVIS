"""Authenticated Wesal.ai proxy endpoints for CRM Management Copilot (All 96 tools & Cards)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.connectors.crm_client import CrmApiClient, CrmClientError
from app.core.security import (
    enforce_wesal_run_quota,
    is_emergency_stop_active,
    require_crm_entitled_context,
    resolve_crm_request_client,
)
from app.services.crm_copilot_store import copilot_store
from app.services.crm_guardrail import check_crm_guardrail
from app.services.voice_intents import detect_voice_style

router = APIRouter(prefix="/api/v1/crm/copilot", tags=["CRM Management Copilot Bridge"])


class CopilotAskIn(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    session_id: int | None = None


class CopilotConfirmIn(BaseModel):
    token: str = Field(..., min_length=1)
    nonce: str = ""
    decision: str = "execute"
    action_name: str = ""
    entity_id: int = 0
    params: dict[str, Any] = Field(default_factory=dict)


def _authenticated_client(request: Request) -> tuple[dict[str, Any], CrmApiClient]:
    return resolve_crm_request_client(request, verify_live=False, require_user_id=True, client_cls=CrmApiClient)


@router.get("/tools")
async def get_copilot_tools(request: Request) -> dict[str, Any]:
    _, client = _authenticated_client(request)
    try:
        res = await client.copilot_tools()
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return {"status": "ok", "data": res.get("data") or {}}


@router.get("/history")
async def get_copilot_history(request: Request, limit: int = 30) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    if not account.get("company_id") or not account.get("crm_user_id"):
        raise HTTPException(status_code=403, detail="CRM user identity missing for this session.")
    turns = copilot_store.list_turns(
        company_id=int(account["company_id"]),
        crm_user_id=int(account["crm_user_id"]),
        limit=limit,
    )
    return {"status": "ok", "turns": turns}


@router.delete("/history")
async def clear_copilot_history(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    if not account.get("company_id") or not account.get("crm_user_id"):
        raise HTTPException(status_code=403, detail="CRM user identity missing for this session.")
    deleted = copilot_store.clear_turns(
        company_id=int(account["company_id"]),
        crm_user_id=int(account["crm_user_id"]),
    )
    return {"status": "ok", "deleted": deleted}


@router.post("/ask")
async def ask_copilot(body: CopilotAskIn, request: Request) -> dict[str, Any]:
    account, client = _authenticated_client(request)
    company_id = int(account["company_id"])
    crm_user_id = int(account["crm_user_id"])

    query = body.query.strip()
    if not query:
        raise HTTPException(status_code=422, detail="Query cannot be empty.")

    org_name = str(account.get("company_name") or "").strip()
    guard = check_crm_guardrail(query, organization_name=org_name, style=detect_voice_style(query, "auto"))
    if guard is not None:
        guard_payload = {
            "success": True,
            "answer": guard["reply"],
            "tool_call": {
                "name": "wesal-domain-guardrail",
                "mode": "read_only",
                "domain": "guardrail",
                "summary": f"Out-of-scope request blocked for {org_name or 'CRM workspace'}.",
            },
            "guardrail_blocked": True,
            "follow_up_pills": ["Show hot leads", "Pending approvals", "Today's quotations"],
        }
        saved_turn = copilot_store.append_turn(
            company_id=company_id,
            crm_user_id=crm_user_id,
            query=query,
            payload=guard_payload,
        )
        return {"status": "ok", "turn": saved_turn, "payload": guard_payload}

    session_id = body.session_id or copilot_store.get_latest_crm_session_id(
        company_id=company_id,
        crm_user_id=crm_user_id,
    )

    enforce_wesal_run_quota(account, action="copilot_ask")

    try:
        res = await client.copilot_ask(query, session_id=session_id)
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    payload = res.get("data") if isinstance(res.get("data"), dict) else {}
    saved_turn = copilot_store.append_turn(
        company_id=company_id,
        crm_user_id=crm_user_id,
        query=query,
        payload=payload,
    )
    return {"status": "ok", "turn": saved_turn, "payload": payload}


@router.post("/confirm")
async def confirm_copilot_action(body: CopilotConfirmIn, request: Request) -> dict[str, Any]:
    account, client = _authenticated_client(request)
    company_id = int(account["company_id"])
    crm_user_id = int(account["crm_user_id"])

    decision = (body.decision or "execute").strip().lower()
    if decision != "dismiss" and is_emergency_stop_active(request, company_id):
        raise HTTPException(
            status_code=403,
            detail="Emergency stop is active in Wesal.ai. Disable Emergency Stop before executing mutating CRM actions.",
        )

    try:
        res = await client.copilot_confirm(
            token=body.token,
            nonce=body.nonce,
            decision=decision,
            action_name=body.action_name,
            entity_id=body.entity_id,
            params=body.params,
        )
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    result = res.get("data") if isinstance(res.get("data"), dict) else res
    new_status = "dismissed" if decision == "dismiss" else ("executed" if result.get("success", True) else "failed")
    copilot_store.mark_confirmation_status(
        company_id=company_id,
        crm_user_id=crm_user_id,
        token=body.token,
        status=new_status,
        result_message=str(result.get("message") or ""),
    )
    return {"status": "ok", "result": result, "confirm_status": new_status}
