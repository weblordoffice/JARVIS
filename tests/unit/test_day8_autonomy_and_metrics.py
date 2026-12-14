"""Day 8 tests: J-401 Policy & Dry-Run Preview, J-402 Bounded Auto-Steps & Stop Gates, J-403 Outcomes & 8 KPIs."""

from __future__ import annotations

import asyncio
import sys
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.db import store  # noqa: E402
from app.repositories.connections import connection_repo  # noqa: E402
from app.services.crm_auth import get_session_account  # noqa: E402
from app.services.workflow_engine import record_usage  # noqa: E402
from app.services.workflow_orchestrator import start_case_workflow  # noqa: E402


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
                    "email": f"u{crm_user_id}_org{company_id}@example.com",
                    "fullname": f"User {crm_user_id}",
                    "role_id": 1 if role_name == "Admin" else 5,
                    "role_name": role_name,
                    "company_id": company_id,
                    "company_name": f"Org {company_id}",
                    "company_slug": f"org_{company_id}",
                    "plan_slug": "enterprise",
                    "selected_ai": "both",
                    "wesal_workspace_id": f"ws_crm_{company_id}",
                    "monthly_run_limit": 500,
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


def test_j401_dry_run_preview_performs_zero_writes_and_blocks_commercial_scope():
    tok_adm = _create_crm_session(company_id=101, crm_user_id=1, role_name="Admin", crm_token="tok101")
    tok_rep = _create_crm_session(company_id=101, crm_user_id=9, role_name="Sales", crm_token="tok109")

    store.sla_policies.insert_one(
        {
            "company_id": 101,
            "timezone": "UTC",
            "working_days": [0, 1, 2, 3, 4, 5, 6],
            "work_start_hhmm": "00:00",
            "work_end_hhmm": "23:59",
            "holidays": [],
        }
    )
    store.business_cases.insert_one(
        {
            "case_id": "case_sim_1",
            "company_id": 101,
            "title": "Acme Corp PO #101",
            "status": "ready",
            "workflow_stage": "ready",
            "linking_confidence": 97,
        }
    )

    client = TestClient(app)
    # Non-admin role cannot save automation policies (403)
    rep_save = client.put(
        "/api/v1/crm/policies",
        headers={"Authorization": f"Bearer {tok_rep}"},
        json={"daily_action_limit": 10},
    )
    assert rep_save.status_code == 403

    # Commercial action cannot be added to safe_auto_steps (403)
    bad_save = client.put(
        "/api/v1/crm/policies",
        headers={"Authorization": f"Bearer {tok_adm}"},
        json={"safe_auto_steps": ["link_matched_case", "create_sales_order"]},
    )
    assert bad_save.status_code == 403

    # Dry-run preview returns clear outcomes with zero CRM writes and zero usage deductions
    prev = client.post(
        "/api/v1/crm/policies/preview",
        headers={"Authorization": f"Bearer {tok_adm}"},
        json={
            "case_id": "case_sim_1",
            "policy_draft": {
                "safe_auto_steps": ["link_matched_case", "assign_routing_owner"],
                "business_hours_only": False,
            },
        },
    )
    assert prev.status_code == 200
    body = prev.json()
    assert body["dry_run"] is True
    assert body["crm_writes"] == 0
    assert body["messages_sent"] == 0
    assert body["summary"]["would_run"] == 2
    assert body["summary"]["would_ask_approval"] == 3
    assert len(list(store.usage_ledger.find({"company_id": 101}))) == 0


def test_j402_stop_gates_paused_policy_subscription_expired_and_quota_exhausted():
    tok_adm = _create_crm_session(company_id=101, crm_user_id=1, role_name="Admin", crm_token="tok101")
    store.sla_policies.insert_one(
        {
            "company_id": 101,
            "timezone": "UTC",
            "working_days": [0, 1, 2, 3, 4, 5, 6],
            "work_start_hhmm": "00:00",
            "work_end_hhmm": "23:59",
            "holidays": [],
        }
    )
    store.business_cases.insert_one(
        {
            "case_id": "case_auto_1",
            "company_id": 101,
            "title": "Auto Step Test Case",
            "request_type": "customer_po",
            "entity_type": "quotation",
            "entity_id": 44,
            "status": "ready",
        }
    )

    client = TestClient(app)
    with patch("app.core.security.verify_runtime_crm_entitlement", side_effect=lambda tok: get_session_account(tok)):
        # 1. Paused by default -> auto-step blocked (403)
        r_paused = client.post(
            "/api/v1/crm/policies/cases/case_auto_1/auto-step",
            headers={"Authorization": f"Bearer {tok_adm}"},
            json={"action": "assign_routing_owner"},
        )
        assert r_paused.status_code == 403

        # Enable safe step + activate policy v2
        save_res = client.put(
            "/api/v1/crm/policies",
            headers={"Authorization": f"Bearer {tok_adm}"},
            json={
                "safe_auto_steps": ["link_matched_case", "assign_routing_owner"],
                "daily_action_limit": 2,
                "business_hours_only": False,
                "status": "active",
            },
        )
        assert save_res.status_code == 200
        assert save_res.json()["policy"]["status"] == "active"

        # 2. Commercial step outside approval gate -> 403
        r_comm = client.post(
            "/api/v1/crm/policies/cases/case_auto_1/auto-step",
            headers={"Authorization": f"Bearer {tok_adm}"},
            json={"action": "create_sales_order"},
        )
        assert r_comm.status_code == 403

        # 3. Safe step succeeds when policy active & within quota
        r_ok = client.post(
            "/api/v1/crm/policies/cases/case_auto_1/auto-step",
            headers={"Authorization": f"Bearer {tok_adm}"},
            json={"action": "assign_routing_owner"},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["status"] == "executed"

        # 4. Daily / monthly quota exhaustion -> blocks further steps & new workflow runs cleanly (429)
        record_usage(company_id=101, action="auto:link_matched_case", run_id="run_q2")
        r_quota = client.post(
            "/api/v1/crm/policies/cases/case_auto_1/auto-step",
            headers={"Authorization": f"Bearer {tok_adm}"},
            json={"action": "link_matched_case"},
        )
        assert r_quota.status_code == 429

        # Independent workflow start also blocked cleanly with 429
        with pytest.raises(Exception) as exc_info:
            asyncio.run(
                start_case_workflow(
                    company_id=101,
                    crm_user_id=1,
                    client=MagicMock(),
                    case_id="case_auto_1",
                )
            )
        assert getattr(exc_info.value, "status_code", None) == 429

        # 5. Workspace connection paused -> immediately blocks execution (403)
        connection_repo.set_status(101, "paused", reason="Subscription suspended")
        r_conn_paused = client.post(
            "/api/v1/crm/policies/cases/case_auto_1/auto-step",
            headers={"Authorization": f"Bearer {tok_adm}"},
            json={"action": "assign_routing_owner"},
        )
        assert r_conn_paused.status_code == 403


def test_j403_metrics_eight_kpis_outcome_verification_and_isolation():
    tok_101 = _create_crm_session(company_id=101, crm_user_id=1, role_name="Admin", crm_token="tok101")
    tok_202 = _create_crm_session(company_id=202, crm_user_id=2, role_name="Admin", crm_token="tok202")
    now_iso = datetime.now(UTC).isoformat()

    store.business_cases.insert_one(
        {
            "case_id": "c_done",
            "company_id": 101,
            "title": "Done Deal",
            "quote_id": 10,
            "pi_id": 200,
            "pi_number": "PI-0200",
            "order_id": 300,
            "order_number": "ORD-0300",
            "workflow_stage": "completed",
            "finding_overrides": {"po_number": "PO-1"},
            "created_at": now_iso,
            "updated_at": now_iso,
        }
    )
    store.business_cases.insert_one(
        {
            "case_id": "c_blocked",
            "company_id": 101,
            "title": "Blocked Deal",
            "status": "blocked",
            "readiness": {"readiness": "blocked"},
            "created_at": now_iso,
            "updated_at": now_iso,
        }
    )
    store.workflow_exceptions.insert_one(
        {
            "exception_id": "exc_dup_1",
            "company_id": 101,
            "case_id": "c_done",
            "status": "reconciled",
        }
    )

    client = TestClient(app)
    res_101 = client.get("/api/v1/crm/metrics", headers={"Authorization": f"Bearer {tok_101}"})
    assert res_101.status_code == 200
    data = res_101.json()
    k = data["kpis"]
    assert k["total_cases"] == 2
    assert k["cases_linked_correctly_count"] == 1
    assert k["cases_linked_correctly_pct"] == 50
    assert k["extraction_corrections_required"] == 1
    assert k["completed_cases"] == 1
    assert k["blocked_cases"] == 1
    assert k["duplicate_prevented_count"] == 1
    assert k["duplicate_incidents"] == 0
    assert data["outcomes"]["order_created_count"] == 1
    assert len(data["suggestions"]) >= 1

    # Company 202 sees zero metrics from Company 101
    res_202 = client.get("/api/v1/crm/metrics", headers={"Authorization": f"Bearer {tok_202}"})
    assert res_202.status_code == 200
    assert res_202.json()["kpis"]["total_cases"] == 0


def test_day8_stronger_role_permissions_and_two_person_guard():
    tok_adm = _create_crm_session(company_id=101, crm_user_id=1, role_name="Super Admin", crm_token="tok_adm")
    tok_mgr = _create_crm_session(company_id=101, crm_user_id=2, role_name="Manager", crm_token="tok_mgr")
    tok_rep = _create_crm_session(company_id=101, crm_user_id=3, role_name="Sales", crm_token="tok_rep")

    client = TestClient(app)
    # 1. Admin enables strict permission guards (including two-person check)
    r_adm = client.put(
        "/api/v1/crm/policies",
        headers={"Authorization": f"Bearer {tok_adm}"},
        json={
            "permission_guards": {
                "admin_only_rule_activation": True,
                "admin_only_order_approval": True,
                "two_person_check": True,
                "require_live_crm_check": True,
            }
        },
    )
    assert r_adm.status_code == 200
    assert r_adm.json()["permissions"]["can_activate"] is True
    assert r_adm.json()["policy"]["permission_guards"]["two_person_check"] is True

    # 2. Sales rep cannot edit drafts or toggle state (403)
    assert (
        client.put(
            "/api/v1/crm/policies", headers={"Authorization": f"Bearer {tok_rep}"}, json={"daily_action_limit": 10}
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/crm/policies/state", headers={"Authorization": f"Bearer {tok_rep}"}, json={"status": "active"}
        ).status_code
        == 403
    )

    # 3. Manager can view permissions, save draft schedule, but CANNOT activate rules or change guards/credit caps (403)
    mgr_get = client.get("/api/v1/crm/policies", headers={"Authorization": f"Bearer {tok_mgr}"})
    assert mgr_get.status_code == 200
    assert mgr_get.json()["permissions"]["can_edit_draft"] is True
    assert mgr_get.json()["permissions"]["can_activate"] is False

    assert (
        client.put(
            "/api/v1/crm/policies", headers={"Authorization": f"Bearer {tok_mgr}"}, json={"daily_action_limit": 15}
        ).status_code
        == 200
    )
    assert (
        client.put(
            "/api/v1/crm/policies", headers={"Authorization": f"Bearer {tok_mgr}"}, json={"monthly_budget_limit": 900}
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/crm/policies/state", headers={"Authorization": f"Bearer {tok_mgr}"}, json={"status": "active"}
        ).status_code
        == 403
    )

    # 4. Two-Person Guard blocks creator from self-approving their own case's commercial step
    from app.services.workflow_orchestrator import decide_and_execute_approval

    store.business_cases.insert_one(
        {"case_id": "c_2p", "company_id": 101, "created_by_user_id": 1, "active_approval_id": "apr_self_1"}
    )
    with pytest.raises(Exception) as self_exc:
        asyncio.run(
            decide_and_execute_approval(
                company_id=101,
                crm_user_id=1,
                client=MagicMock(),
                approval_id="apr_self_1",
                decision="approved",
                role_name="Super Admin",
            )
        )
    assert getattr(self_exc.value, "status_code", None) == 403


def test_day8_all_four_guards_on_and_off_matrix():
    from unittest.mock import AsyncMock

    from app.services.workflow_orchestrator import _stage_order_approval, decide_and_execute_approval
    from fastapi import HTTPException

    tok_adm = _create_crm_session(company_id=101, crm_user_id=1, role_name="Super Admin", crm_token="tok_adm")
    tok_mgr = _create_crm_session(company_id=101, crm_user_id=2, role_name="Manager", crm_token="tok_mgr")
    tok_rep = _create_crm_session(company_id=101, crm_user_id=3, role_name="Sales", crm_token="tok_rep")
    client = TestClient(app)

    store.business_cases.insert_one(
        {
            "case_id": "c_matrix",
            "company_id": 101,
            "created_by_user_id": 1,
            "workflow_stage": "waiting_order_approval",
            "active_approval_id": "apr_m_1",
            "extracted_doc": {"po_number": "PO-M1"},
        }
    )

    mock_crm = MagicMock()
    mock_crm.preview_order = AsyncMock(
        return_value={"data": {"pi_number": "PI-10", "payload_hash": "h1", "record_versions": {}}}
    )
    mock_crm.create_approval = AsyncMock(return_value={"data": {"approval_id": "apr_staged"}})
    mock_crm.decide_approval = AsyncMock(
        return_value={
            "data": {"approval_id": "apr_m_1", "decision": "approved", "action": "send_clarification", "payload": {}}
        }
    )
    mock_crm.send_message = AsyncMock(return_value={"data": {"message_id": 1}})

    # --- PART A: ALL 4 GUARDS TURNED ON ---
    assert (
        client.put(
            "/api/v1/crm/policies",
            headers={"Authorization": f"Bearer {tok_adm}"},
            json={
                "status": "active",
                "safe_auto_steps": ["assign_routing_owner"],
                "business_hours_only": False,
                "permission_guards": {
                    "admin_only_rule_activation": True,
                    "admin_only_order_approval": True,
                    "two_person_check": True,
                    "require_live_crm_check": True,
                },
            },
        ).status_code
        == 200
    )
    # 1. admin_only_rule_activation=ON -> Manager blocked from toggling state
    assert (
        client.post(
            "/api/v1/crm/policies/state", headers={"Authorization": f"Bearer {tok_mgr}"}, json={"status": "paused"}
        ).status_code
        == 403
    )
    # 2. admin_only_order_approval=ON -> stages Admin-only & blocks Manager approval
    asyncio.run(
        _stage_order_approval(
            cid=101,
            client=mock_crm,
            case_doc={"case_id": "c_matrix", "extracted_doc": {"po_number": "PO-M1"}},
            run_id="r1",
            pi_id=10,
        )
    )
    assert mock_crm.create_approval.call_args[0][0]["eligible_role"] == "Admin"
    # Re-pin active_approval_id cleanly after _stage_order_approval updated it
    store.business_cases.update_one(
        {"company_id": 101, "case_id": "c_matrix"},
        {"$set": {"active_approval_id": "apr_m_1", "workflow_stage": "waiting_order_approval"}},
    )
    with pytest.raises(HTTPException) as mgr_ord_err:
        asyncio.run(
            decide_and_execute_approval(
                company_id=101,
                crm_user_id=2,
                client=mock_crm,
                approval_id="apr_m_1",
                decision="approved",
                role_name="Manager",
            )
        )
    assert mgr_ord_err.value.status_code == 403
    # 3. two_person_check=ON -> creator (uid=1) blocked from self-approving
    with pytest.raises(HTTPException) as self_err:
        asyncio.run(
            decide_and_execute_approval(
                company_id=101,
                crm_user_id=1,
                client=mock_crm,
                approval_id="apr_m_1",
                decision="approved",
                role_name="Super Admin",
            )
        )
    assert self_err.value.status_code == 403
    # 4. require_live_crm_check=ON -> live check invoked & enforces failure (401)
    with patch(
        "app.core.security.verify_runtime_crm_entitlement",
        side_effect=HTTPException(status_code=401, detail="CRM offline"),
    ):
        r_live_on = client.post(
            "/api/v1/crm/policies/cases/c_matrix/auto-step",
            headers={"Authorization": f"Bearer {tok_adm}"},
            json={"action": "assign_routing_owner"},
        )
        assert r_live_on.status_code == 401

    # --- PART B: ALL 4 GUARDS TURNED OFF ---
    assert (
        client.put(
            "/api/v1/crm/policies",
            headers={"Authorization": f"Bearer {tok_adm}"},
            json={
                "status": "active",
                "safe_auto_steps": ["assign_routing_owner"],
                "business_hours_only": False,
                "permission_guards": {
                    "admin_only_rule_activation": False,
                    "admin_only_order_approval": False,
                    "two_person_check": False,
                    "require_live_crm_check": False,
                },
            },
        ).status_code
        == 200
    )
    # 1. admin_only_rule_activation=OFF -> Manager CAN toggle state (200), Sales STILL blocked (403)
    assert (
        client.get("/api/v1/crm/policies", headers={"Authorization": f"Bearer {tok_mgr}"}).json()["permissions"][
            "can_activate"
        ]
        is True
    )
    assert (
        client.post(
            "/api/v1/crm/policies/state", headers={"Authorization": f"Bearer {tok_mgr}"}, json={"status": "paused"}
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/crm/policies/state", headers={"Authorization": f"Bearer {tok_mgr}"}, json={"status": "active"}
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/crm/policies/state", headers={"Authorization": f"Bearer {tok_rep}"}, json={"status": "paused"}
        ).status_code
        == 403
    )

    # 2. admin_only_order_approval=OFF -> stages Manager-eligible & Manager CAN approve Sales Order (200)
    asyncio.run(
        _stage_order_approval(
            cid=101,
            client=mock_crm,
            case_doc={"case_id": "c_matrix", "extracted_doc": {"po_number": "PO-M1"}},
            run_id="r2",
            pi_id=10,
        )
    )
    assert mock_crm.create_approval.call_args[0][0]["eligible_role"] == "Manager"
    store.business_cases.update_one(
        {"company_id": 101, "case_id": "c_matrix"},
        {"$set": {"active_approval_id": "apr_m_1", "workflow_stage": "waiting_order_approval"}},
    )
    res_mgr_ok = asyncio.run(
        decide_and_execute_approval(
            company_id=101,
            crm_user_id=2,
            client=mock_crm,
            approval_id="apr_m_1",
            decision="approved",
            role_name="Manager",
        )
    )
    assert res_mgr_ok["approval"]["decision"] == "approved"

    # 3. two_person_check=OFF -> creator (uid=1) CAN self-approve when authorized by role
    res_self_ok = asyncio.run(
        decide_and_execute_approval(
            company_id=101,
            crm_user_id=1,
            client=mock_crm,
            approval_id="apr_m_1",
            decision="approved",
            role_name="Super Admin",
        )
    )
    assert res_self_ok["approval"]["decision"] == "approved"

    # 4. require_live_crm_check=OFF -> auto-step executes cleanly from cached active session even if verify_runtime_crm_entitlement would reject
    with patch(
        "app.core.security.verify_runtime_crm_entitlement",
        side_effect=HTTPException(status_code=401, detail="CRM offline"),
    ):
        r_live_off = client.post(
            "/api/v1/crm/policies/cases/c_matrix/auto-step",
            headers={"Authorization": f"Bearer {tok_adm}"},
            json={"action": "assign_routing_owner"},
        )
        assert r_live_off.status_code == 200
        assert r_live_off.json()["status"] == "executed"
