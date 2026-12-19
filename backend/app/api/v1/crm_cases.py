"""Day 3 & Day 4 Company-Scoped Cases, PO Checker, Durable Workflows & Event Sync Endpoints."""

from __future__ import annotations

import secrets
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field

from app.connectors.crm_client import CrmApiClient, CrmClientError
from app.core.config import get_settings
from app.core.db import store
from app.core.security import is_emergency_stop_active, require_crm_entitled_context, resolve_crm_request_client
from app.core.utils import role_tier
from app.services.case_orchestrator import (
    _hydrate_case_detail,
    draft_mismatch_clarification,
    get_case_document,
    ingest_and_analyze_case,
    override_case_finding,
    recheck_case,
    select_case_candidate,
)
from app.services.doc_extractor import build_simple_po_pdf
from app.services.event_poller import sync_missed_events_for_company
from app.services.exception_recovery import list_company_exceptions
from app.services.po_checker_settings import get_po_checker_settings, upsert_po_checker_settings
from app.services.sla_monitor import evaluate_company_slas
from app.services.workflow_engine import create_workflow_run, execute_run_to_completion
from app.services.workflow_orchestrator import (
    advance_handoff_task_status,
    decide_and_execute_approval,
    resume_case_workflow,
    stage_case_customer_reply,
    start_case_workflow,
    submit_clarification_reply,
)

router = APIRouter(prefix="/api/v1/crm", tags=["CRM Cases, PO Checker & Workflows"])


class ExecuteTaskIn(BaseModel):
    lead_id: int = Field(..., gt=0)
    title: str = Field(..., min_length=1, max_length=255)
    description: str = ""
    priority: str = "medium"
    activity_note: str = ""


class SelectCandidateIn(BaseModel):
    entity_type: str = Field(..., min_length=1, max_length=40)
    entity_id: int = Field(..., gt=0)


class OverrideFindingIn(BaseModel):
    corrected_value: str = Field(..., max_length=500)


class ApprovalDecisionIn(BaseModel):
    decision: str = Field(..., pattern="^(approved|rejected)$")
    reason: str = Field("", max_length=500)


class HandoffStatusIn(BaseModel):
    status: str = Field(..., pattern="^(accepted|in_progress|completed)$")


class CaseReplyIn(BaseModel):
    channel: str = Field("whatsapp", pattern="^(whatsapp|email)$")
    recipient: str = Field("", max_length=255)
    subject: str = Field("", max_length=255)
    body: str = Field(..., min_length=1, max_length=4000)


class ClarificationReplyIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    sender_handle: str = Field("", max_length=255)


class DraftMismatchReplyIn(BaseModel):
    language: str = Field("english", pattern="^(english|hinglish|friendly_hinglish|short_whatsapp)$")
    channel: str = Field("", max_length=20)
    recipient: str = Field("", max_length=255)
    stage_approval: bool = False


class PoCheckerSettingsIn(BaseModel):
    setup_mode: str = Field("automated", pattern="^(automated|manual)$")
    auto_ingest_whatsapp: bool = True
    auto_ingest_text_po: bool = True
    strict_pdf_only: bool = False
    notify_on_ready: bool = True
    notify_on_mismatch: bool = True


_MAX_UPLOAD_BYTES = 10 * 1024 * 1024


def _crm_client_from_request(request: Request, *, verify_live: bool = False) -> tuple[dict[str, Any], CrmApiClient]:
    return resolve_crm_request_client(request, verify_live=verify_live, client_cls=CrmApiClient)


def _strip_id(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: v for k, v in r.items() if k != "_id"} for r in rows]


@router.get("/cases")
def list_company_cases(request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    rows = _strip_id(list(store.business_cases.find({"company_id": cid})))
    rows.sort(key=lambda r: str(r.get("updated_at") or ""), reverse=True)
    return {"status": "ok", "company_id": cid, "cases": rows, "settings": get_po_checker_settings(cid)}


@router.get("/cases/settings")
def get_po_checker_settings_endpoint(request: Request) -> dict[str, Any]:
    """Return company PO Checker setup mode (Automated vs Manual) and integration readiness."""
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    cfg = get_po_checker_settings(cid)
    auto_cases = [c for c in store.business_cases.find({"company_id": cid}) if c.get("auto_ingested")]
    auto_cases.sort(key=lambda r: str(r.get("updated_at") or ""), reverse=True)
    app_settings = get_settings()
    return {
        "status": "ok",
        "company_id": cid,
        "can_edit": role_tier(account) != "member",
        "settings": cfg,
        "automation_health": {
            "crm_base_configured": bool(app_settings.crm_base_url),
            "internal_service_key_ready": bool(app_settings.internal_service_key),
            "auto_cases_count": len(auto_cases),
            "last_auto_case_at": str(auto_cases[0].get("updated_at") or "") if auto_cases else "",
        },
    }


@router.put("/cases/settings")
def update_po_checker_settings_endpoint(body: PoCheckerSettingsIn, request: Request) -> dict[str, Any]:
    """Save company PO Checker setup mode (Automated vs Manual) — Managers & Admins only."""
    account = require_crm_entitled_context(request, verify_live=False)
    if role_tier(account) == "member":
        raise HTTPException(
            status_code=403,
            detail="Only Managers or Workspace Admins can switch PO Checker between Automated and Manual setup.",
        )
    cid = int(account["company_id"])
    actor = str(account.get("name") or account.get("email") or "Workspace Admin")
    try:
        saved = upsert_po_checker_settings(cid, body.model_dump(), actor_name=actor)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", "settings": saved, "can_edit": True}


@router.post("/cases/intake")
async def intake_case_or_po(
    request: Request,
    text: str = Form(""),
    channel: str = Form("manual"),
    sender_name: str = Form(""),
    sender_handle: str = Form(""),
    quote_id: str = Form(""),
    file: UploadFile | None = File(None),
) -> dict[str, Any]:
    """Day 4 J-101/J-102/J-103: Check an incoming message or uploaded Customer PO PDF against CRM."""
    account, client = _crm_client_from_request(request)
    cid = int(account["company_id"])
    uid = int(account.get("crm_user_id") or 0)

    # Support JSON body seamlessly alongside multipart/form-data
    ctype = (request.headers.get("content-type") or "").lower()
    body_text = text
    body_channel = channel
    body_sender_name = sender_name
    body_sender_handle = sender_handle
    raw_qid = quote_id.strip()
    explicit_qid: int | None = int(raw_qid) if raw_qid.isdigit() else None

    if "application/json" in ctype:
        try:
            raw = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Could not read the submitted details cleanly.") from exc
        if isinstance(raw, dict):
            body_text = str(raw.get("text") or "")
            body_channel = str(raw.get("channel") or "manual")
            body_sender_name = str(raw.get("sender_name") or "")
            body_sender_handle = str(raw.get("sender_handle") or "")
            if raw.get("quote_id"):
                raw_qid = str(raw["quote_id"]).strip()
                explicit_qid = int(raw_qid) if raw_qid.isdigit() else None

    if raw_qid and explicit_qid is None and raw_qid.lower() not in body_text.lower():
        body_text = f"Quote Reference: {raw_qid}\n{body_text}".strip()

    pdf_bytes: bytes | None = None
    filename = ""
    if file is not None and file.filename:
        filename = file.filename.strip()
        pdf_bytes = await file.read(_MAX_UPLOAD_BYTES + 1)
        if len(pdf_bytes) == 0:
            raise HTTPException(
                status_code=422,
                detail=f"The uploaded file '{filename}' is empty (0 bytes). Please choose a valid Customer PO PDF.",
            )
        if len(pdf_bytes) > _MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail="PDF file is too large (maximum 10 MB). Please upload a smaller file.",
            )
        ctype_file = (file.content_type or "").lower()
        has_pdf_header = pdf_bytes.lstrip().startswith(b"%PDF")
        is_pdf_ext = filename.lower().endswith(".pdf") or ("pdf" in ctype_file)
        if not has_pdf_header and not is_pdf_ext:
            raise HTTPException(
                status_code=422,
                detail=f"Only PDF files (.pdf) are supported. '{filename}' is not a valid Customer PO PDF.",
            )

    if not body_text.strip() and not pdf_bytes:
        raise HTTPException(status_code=422, detail="Please enter message text or upload a Customer PO PDF.")

    try:
        detail = await ingest_and_analyze_case(
            company_id=cid,
            crm_user_id=uid,
            client=client,
            text=body_text,
            pdf_bytes=pdf_bytes,
            filename=filename,
            channel=body_channel,
            sender_name=body_sender_name,
            sender_handle=body_sender_handle,
            explicit_quote_id=explicit_qid,
        )
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return {"status": "ok", **detail}


@router.get("/cases/sample-po/{quote_id}")
async def download_sample_po_for_quote(quote_id: int, request: Request, mode: str = "mismatch") -> Response:
    """Generate a company-scoped Sample Customer PO PDF against a live CRM quotation for safe testing."""
    _, client = _crm_client_from_request(request)
    try:
        res = await client.get_quotation(quote_id)
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    q = res.get("data") or {}
    if not isinstance(q, dict) or not q.get("id"):
        raise HTTPException(status_code=404, detail="Quotation not found in your CRM company.")

    items = list(q.get("items") or [])
    first = items[0] if items and isinstance(items[0], dict) else {}
    q_no = str(q.get("quote_number") or f"QT-{quote_id}")
    cust = str(q.get("customer_name") or "Customer")
    comp = str(q.get("customer_company") or "")
    cust_line = f"{cust} ({comp})" if comp else cust
    p_code = str(first.get("product_code") or "").strip()
    p_name = str(first.get("product_name") or first.get("description") or "Standard Item").strip()
    qty = float(first.get("quantity") or 1)
    qty_disp = str(int(qty)) if qty.is_integer() else f"{qty:.2f}"
    unit = str(first.get("unit") or "Nos").strip()
    live_rate = float(first.get("rate") or 1000)

    is_mismatch = mode.strip().lower() != "ready"
    rate = round(live_rate - 150.0 if live_rate > 200 else live_rate + 150.0, 2) if is_mismatch else live_rate
    prefix = f"{p_code} | " if p_code else ""

    lines = [
        "PURCHASE ORDER",
        f"Customer PO No: PO-TEST-{quote_id}-{'BAD' if is_mismatch else 'OK'}",
        f"Quote Reference: {q_no}",
        f"Customer: {cust_line}",
        "Delivery Date: 2026-12-28",
        "Payment Terms: Net 30 Days",
        "Items:",
        f"{prefix}{p_name} | {qty_disp} {unit} | Rs. {rate:.2f}",
    ]
    pdf_bytes = build_simple_po_pdf(lines)
    safe_ref = "".join(ch for ch in q_no if ch.isalnum() or ch in "-_") or str(quote_id)
    tag = "Mismatch" if is_mismatch else "Ready"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="PO-{tag}-{safe_ref}.pdf"'},
    )


@router.get("/cases/{case_id}/document")
def download_case_document_preview(case_id: str, request: Request) -> Response:
    """Serve company-scoped uploaded Customer PO PDF inline for split-screen proof preview."""
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    doc = get_case_document(cid, case_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Case not found in this workspace.")
    if doc.get("missing_file"):
        raise HTTPException(status_code=404, detail="No uploaded PO PDF attached to this case.")
    return Response(
        content=doc["content"],
        media_type=doc["content_type"],
        headers={
            "Content-Disposition": f'inline; filename="{doc["filename"]}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/cases/{case_id}/draft-mismatch-reply")
async def draft_case_mismatch_reply(
    case_id: str,
    body: DraftMismatchReplyIn,
    request: Request,
) -> dict[str, Any]:
    """Day 11: Draft a polite customer clarification listing exact PO diffs (optionally stage for approval)."""
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    res = draft_mismatch_clarification(
        company_id=cid,
        case_id=case_id,
        language=body.language,
        actor_name=str(account.get("name") or ""),
        company_name=str(account.get("company_name") or ""),
    )
    if res is None:
        raise HTTPException(status_code=404, detail="Case not found in this workspace.")

    channel = body.channel.strip().lower() or res["channel"]
    recipient = body.recipient.strip() or res["recipient"]
    res["channel"] = channel
    res["recipient"] = recipient

    if body.stage_approval:
        if is_emergency_stop_active(request, cid):
            raise HTTPException(status_code=403, detail="Emergency stop is active. Outbound messages paused.")
        _, client = _crm_client_from_request(request)
        try:
            appr = await stage_case_customer_reply(
                company_id=cid,
                client=client,
                case_id=case_id,
                channel=channel,
                recipient=recipient,
                body_text=res["draft"],
                subject=res["subject"],
            )
        except CrmClientError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        res["staged"] = True
        res["approval"] = appr

    return {"status": "ok", **res}


@router.get("/cases/{case_id}")
async def get_case_detail(case_id: str, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    detail = _hydrate_case_detail(cid, case_id)
    if not detail.get("case"):
        raise HTTPException(status_code=404, detail="Case not found in this workspace.")
    approvals: list[dict[str, Any]] = []
    messages: list[dict[str, Any]] = []
    crm_token = str(getattr(request.state, "crm_token_cache", "") or "")
    if crm_token:
        client = CrmApiClient(
            crm_token=crm_token,
            company_id=cid,
            request_id=request.headers.get("x-request-id") or None,
        )
        try:
            a_res = await client.list_approvals(case_id=case_id, limit=20)
            approvals = (a_res.get("data") or {}).get("items") or []
        except CrmClientError:
            approvals = []
        try:
            m_res = await client.list_messages(case_id=case_id, limit=20)
            messages = (m_res.get("data") or {}).get("items") or []
        except CrmClientError:
            messages = []
    sla_info = evaluate_company_slas(cid)
    case_exc = [e for e in list_company_exceptions(cid, status="open") if e.get("case_id") == case_id]
    return {
        "status": "ok",
        **detail,
        "approvals": approvals,
        "messages": messages,
        "sla_timer": sla_info["case_timers"].get(case_id),
        "exceptions": case_exc,
    }


@router.post("/cases/{case_id}/select-candidate")
async def select_candidate_for_case(
    case_id: str,
    body: SelectCandidateIn,
    request: Request,
) -> dict[str, Any]:
    account, client = _crm_client_from_request(request)
    cid = int(account["company_id"])
    try:
        updated = await select_case_candidate(
            company_id=cid,
            case_id=case_id,
            client=client,
            entity_type=body.entity_type,
            entity_id=body.entity_id,
        )
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    if not updated:
        raise HTTPException(status_code=404, detail="Case or candidate not found.")
    return {"status": "ok", **updated}


@router.patch("/cases/{case_id}/findings/{finding_id}")
async def update_case_finding(
    case_id: str,
    finding_id: str,
    body: OverrideFindingIn,
    request: Request,
) -> dict[str, Any]:
    account, client = _crm_client_from_request(request)
    cid = int(account["company_id"])
    try:
        updated = await override_case_finding(
            company_id=cid,
            case_id=case_id,
            finding_id=finding_id,
            corrected_value=body.corrected_value,
            client=client,
        )
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    if not updated:
        raise HTTPException(status_code=404, detail="Case or finding not found.")
    return {"status": "ok", **updated}


@router.post("/cases/{case_id}/recheck")
async def recheck_case_readiness(case_id: str, request: Request) -> dict[str, Any]:
    account, client = _crm_client_from_request(request)
    cid = int(account["company_id"])
    try:
        updated = await recheck_case(company_id=cid, case_id=case_id, client=client)
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    if not updated:
        raise HTTPException(status_code=404, detail="Case not found.")
    return {"status": "ok", **updated}


@router.get("/cases/{case_id}/runs")
def list_case_runs(case_id: str, request: Request) -> dict[str, Any]:
    account = require_crm_entitled_context(request, verify_live=False)
    cid = int(account["company_id"])
    case_doc = store.business_cases.find_one({"company_id": cid, "case_id": case_id})
    if not case_doc:
        raise HTTPException(status_code=404, detail="Case not found in this workspace.")
    runs = _strip_id(list(store.workflow_runs.find({"company_id": cid, "case_id": case_id})))
    steps = _strip_id(
        list(store.workflow_steps.find({"company_id": cid, "run_id": {"$in": [r["run_id"] for r in runs]}}))
    )
    return {
        "status": "ok",
        "case": {k: v for k, v in case_doc.items() if k != "_id"},
        "runs": runs,
        "steps": steps,
    }


@router.post("/events/sync")
async def sync_missed_crm_events(request: Request) -> dict[str, Any]:
    account, client = _crm_client_from_request(request)
    cid = int(account["company_id"])
    try:
        stats = await sync_missed_events_for_company(company_id=cid, crm_token=client.crm_token, client=client)
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return {"status": "ok", **stats}


@router.post("/cases/{case_id}/execute-task")
async def execute_case_followup_task(case_id: str, body: ExecuteTaskIn, request: Request) -> dict[str, Any]:
    """Doc 2 First Release action: durable workflow creating a CRM task + linked CRM activity."""
    account, client = _crm_client_from_request(request)
    cid = int(account["company_id"])
    if is_emergency_stop_active(request, cid):
        raise HTTPException(status_code=403, detail="Emergency stop is active. Execution halted.")

    case_doc = store.business_cases.find_one({"company_id": cid, "case_id": case_id})
    if not case_doc:
        case_doc = {
            "case_id": case_id,
            "company_id": cid,
            "entity_type": "lead",
            "entity_id": body.lead_id,
            "entity_version": 1,
            "status": "ready",
            "title": body.title,
        }
        store.business_cases.insert_one(case_doc)

    steps_spec = [
        {"step_key": "create_crm_task", "depends_on": []},
        {"step_key": "log_crm_activity", "depends_on": ["create_crm_task"]},
    ]
    run = create_workflow_run(
        company_id=cid,
        case_id=case_id,
        template_key="followup_task_and_activity",
        template_version=1,
        steps_spec=steps_spec,
        input_data=body.model_dump(),
    )
    run_id = run["run_id"]

    async def handle_create_task(run_doc: dict[str, Any], step_doc: dict[str, Any]) -> dict[str, Any]:
        inp = run_doc["input_data"]
        res = await client.create_task(
            {
                "title": inp["title"],
                "description": inp.get("description") or "",
                "entity_type": "lead",
                "entity_id": inp["lead_id"],
                "priority": inp.get("priority") or "medium",
                "external_ref": f"{case_id}:{run_id}",
                "origin": "wesal",
                "correlation_id": run_id,
            },
            idempotency_key=f"{run_id}:create_crm_task",
        )
        return dict(res.get("data") or {})

    async def handle_log_activity(run_doc: dict[str, Any], step_doc: dict[str, Any]) -> dict[str, Any]:
        inp = run_doc["input_data"]
        task_out = (run_doc.get("result_data") or {}).get("create_crm_task") or {}
        note = inp.get("activity_note") or f"Wesal.ai created follow-up task {task_out.get('task_code', '')}"
        res = await client.create_activity(
            {
                "lead_id": inp["lead_id"],
                "activity_type": "task",
                "title": inp["title"],
                "description": note,
                "case_id": case_id,
                "external_ref": f"{case_id}:{run_id}",
                "origin": "wesal",
                "correlation_id": run_id,
            },
            idempotency_key=f"{run_id}:log_crm_activity",
        )
        return dict(res.get("data") or {})

    try:
        completed_run = await execute_run_to_completion(
            company_id=cid,
            run_id=run_id,
            worker_id=f"api_worker_{secrets.token_hex(4)}",
            handlers={
                "create_crm_task": handle_create_task,
                "log_crm_activity": handle_log_activity,
            },
        )
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    store.business_cases.update_one(
        {"company_id": cid, "case_id": case_id},
        {"$set": {"status": "completed", "last_run_id": run_id}},
    )
    return {
        "status": "ok",
        "case_id": case_id,
        "run": {k: v for k, v in completed_run.items() if k != "_id"},
    }


# ---- Day 5 & Day 6: Workflow Processing, Approvals, Handoffs & Unified Channel Dispatch ----


@router.post("/cases/{case_id}/start-workflow")
async def start_workflow_for_case(case_id: str, request: Request) -> dict[str, Any]:
    account, client = _crm_client_from_request(request)
    cid = int(account["company_id"])
    if is_emergency_stop_active(request, cid):
        raise HTTPException(status_code=403, detail="Emergency stop is active. Processing paused.")
    uid = int(account.get("crm_user_id") or 0)
    try:
        res = await start_case_workflow(company_id=cid, crm_user_id=uid, client=client, case_id=case_id)
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return {"status": "ok", **res, **_hydrate_case_detail(cid, case_id)}


@router.post("/cases/{case_id}/resume-workflow")
async def resume_workflow_for_case(case_id: str, request: Request) -> dict[str, Any]:
    account, client = _crm_client_from_request(request)
    cid = int(account["company_id"])
    if is_emergency_stop_active(request, cid):
        raise HTTPException(status_code=403, detail="Emergency stop is active. Processing paused.")
    uid = int(account.get("crm_user_id") or 0)
    try:
        res = await resume_case_workflow(company_id=cid, crm_user_id=uid, client=client, case_id=case_id)
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return {"status": "ok", **res, **_hydrate_case_detail(cid, case_id)}


@router.post("/cases/{case_id}/clarification-reply")
async def clarify_and_resume_case(
    case_id: str,
    body: ClarificationReplyIn,
    request: Request,
) -> dict[str, Any]:
    account, client = _crm_client_from_request(request)
    cid = int(account["company_id"])
    if is_emergency_stop_active(request, cid):
        raise HTTPException(status_code=403, detail="Emergency stop is active. Processing paused.")
    uid = int(account.get("crm_user_id") or 0)
    try:
        res = await submit_clarification_reply(
            company_id=cid,
            crm_user_id=uid,
            client=client,
            case_id=case_id,
            clarification_text=body.text,
            sender_handle=body.sender_handle,
        )
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return {"status": "ok", **res, **_hydrate_case_detail(cid, case_id)}


@router.post("/cases/{case_id}/send-reply")
async def stage_reply_for_case(case_id: str, body: CaseReplyIn, request: Request) -> dict[str, Any]:
    account, client = _crm_client_from_request(request)
    cid = int(account["company_id"])
    if is_emergency_stop_active(request, cid):
        raise HTTPException(status_code=403, detail="Emergency stop is active. Outbound messages paused.")
    try:
        appr = await stage_case_customer_reply(
            company_id=cid,
            client=client,
            case_id=case_id,
            channel=body.channel,
            recipient=body.recipient,
            body_text=body.body,
            subject=body.subject,
        )
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return {"status": "ok", "approval": appr}


@router.get("/approvals")
async def list_company_approvals(
    request: Request,
    case_id: str = "",
    decision: str = "",
    limit: int = 30,
) -> dict[str, Any]:
    _, client = _crm_client_from_request(request)
    try:
        res = await client.list_approvals(case_id=case_id, decision=decision, limit=limit)
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return {"status": "ok", "items": (res.get("data") or {}).get("items") or []}


@router.post("/approvals/{approval_id}/decision")
async def decide_crm_approval(
    approval_id: str,
    body: ApprovalDecisionIn,
    request: Request,
) -> dict[str, Any]:
    account, client = _crm_client_from_request(request, verify_live=False)
    cid = int(account["company_id"])
    if is_emergency_stop_active(request, cid) and body.decision == "approved":
        raise HTTPException(status_code=403, detail="Emergency stop is active. Execution halted.")
    from app.services.autonomy_policy import get_company_policy

    if (get_company_policy(cid).get("permission_guards") or {}).get("require_live_crm_check", True):
        account, client = _crm_client_from_request(request, verify_live=True)
    uid = int(account.get("crm_user_id") or 0)
    try:
        res = await decide_and_execute_approval(
            company_id=cid,
            crm_user_id=uid,
            client=client,
            approval_id=approval_id,
            decision=body.decision,
            reason=body.reason,
            role_name=str(account.get("role_name") or ""),
        )
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return {"status": "ok", **res}


@router.post("/cases/{case_id}/handoff/{task_id}/status")
async def update_case_handoff_status(
    case_id: str,
    task_id: int,
    body: HandoffStatusIn,
    request: Request,
) -> dict[str, Any]:
    account, client = _crm_client_from_request(request)
    cid = int(account["company_id"])
    if is_emergency_stop_active(request, cid):
        raise HTTPException(status_code=403, detail="Emergency stop is active. Task updates paused.")
    try:
        res = await advance_handoff_task_status(
            company_id=cid,
            client=client,
            case_id=case_id,
            task_id=task_id,
            new_status=body.status,
        )
    except CrmClientError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    return {"status": "ok", **res, **_hydrate_case_detail(cid, case_id)}
