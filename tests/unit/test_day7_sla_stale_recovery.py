"""Day 7 tests: J-301 SLA & Process Monitoring, J-302 Change Impact & Stale Approvals, J-303 Exception Recovery & Isolation."""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.db import store  # noqa: E402
from app.services.change_impact import apply_change_impact_for_quote, build_quotation_snapshot  # noqa: E402
from app.services.exception_recovery import classify_failure, record_step_exception  # noqa: E402
from app.services.sla_monitor import (  # noqa: E402
    acknowledge_sla_alert,
    compute_business_elapsed_minutes,
    evaluate_company_slas,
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
def reset_state_each_test():
    store._mongo_checked = True
    store._db = None
    store.reset_memory()
    app.state.emergency_stop = False
    yield
    app.state.emergency_stop = False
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
                    "email": f"u{crm_user_id}_org{company_id}@example.com",
                    "fullname": f"User {crm_user_id}",
                    "role_id": 1 if role_name == "Admin" else 3,
                    "role_name": role_name,
                    "company_id": company_id,
                    "company_name": f"Org {company_id}",
                    "company_slug": f"org_{company_id}",
                    "plan_slug": "enterprise",
                    "selected_ai": "both",
                    "wesal_workspace_id": f"ws_crm_{company_id}",
                    "monthly_run_limit": 5000,
                    "can_access_wesal": True,
                },
            },
        )

    mock_sync = MagicMock()
    mock_sync.__enter__.return_value.get.side_effect = fake_crm_sso_get
    sso_tok = f"sso_{company_id}_{crm_user_id}_{crm_token}_123456"
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_sync):
        exch = client.post("/api/v1/auth/sso-exchange", json={"sso_token": sso_tok})
        assert exch.status_code == 200
        return exch.json()["token"]


# ---------------------------------------------------------------------------
# J-301: SLA Calendar, Timers, Deduplication, Acknowledge vs Resolve
# ---------------------------------------------------------------------------


def test_j301_business_hours_and_holidays_pause_sla_clock():
    policy = {
        "timezone": "Asia/Kolkata",  # IST (+05:30)
        "working_days": [0, 1, 2, 3, 4],  # Mon..Fri
        "work_start_hhmm": "09:30",
        "work_end_hhmm": "18:30",
        "holidays": ["2026-12-09"],  # Wednesday holiday
    }
    # Start Tuesday 2026-12-08 17:30 IST (= 12:00 UTC), End Thursday 2026-12-10 10:30 IST (= 05:00 UTC)
    # Tuesday contributes 60 min (17:30..18:30), Wednesday is a holiday -> 0 min, Thursday contributes 60 min (09:30..10:30)
    start_dt = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
    end_dt = datetime(2026, 12, 10, 5, 0, tzinfo=UTC)
    elapsed = compute_business_elapsed_minutes(start_dt, end_dt, policy)
    assert elapsed == 120


def test_j301_separates_timers_deduplicates_and_auto_resolves_when_blocker_clears():
    store.sla_policies.insert_one(
        {
            "company_id": 101,
            "timezone": "UTC",
            "working_days": [0, 1, 2, 3, 4, 5, 6],
            "work_start_hhmm": "00:00",
            "work_end_hhmm": "23:59",
            "holidays": [],
            "internal_warn_minutes": 30,
            "internal_breach_minutes": 90,
            "customer_warn_minutes": 120,
            "customer_breach_minutes": 240,
            "escalation_owner": "Sales Lead",
        }
    )
    # Case 1: Internal wait started 45 min ago -> warning (30..90)
    # Case 2: Customer wait started 150 min ago -> warning (120..240)
    t0 = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
    store.business_cases.insert_one(
        {
            "case_id": "case_int_1",
            "company_id": 101,
            "title": "Internal Approval Hold",
            "workflow_stage": "waiting_order_approval",
            "wait_started_at": "2026-12-08T11:15:00+00:00",
        }
    )
    store.business_cases.insert_one(
        {
            "case_id": "case_cust_1",
            "company_id": 101,
            "title": "Waiting on PO Fix",
            "workflow_stage": "waiting_clarification_reply",
            "wait_started_at": "2026-12-08T09:30:00+00:00",
        }
    )

    res1 = evaluate_company_slas(101, now=t0)
    assert res1["case_timers"]["case_int_1"]["timer_kind"] == "internal_wait"
    assert res1["case_timers"]["case_cust_1"]["timer_kind"] == "waiting_customer"
    assert res1["summary"]["open_total"] == 2
    int_alert = next(a for a in res1["alerts"] if a["case_id"] == "case_int_1")
    assert int_alert["level"] == "warning"

    # Re-evaluate repeatedly -> no duplicate alerts
    res2 = evaluate_company_slas(101, now=datetime(2026, 12, 8, 13, 0, tzinfo=UTC))
    assert len(res2["alerts"]) == 2
    escalated_int = next(a for a in res2["alerts"] if a["case_id"] == "case_int_1")
    assert escalated_int["level"] == "escalated"
    assert escalated_int["escalated_to"] == "Sales Lead"

    # Acknowledge keeps alert open until underlying blocker actually resolves
    ack = acknowledge_sla_alert(101, escalated_int["alert_id"], "Admin User")
    assert ack is not None
    assert ack["status"] == "open"
    assert ack["acknowledged_by"] == "Admin User"

    # Complete case -> SLA monitor auto-resolves alert without manual clean-up
    store.business_cases.update_one(
        {"company_id": 101, "case_id": "case_int_1"},
        {"$set": {"workflow_stage": "completed"}},
    )
    res3 = evaluate_company_slas(101, now=datetime(2026, 12, 8, 13, 15, tzinfo=UTC))
    resolved_int = next(a for a in res3["alerts"] if a["case_id"] == "case_int_1")
    assert resolved_int["status"] == "resolved"
    assert resolved_int["resolved_at"] is not None


def test_j301_monitoring_endpoints_and_tenant_isolation():
    tok_101 = _create_crm_session(company_id=101, crm_user_id=1, role_name="Admin", crm_token="tok101")
    tok_202 = _create_crm_session(company_id=202, crm_user_id=2, role_name="Admin", crm_token="tok202")
    store.sla_alerts.insert_one(
        {
            "alert_id": "sla_org101",
            "company_id": 101,
            "alert_key": "case_x:internal_wait:pending_approval",
            "case_id": "case_x",
            "case_title": "Org 101 Deal",
            "timer_kind": "internal_wait",
            "blocker_code": "pending_approval",
            "summary": "Waiting",
            "level": "warning",
            "owner": "Admin",
            "status": "open",
            "elapsed_business_minutes": 140,
        }
    )

    client = TestClient(app)
    put_res = client.put(
        "/api/v1/crm/monitoring/sla-policy",
        headers={"Authorization": f"Bearer {tok_101}"},
        json={"holidays": ["2026-12-25"], "internal_warn_minutes": 90},
    )
    assert put_res.status_code == 200
    assert put_res.json()["policy"]["holidays"] == ["2026-12-25"]
    assert put_res.json()["policy"]["internal_warn_minutes"] == 90

    # Org 202 cannot see or acknowledge Org 101 alert
    get_202 = client.get("/api/v1/crm/monitoring/sla", headers={"Authorization": f"Bearer {tok_202}"})
    assert get_202.status_code == 200
    assert get_202.json()["alerts"] == []

    ack_202 = client.post(
        "/api/v1/crm/monitoring/sla/alerts/sla_org101/acknowledge", headers={"Authorization": f"Bearer {tok_202}"}
    )
    assert ack_202.status_code == 404


# ---------------------------------------------------------------------------
# J-302: Change Impact & Stale Approval Detection
# ---------------------------------------------------------------------------


def test_j302_unrelated_metadata_edit_does_not_pause_workflow():
    base_quote = {
        "id": 77,
        "quote_number": "QT-0077",
        "record_version": 1,
        "status": "Pending",
        "valid_until": "2026-12-30",
        "totals": {"subtotal": 10000, "tax_amount": 1800, "grand_total": 11800},
        "items": [{"product_code": "P1", "product_name": "Valve", "quantity": 10, "unit": "pcs", "rate": 1000}],
    }
    store.business_cases.insert_one(
        {
            "case_id": "case_meta",
            "company_id": 101,
            "quote_id": 77,
            "workflow_stage": "waiting_order_approval",
            "active_approval_id": "apr_meta_1",
            "quotation_snapshot": build_quotation_snapshot(base_quote),
        }
    )

    updated_quote = {**base_quote, "record_version": 2, "notes": "Customer requested urgent dispatch call"}
    impact = apply_change_impact_for_quote(
        company_id=101,
        quote_id=77,
        fresh_quotation=updated_quote,
        event_type="quotation.updated",
        changed_fields=["notes", "followup_date"],
    )
    assert impact["affected_cases"] == ["case_meta"]
    assert impact["paused_cases"] == []

    case_after = store.business_cases.find_one({"company_id": 101, "case_id": "case_meta"})
    assert case_after["workflow_stage"] == "waiting_order_approval"
    assert case_after["active_approval_id"] == "apr_meta_1"
    assert case_after.get("change_impact") is None


def test_j302_material_change_pauses_invalidates_and_protects_issued_pi():
    base_quote = {
        "id": 88,
        "quote_number": "QT-0088",
        "record_version": 1,
        "status": "Pending",
        "valid_until": "2026-12-30",
        "totals": {"subtotal": 10000, "tax_amount": 1800, "grand_total": 11800},
        "items": [{"product_code": "P1", "product_name": "Pump", "quantity": 10, "unit": "pcs", "rate": 1000}],
    }
    store.business_cases.insert_one(
        {
            "case_id": "case_mat",
            "company_id": 101,
            "quote_id": 88,
            "entity_type": "quotation",
            "entity_id": 88,
            "entity_version": 1,
            "pi_id": 501,
            "pi_number": "PI-0501",
            "workflow_stage": "waiting_order_approval",
            "active_approval_id": "apr_stale_1",
            "quotation_snapshot": build_quotation_snapshot(base_quote),
            "extracted_doc": {
                "readable": True,
                "po_number": "PO-8801",
                "items": [
                    {
                        "line_index": 1,
                        "product_code": "P1",
                        "description": "Pump",
                        "quantity": "10",
                        "unit": "pcs",
                        "unit_price": "1000.00",
                        "line_total": "10000.00",
                        "evidence": {"page": 1, "line": 1, "snippet": "Pump 10 pcs @ 1000"},
                    }
                ],
            },
        }
    )

    changed_quote = {
        "id": 88,
        "quote_number": "QT-0088",
        "record_version": 2,
        "status": "Pending",
        "valid_until": "2026-12-30",
        "totals": {"subtotal": 12000, "tax_amount": 2160, "grand_total": 14160},
        "items": [{"product_code": "P1", "product_name": "Pump", "quantity": 10, "unit": "pcs", "rate": 1200}],
    }
    impact = apply_change_impact_for_quote(
        company_id=101,
        quote_id=88,
        fresh_quotation=changed_quote,
        event_type="quotation.updated",
        changed_fields=["grand_total", "items"],
    )
    assert impact["paused_cases"] == ["case_mat"]

    case_after = store.business_cases.find_one({"company_id": 101, "case_id": "case_mat"})
    assert case_after["workflow_stage"] == "paused_change_impact"
    assert case_after["active_approval_id"] == ""
    assert case_after["pi_id"] == 501  # Already-issued PI preserved, never overwritten/deleted
    assert case_after["change_impact"]["issued_records_protected"] is True
    assert any("11800.00 -> ₹14160.00" in line for line in case_after["change_impact"]["what_changed"])
    assert any("PI PI-0501" in line for line in case_after["change_impact"]["what_needs_review"])

    # Correction exception created for already-issued PI
    excs = list(store.workflow_exceptions.find({"company_id": 101, "case_id": "case_mat"}))
    assert len(excs) == 1
    assert excs[0]["action"] == "quotation_change_correction"
    assert excs[0]["confirmed_ids"]["pi_id"] == 501


# ---------------------------------------------------------------------------
# J-303: Failure Taxonomy, No Validation Loops & Timeout Reconciliation (§15)
# ---------------------------------------------------------------------------


def test_j303_failure_classifier_and_blocks_validation_retry():
    assert classify_failure(status_code=422, detail="Invalid PO")[0:2] == ("validation", False)
    assert classify_failure(status_code=403, detail="Role forbidden")[0:2] == ("permission", False)
    assert classify_failure(status_code=503, detail="Service unavailable")[0:2] == ("temporary", True)
    assert classify_failure(exc=httpx.ReadTimeout("timeout"))[0:2] == ("unknown_outcome", True)

    tok_101 = _create_crm_session(company_id=101, crm_user_id=1, role_name="Admin", crm_token="tok101")
    exc_doc = record_step_exception(
        company_id=101,
        case_id="case_val_1",
        run_id="run_1",
        step_id="step_1",
        action="create_sales_order",
        operation_id="j202_ord_case_val_1_1",
        category="validation",
        retryable=False,
        readable_reason="Delivery date missing",
        confirmed_ids={"pi_id": 9001},
    )

    client = TestClient(app)
    retry_res = client.post(
        f"/api/v1/crm/exceptions/{exc_doc['exception_id']}/retry",
        headers={"Authorization": f"Bearer {tok_101}"},
    )
    assert retry_res.status_code == 422
    assert "Cannot auto-retry 'validation'" in retry_res.json()["detail"]


def test_j303_timeout_reconciliation_prevents_duplicate_order_and_message_writes():
    tok_101 = _create_crm_session(company_id=101, crm_user_id=1, role_name="Admin", crm_token="tok101")
    store.business_cases.insert_one(
        {
            "case_id": "case_to_ord",
            "company_id": 101,
            "pi_id": 310,
            "pi_number": "PI-0310",
            "workflow_stage": "order_failed_resumable",
            "active_approval_id": "apr_ord_1",
        }
    )
    exc_ord = record_step_exception(
        company_id=101,
        case_id="case_to_ord",
        run_id="run_ord_1",
        step_id="step_ord_1",
        action="create_sales_order",
        operation_id="j202_ord_case_to_ord_1",
        category="unknown_outcome",
        retryable=True,
        readable_reason="CRM request timed out",
        confirmed_ids={"pi_id": 310},
        payload={"pi_id": 310},
    )
    exc_msg = record_step_exception(
        company_id=101,
        case_id="case_to_ord",
        run_id="run_ord_1",
        step_id="step_msg_1",
        action="send_customer_reply",
        operation_id="msg_apr_clr_1",
        category="unknown_outcome",
        retryable=True,
        readable_reason="Message gateway timed out",
        payload={"channel": "whatsapp", "body": "Hi"},
    )

    mock_crm = MagicMock()
    mock_crm.get_operation = AsyncMock(
        return_value={
            "success": True,
            "data": {
                "operation_id": "op_777",
                "status": "succeeded",
                "entity_type": "order",
                "entity_id": 442,
                "result": {"id": 442, "order_number": "ORD-0442"},
            },
        }
    )
    mock_crm.get_message = AsyncMock(
        return_value={
            "success": True,
            "data": {
                "message_id": 818,
                "external_ref": "msg_apr_clr_1",
                "delivery_status": "sent",
            },
        }
    )
    mock_crm.create_order = AsyncMock()
    mock_crm.send_message = AsyncMock()

    client = TestClient(app)
    with patch("app.api.v1.crm_operations_day7.CrmApiClient", return_value=mock_crm):
        rec_ord = client.post(
            f"/api/v1/crm/exceptions/{exc_ord['exception_id']}/reconcile",
            headers={"Authorization": f"Bearer {tok_101}"},
        )
        rec_msg = client.post(
            f"/api/v1/crm/exceptions/{exc_msg['exception_id']}/reconcile",
            headers={"Authorization": f"Bearer {tok_101}"},
        )

    assert rec_ord.status_code == 200
    assert rec_ord.json()["reconciled"] is True
    assert rec_ord.json()["exception"]["status"] == "reconciled"
    assert rec_ord.json()["exception"]["confirmed_ids"]["order_id"] == 442

    assert rec_msg.status_code == 200
    assert rec_msg.json()["reconciled"] is True
    assert rec_msg.json()["exception"]["status"] == "reconciled"

    # Zero duplicate writes on retry path!
    mock_crm.create_order.assert_not_awaited()
    mock_crm.send_message.assert_not_awaited()

    case_after = store.business_cases.find_one({"company_id": 101, "case_id": "case_to_ord"})
    assert case_after["order_id"] == 442
    assert case_after["order_number"] == "ORD-0442"
    assert case_after["workflow_stage"] == "waiting_handoff"


def test_j302_cancelled_quotation_pauses_and_j303_exception_isolation():
    tok_101 = _create_crm_session(company_id=101, crm_user_id=1, role_name="Admin", crm_token="tok101")
    tok_202 = _create_crm_session(company_id=202, crm_user_id=2, role_name="Admin", crm_token="tok202")
    store.business_cases.insert_one(
        {
            "case_id": "case_cancel_1",
            "company_id": 101,
            "quote_id": 99,
            "workflow_stage": "waiting_pi_approval",
            "active_approval_id": "apr_cancel_1",
            "quotation_snapshot": {"id": 99, "quote_number": "QT-0099", "status": "Pending", "grand_total": "5000.00"},
        }
    )
    impact = apply_change_impact_for_quote(
        company_id=101,
        quote_id=99,
        fresh_quotation={"id": 99, "quote_number": "QT-0099", "status": "Cancelled", "grand_total": "5000.00"},
        event_type="quotation.cancelled",
        changed_fields=["status"],
    )
    assert impact["paused_cases"] == ["case_cancel_1"]
    cancelled_case = store.business_cases.find_one({"company_id": 101, "case_id": "case_cancel_1"})
    assert cancelled_case["workflow_stage"] == "paused_change_impact"
    assert cancelled_case["change_impact"]["cancelled"] is True
    assert cancelled_case["active_approval_id"] == ""

    exc_101 = record_step_exception(
        company_id=101,
        case_id="case_cancel_1",
        run_id="run_c",
        step_id="step_c",
        action="create_proforma_invoice",
        operation_id="j202_pi_cancel_1",
        category="temporary",
        retryable=True,
        readable_reason="Temporary outage",
    )

    client = TestClient(app)
    # Company 202 cannot list, reconcile, retry, or resolve Company 101 exception
    list_202 = client.get("/api/v1/crm/exceptions", headers={"Authorization": f"Bearer {tok_202}"})
    assert list_202.status_code == 200
    assert list_202.json()["items"] == []

    res_202 = client.post(
        f"/api/v1/crm/exceptions/{exc_101['exception_id']}/resolve",
        headers={"Authorization": f"Bearer {tok_202}"},
        json={"note": "cross tenant check"},
    )
    assert res_202.status_code == 404

    res_101 = client.post(
        f"/api/v1/crm/exceptions/{exc_101['exception_id']}/resolve",
        headers={"Authorization": f"Bearer {tok_101}"},
        json={"note": "Confirmed quote cancelled"},
    )
    assert res_101.status_code == 200
    assert res_101.json()["exception"]["status"] == "resolved"
