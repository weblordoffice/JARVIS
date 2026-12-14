"""Authenticated Wesal.ai proxy endpoints for authorized live CRM read & safe action access."""

from __future__ import annotations

import secrets
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.connectors.crm_client import CrmApiClient, CrmClientError
from app.core.security import is_emergency_stop_active, resolve_crm_request_client

router = APIRouter(prefix="/api/v1/crm", tags=["Authorized CRM Read"])


class LeadCreateIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    mobile: str = Field("", max_length=20)
    email: str = Field("", max_length=120)
    company: str = Field("", max_length=120)
    lead_type: int | None = None
    source: str = Field("Wesal.ai", max_length=100)
    lead_value: str = Field("", max_length=40)
    status: str = Field("New Lead", max_length=60)
    assigned_to: int | None = None
    city: str = Field("", max_length=100)
    state: str = Field("", max_length=100)
    pin_code: str = Field("", max_length=20)
    gst: str = Field("", max_length=100)
    address: str = Field("", max_length=1000)
    description: str = Field("", max_length=4000)
    note: str = Field("", max_length=1000)


class LeadUpdateIn(BaseModel):
    status: str | None = Field(default=None, max_length=60)
    expected_version: int | None = None
    lead_value: str | None = Field(default=None, max_length=40)
    note: str | None = Field(default=None, max_length=1000)
    city: str | None = Field(default=None, max_length=80)


class TaskUpdateIn(BaseModel):
    status: str | None = Field(default=None, max_length=40)
    priority: str | None = Field(default=None, max_length=20)
    expected_version: int | None = None
    title: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=1500)


class ActivityCreateIn(BaseModel):
    lead_id: int = Field(..., ge=1)
    title: str = Field(..., min_length=1, max_length=255)
    activity_type: str = Field("note", max_length=40)
    description: str = Field("", max_length=1500)


class TaskCreateIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: str = Field("", max_length=1500)
    entity_type: str = Field("lead", max_length=40)
    entity_id: int = Field(0, ge=0)
    priority: str = Field("medium", max_length=20)
    due_at: str = Field("", max_length=60)


def _client_for_request(request: Request) -> CrmApiClient:
    _, client = resolve_crm_request_client(request, verify_live=False, client_cls=CrmApiClient)
    if request.query_params.get("refresh") == "1" or request.headers.get("x-bypass-cache", "").strip() == "1":
        client.bypass_cache = True
    return client


def _mutating_client_for_request(request: Request) -> tuple[dict[str, Any], CrmApiClient, str]:
    account, client = resolve_crm_request_client(
        request, verify_live=False, require_user_id=True, client_cls=CrmApiClient
    )
    cid = int(account["company_id"])
    if is_emergency_stop_active(request, cid):
        raise HTTPException(
            status_code=403,
            detail="Emergency stop is active in your organization. Disable Emergency Stop before modifying CRM records.",
        )
    idem_key = (request.headers.get("idempotency-key") or "").strip() or f"wesal_{secrets.token_hex(12)}"
    return account, client, idem_key


async def _forward(coro):
    try:
        return await coro
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.get("/search")
async def search_crm_entities(request: Request, q: str = "", types: str = "", limit: int = 50) -> dict:
    client = _client_for_request(request)
    type_list = [t.strip() for t in types.split(",") if t.strip()] if types else None
    return await _forward(client.search_entities(q, types=type_list, limit=limit))


@router.get("/leads")
async def list_crm_leads(
    request: Request,
    limit: int = 250,
    status: str = "",
    q: str = "",
    offset: int = 0,
) -> dict:
    client = _client_for_request(request)
    return await _forward(client.list_leads(limit=limit, status=status, query=q, offset=offset))


@router.get("/leads/meta")
async def get_crm_lead_meta(request: Request) -> dict:
    client = _client_for_request(request)
    return await _forward(client.get_lead_meta())


@router.get("/leads/{lead_id}")
async def get_crm_lead(lead_id: int, request: Request) -> dict:
    client = _client_for_request(request)
    return await _forward(client.get_lead(lead_id))


@router.get("/quotations")
async def list_crm_quotations(request: Request, limit: int = 200, status: str = "", q: str = "") -> dict:
    client = _client_for_request(request)
    return await _forward(client.list_quotations(limit=limit, status=status, query=q))


@router.get("/quotations/{quote_id}")
async def get_crm_quotation(quote_id: int, request: Request) -> dict:
    client = _client_for_request(request)
    return await _forward(client.get_quotation(quote_id))


@router.get("/quotations/{quote_id}/items")
async def get_crm_quotation_items(quote_id: int, request: Request) -> dict:
    client = _client_for_request(request)
    return await _forward(client.get_quotation_items(quote_id))


@router.get("/orders")
async def list_crm_orders(request: Request, limit: int = 200, status: str = "", q: str = "") -> dict:
    client = _client_for_request(request)
    return await _forward(client.list_orders(limit=limit, status=status, query=q))


@router.get("/orders/{order_id}")
async def get_crm_order(order_id: int, request: Request) -> dict:
    client = _client_for_request(request)
    return await _forward(client.get_order(order_id))


@router.get("/documents/{doc_id}")
async def get_crm_document(doc_id: int, request: Request) -> dict:
    client = _client_for_request(request)
    return await _forward(client.get_document(doc_id))


@router.get("/channels/status")
async def get_crm_channels_status(request: Request) -> dict:
    client = _client_for_request(request)
    return await _forward(client.get_channel_status())


@router.get("/messages")
async def list_crm_messages(request: Request, case_id: str = "", limit: int = 30) -> dict:
    client = _client_for_request(request)
    return await _forward(client.list_messages(case_id=case_id, limit=max(1, min(100, int(limit or 30)))))


@router.get("/messages/email-inbox")
async def sync_crm_email_inbox(request: Request, limit: int = 15) -> dict:
    client = _client_for_request(request)
    return await _forward(client.fetch_email_inbox(limit=max(1, min(25, int(limit or 15)))))


@router.post("/leads")
async def create_crm_lead(body: LeadCreateIn, request: Request) -> dict:
    _, client, idem_key = _mutating_client_for_request(request)
    payload = {k: v for k, v in body.model_dump().items() if v is not None and str(v).strip() != ""}
    payload["name"] = body.name.strip()
    if not payload.get("mobile") and not payload.get("email"):
        raise HTTPException(status_code=422, detail="Please enter at least a mobile number or email address.")
    return await _forward(client.create_lead(payload, idempotency_key=idem_key))


@router.patch("/leads/{lead_id}")
async def update_crm_lead(lead_id: int, body: LeadUpdateIn, request: Request) -> dict:
    _, client, idem_key = _mutating_client_for_request(request)
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if "expected_version" not in updates or not updates["expected_version"]:
        current = await _forward(client.get_lead(lead_id))
        cur_data = current.get("data") if isinstance(current.get("data"), dict) else current
        updates["expected_version"] = int((cur_data or {}).get("record_version") or 1)
    return await _forward(client.update_lead(lead_id, updates, idempotency_key=idem_key))


@router.post("/activities")
async def create_crm_activity(body: ActivityCreateIn, request: Request) -> dict:
    _, client, idem_key = _mutating_client_for_request(request)
    return await _forward(client.create_activity(body.model_dump(), idempotency_key=idem_key))


@router.get("/tasks")
async def list_crm_tasks(request: Request, limit: int = 50, status: str = "", q: str = "") -> dict:
    client = _client_for_request(request)
    return await _forward(client.list_tasks(limit=limit, status=status, query=q))


@router.post("/tasks")
async def create_crm_task(body: TaskCreateIn, request: Request) -> dict:
    _, client, idem_key = _mutating_client_for_request(request)
    payload = body.model_dump()
    if not payload.get("due_at"):
        payload.pop("due_at", None)
    return await _forward(client.create_task(payload, idempotency_key=idem_key))


@router.patch("/tasks/{task_id}")
async def update_crm_task(task_id: int, body: TaskUpdateIn, request: Request) -> dict:
    _, client, idem_key = _mutating_client_for_request(request)
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=422, detail="At least one field to update is required.")
    if "expected_version" not in updates or not updates["expected_version"]:
        current = await _forward(client.get_task(task_id))
        cur_data = current.get("data") if isinstance(current.get("data"), dict) else current
        updates["expected_version"] = int((cur_data or {}).get("record_version") or 1)
    return await _forward(client.update_task(task_id, updates, idempotency_key=idem_key))
