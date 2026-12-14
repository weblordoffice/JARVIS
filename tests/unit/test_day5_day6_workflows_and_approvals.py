"""Day 5 & Day 6 tests: J-201 Enquiry, J-202 PO-to-Order + Crash Resume, J-203 Approvals/Handoffs, Unified Channels, Isolation."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.connectors.crm_client import CrmClientError  # noqa: E402
from app.core.db import store  # noqa: E402
from app.services.crm_auth import get_session_account  # noqa: E402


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
    with patch("app.core.security.verify_runtime_crm_entitlement", side_effect=lambda tok: get_session_account(tok)):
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


def _seed_po_case(*, company_id: int, case_id: str, mismatched: bool = False) -> None:
    store.business_cases.insert_one(
        {
            "case_id": case_id,
            "company_id": company_id,
            "created_by_user_id": 19,
            "channel": "whatsapp",
            "sender_name": "Acme Buyer",
            "sender_handle": "buyer@acme.example",
            "request_type": "customer_po",
            "is_supplier_po": False,
            "title": "PO PO-2026-10 · QT-0001",
            "entity_type": "quotation",
            "entity_id": 2176,
            "entity_version": 2,
            "quote_id": 2176,
            "quote_number": "QT-0001",
            "linked_candidate": {"entity_type": "quotation", "entity_id": 2176, "ref_code": "QT-0001", "lead_id": 1727},
            "extracted_doc": {"po_number": "PO-2026-10", "delivery_date": "2026-12-30", "readable": True},
            "status": "blocked" if mismatched else "ready",
            "readiness": {"readiness": "blocked" if mismatched else "ready", "next_steps": []},
        }
    )
    if mismatched:
        store.case_findings.insert_one(
            {
                "finding_id": "fnd_price_1",
                "company_id": company_id,
                "case_id": case_id,
                "field": "item_1_unit_price",
                "label": "Unit Price",
                "status": "different",
                "severity": "blocker",
                "expected": "₹5,000.00",
                "actual": "₹4,500.00",
            }
        )


def test_day5_j202_mismatch_routes_to_approval_and_crash_resume_avoids_duplicate_pi():
    """
    Day 5 Exit Criteria:
    - Mismatch PO pauses at mismatch approval before any PI/Order creation.
    - PI created once (pi_id=501); if Order creation fails (503), resuming skips PI and uses canonical pi_id=501 (`0` duplicates).
    - Handoff task gates completion (`accepted` is NOT complete; `completed` closes workflow).
    """
    client = TestClient(app)
    tok = _create_crm_session(company_id=8, crm_user_id=19, role_name="Admin", crm_token="crm_adm")
    _seed_po_case(company_id=8, case_id="case_po_1", mismatched=True)

    pi_create_calls = 0
    order_attempts = 0
    approvals_db: dict[str, dict] = {}
    tasks_db: dict[int, dict] = {}

    async def fake_create_appr(self, payload: dict):
        aid = f"apr_{len(approvals_db) + 1}"
        doc = {"approval_id": aid, "decision": "pending", **payload}
        approvals_db[aid] = doc
        return {"data": doc}

    async def fake_decide_appr(self, approval_id: str, *, decision: str, reason: str = "", payload_hash: str = ""):
        doc = approvals_db[approval_id]
        doc["decision"] = decision
        doc["decision_reason"] = reason
        return {"data": doc}

    async def fake_preview_pi(self, payload: dict):
        return {
            "data": {
                "quote_id": 2176,
                "quote_number": "QT-0001",
                "totals": {"grand_total": 5900},
                "payload_hash": "hash_pi_1",
                "record_versions": {"quotation": {2176: 2}},
            }
        }

    async def fake_create_pi(self, payload: dict, *, idempotency_key: str):
        nonlocal pi_create_calls
        pi_create_calls += 1
        return {"id": 501, "data": {"id": 501, "pi_number": "PI-0501", "lead_id": 1727}}

    async def fake_preview_order(self, payload: dict):
        return {
            "data": {
                "piid": payload["piid"],
                "pi_number": "PI-0501",
                "payload_hash": "hash_ord_1",
                "record_versions": {"proforma_invoice": {501: 1}},
            }
        }

    async def fake_create_order_flaky(self, payload: dict, *, idempotency_key: str):
        nonlocal order_attempts
        order_attempts += 1
        assert payload["piid"] == 501
        assert payload["committed_delivery_date"] == ""  # Never auto-commits requested PO date
        if order_attempts == 1:
            raise CrmClientError(503, "Temporary DB timeout during order creation", retryable=True)
        return {"id": 801, "data": {"id": 801, "order_number": "ORD-0801", "lead_id": 1727, "piid": 501}}

    async def fake_create_task(self, payload: dict, *, idempotency_key: str):
        tasks_db[901] = {"id": 901, "status": "pending", "record_version": 1, **payload}
        return {"data": tasks_db[901]}

    async def fake_get_task(self, task_id: int):
        return {"data": tasks_db[task_id]}

    async def fake_update_task(self, task_id: int, payload: dict, *, idempotency_key: str):
        t = tasks_db[task_id]
        t["status"] = payload["status"]
        t["record_version"] += 1
        return {"data": t}

    with (
        patch("app.connectors.crm_client.CrmApiClient.create_approval", new=fake_create_appr),
        patch("app.connectors.crm_client.CrmApiClient.decide_approval", new=fake_decide_appr),
        patch("app.connectors.crm_client.CrmApiClient.preview_proforma_invoice", new=fake_preview_pi),
        patch("app.connectors.crm_client.CrmApiClient.create_proforma_invoice", new=fake_create_pi),
        patch("app.connectors.crm_client.CrmApiClient.preview_order", new=fake_preview_order),
        patch("app.connectors.crm_client.CrmApiClient.create_order", new=fake_create_order_flaky),
        patch("app.connectors.crm_client.CrmApiClient.create_task", new=fake_create_task),
        patch("app.connectors.crm_client.CrmApiClient.get_task", new=fake_get_task),
        patch("app.connectors.crm_client.CrmApiClient.update_task", new=fake_update_task),
    ):
        # 1. Start workflow on mismatched PO -> stops at mismatch approval (`0` PI/Order calls)
        r_start = client.post("/api/v1/crm/cases/case_po_1/start-workflow", headers={"Authorization": f"Bearer {tok}"})
        assert r_start.status_code == 200
        assert r_start.json()["approval"]["action"] == "approve_po_mismatch_override"
        assert pi_create_calls == 0

        # 2. Approve mismatch -> stages PI approval (`0` PI calls yet)
        r_d1 = client.post(
            "/api/v1/crm/approvals/apr_1/decision",
            headers={"Authorization": f"Bearer {tok}"},
            json={"decision": "approved"},
        )
        assert r_d1.status_code == 200
        assert r_d1.json()["next_approval"]["action"] == "create_proforma_invoice"
        assert pi_create_calls == 0

        # 3. Approve PI -> creates PI ONCE (pi_id=501) and stages Order approval
        r_d2 = client.post(
            "/api/v1/crm/approvals/apr_2/decision",
            headers={"Authorization": f"Bearer {tok}"},
            json={"decision": "approved"},
        )
        assert r_d2.status_code == 200
        assert pi_create_calls == 1
        assert r_d2.json()["next_approval"]["action"] == "create_sales_order"

        # 4. First Order approval attempt fails with 503 -> workflow enters resumable failed state with pi_id=501 saved
        r_d3_fail = client.post(
            "/api/v1/crm/approvals/apr_3/decision",
            headers={"Authorization": f"Bearer {tok}"},
            json={"decision": "approved"},
        )
        assert r_d3_fail.status_code == 503

        # 5. Resume workflow -> resumes directly from stored pi_id=501 WITHOUT creating duplicate PI!
        r_res = client.post("/api/v1/crm/cases/case_po_1/resume-workflow", headers={"Authorization": f"Bearer {tok}"})
        assert r_res.status_code == 200
        assert r_res.json()["resumed_from_pi_id"] == 501
        assert pi_create_calls == 1

        # 6. Approve resumed Order -> creates Order #ORD-0801 + Handoff Task #901, still waiting_handoff
        r_d4 = client.post(
            "/api/v1/crm/approvals/apr_4/decision",
            headers={"Authorization": f"Bearer {tok}"},
            json={"decision": "approved"},
        )
        assert r_d4.status_code == 200
        case_after_ord = store.business_cases.find_one({"company_id": 8, "case_id": "case_po_1"})
        assert case_after_ord["pi_id"] == 501
        assert case_after_ord["order_id"] == 801
        assert case_after_ord["workflow_stage"] == "waiting_handoff"

        # 7. Accept handoff task -> NOT complete yet! Only 'completed' closes workflow (`§15` Day 6 gate)
        r_acc = client.post(
            "/api/v1/crm/cases/case_po_1/handoff/901/status",
            headers={"Authorization": f"Bearer {tok}"},
            json={"status": "accepted"},
        )
        assert r_acc.status_code == 200
        assert r_acc.json()["workflow_stage"] == "waiting_handoff"

        r_comp = client.post(
            "/api/v1/crm/cases/case_po_1/handoff/901/status",
            headers={"Authorization": f"Bearer {tok}"},
            json={"status": "completed"},
        )
        assert r_comp.status_code == 200
        assert r_comp.json()["workflow_stage"] == "completed"


def test_day5_j201_no_duplicate_lead_clarification_wait_and_day6_reply_dispatch():
    """
    Day 5 & Day 6:
    - Missing enquiry info sends approved clarification WITHOUT completing workflow; reply resumes cleanly.
    - Existing lead matched updates rather than creating duplicate lead.
    - Outbound customer reply requires approval and dispatches once via CRM with external_ref deduplication.
    """
    client = TestClient(app)
    tok = _create_crm_session(company_id=8, crm_user_id=19, role_name="Admin", crm_token="crm_adm")

    store.business_cases.insert_one(
        {
            "case_id": "case_enq_1",
            "company_id": 8,
            "channel": "whatsapp",
            "sender_name": "Priya Patel",
            "sender_handle": "+919988776655",
            "request_type": "enquiry",
            "is_supplier_po": False,
            "raw_text": "Hi",  # Missing requirement
            "status": "missing_information",
            "readiness": {"readiness": "missing_information"},
        }
    )

    approvals_db: dict[str, dict] = {}
    lead_creates = 0
    lead_updates = 0
    sent_messages: list[dict] = []

    async def fake_search_leads(self, query: str, *, types=None, limit=10):
        return {"data": {"results": {"leads": [{"id": 77, "name": "Priya Patel", "record_version": 2}]}}}

    async def fake_create_appr(self, payload: dict):
        aid = f"apr_{len(approvals_db) + 1}"
        doc = {"approval_id": aid, "decision": "pending", **payload}
        approvals_db[aid] = doc
        return {"data": doc}

    async def fake_decide_appr(self, approval_id: str, *, decision: str, reason: str = "", payload_hash: str = ""):
        doc = approvals_db[approval_id]
        doc["decision"] = decision
        return {"data": doc}

    async def fake_send_msg(self, payload: dict):
        sent_messages.append(payload)
        return {"data": {"message_id": "msg_99", **payload, "delivery_status": "sent"}}

    async def fake_create_lead(self, payload: dict, *, idempotency_key: str):
        nonlocal lead_creates
        lead_creates += 1
        return {"id": 999, "data": {"id": 999}}

    async def fake_update_lead(self, lead_id: int, payload: dict, *, idempotency_key: str):
        nonlocal lead_updates
        lead_updates += 1
        return {"id": lead_id, "data": {"id": lead_id, "record_version": 3}}

    async def fake_create_act(self, payload: dict, *, idempotency_key: str):
        return {"data": {"id": 12}}

    async def fake_create_task(self, payload: dict, *, idempotency_key: str):
        return {"data": {"id": 55, "status": "pending", "record_version": 1}}

    with (
        patch("app.connectors.crm_client.CrmApiClient.search_entities", new=fake_search_leads),
        patch("app.connectors.crm_client.CrmApiClient.create_approval", new=fake_create_appr),
        patch("app.connectors.crm_client.CrmApiClient.decide_approval", new=fake_decide_appr),
        patch("app.connectors.crm_client.CrmApiClient.send_message", new=fake_send_msg),
        patch("app.connectors.crm_client.CrmApiClient.create_lead", new=fake_create_lead),
        patch("app.connectors.crm_client.CrmApiClient.update_lead", new=fake_update_lead),
        patch("app.connectors.crm_client.CrmApiClient.create_activity", new=fake_create_act),
        patch("app.connectors.crm_client.CrmApiClient.create_task", new=fake_create_task),
    ):
        # 1. Start enquiry workflow -> stages clarification message (NOT complete)
        r1 = client.post("/api/v1/crm/cases/case_enq_1/start-workflow", headers={"Authorization": f"Bearer {tok}"})
        assert r1.status_code == 200
        assert r1.json()["approval"]["action"] == "send_clarification"

        # 2. Approve clarification -> dispatches message once & stays waiting_clarification_reply (never marks done)
        r_clr = client.post(
            "/api/v1/crm/approvals/apr_1/decision",
            headers={"Authorization": f"Bearer {tok}"},
            json={"decision": "approved"},
        )
        assert r_clr.status_code == 200
        assert len(sent_messages) == 1
        assert (
            store.business_cases.find_one({"case_id": "case_enq_1"})["workflow_stage"] == "waiting_clarification_reply"
        )

        # 3. Customer replies with actual product need -> resumes to lead update (0 duplicate creates!)
        r_rep = client.post(
            "/api/v1/crm/cases/case_enq_1/clarification-reply",
            headers={"Authorization": f"Bearer {tok}"},
            json={"text": "Need 25 Steel Valves next Tuesday, quote please."},
        )
        assert r_rep.status_code == 200
        assert r_rep.json()["approval"]["action"] == "enquiry_sales_ready"

        r_exec = client.post(
            "/api/v1/crm/approvals/apr_2/decision",
            headers={"Authorization": f"Bearer {tok}"},
            json={"decision": "approved"},
        )
        assert r_exec.status_code == 200
        assert lead_creates == 0
        assert lead_updates == 1

        # 4. Stage & send customer reply explicitly
        r_stage = client.post(
            "/api/v1/crm/cases/case_enq_1/send-reply",
            headers={"Authorization": f"Bearer {tok}"},
            json={"channel": "whatsapp", "recipient": "+919988776655", "body": "Prepared quote details for you."},
        )
        assert r_stage.status_code == 200
        r_send = client.post(
            f"/api/v1/crm/approvals/{r_stage.json()['approval']['approval_id']}/decision",
            headers={"Authorization": f"Bearer {tok}"},
            json={"decision": "approved"},
        )
        assert r_send.status_code == 200
        assert len(sent_messages) == 2


@pytest.mark.isolation
def test_day5_day6_cross_company_workflow_and_handoff_blocked():
    """Org 202 cannot start, resume, or advance handoff on Org 101's business case."""
    client = TestClient(app)
    _seed_po_case(company_id=101, case_id="case_iso_101", mismatched=False)
    tok_202 = _create_crm_session(company_id=202, crm_user_id=2, role_name="Admin", crm_token="crm_202")

    assert (
        client.post(
            "/api/v1/crm/cases/case_iso_101/start-workflow", headers={"Authorization": f"Bearer {tok_202}"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/crm/cases/case_iso_101/resume-workflow", headers={"Authorization": f"Bearer {tok_202}"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/crm/cases/case_iso_101/handoff/1/status",
            headers={"Authorization": f"Bearer {tok_202}"},
            json={"status": "completed"},
        ).status_code
        == 404
    )


def test_day5_invalidated_approval_auto_recovers_case():
    """When CRM returns 409 invalidated (e.g., deleted PI), stale case pointers reset so user isn't deadlocked."""
    from app.connectors.crm_client import CrmClientError

    client = TestClient(app)
    _seed_po_case(company_id=8, case_id="case_inv_1", mismatched=False)
    store.business_cases.update_one(
        {"company_id": 8, "case_id": "case_inv_1"},
        {
            "$set": {
                "workflow_stage": "waiting_order_approval",
                "active_approval_id": "apr_dead_1",
                "pi_id": 999,
                "pi_number": "PI-0999",
            }
        },
    )
    tok = _create_crm_session(company_id=8, crm_user_id=19, role_name="Admin", crm_token="crm_adm")

    async def fake_decide_409(self, approval_id: str, *, decision: str, reason: str = ""):
        raise CrmClientError(409, "Approval invalidated: proforma_invoice #999 no longer exists in this CRM workspace.")

    with patch("app.connectors.crm_client.CrmApiClient.decide_approval", new=fake_decide_409):
        res = client.post(
            "/api/v1/crm/approvals/apr_dead_1/decision",
            headers={"Authorization": f"Bearer {tok}"},
            json={"decision": "approved"},
        )
    assert res.status_code == 409
    recovered = store.business_cases.find_one({"company_id": 8, "case_id": "case_inv_1"})
    assert recovered["active_approval_id"] == ""
    assert recovered["workflow_stage"] == ""
    assert recovered["pi_id"] == 0
    assert recovered["pi_number"] == ""
