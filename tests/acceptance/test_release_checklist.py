"""Day 9 Section 15 Release Acceptance Matrix — All 14 Mandatory End-to-End Scenarios."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.connectors.crm_client import CrmApiClient, CrmClientError  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.db import store  # noqa: E402
from app.repositories.connections import connection_repo  # noqa: E402
from app.services.autonomy_policy import preview_policy_simulation, run_safe_auto_steps_for_case  # noqa: E402
from app.services.case_linker import link_event_to_candidates  # noqa: E402
from app.services.change_impact import apply_change_impact_for_quote, build_quotation_snapshot  # noqa: E402
from app.services.crm_auth import get_session_account  # noqa: E402
from app.services.doc_comparator import compare_document_with_quotation  # noqa: E402
from app.services.doc_extractor import extract_from_pdf_bytes, extract_from_text  # noqa: E402
from app.services.exception_recovery import (  # noqa: E402
    classify_failure,
    reconcile_exception_with_crm,
    record_step_exception,  # noqa: E402
)
from app.services.workflow_engine import claim_next_step, complete_step, create_workflow_run  # noqa: E402
from app.services.workflow_orchestrator import (  # noqa: E402
    decide_and_execute_approval,
    resume_case_workflow,
    start_case_workflow,  # noqa: E402
)


def _get_app():
    mock_client = MagicMock()
    mock_client.admin.command.return_value = {"ok": 1}
    mock_col = MagicMock()
    mock_col.find_one.return_value = None
    mock_client.__getitem__.return_value.__getitem__.return_value = mock_col
    with patch("pymongo.MongoClient", return_value=mock_client):
        from main import app as fastapi_app

        return fastapi_app


app = _get_app()


@pytest.fixture(autouse=True)
def reset_state():
    store._mongo_checked = True
    store._db = None
    store.reset_memory()
    connection_repo._mem_connections = {}
    app.state.emergency_stop = False
    yield
    app.state.emergency_stop = False
    connection_repo._mem_connections = {}
    store.reset_memory()


def _create_crm_session(*, company_id: int, crm_user_id: int, role_name: str, crm_token: str) -> str:
    client = TestClient(app)

    def fake_crm_sso_get(url: str, **_kw) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={
                "success": True,
                "context": {
                    "user_id": crm_user_id,
                    "email": f"u{crm_user_id}_co{company_id}@example.com",
                    "fullname": f"User {crm_user_id}",
                    "role_id": 1 if "admin" in role_name.lower() else 3,
                    "role_name": role_name,
                    "company_id": company_id,
                    "company_name": f"Company {company_id}",
                    "company_slug": f"co-{company_id}",
                    "plan_slug": "enterprise",
                    "selected_ai": "both",
                    "wesal_workspace_id": f"ws_crm_{company_id}",
                    "monthly_run_limit": 500,
                    "can_access_wesal": True,
                    "crm_token": crm_token,
                },
            },
        )

    mock_sync = MagicMock()
    mock_sync.__enter__.return_value.get.side_effect = fake_crm_sso_get
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_sync):
        res = client.post(
            "/api/v1/auth/sso-exchange",
            json={"sso_token": f"sso_tok_{company_id:04d}_{crm_user_id:04d}_{crm_token}"},
        )
    assert res.status_code == 200
    return res.json()["token"]


def _signed_webhook(payload: dict) -> tuple[bytes, dict[str, str]]:
    raw = json.dumps(payload).encode("utf-8")
    ts = str(int(time.time()))
    secret = get_settings().internal_service_key.encode()
    sig = hmac.new(secret, f"{ts}.".encode() + raw, hashlib.sha256).hexdigest()
    return raw, {"X-Wesal-Timestamp": ts, "X-Wesal-Signature": f"sha256={sig}", "Content-Type": "application/json"}


# ---------------------------------------------------------------------------
# Scenario 1: Same event delivered repeatedly -> 1 logical case / 1 receipt
# ---------------------------------------------------------------------------
@pytest.mark.acceptance
def test_s01_duplicate_event_deduplicated():
    client = TestClient(app)
    event = {
        "event_id": "evt_dup_s01",
        "type": "lead.created",
        "company_id": 101,
        "entity": {"type": "lead", "id": 501, "version": 1},
        "payload": {"name": "Rohan Traders", "email": "rohan@traders.in"},
    }
    raw, headers = _signed_webhook(event)
    r1 = client.post("/api/v1/webhooks/crm-events", content=raw, headers=headers)
    r2 = client.post("/api/v1/webhooks/crm-events", content=raw, headers=headers)

    assert r1.status_code == 200 and r1.json()["deduplicated"] is False
    assert r2.status_code == 200 and r2.json()["deduplicated"] is True
    assert r1.json()["case_id"] == r2.json()["case_id"]
    assert len(store.business_cases.find({"company_id": 101, "entity_id": 501})) == 1
    assert len(store.event_receipts.find({"company_id": 101, "event_id": "evt_dup_s01"})) == 1


# ---------------------------------------------------------------------------
# Scenario 2: Same mutation retried with Idempotency-Key -> original result; mismatch -> 409
# ---------------------------------------------------------------------------
@pytest.mark.acceptance
def test_s02_idempotency_key_replay_and_mismatch_conflict():
    ledger: dict[str, tuple[str, dict]] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        idem = req.headers.get("Idempotency-Key") or ""
        body_raw = req.content.decode("utf-8")
        if idem in ledger:
            prev_raw, prev_resp = ledger[idem]
            if prev_raw != body_raw:
                return httpx.Response(409, json={"detail": "Idempotency-Key reused with mismatched payload."})
            return httpx.Response(201, json=prev_resp)
        created = {"data": {"id": 880, "name": json.loads(body_raw).get("name"), "replayed": False}}
        ledger[idem] = (body_raw, {"data": {**created["data"], "replayed": True}})
        return httpx.Response(201, json=created)

    mock_transport = httpx.MockTransport(handler)
    crm = CrmApiClient(crm_token="tok_idem")

    async def _run():
        real_async_client = httpx.AsyncClient
        with patch(
            "app.connectors.crm_client.httpx.AsyncClient",
            lambda **kw: real_async_client(transport=mock_transport, **kw),
        ):
            r1 = await crm.create_lead({"name": "Alpha Co"}, idempotency_key="idem_s02")
            r2 = await crm.create_lead({"name": "Alpha Co"}, idempotency_key="idem_s02")
            assert r1["data"]["id"] == 880 and r2["data"]["id"] == 880
            assert r2["data"]["replayed"] is True

            with pytest.raises(CrmClientError) as conflict_err:
                await crm.create_lead({"name": "Different Name"}, idempotency_key="idem_s02")
            assert conflict_err.value.status_code == 409

    asyncio.run(_run())


# ---------------------------------------------------------------------------
# Scenario 3: Company A requests Company B record -> 403/404, zero cross-tenant leakage
# ---------------------------------------------------------------------------
@pytest.mark.acceptance
@pytest.mark.isolation
def test_s03_cross_tenant_access_denied():
    tok_a = _create_crm_session(company_id=101, crm_user_id=1, role_name="Super Admin", crm_token="tok_a")
    _create_crm_session(company_id=202, crm_user_id=2, role_name="Super Admin", crm_token="tok_b")
    store.business_cases.insert_one({"case_id": "case_co_b", "company_id": 202, "title": "Confidential B Deal"})
    client = TestClient(app)

    r_get = client.get("/api/v1/crm/cases/case_co_b", headers={"Authorization": f"Bearer {tok_a}"})
    assert r_get.status_code in {403, 404}
    r_spoof = client.get("/api/v1/crm/cases?company_id=202", headers={"Authorization": f"Bearer {tok_a}"})
    assert r_spoof.status_code == 403


# ---------------------------------------------------------------------------
# Scenario 4: Customer match ambiguous -> held for manual review; zero auto-selection
# ---------------------------------------------------------------------------
@pytest.mark.acceptance
def test_s04_ambiguous_customer_match_held_for_manual_review():
    crm = MagicMock()
    crm.search_entities = AsyncMock(
        return_value={
            "data": {
                "results": {
                    "leads": [
                        {
                            "id": 31,
                            "lead_code": "LD-31",
                            "name": "Apex Ltd",
                            "email": "ops@apex.in",
                            "status": "Interested",
                            "record_version": 1,
                        },
                        {
                            "id": 32,
                            "lead_code": "LD-32",
                            "name": "Apex Systems",
                            "email": "ops@apex.in",
                            "status": "Interested",
                            "record_version": 1,
                        },
                    ],
                    "quotations": [],
                }
            }
        }
    )
    crm.list_quotations = AsyncMock(return_value={"data": []})
    crm.list_leads = AsyncMock(return_value={"data": []})

    result = asyncio.run(
        link_event_to_candidates(
            client=crm,
            text="Please process our order for Apex Ltd",
            sender_name="Apex Ltd",
            sender_handle="ops@apex.in",
        )
    )
    assert result["ambiguous"] is True
    assert result["linked"] is None
    assert len(result["candidates"]) >= 2


# ---------------------------------------------------------------------------
# Scenario 5: PO price differs from quotation -> commercial processing blocked pending mismatch approval
# ---------------------------------------------------------------------------
@pytest.mark.acceptance
def test_s05_po_price_mismatch_blocks_direct_pi_until_override():
    po_doc = extract_from_text("Customer PO: PO-505\nQuote Ref: QT-505\nWidget Pro Qty 5 @ 900.00")
    quote = {
        "id": 505,
        "quote_number": "QT-505",
        "grand_total": "5000.00",
        "items": [{"product_code": "", "product_name": "Widget Pro", "quantity": 5, "unit": "nos", "rate": 1000}],
    }
    findings = compare_document_with_quotation(company_id=101, case_id="case_s05", extracted=po_doc, quotation=quote)
    assert any(
        f["status"] == "different" and f["severity"] == "blocker" and "unit_price" in f["field"] for f in findings
    )

    store.business_cases.insert_one(
        {
            "case_id": "case_s05",
            "company_id": 101,
            "request_type": "customer_po",
            "entity_type": "quotation",
            "entity_id": 505,
            "extracted_doc": po_doc.model_dump(),
        }
    )

    mock_crm = MagicMock()
    mock_crm.create_approval = AsyncMock(
        return_value={"data": {"approval_id": "apr_mismatch_5", "action": "approve_po_mismatch_override"}}
    )
    res = asyncio.run(start_case_workflow(company_id=101, crm_user_id=1, client=mock_crm, case_id="case_s05"))
    assert res["status"] == "waiting_approval"
    assert res["approval"]["action"] == "approve_po_mismatch_override"


# ---------------------------------------------------------------------------
# Scenario 6: Quote changes after approval -> stale action rejected (409) & paused for review
# ---------------------------------------------------------------------------
@pytest.mark.acceptance
def test_s06_quote_change_after_approval_flags_stale_409_and_pauses():
    prior_q = {"id": 606, "quote_number": "QT-606", "status": "Sent", "grand_total": "10000.00", "items": []}
    snap = build_quotation_snapshot(prior_q)
    store.business_cases.insert_one(
        {
            "case_id": "case_s06",
            "company_id": 101,
            "entity_type": "quotation",
            "entity_id": 606,
            "workflow_stage": "waiting_order_approval",
            "active_approval_id": "apr_stale_6",
            "quotation_snapshot": snap,
        }
    )
    store.automation_policies.insert_one(
        {
            "company_id": 101,
            "policy_key": "company_default",
            "status": "active",
            "safe_auto_steps": ["assign_routing_owner"],
            "business_hours_only": False,
        }
    )

    fresh_q = {"id": 606, "quote_number": "QT-606", "status": "Revised", "grand_total": "12500.00", "items": []}
    impact = apply_change_impact_for_quote(company_id=101, quote_id=606, fresh_quotation=fresh_q)
    assert "case_s06" in impact["paused_cases"]
    case_after = store.business_cases.find_one({"company_id": 101, "case_id": "case_s06"})
    assert case_after["workflow_stage"] == "paused_change_impact"

    with pytest.raises(HTTPException) as err:
        run_safe_auto_steps_for_case(company_id=101, case_id="case_s06", action="assign_routing_owner")
    assert err.value.status_code == 409


# ---------------------------------------------------------------------------
# Scenario 7: Approver loses CRM permission -> approval & execution denied (403)
# ---------------------------------------------------------------------------
@pytest.mark.acceptance
def test_s07_revoked_approver_permission_denied_403():
    tok_mgr = _create_crm_session(company_id=101, crm_user_id=2, role_name="Manager", crm_token="tok_revoked_mgr")
    client = TestClient(app)

    def crm_permission_lost(url: str, **_kw) -> httpx.Response:
        return httpx.Response(
            403, headers={"content-type": "application/json"}, json={"detail": "Role permission revoked by CRM."}
        )

    mock_lost = MagicMock()
    mock_lost.__enter__.return_value.get.side_effect = crm_permission_lost
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_lost):
        res = client.post(
            "/api/v1/crm/approvals/apr_any/decision",
            headers={"Authorization": f"Bearer {tok_mgr}"},
            json={"decision": "approved", "reason": "Try approve"},
        )
    assert res.status_code == 403

    mock_crm = MagicMock()
    mock_crm.decide_approval = AsyncMock(side_effect=CrmClientError(403, "Approver ineligible in CRM"))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            decide_and_execute_approval(
                company_id=101,
                crm_user_id=2,
                client=mock_crm,
                approval_id="apr_any",
                decision="approved",
                role_name="Sales",
            )
        )
    assert exc.value.status_code == 403


# ---------------------------------------------------------------------------
# Scenario 8: PI created, order creation fails -> resume strictly from canonical PI ID (no duplicate PI)
# ---------------------------------------------------------------------------
@pytest.mark.acceptance
def test_s08_pi_created_order_fails_resumes_from_canonical_pi_id():
    store.business_cases.insert_one(
        {
            "case_id": "case_s08",
            "company_id": 101,
            "entity_type": "quotation",
            "entity_id": 808,
            "pi_id": 9108,
            "pi_number": "PI-9108",
            "workflow_stage": "order_failed_resumable",
            "extracted_doc": {"po_number": "PO-808"},
        }
    )
    mock_crm = MagicMock()
    mock_crm.create_proforma_invoice = AsyncMock()
    mock_crm.preview_order = AsyncMock(
        return_value={"data": {"pi_number": "PI-9108", "payload_hash": "h8", "record_versions": {}}}
    )
    mock_crm.create_approval = AsyncMock(return_value={"data": {"approval_id": "apr_ord_resume_8"}})

    res = asyncio.run(resume_case_workflow(company_id=101, crm_user_id=1, client=mock_crm, case_id="case_s08"))
    assert res["status"] == "waiting_approval"
    assert res["resumed_from_pi_id"] == 9108
    assert mock_crm.create_proforma_invoice.call_count == 0
    assert mock_crm.preview_order.call_args[0][0]["piid"] == 9108


# ---------------------------------------------------------------------------
# Scenario 9: Worker restarts mid-run -> recovers durable state and resumes exact next step
# ---------------------------------------------------------------------------
@pytest.mark.acceptance
def test_s09_worker_restart_mid_run_resumes_exact_next_step():
    run = create_workflow_run(
        company_id=101,
        case_id="case_s09",
        template_key="j202_customer_po_to_order",
        template_version=1,
        steps_spec=[{"step_key": "validate_po"}, {"step_key": "create_pi", "depends_on": ["validate_po"]}],
        initial_state="running",
    )
    run_id = run["run_id"]
    now = datetime.now(UTC)

    s1 = claim_next_step(company_id=101, run_id=run_id, worker_id="worker_old", lease_seconds=10, now_dt=now)
    assert s1 is not None and s1["step_key"] == "validate_po"
    assert (
        complete_step(
            company_id=101, run_id=run_id, step_id=s1["step_id"], worker_id="worker_old", output_data={"ok": True}
        )
        is True
    )

    # Worker claims step 2 then crashes (lease expires before completion)
    s2_crashed = claim_next_step(company_id=101, run_id=run_id, worker_id="worker_old", lease_seconds=10, now_dt=now)
    assert s2_crashed is not None and s2_crashed["step_key"] == "create_pi"

    # Restarted worker polls after lease expiration -> never reruns validate_po, claims create_pi cleanly
    after_lease = now + timedelta(seconds=15)
    s2_resumed = claim_next_step(
        company_id=101, run_id=run_id, worker_id="worker_new", lease_seconds=20, now_dt=after_lease
    )
    assert s2_resumed is not None and s2_resumed["step_key"] == "create_pi"
    assert s2_resumed["attempts"] == 2
    assert complete_step(company_id=101, run_id=run_id, step_id=s2_resumed["step_id"], worker_id="worker_new") is True


# ---------------------------------------------------------------------------
# Scenario 10: Message send times out -> reconciles via GET /api/v1/messages/{id}; zero blind resend
# ---------------------------------------------------------------------------
@pytest.mark.acceptance
def test_s10_message_timeout_reconciles_without_blind_resend():
    timeout_exc = httpx.ReadTimeout("CRM SMTP read timed out")
    cat, retryable, reason = classify_failure(exc=timeout_exc)
    assert cat == "unknown_outcome" and retryable is True

    store.business_cases.insert_one(
        {"case_id": "case_s10", "company_id": 101, "workflow_stage": "waiting_clarification_approval"}
    )
    exc_doc = record_step_exception(
        company_id=101,
        case_id="case_s10",
        run_id="run_s10",
        step_id="send_clarification",
        action="send_clarification",
        operation_id="msg_apr_s10",
        category=cat,
        retryable=retryable,
        readable_reason=reason,
    )
    mock_crm = MagicMock()
    mock_crm.get_message = AsyncMock(
        return_value={"data": {"id": 77, "external_ref": "msg_apr_s10", "delivery_status": "sent"}}
    )
    mock_crm.send_message = AsyncMock()

    rec = asyncio.run(
        reconcile_exception_with_crm(company_id=101, exception_id=exc_doc["exception_id"], client=mock_crm)
    )
    assert rec["reconciled"] is True
    assert rec["exception"]["status"] == "reconciled"
    assert mock_crm.send_message.call_count == 0


# ---------------------------------------------------------------------------
# Scenario 11: Policy paused / subscription expired -> pending execution stops immediately
# ---------------------------------------------------------------------------
@pytest.mark.acceptance
def test_s11_paused_policy_or_revoked_subscription_stops_execution():
    tok_adm = _create_crm_session(company_id=101, crm_user_id=1, role_name="Super Admin", crm_token="tok_s11")
    client = TestClient(app)

    store.business_cases.insert_one(
        {
            "case_id": "c_11",
            "company_id": 101,
            "request_type": "customer_po",
            "entity_type": "quotation",
            "entity_id": 111,
        }
    )
    store.automation_policies.insert_one(
        {
            "company_id": 101,
            "policy_key": "company_default",
            "status": "paused",
            "safe_auto_steps": ["assign_routing_owner"],
        }
    )
    with patch("app.core.security.verify_runtime_crm_entitlement", side_effect=lambda tok: get_session_account(tok)):
        r_paused = client.post(
            "/api/v1/crm/policies/cases/c_11/auto-step",
            headers={"Authorization": f"Bearer {tok_adm}"},
            json={"action": "assign_routing_owner"},
        )
    assert r_paused.status_code == 403

    store.automation_policies.update_one(
        {"company_id": 101, "policy_key": "company_default"},
        {"$set": {"status": "active", "business_hours_only": False}},
    )
    store.workspaces.update_one({"company_id": 101}, {"$set": {"connection_status": "revoked"}})
    r_expired = client.post("/api/v1/crm/cases/c_11/start-workflow", headers={"Authorization": f"Bearer {tok_adm}"})
    assert r_expired.status_code == 403


# ---------------------------------------------------------------------------
# Scenario 12: Required handoff incomplete -> workflow does not show completed
# ---------------------------------------------------------------------------
@pytest.mark.acceptance
def test_s12_incomplete_handoff_prevents_completed_status():
    store.business_cases.insert_one(
        {
            "case_id": "case_s12",
            "company_id": 101,
            "handoff_task_id": 412,
            "handoff_task_status": "pending",
            "workflow_stage": "waiting_handoff",
        }
    )
    mock_crm = MagicMock()
    mock_crm.get_task = AsyncMock(return_value={"data": {"id": 412, "status": "in_progress", "record_version": 2}})

    res = asyncio.run(resume_case_workflow(company_id=101, crm_user_id=1, client=mock_crm, case_id="case_s12"))
    assert res["status"] == "waiting_handoff"
    assert store.business_cases.find_one({"company_id": 101, "case_id": "case_s12"})["workflow_stage"] != "completed"

    mock_crm.get_task = AsyncMock(return_value={"data": {"id": 412, "status": "completed", "record_version": 3}})
    res_done = asyncio.run(resume_case_workflow(company_id=101, crm_user_id=1, client=mock_crm, case_id="case_s12"))
    assert res_done["status"] == "completed"


# ---------------------------------------------------------------------------
# Scenario 13: Document unreadable -> routes to manual review; zero fabricated extractions
# ---------------------------------------------------------------------------
@pytest.mark.acceptance
def test_s13_unreadable_document_routes_to_manual_review_without_fabrication():
    empty_pdf = extract_from_pdf_bytes(b"")
    assert empty_pdf.readable is False
    assert empty_pdf.needs_review is True
    assert empty_pdf.items == []
    assert empty_pdf.po_number == ""

    corrupt_pdf = extract_from_pdf_bytes(b"NOT_A_VALID_PDF_STREAM_%!@#")
    assert corrupt_pdf.readable is False
    assert corrupt_pdf.needs_review is True
    assert corrupt_pdf.items == []
    assert corrupt_pdf.po_number == ""


# ---------------------------------------------------------------------------
# Scenario 14: Dry run executed -> zero CRM business writes and zero external message sends
# ---------------------------------------------------------------------------
@pytest.mark.acceptance
def test_s14_dry_run_makes_zero_crm_writes_and_zero_sends():
    store.business_cases.insert_one(
        {
            "case_id": "case_s14",
            "company_id": 101,
            "title": "Sample Dry Run Case",
            "sender_name": "Acme Buyer",
            "status": "ready",
            "linking_confidence": 96,
        }
    )
    crm_spy = MagicMock()
    with patch("app.connectors.crm_client.httpx.AsyncClient", crm_spy):
        sim = preview_policy_simulation(
            company_id=101, policy_draft={"safe_auto_steps": ["assign_routing_owner"], "business_hours_only": False}
        )
    assert sim["dry_run"] is True
    assert sim["crm_writes"] == 0
    assert sim["messages_sent"] == 0
    assert crm_spy.call_count == 0
