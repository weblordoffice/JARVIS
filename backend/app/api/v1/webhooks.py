"""Signed CRM webhook receiver endpoint (F-03)."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request

from app.services.webhook_receiver import (
    ingest_crm_event,
    process_inbound_po_event,
    should_auto_ingest_po_event,
    verify_webhook_signature,
)

router = APIRouter(prefix="/api/v1/webhooks", tags=["CRM Webhooks"])


@router.post("/crm-events")
async def receive_crm_event(request: Request, background_tasks: BackgroundTasks) -> dict[str, Any]:
    raw_body = await request.body()
    verify_webhook_signature(
        raw_body,
        request.headers.get("x-wesal-timestamp"),
        request.headers.get("x-wesal-signature"),
    )
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Malformed webhook JSON payload.") from exc

    if not isinstance(payload, dict):
        raise HTTPException(status_code=422, detail="Webhook body must be a JSON object.")

    result = ingest_crm_event(payload)
    if (
        not result.get("deduplicated")
        and not result.get("ignored_loop")
        and should_auto_ingest_po_event(int(payload["company_id"]), payload)[0]
    ):
        background_tasks.add_task(
            process_inbound_po_event,
            int(payload["company_id"]),
            payload,
            preassigned_case_id=str(result.get("case_id") or "") or None,
        )
    return {"status": "ok", **result}
