"""Cursor-based missed CRM event poller for crash/downtime reconciliation."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.connectors.crm_client import CrmApiClient
from app.core.db import store
from app.services.webhook_receiver import ingest_crm_event


async def sync_missed_events_for_company(
    *,
    company_id: int,
    crm_token: str,
    client: CrmApiClient | None = None,
    limit: int = 50,
    max_pages: int = 10,
) -> dict[str, Any]:
    """Fetch any CRM outbox events missed during downtime using company-scoped cursor."""
    cid = int(company_id)
    snap = store.crm_snapshots.find_one({"company_id": cid, "snapshot_key": "event_cursor"})
    cursor = int(snap.get("cursor", 0)) if snap else 0

    crm = client or CrmApiClient(crm_token=crm_token)
    fetched = 0
    processed = 0
    deduplicated = 0
    ignored_loop = 0

    for _ in range(max_pages):
        res = await crm.fetch_events_cursor(cursor=cursor, limit=limit)
        events = list(res.get("events") or [])
        next_cursor = int(res.get("next_cursor") or cursor)
        has_more = bool(res.get("has_more"))

        for evt in events:
            fetched += 1
            outcome = ingest_crm_event(evt)
            if outcome.get("deduplicated"):
                deduplicated += 1
            elif outcome.get("ignored_loop"):
                ignored_loop += 1
            else:
                processed += 1

        if next_cursor > cursor:
            cursor = next_cursor
            store.crm_snapshots.update_one(
                {"company_id": cid, "snapshot_key": "event_cursor"},
                {
                    "$set": {
                        "company_id": cid,
                        "snapshot_key": "event_cursor",
                        "cursor": cursor,
                        "updated_at": datetime.now(UTC).isoformat(),
                    }
                },
                upsert=True,
            )

        if not has_more or not events:
            break

    return {
        "company_id": cid,
        "cursor": cursor,
        "fetched": fetched,
        "processed": processed,
        "deduplicated": deduplicated,
        "ignored_loop": ignored_loop,
    }
