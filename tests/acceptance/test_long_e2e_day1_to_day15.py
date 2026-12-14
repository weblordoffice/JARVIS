"""Long End-to-End Acceptance Suite: Complete Day 1 through Day 15 Customer & Order Lifecycle."""

from __future__ import annotations

import csv
import io
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.connectors.crm_client import CrmClientError  # noqa: E402
from app.core.db import store  # noqa: E402
from app.repositories.connections import connection_repo  # noqa: E402
from app.services.crm_auth import get_session_account  # noqa: E402
from app.services.doc_extractor import build_simple_po_pdf  # noqa: E402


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
    with patch("app.core.security.verify_runtime_crm_entitlement", side_effect=lambda tok: get_session_account(tok)):
        yield
    app.state.emergency_stop = False
    connection_repo._mem_connections = {}
    store.reset_memory()


def _sso_login(client: TestClient, *, company_id: int, user_id: int, role_name: str, crm_token: str) -> str:
    def fake_get(url: str, **_kw) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={
                "success": True,
                "context": {
                    "user_id": user_id,
                    "email": f"u{user_id}_org{company_id}@example.com",
                    "fullname": f"User {user_id}",
                    "role_id": 1 if role_name in {"Admin", "Super Admin"} else 5,
                    "role_name": role_name,
                    "company_id": company_id,
                    "company_name": f"Org {company_id}",
                    "company_slug": f"org_{company_id}",
                    "plan_slug": "enterprise",
                    "selected_ai": "both",
                    "wesal_workspace_id": f"ws_crm_{company_id}",
                    "monthly_run_limit": 1000,
                    "can_access_wesal": True,
                },
            },
        )

    mock_sync = MagicMock()
    mock_sync.__enter__.return_value.get.side_effect = fake_get
    sso_tok = f"sso_{company_id}_{user_id}_{crm_token}_long_e2e"
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_sync):
        res = client.post("/api/v1/auth/sso-exchange", json={"sso_token": sso_tok})
        assert res.status_code == 200
        return res.json()["token"]


@pytest.mark.acceptance
def test_long_continuous_e2e_day1_to_day15_lifecycle():
    """Walk one real tenant deal smoothly from SSO provisioning (Day 1) through Exports & Self-Fix (Day 15)."""
    client = TestClient(app)

    # Day 1: SSO Login (Admin + Sales Rep in Org 701, plus Rival Org 702)
    tok_adm = _sso_login(client, company_id=701, user_id=1, role_name="Super Admin", crm_token="crm_adm_701")
    tok_rep = _sso_login(client, company_id=701, user_id=2, role_name="Sales Executive", crm_token="crm_rep_701")
    tok_rival = _sso_login(client, company_id=702, user_id=9, role_name="Super Admin", crm_token="crm_adm_702")

    # Day 10 Initial: My Day before calendar/rules/channels -> 1 of 3 setup ready
    with (
        patch(
            "app.connectors.crm_client.CrmApiClient.list_approvals", new=AsyncMock(return_value={"data": {"items": []}})
        ),
        patch(
            "app.connectors.crm_client.CrmApiClient.get_channel_status",
            new=AsyncMock(return_value={"data": {"whatsapp": {"connected": False}, "email": {"connected": False}}}),
        ),
    ):
        md0 = client.get("/api/v1/crm/my-day", headers={"Authorization": f"Bearer {tok_adm}"})
        assert md0.status_code == 200
        assert md0.json()["setup_done_count"] == 1

    # Day 7 & Day 8 Setup: Save SLA Calendar + Activate Safe Policy Rules -> setup completes (3/3)
    sla_save = client.put(
        "/api/v1/crm/monitoring/sla-policy",
        headers={"Authorization": f"Bearer {tok_adm}"},
        json={
            "timezone": "Asia/Kolkata",
            "working_days": [0, 1, 2, 3, 4, 5],
            "work_start_hhmm": "09:00",
            "work_end_hhmm": "20:00",
            "holidays": ["2026-01-26"],
            "holiday_labels": {"2026-01-26": "Republic Day"},
        },
    )
    assert sla_save.status_code == 200

    pol_save = client.put(
        "/api/v1/crm/policies",
        headers={"Authorization": f"Bearer {tok_adm}"},
        json={
            "safe_auto_steps": ["link_matched_case", "attach_verified_evidence"],
            "business_hours_only": False,
            "status": "active",
        },
    )
    assert pol_save.status_code == 200

    # Day 4 & Day 11: Upload mismatched Customer PO PDF -> verify PDF preview + mismatch clarification draft
    po_pdf = build_simple_po_pdf(
        [
            "PURCHASE ORDER",
            "Customer PO No: PO-701",
            "Quote Reference: QT-701",
            "Customer: Bharat Forge Ltd",
            "Delivery Date: 2026-12-28",
            "Payment Terms: Net 30 Days",
            "Items:",
            "SKU-9 | Hydraulic Pump | 2 Nos | Rs. 900.00",
        ]
    )
    quote_701 = {
        "id": 701,
        "quote_number": "QT-701",
        "customer_name": "Karan Patel",
        "customer_company": "Bharat Forge Ltd",
        "status": "sent",
        "record_version": 1,
        "payment_terms": "Net 30 Days",
        "delivery_date": "2026-12-28",
        "totals": {"grand_total": 2000.0},
        "items": [
            {"product_code": "SKU-9", "product_name": "Hydraulic Pump", "quantity": 2, "unit": "Nos", "rate": 1000.0}
        ],
    }

    with (
        patch(
            "app.connectors.crm_client.CrmApiClient.search_entities",
            new=AsyncMock(return_value={"data": {"items": []}}),
        ),
        patch("app.connectors.crm_client.CrmApiClient.get_quotation", new=AsyncMock(return_value={"data": quote_701})),
        patch(
            "app.connectors.crm_client.CrmApiClient.list_approvals", new=AsyncMock(return_value={"data": {"items": []}})
        ),
        patch(
            "app.connectors.crm_client.CrmApiClient.list_messages", new=AsyncMock(return_value={"data": {"items": []}})
        ),
    ):
        intake = client.post(
            "/api/v1/crm/cases/intake",
            headers={"Authorization": f"Bearer {tok_rep}"},
            data={
                "channel": "whatsapp",
                "sender_name": "Karan Patel",
                "sender_handle": "+919800011122",
                "quote_id": "701",
            },
            files={"file": ("PO-701.pdf", po_pdf, "application/pdf")},
        )
        assert intake.status_code == 200
        case_id = intake.json()["case"]["case_id"]
        assert intake.json()["case"]["has_document"] is True
        assert intake.json()["case"]["status"] == "blocked"

    # Cross-tenant guard on uploaded PDF
    assert (
        client.get(f"/api/v1/crm/cases/{case_id}/document", headers={"Authorization": f"Bearer {tok_adm}"}).content
        == po_pdf
    )
    assert (
        client.get(
            f"/api/v1/crm/cases/{case_id}/document", headers={"Authorization": f"Bearer {tok_rival}"}
        ).status_code
        == 404
    )

    # Day 11: 1-click Hinglish Mismatch Reply Draft (approval-gated, zero auto-send)
    with patch("app.connectors.crm_client.CrmApiClient.send_message", new=AsyncMock()) as send_spy:
        mismatch_draft = client.post(
            f"/api/v1/crm/cases/{case_id}/draft-mismatch-reply",
            headers={"Authorization": f"Bearer {tok_rep}"},
            json={"language": "hinglish", "stage_approval": False},
        )
        assert mismatch_draft.status_code == 200
        assert "900.00" in mismatch_draft.json()["draft"]
        assert "1,000.00" in mismatch_draft.json()["draft"]
        assert send_spy.call_count == 0

    # Day 11 Quick-Fix: Resolve rate mismatch to quoted rate -> readiness turns ready
    findings = list(store.case_findings.find({"company_id": 701, "case_id": case_id}))
    diff_fnd = next(f for f in findings if f.get("status") == "different")
    with patch("app.connectors.crm_client.CrmApiClient.get_quotation", new=AsyncMock(return_value={"data": quote_701})):
        fixed = client.patch(
            f"/api/v1/crm/cases/{case_id}/findings/{diff_fnd['finding_id']}",
            headers={"Authorization": f"Bearer {tok_adm}"},
            json={"corrected_value": "1000.00"},
        )
        assert fixed.status_code == 200
        assert fixed.json()["case"]["status"] == "ready"

    # Day 5 & Day 6: Approve PI -> Create Order -> Complete Handoff
    approvals_db: dict[str, dict] = {}
    appr_seq = 0

    async def fake_create_appr(self, payload: dict):
        nonlocal appr_seq
        appr_seq += 1
        aid = f"apr_e2e_{appr_seq}"
        row = {"approval_id": aid, "decision": "pending", **payload}
        approvals_db[aid] = row
        return {"data": row}

    async def fake_decide_appr(self, approval_id: str, *, decision: str, reason: str = "", payload_hash: str = ""):
        approvals_db[approval_id]["decision"] = decision
        return {"data": approvals_db[approval_id]}

    async def fake_list_appr(self, *, case_id: str = "", decision: str = "", limit: int = 30):
        items = list(approvals_db.values())
        if case_id:
            items = [x for x in items if x.get("case_id") == case_id]
        if decision:
            items = [x for x in items if x.get("decision") == decision]
        return {"data": {"items": items[:limit]}}

    with (
        patch("app.connectors.crm_client.CrmApiClient.create_approval", new=fake_create_appr),
        patch("app.connectors.crm_client.CrmApiClient.decide_approval", new=fake_decide_appr),
        patch("app.connectors.crm_client.CrmApiClient.list_approvals", new=fake_list_appr),
        patch(
            "app.connectors.crm_client.CrmApiClient.preview_proforma_invoice",
            new=AsyncMock(
                return_value={
                    "data": {
                        "quote_id": 701,
                        "quote_number": "QT-701",
                        "totals": {"grand_total": 2000},
                        "record_versions": {"quotation": 1},
                    }
                }
            ),
        ),
        patch(
            "app.connectors.crm_client.CrmApiClient.create_proforma_invoice",
            new=AsyncMock(return_value={"data": {"id": 801, "pi_number": "PI-801", "record_version": 1}}),
        ),
        patch(
            "app.connectors.crm_client.CrmApiClient.preview_order", new=AsyncMock(return_value={"data": {"pi_id": 801}})
        ),
        patch(
            "app.connectors.crm_client.CrmApiClient.create_order",
            new=AsyncMock(return_value={"data": {"id": 901, "order_number": "SO-901", "record_version": 1}}),
        ),
        patch(
            "app.connectors.crm_client.CrmApiClient.create_task",
            new=AsyncMock(return_value={"data": {"id": 44, "status": "pending", "record_version": 1}}),
        ),
        patch(
            "app.connectors.crm_client.CrmApiClient.create_activity", new=AsyncMock(return_value={"data": {"id": 1}})
        ),
        patch(
            "app.connectors.crm_client.CrmApiClient.get_task",
            new=AsyncMock(return_value={"data": {"id": 44, "status": "pending", "record_version": 1}}),
        ),
        patch(
            "app.connectors.crm_client.CrmApiClient.update_task",
            new=AsyncMock(return_value={"data": {"id": 44, "status": "completed", "record_version": 2}}),
        ),
    ):
        wf_start = client.post(
            f"/api/v1/crm/cases/{case_id}/start-workflow", headers={"Authorization": f"Bearer {tok_adm}"}
        )
        assert wf_start.status_code == 200
        pi_aid = wf_start.json()["approval"]["approval_id"]

        # Day 13 guard: Batch approve MUST reject commercial PI approval (403)
        batch_block = client.post(
            "/api/v1/crm/approvals/batch-decision",
            headers={"Authorization": f"Bearer {tok_adm}"},
            json={"approval_ids": [pi_aid]},
        )
        assert batch_block.status_code == 403

        # Single-review PI -> creates PI-801 & stages Sales Order
        pi_dec = client.post(
            f"/api/v1/crm/approvals/{pi_aid}/decision",
            headers={"Authorization": f"Bearer {tok_adm}"},
            json={"decision": "approved"},
        )
        assert pi_dec.status_code == 200
        ord_aid = pi_dec.json()["next_approval"]["approval_id"]

        # Single-review Sales Order -> creates SO-901 & creates handoff task #44
        ord_dec = client.post(
            f"/api/v1/crm/approvals/{ord_aid}/decision",
            headers={"Authorization": f"Bearer {tok_adm}"},
            json={"decision": "approved"},
        )
        assert ord_dec.status_code == 200
        assert ord_dec.json()["result"]["order_number"] == "SO-901"

        # Complete handoff -> deal finishes cleanly
        done_hf = client.post(
            f"/api/v1/crm/cases/{case_id}/handoff/44/status",
            headers={"Authorization": f"Bearer {tok_rep}"},
            json={"status": "completed"},
        )
        assert done_hf.status_code == 200
        assert done_hf.json()["case"]["workflow_stage"] == "completed"

    # Day 12: Templates apply & Hinglish voice normalizer
    tpl_res = client.post(
        "/api/v1/crm/templates/dispatch_info/apply",
        headers={"Authorization": f"Bearer {tok_rep}"},
        json={"customer_name": "Karan Patel", "quote_number": "QT-701", "amount": "₹2,000.00"},
    )
    assert tpl_res.status_code == 200
    assert "QT-701" in tpl_res.json()["rendered_body"]
    assert "₹2,000.00" in tpl_res.json()["rendered_body"]

    # Day 13 & 14: Notifications, Daily Digest, Formula-Safe CSV Export & Self-Fix + Error Handling
    with patch(
        "app.connectors.crm_client.CrmApiClient.get_channel_status",
        new=AsyncMock(return_value={"data": {"whatsapp": {"connected": True}, "email": {"connected": False}}}),
    ):
        md_done = client.get("/api/v1/crm/my-day", headers={"Authorization": f"Bearer {tok_adm}"})
        assert md_done.status_code == 200
        assert md_done.json()["setup_done_count"] == 3
        assert md_done.json()["setup_complete"] is True

        dig = client.get("/api/v1/crm/digest", headers={"Authorization": f"Bearer {tok_adm}"})
        assert dig.status_code == 200

        sf = client.get("/api/v1/crm/self-fix", headers={"Authorization": f"Bearer {tok_adm}"})
        assert sf.status_code == 200
        assert sf.json()["healthy"] is True

    # Global CrmClientError handler catches CRM failures cleanly as structured JSON (never raw 500)
    with patch(
        "app.connectors.crm_client.CrmApiClient.list_approvals",
        new=AsyncMock(side_effect=CrmClientError(503, "CRM rebooting")),
    ):
        batch_err = client.post(
            "/api/v1/crm/approvals/batch-decision",
            headers={"Authorization": f"Bearer {tok_adm}"},
            json={"approval_ids": ["apr_missing"]},
        )
        assert batch_err.status_code == 503
        assert batch_err.json()["detail"] == "CRM rebooting"

    # Day 14 CSV export includes SO-901 outcome cleanly with zero Org 702 leakage
    csv_res = client.get("/api/v1/crm/metrics/export", headers={"Authorization": f"Bearer {tok_adm}"})
    assert csv_res.status_code == 200
    csv_text = csv_res.content.decode("utf-8-sig")
    parsed = list(csv.reader(io.StringIO(csv_text)))
    assert any(r and r[0] == case_id and "SO-901" in r for r in parsed)
