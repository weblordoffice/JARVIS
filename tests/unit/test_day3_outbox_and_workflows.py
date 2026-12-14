"""Day 3 acceptance tests: outbox webhooks, deduplication, loop protection, crash recovery & First Release."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.core.db import DAY3_COLLECTIONS, store  # noqa: E402
from app.services.event_poller import sync_missed_events_for_company  # noqa: E402
from app.services.workflow_engine import (  # noqa: E402
    claim_next_step,
    complete_step,
    create_workflow_run,
    execute_run_to_completion,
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
    app.state.emergency_stop = False
    yield
    app.state.emergency_stop = False
    store.reset_memory()


def _signed_headers(body_bytes: bytes, *, ts: int | None = None, secret_override: str | None = None) -> dict[str, str]:
    timestamp = int(time.time()) if ts is None else ts
    secret = (secret_override if secret_override is not None else get_settings().internal_service_key).encode()
    sig = hmac.new(secret, f"{timestamp}.".encode() + body_bytes, hashlib.sha256).hexdigest()
    return {
        "X-Wesal-Timestamp": str(timestamp),
        "X-Wesal-Signature": f"sha256={sig}",
        "Content-Type": "application/json",
    }


def _create_crm_session(*, company_id: int = 8, crm_user_id: int = 19, crm_token: str | None = None) -> str:
    client = TestClient(app)
    token_val = crm_token or ("sso_day3_sample_" + str(crm_user_id))

    def fake_crm_sso_get(url: str, **_kw) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={
                "success": True,
                "context": {
                    "user_id": crm_user_id,
                    "email": f"u{crm_user_id}@c{company_id}.test",
                    "fullname": "Day3 Admin",
                    "role_id": 1,
                    "role_name": "Admin",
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
    with patch("app.services.crm_auth.httpx.Client", return_value=mock_sync):
        res = client.post("/api/v1/auth/sso-exchange", json={"sso_token": token_val})
        assert res.status_code == 200
        return res.json()["token"]


def test_day3_collections_provisioned_per_company():
    assert len(DAY3_COLLECTIONS) == 10
    for name in DAY3_COLLECTIONS:
        assert hasattr(store, name)


@pytest.mark.security
def test_webhook_rejects_invalid_signature_and_stale_timestamp():
    client = TestClient(app)
    event = {
        "event_id": "evt_bad_sig",
        "type": "lead.created",
        "company_id": 8,
        "entity": {"type": "lead", "id": 10, "version": 1},
    }
    raw = json.dumps(event).encode("utf-8")

    # 1. Invalid signature -> 401
    bad_sig_headers = _signed_headers(raw, secret_override="wrong_secret")
    r_bad = client.post("/api/v1/webhooks/crm-events", content=raw, headers=bad_sig_headers)
    assert r_bad.status_code == 401

    # 2. Stale timestamp (>300s old) -> 401
    stale_ts = int(time.time()) - 600
    stale_headers = _signed_headers(raw, ts=stale_ts)
    r_stale = client.post("/api/v1/webhooks/crm-events", content=raw, headers=stale_headers)
    assert r_stale.status_code == 401
    assert len(store.event_receipts.find()) == 0


@pytest.mark.isolation
def test_duplicate_event_3x_and_loop_protection():
    client = TestClient(app)
    evt = {
        "event_id": "evt_01",
        "schema_version": "1.0",
        "type": "lead.created",
        "company_id": 8,
        "entity": {"type": "lead", "id": 501, "version": 1},
        "origin": "crm",
    }
    raw = json.dumps(evt).encode("utf-8")

    # Deliver evt_01 3 times -> 1 receipt and 1 business case
    outcomes = []
    for _ in range(3):
        headers = _signed_headers(raw)
        resp = client.post("/api/v1/webhooks/crm-events", content=raw, headers=headers)
        assert resp.status_code == 200
        outcomes.append(resp.json())

    assert outcomes[0]["deduplicated"] is False
    assert outcomes[1]["deduplicated"] is True
    assert outcomes[2]["deduplicated"] is True
    assert outcomes[0]["case_id"] == outcomes[1]["case_id"] == outcomes[2]["case_id"]
    assert len(store.event_receipts.find({"company_id": 8, "event_id": "evt_01"})) == 1
    assert store.event_receipts.find_one({"company_id": 8, "event_id": "evt_01"})["status"] == "processed"
    assert len(store.business_cases.find({"company_id": 8})) == 1

    # Echo loop: origin="wesal" MUST be ignored without creating a second case
    echo_evt = {
        "event_id": "evt_echo_02",
        "type": "task.created",
        "company_id": 8,
        "entity": {"type": "task", "id": 77, "version": 1},
        "origin": "wesal",
    }
    raw_echo = json.dumps(echo_evt).encode("utf-8")
    r_echo = client.post("/api/v1/webhooks/crm-events", content=raw_echo, headers=_signed_headers(raw_echo))
    assert r_echo.status_code == 200
    assert r_echo.json()["ignored_loop"] is True
    assert len(store.business_cases.find({"company_id": 8})) == 1

    # Causation loop: matching processed event_id MUST be ignored
    causation_evt = {
        "event_id": "evt_cause_03",
        "type": "lead.updated",
        "company_id": 8,
        "entity": {"type": "lead", "id": 999, "version": 2},
        "origin": "crm",
        "causation_id": "evt_01",
    }
    raw_cause = json.dumps(causation_evt).encode("utf-8")
    r_cause = client.post("/api/v1/webhooks/crm-events", content=raw_cause, headers=_signed_headers(raw_cause))
    assert r_cause.status_code == 200
    assert r_cause.json()["ignored_loop"] is True
    assert len(store.business_cases.find({"company_id": 8})) == 1


def test_atomic_step_lease_and_worker_crash_recovery():
    steps_spec = [
        {"step_key": "step_one", "depends_on": []},
        {"step_key": "step_two", "depends_on": ["step_one"]},
        {"step_key": "step_three", "depends_on": ["step_two"]},
    ]
    run = create_workflow_run(
        company_id=8,
        case_id="case_crash_1",
        template_key="demo_pipeline",
        template_version=2,
        steps_spec=steps_spec,
    )
    run_id = run["run_id"]
    assert run["template_version"] == 2

    # Concurrent claim race: Worker A claims step_one, Worker B gets None while step_two depends on step_one
    s1 = claim_next_step(company_id=8, run_id=run_id, worker_id="worker_a", lease_seconds=60)
    assert s1 is not None and s1["step_key"] == "step_one"
    s_blocked = claim_next_step(company_id=8, run_id=run_id, worker_id="worker_b", lease_seconds=60)
    assert s_blocked is None

    # Worker A finishes step_one and then claims step_two right before crashing!
    assert complete_step(company_id=8, run_id=run_id, step_id=s1["step_id"], worker_id="worker_a", output_data={"v": 1})
    s2 = claim_next_step(company_id=8, run_id=run_id, worker_id="worker_a", lease_seconds=10)
    assert s2 is not None and s2["step_key"] == "step_two"

    # Simulate worker_a death + lease expiry in the past
    expired_iso = (datetime.now(UTC) - timedelta(seconds=120)).isoformat()
    store.workflow_steps.update_one(
        {"company_id": 8, "step_id": s2["step_id"]},
        {"$set": {"lease_expires_at": expired_iso}},
    )

    executed_keys: list[str] = []

    async def h_one(_r, _s):
        executed_keys.append("step_one")
        return {"ran": 1}

    async def h_two(_r, _s):
        executed_keys.append("step_two")
        return {"ran": 2}

    async def h_three(_r, _s):
        executed_keys.append("step_three")
        return {"ran": 3}

    final_run = asyncio.run(
        execute_run_to_completion(
            company_id=8,
            run_id=run_id,
            worker_id="worker_recovery",
            handlers={"step_one": h_one, "step_two": h_two, "step_three": h_three},
        )
    )
    assert final_run["status"] == "completed"
    # Step 1 was already succeeded and MUST NOT re-run after recovery!
    assert executed_keys == ["step_two", "step_three"]


def test_missed_event_cursor_poller_catches_up_cleanly():
    class FakeCursorClient:
        crm_token = "tok_c8"

        async def fetch_events_cursor(self, *, cursor: int = 0, limit: int = 50):
            if cursor == 0:
                return {
                    "events": [
                        {
                            "event_id": "evt_p1",
                            "type": "lead.created",
                            "company_id": 8,
                            "entity": {"type": "lead", "id": 11},
                        },
                        {
                            "event_id": "evt_p2",
                            "type": "quotation.updated",
                            "company_id": 8,
                            "entity": {"type": "quotation", "id": 22},
                        },
                    ],
                    "next_cursor": 102,
                    "has_more": True,
                }
            return {
                "events": [
                    {
                        "event_id": "evt_p3",
                        "type": "order.created",
                        "company_id": 8,
                        "entity": {"type": "order", "id": 33},
                    },
                ],
                "next_cursor": 103,
                "has_more": False,
            }

    stats = asyncio.run(sync_missed_events_for_company(company_id=8, crm_token="tok_c8", client=FakeCursorClient()))
    assert stats["fetched"] == 3
    assert stats["processed"] == 3
    assert stats["cursor"] == 103
    assert store.crm_snapshots.find_one({"company_id": 8, "snapshot_key": "event_cursor"})["cursor"] == 103
    assert len(store.business_cases.find({"company_id": 8})) == 3


def test_first_release_case_execute_task_creates_task_and_activity_durably():
    tok = _create_crm_session(company_id=8, crm_user_id=19)
    client = TestClient(app)
    recorded_idemp: list[str] = []

    async def fake_create_task(self, payload: dict, *, idempotency_key: str):
        recorded_idemp.append(idempotency_key)
        return {"status": "ok", "data": {"id": 91, "task_code": "TSK-0091", "record_version": 1}}

    async def fake_create_activity(self, payload: dict, *, idempotency_key: str):
        recorded_idemp.append(idempotency_key)
        assert payload["lead_id"] == 44
        assert payload["case_id"] == "case_rel_1"
        return {"status": "ok", "data": {"id": 302, "lead_id": 44, "title": payload["title"]}}

    with (
        patch("app.connectors.crm_client.CrmApiClient.create_task", new=fake_create_task),
        patch("app.connectors.crm_client.CrmApiClient.create_activity", new=fake_create_activity),
    ):
        res = client.post(
            "/api/v1/crm/cases/case_rel_1/execute-task",
            headers={"Authorization": f"Bearer {tok}"},
            json={"lead_id": 44, "title": "Call customer for PO signature", "priority": "high"},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["run"]["status"] == "completed"
    assert body["run"]["result_data"]["create_crm_task"]["id"] == 91
    assert body["run"]["result_data"]["log_crm_activity"]["id"] == 302
    assert len(recorded_idemp) == 2 and all(":create_" in k or ":log_" in k for k in recorded_idemp)
    assert len(store.usage_ledger.find({"company_id": 8})) == 2
