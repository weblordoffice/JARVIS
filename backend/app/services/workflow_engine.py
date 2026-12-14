"""F-04 / §12 Durable Company-Scoped Workflow Run & Step State Machine with Atomic Leases."""

from __future__ import annotations

import secrets
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from pymongo import ASCENDING, ReturnDocument

from app.core.db import store

RUN_STATES = {
    "received",
    "analyzing",
    "ready",
    "running",
    "completed",
    "needs_review",
    "waiting_approval",
    "waiting_input",
    "blocked",
    "paused",
    "failed",
    "cancelled",
}

STEP_STATES = {"pending", "running", "waiting", "succeeded", "failed", "cancelled"}


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _utc_iso(dt: datetime | None = None) -> str:
    return (dt or _utc_now()).isoformat()


def ensure_workflow_template(
    *,
    company_id: int,
    template_key: str,
    version: int,
    steps_spec: list[dict[str, Any]],
) -> dict[str, Any]:
    """Ensure a versioned company-scoped workflow template exists."""
    cid = int(company_id)
    ver = int(version)
    existing = store.workflow_templates.find_one({"company_id": cid, "template_key": template_key, "version": ver})
    if existing:
        return dict(existing)

    doc = {
        "company_id": cid,
        "template_key": template_key,
        "version": ver,
        "steps_spec": list(steps_spec),
        "created_at": _utc_iso(),
    }
    store.workflow_templates.insert_one(doc)
    return dict(doc)


def record_usage(
    *,
    company_id: int,
    action: str,
    run_id: str,
    step_id: str = "",
    units: int = 1,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Append durable usage metering entry scoped by company_id & billing month."""
    now = _utc_now()
    store.usage_ledger.insert_one(
        {
            "ledger_id": f"use_{secrets.token_hex(6)}",
            "company_id": int(company_id),
            "period": now.strftime("%Y-%m"),
            "run_id": run_id,
            "step_id": step_id,
            "action": action,
            "units": int(units),
            "metadata": metadata or {},
            "created_at": now.isoformat(),
        }
    )


def create_workflow_run(
    *,
    company_id: int,
    case_id: str,
    template_key: str,
    template_version: int,
    steps_spec: list[dict[str, Any]],
    initial_state: str = "ready",
    input_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a durable company-scoped workflow run with pinned template_version and ordered steps."""
    cid = int(company_id)
    if initial_state not in RUN_STATES:
        raise ValueError(f"Unsupported workflow run state: {initial_state}")

    ensure_workflow_template(
        company_id=cid,
        template_key=template_key,
        version=template_version,
        steps_spec=steps_spec,
    )

    run_id = f"run_{secrets.token_hex(8)}"
    now = _utc_iso()
    run_doc = {
        "run_id": run_id,
        "company_id": cid,
        "case_id": case_id,
        "template_key": template_key,
        "template_version": int(template_version),
        "status": initial_state,
        "input_data": dict(input_data or {}),
        "result_data": {},
        "created_at": now,
        "updated_at": now,
    }
    store.workflow_runs.insert_one(run_doc)

    step_id_by_key: dict[str, str] = {}
    for idx, spec in enumerate(steps_spec, start=1):
        step_key = str(spec["step_key"])
        sid = f"stp_{secrets.token_hex(6)}"
        step_id_by_key[step_key] = sid
        depends_on = [step_id_by_key[dk] for dk in spec.get("depends_on", []) if dk in step_id_by_key]
        store.workflow_steps.insert_one(
            {
                "step_id": sid,
                "run_id": run_id,
                "company_id": cid,
                "seq": idx,
                "step_key": step_key,
                "status": "pending",
                "depends_on": depends_on,
                "worker_id": None,
                "lease_expires_at": None,
                "attempts": 0,
                "output_data": {},
                "last_error": None,
                "created_at": now,
                "updated_at": now,
            }
        )

    return run_doc


def transition_run_state(company_id: int, run_id: str, new_state: str, **extra: Any) -> None:
    if new_state not in RUN_STATES:
        raise ValueError(f"Invalid workflow run state: {new_state}")
    payload = {"status": new_state, "updated_at": _utc_iso(), **extra}
    store.workflow_runs.update_one({"company_id": int(company_id), "run_id": run_id}, {"$set": payload})


def claim_next_step(
    *,
    company_id: int,
    run_id: str,
    worker_id: str,
    lease_seconds: int = 30,
    now_dt: datetime | None = None,
) -> dict[str, Any] | None:
    """
    Atomically claim the next runnable step whose dependencies have succeeded
    and whose lease is either unset or expired.
    """
    cid = int(company_id)
    now = now_dt or _utc_now()
    now_iso = now.isoformat()
    lease_until_iso = (now + timedelta(seconds=max(5, lease_seconds))).isoformat()

    steps = list(store.workflow_steps.find({"company_id": cid, "run_id": run_id}))
    steps.sort(key=lambda s: int(s.get("seq") or 0))
    status_by_id = {str(s["step_id"]): str(s.get("status") or "pending") for s in steps}

    for step in steps:
        st = str(step.get("status") or "")
        if st not in {"pending", "running"}:
            continue
        if st == "running":
            lease_exp = step.get("lease_expires_at")
            if not lease_exp or str(lease_exp) > now_iso:
                continue

        deps = list(step.get("depends_on") or [])
        if any(status_by_id.get(dep_id) != "succeeded" for dep_id in deps):
            continue

        claimed = store.workflow_steps.find_one_and_update(
            {
                "company_id": cid,
                "run_id": run_id,
                "step_id": step["step_id"],
                "$or": [{"status": "pending"}, {"status": "running", "lease_expires_at": {"$lte": now_iso}}],
            },
            {
                "$set": {
                    "status": "running",
                    "worker_id": worker_id,
                    "lease_expires_at": lease_until_iso,
                    "updated_at": now_iso,
                },
                "$inc": {"attempts": 1},
            },
            sort=[("seq", ASCENDING)],
            return_document=ReturnDocument.AFTER,
        )
        if claimed:
            return claimed

    return None


def complete_step(
    *,
    company_id: int,
    run_id: str,
    step_id: str,
    worker_id: str,
    output_data: dict[str, Any] | None = None,
) -> bool:
    """Persist durable step completion if caller still holds the active claim."""
    cid = int(company_id)
    updated = store.workflow_steps.find_one_and_update(
        {"company_id": cid, "run_id": run_id, "step_id": step_id, "status": "running", "worker_id": worker_id},
        {
            "$set": {
                "status": "succeeded",
                "output_data": output_data or {},
                "lease_expires_at": None,
                "last_error": None,
                "updated_at": _utc_iso(),
            }
        },
        return_document=ReturnDocument.AFTER,
    )
    return updated is not None


def fail_step(
    *,
    company_id: int,
    run_id: str,
    step_id: str,
    worker_id: str,
    error_message: str,
) -> bool:
    cid = int(company_id)
    updated = store.workflow_steps.find_one_and_update(
        {"company_id": cid, "run_id": run_id, "step_id": step_id, "status": "running", "worker_id": worker_id},
        {
            "$set": {
                "status": "failed",
                "lease_expires_at": None,
                "last_error": error_message[:500],
                "updated_at": _utc_iso(),
            }
        },
        return_document=ReturnDocument.AFTER,
    )
    return updated is not None


async def execute_run_to_completion(
    *,
    company_id: int,
    run_id: str,
    worker_id: str,
    handlers: dict[str, Callable[[dict[str, Any], dict[str, Any]], Awaitable[dict[str, Any]]]],
    lease_seconds: int = 30,
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    """
    Execute or resume a durable workflow run from the next uncompleted step.
    Already `succeeded` steps are never re-run.
    """
    cid = int(company_id)
    run = store.workflow_runs.find_one({"company_id": cid, "run_id": run_id})
    if not run:
        raise ValueError(f"Workflow run {run_id} not found for company {cid}.")

    transition_run_state(cid, run_id, "running")
    combined_results = dict(run.get("result_data") or {})

    while True:
        step = claim_next_step(
            company_id=cid,
            run_id=run_id,
            worker_id=worker_id,
            lease_seconds=lease_seconds,
            now_dt=now_dt,
        )
        if not step:
            break

        step_key = str(step["step_key"])
        handler = handlers.get(step_key)
        if not handler:
            fail_step(
                company_id=cid,
                run_id=run_id,
                step_id=step["step_id"],
                worker_id=worker_id,
                error_message=f"No handler registered for step '{step_key}'.",
            )
            transition_run_state(cid, run_id, "failed", result_data=combined_results)
            return store.workflow_runs.find_one({"company_id": cid, "run_id": run_id}) or {}

        try:
            out = await handler(run, step)
            complete_step(
                company_id=cid,
                run_id=run_id,
                step_id=step["step_id"],
                worker_id=worker_id,
                output_data=out,
            )
            combined_results[step_key] = out
            run["result_data"] = dict(combined_results)
            record_usage(company_id=cid, action=f"step:{step_key}", run_id=run_id, step_id=step["step_id"])
            store.workflow_runs.update_one(
                {"company_id": cid, "run_id": run_id},
                {"$set": {"result_data": combined_results, "updated_at": _utc_iso()}},
            )
        except Exception as exc:
            fail_step(
                company_id=cid,
                run_id=run_id,
                step_id=step["step_id"],
                worker_id=worker_id,
                error_message=str(exc),
            )
            transition_run_state(cid, run_id, "failed", result_data=combined_results)
            raise

    steps = list(store.workflow_steps.find({"company_id": cid, "run_id": run_id}))
    if steps and all(s.get("status") == "succeeded" for s in steps):
        transition_run_state(cid, run_id, "completed", result_data=combined_results)
    elif any(s.get("status") == "failed" for s in steps):
        transition_run_state(cid, run_id, "failed", result_data=combined_results)

    return store.workflow_runs.find_one({"company_id": cid, "run_id": run_id}) or {}
