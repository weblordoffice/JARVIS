"""MongoDB store with thread-safe in-memory fallback and Day 3 company-scoped collections."""

from __future__ import annotations

import os
import threading
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from pymongo import ASCENDING, MongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.core.config import get_settings

DAY3_COLLECTIONS = (
    "event_receipts",
    "business_cases",
    "case_evidence",
    "case_findings",
    "workflow_templates",
    "workflow_runs",
    "workflow_steps",
    "automation_policies",
    "usage_ledger",
    "crm_snapshots",
)

DAY7_COLLECTIONS = (
    "sla_policies",
    "sla_alerts",
    "workflow_exceptions",
)

DAY11_12_COLLECTIONS = (
    "case_documents",
    "message_templates",
    "po_checker_settings",
)

FEATURE2_COLLECTIONS = (
    "followup_entries",
    "followup_settings",
)

FEATURE3_COLLECTIONS = (
    "appointments",
    "booking_settings",
    "booking_invites",
    "meeting_minutes",
)

PITCH_COLLECTIONS = (
    "pitch_profiles",
    "pitch_history",
)

REPORT_TRACKING_COLLECTIONS = (
    "referral_entries",
    "training_records",
    "weekly_reports",
    "report_settings",
)

DAILY_VIDEO_COLLECTIONS = (
    "daily_video_logs",
    "video_settings",
)

ALL_COMPANY_COLLECTIONS = (
    *DAY3_COLLECTIONS,
    *DAY7_COLLECTIONS,
    *DAY11_12_COLLECTIONS,
    *FEATURE2_COLLECTIONS,
    *FEATURE3_COLLECTIONS,
    *PITCH_COLLECTIONS,
    *REPORT_TRACKING_COLLECTIONS,
    *DAILY_VIDEO_COLLECTIONS,
)


class _InMemoryCollection:
    """Thread-safe Mongo-compatible collection subset supporting atomic updates & operators."""

    def __init__(self, unique_keys: tuple[tuple[str, ...], ...] = ()) -> None:
        self._lock = threading.Lock()
        self._docs: list[dict[str, Any]] = []
        self._unique_keys = unique_keys

    def create_index(self, *_args: Any, **_kwargs: Any) -> None:
        return None

    def _matches(self, doc: dict[str, Any], filt: dict[str, Any]) -> bool:
        for k, expected in filt.items():
            if k == "$or" and isinstance(expected, list):
                if not any(self._matches(doc, sub) for sub in expected):
                    return False
                continue
            if k == "$and" and isinstance(expected, list):
                if not all(self._matches(doc, sub) for sub in expected):
                    return False
                continue
            actual = doc.get(k)
            if isinstance(expected, dict):
                try:
                    for op, target in expected.items():
                        if op == "$in" and actual not in target:
                            return False
                        elif op == "$ne" and actual == target:
                            return False
                        elif op == "$lte" and (actual is None or actual > target):
                            return False
                        elif op == "$lt" and (actual is None or actual >= target):
                            return False
                        elif op == "$gte" and (actual is None or actual < target):
                            return False
                        elif op == "$gt" and (actual is None or actual <= target):
                            return False
                except TypeError:
                    return False
            elif actual != expected:
                return False
        return True

    def _check_unique(self, candidate: dict[str, Any], ignore_idx: int | None = None) -> None:
        for cols in self._unique_keys:
            vals = tuple(candidate.get(c) for c in cols)
            if any(v is None for v in vals):
                continue
            for idx, existing in enumerate(self._docs):
                if idx == ignore_idx:
                    continue
                if tuple(existing.get(c) for c in cols) == vals:
                    raise DuplicateKeyError(f"Duplicate key on {cols}: {vals}")

    def find_one(self, filt: dict[str, Any]) -> dict[str, Any] | None:
        with self._lock:
            for doc in self._docs:
                if self._matches(doc, filt):
                    return dict(doc)
        return None

    def find(self, filt: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        filt = filt or {}
        with self._lock:
            return [dict(doc) for doc in self._docs if self._matches(doc, filt)]

    def insert_one(self, doc: dict[str, Any]) -> None:
        with self._lock:
            copy_doc = dict(doc)
            self._check_unique(copy_doc)
            self._docs.append(copy_doc)

    def delete_many(self, filt: dict[str, Any]) -> int:
        with self._lock:
            before = len(self._docs)
            self._docs = [doc for doc in self._docs if not self._matches(doc, filt)]
            return before - len(self._docs)

    def update_one(self, filt: dict[str, Any], update: dict[str, Any], upsert: bool = False) -> None:
        with self._lock:
            for idx, doc in enumerate(self._docs):
                if self._matches(doc, filt):
                    updated = dict(doc)
                    if "$set" in update:
                        updated.update(update["$set"])
                    if "$inc" in update:
                        for ik, iv in update["$inc"].items():
                            updated[ik] = updated.get(ik, 0) + iv
                    self._check_unique(updated, ignore_idx=idx)
                    self._docs[idx] = updated
                    return
            if upsert:
                new_doc = {k: v for k, v in filt.items() if not k.startswith("$") and not isinstance(v, dict)}
                if "$setOnInsert" in update:
                    new_doc.update(update["$setOnInsert"])
                if "$set" in update:
                    new_doc.update(update["$set"])
                self._check_unique(new_doc)
                self._docs.append(new_doc)

    def update_many(self, filt: dict[str, Any], update: dict[str, Any]) -> int:
        with self._lock:
            changed = 0
            for idx, doc in enumerate(self._docs):
                if self._matches(doc, filt):
                    updated = dict(doc)
                    if "$set" in update:
                        updated.update(update["$set"])
                    if "$inc" in update:
                        for ik, iv in update["$inc"].items():
                            updated[ik] = updated.get(ik, 0) + iv
                    self._check_unique(updated, ignore_idx=idx)
                    self._docs[idx] = updated
                    changed += 1
            return changed

    def find_one_and_update(
        self,
        filt: dict[str, Any],
        update: dict[str, Any],
        sort: list[tuple[str, int]] | None = None,
        return_document: Any = ReturnDocument.AFTER,
    ) -> dict[str, Any] | None:
        with self._lock:
            candidates = [(idx, doc) for idx, doc in enumerate(self._docs) if self._matches(doc, filt)]
            if not candidates:
                return None
            if sort:
                for field, direction in reversed(sort):
                    candidates.sort(
                        key=lambda pair: (pair[1].get(field) is None, pair[1].get(field)), reverse=(direction < 0)
                    )
            idx, doc = candidates[0]
            updated = dict(doc)
            if "$set" in update:
                updated.update(update["$set"])
            if "$inc" in update:
                for ik, iv in update["$inc"].items():
                    updated[ik] = updated.get(ik, 0) + iv
            self._check_unique(updated, ignore_idx=idx)
            self._docs[idx] = updated
            return dict(updated if return_document == ReturnDocument.AFTER else doc)


_MEM_UNIQUE_MAP: dict[str, tuple[tuple[str, ...], ...]] = {
    "event_receipts": (("company_id", "event_id"),),
    "business_cases": (("company_id", "case_id"),),
    "case_evidence": (),
    "case_findings": (),
    "workflow_templates": (("company_id", "template_key", "version"),),
    "workflow_runs": (("company_id", "run_id"),),
    "workflow_steps": (("company_id", "step_id"),),
    "automation_policies": (("company_id", "policy_key"),),
    "usage_ledger": (),
    "crm_snapshots": (("company_id", "snapshot_key"),),
    "sla_policies": (("company_id",),),
    "sla_alerts": (("company_id", "alert_key"),),
    "workflow_exceptions": (("company_id", "exception_id"),),
    "case_documents": (("company_id", "case_id"),),
    "message_templates": (("company_id", "template_key"),),
    "po_checker_settings": (("company_id",),),
    "followup_entries": (("company_id", "followup_key"),),
    "followup_settings": (("company_id",),),
    "appointments": (("company_id", "appointment_id"),),
    "booking_settings": (("company_id",),),
    "booking_invites": (("invite_token",),),
    "meeting_minutes": (("company_id", "mom_id"),),
    "pitch_profiles": (("company_id", "member_id"),),
    "pitch_history": (("company_id", "pitch_id"),),
    "referral_entries": (("company_id", "ref_id"),),
    "training_records": (("company_id", "training_id"),),
    "weekly_reports": (("company_id", "report_id"),),
    "report_settings": (("company_id",),),
    "daily_video_logs": (("company_id", "video_id"),),
    "video_settings": (("company_id",),),
}


class WorkspaceStore:
    """Tenant-scoped store for workspaces, sessions, Copilot threads, events, cases, and workflows."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._mongo_checked = False
        self._last_mongo_attempt = 0.0
        self._db: Any = None
        self._client: Any = None
        self._mem_workspaces = _InMemoryCollection((("company_id",),))
        self._mem_members = _InMemoryCollection((("company_id", "email"),))
        self._mem_sessions = _InMemoryCollection((("token_hash",),))
        self._mem_copilot_turns = _InMemoryCollection((("turn_id",),))
        self._mem_scheduler_locks = _InMemoryCollection((("job_name",),))
        self._mem_day3: dict[str, _InMemoryCollection] = {
            name: _InMemoryCollection(_MEM_UNIQUE_MAP[name]) for name in ALL_COMPANY_COLLECTIONS
        }

    def _connect(self) -> Any:
        if self._mongo_checked:
            if self._db is not None:
                return self._db
            settings = get_settings()
            if (
                os.getenv("PYTEST_CURRENT_TEST")
                or not settings.require_mongodb
                or (time.monotonic() - self._last_mongo_attempt) < 10.0
            ):
                return None
        with self._lock:
            if self._mongo_checked and self._db is not None:
                return self._db
            self._last_mongo_attempt = time.monotonic()
            settings = get_settings()
            try:
                client = MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=1500)
                client.admin.command("ping")
                db = client[settings.mongodb_db]
                self._client = client
                db["workspaces"].create_index([("company_id", ASCENDING)], unique=True)
                db["workspace_members"].create_index([("company_id", ASCENDING), ("email", ASCENDING)], unique=True)
                db["workspace_sessions"].create_index([("token_hash", ASCENDING)], unique=True)
                db["copilot_turns"].create_index(
                    [("company_id", ASCENDING), ("crm_user_id", ASCENDING), ("created_at", ASCENDING)]
                )
                db["copilot_turns"].create_index([("turn_id", ASCENDING)], unique=True)
                # Day 3 indexed company-scoped collections
                db["event_receipts"].create_index([("company_id", ASCENDING), ("event_id", ASCENDING)], unique=True)
                db["business_cases"].create_index([("company_id", ASCENDING), ("case_id", ASCENDING)], unique=True)
                db["business_cases"].create_index(
                    [("company_id", ASCENDING), ("entity_type", ASCENDING), ("entity_id", ASCENDING)]
                )
                db["case_evidence"].create_index([("company_id", ASCENDING), ("case_id", ASCENDING)])
                db["case_findings"].create_index([("company_id", ASCENDING), ("case_id", ASCENDING)])
                db["workflow_templates"].create_index(
                    [("company_id", ASCENDING), ("template_key", ASCENDING), ("version", ASCENDING)],
                    unique=True,
                )
                db["workflow_runs"].create_index([("company_id", ASCENDING), ("run_id", ASCENDING)], unique=True)
                db["workflow_runs"].create_index(
                    [("company_id", ASCENDING), ("case_id", ASCENDING), ("status", ASCENDING)]
                )
                db["workflow_steps"].create_index([("company_id", ASCENDING), ("step_id", ASCENDING)], unique=True)
                db["workflow_steps"].create_index(
                    [("company_id", ASCENDING), ("run_id", ASCENDING), ("seq", ASCENDING)]
                )
                db["automation_policies"].create_index(
                    [("company_id", ASCENDING), ("policy_key", ASCENDING)], unique=True
                )
                db["usage_ledger"].create_index(
                    [("company_id", ASCENDING), ("period", ASCENDING), ("created_at", ASCENDING)]
                )
                db["crm_snapshots"].create_index([("company_id", ASCENDING), ("snapshot_key", ASCENDING)], unique=True)
                db["sla_policies"].create_index([("company_id", ASCENDING)], unique=True)
                db["sla_alerts"].create_index([("company_id", ASCENDING), ("alert_key", ASCENDING)], unique=True)
                db["sla_alerts"].create_index(
                    [("company_id", ASCENDING), ("status", ASCENDING), ("case_id", ASCENDING)]
                )
                db["workflow_exceptions"].create_index(
                    [("company_id", ASCENDING), ("exception_id", ASCENDING)], unique=True
                )
                db["workflow_exceptions"].create_index(
                    [("company_id", ASCENDING), ("status", ASCENDING), ("case_id", ASCENDING)]
                )
                db["case_documents"].create_index([("company_id", ASCENDING), ("case_id", ASCENDING)], unique=True)
                db["message_templates"].create_index(
                    [("company_id", ASCENDING), ("template_key", ASCENDING)], unique=True
                )
                db["po_checker_settings"].create_index([("company_id", ASCENDING)], unique=True)
                db["followup_entries"].create_index(
                    [("company_id", ASCENDING), ("followup_key", ASCENDING)], unique=True
                )
                db["followup_settings"].create_index([("company_id", ASCENDING)], unique=True)
                db["appointments"].create_index([("company_id", ASCENDING), ("appointment_id", ASCENDING)], unique=True)
                db["appointments"].create_index([("company_id", ASCENDING), ("start_utc", ASCENDING)])
                db["booking_settings"].create_index([("company_id", ASCENDING)], unique=True)
                try:
                    db["booking_settings"].create_index([("booking_slug", ASCENDING)], unique=True, sparse=True)
                except PyMongoError:
                    db["booking_settings"].create_index([("booking_slug", ASCENDING)])
                db["booking_invites"].create_index([("invite_token", ASCENDING)], unique=True)
                db["booking_invites"].create_index([("company_id", ASCENDING), ("created_at", ASCENDING)])
                db["meeting_minutes"].create_index([("company_id", ASCENDING), ("mom_id", ASCENDING)], unique=True)
                db["meeting_minutes"].create_index([("company_id", ASCENDING), ("appointment_id", ASCENDING)])
                db["pitch_profiles"].create_index([("company_id", ASCENDING), ("member_id", ASCENDING)], unique=True)
                db["pitch_history"].create_index([("company_id", ASCENDING), ("pitch_id", ASCENDING)], unique=True)
                db["pitch_history"].create_index([("company_id", ASCENDING), ("created_at", ASCENDING)])
                db["referral_entries"].create_index([("company_id", ASCENDING), ("ref_id", ASCENDING)], unique=True)
                db["referral_entries"].create_index([("company_id", ASCENDING), ("created_at", ASCENDING)])
                db["training_records"].create_index(
                    [("company_id", ASCENDING), ("training_id", ASCENDING)], unique=True
                )
                db["training_records"].create_index([("company_id", ASCENDING), ("scheduled_date", ASCENDING)])
                db["weekly_reports"].create_index([("company_id", ASCENDING), ("report_id", ASCENDING)], unique=True)
                db["weekly_reports"].create_index([("company_id", ASCENDING), ("created_at", ASCENDING)])
                db["report_settings"].create_index([("company_id", ASCENDING)], unique=True)
                db["daily_video_logs"].create_index([("company_id", ASCENDING), ("video_id", ASCENDING)], unique=True)
                db["daily_video_logs"].create_index([("company_id", ASCENDING), ("date_ist", ASCENDING)])
                db["video_settings"].create_index([("company_id", ASCENDING)], unique=True)
                db["scheduler_locks"].create_index([("job_name", ASCENDING)], unique=True)
                self._db = db
            except PyMongoError:
                self._db = None
            finally:
                self._mongo_checked = True
        return self._db

    def _col(self, name: str) -> Any:
        db = self._connect()
        if db is not None:
            return db[name]
        return self._mem_day3[name]

    @property
    def workspaces(self) -> Any:
        db = self._connect()
        return db["workspaces"] if db is not None else self._mem_workspaces

    @property
    def workspace_members(self) -> Any:
        db = self._connect()
        return db["workspace_members"] if db is not None else self._mem_members

    @property
    def workspace_sessions(self) -> Any:
        db = self._connect()
        return db["workspace_sessions"] if db is not None else self._mem_sessions

    @property
    def copilot_turns(self) -> Any:
        db = self._connect()
        return db["copilot_turns"] if db is not None else self._mem_copilot_turns

    @property
    def event_receipts(self) -> Any:
        return self._col("event_receipts")

    @property
    def business_cases(self) -> Any:
        return self._col("business_cases")

    @property
    def case_evidence(self) -> Any:
        return self._col("case_evidence")

    @property
    def case_findings(self) -> Any:
        return self._col("case_findings")

    @property
    def workflow_templates(self) -> Any:
        return self._col("workflow_templates")

    @property
    def workflow_runs(self) -> Any:
        return self._col("workflow_runs")

    @property
    def workflow_steps(self) -> Any:
        return self._col("workflow_steps")

    @property
    def automation_policies(self) -> Any:
        return self._col("automation_policies")

    @property
    def usage_ledger(self) -> Any:
        return self._col("usage_ledger")

    @property
    def crm_snapshots(self) -> Any:
        return self._col("crm_snapshots")

    @property
    def sla_policies(self) -> Any:
        return self._col("sla_policies")

    @property
    def sla_alerts(self) -> Any:
        return self._col("sla_alerts")

    @property
    def workflow_exceptions(self) -> Any:
        return self._col("workflow_exceptions")

    @property
    def case_documents(self) -> Any:
        return self._col("case_documents")

    @property
    def message_templates(self) -> Any:
        return self._col("message_templates")

    @property
    def po_checker_settings(self) -> Any:
        return self._col("po_checker_settings")

    @property
    def followup_entries(self) -> Any:
        return self._col("followup_entries")

    @property
    def followup_settings(self) -> Any:
        return self._col("followup_settings")

    @property
    def appointments(self) -> Any:
        return self._col("appointments")

    @property
    def booking_settings(self) -> Any:
        return self._col("booking_settings")

    @property
    def booking_invites(self) -> Any:
        return self._col("booking_invites")

    @property
    def meeting_minutes(self) -> Any:
        return self._col("meeting_minutes")

    @property
    def pitch_profiles(self) -> Any:
        return self._col("pitch_profiles")

    @property
    def pitch_history(self) -> Any:
        return self._col("pitch_history")

    @property
    def referral_entries(self) -> Any:
        return self._col("referral_entries")

    @property
    def training_records(self) -> Any:
        return self._col("training_records")

    @property
    def weekly_reports(self) -> Any:
        return self._col("weekly_reports")

    @property
    def report_settings(self) -> Any:
        return self._col("report_settings")

    @property
    def daily_video_logs(self) -> Any:
        return self._col("daily_video_logs")

    @property
    def video_settings(self) -> Any:
        return self._col("video_settings")

    def ping_health(self) -> dict[str, Any]:
        """Verify live MongoDB connectivity for readiness probes without throwing."""
        db = self._connect()
        if db is None:
            return {"ok": False, "engine": "memory_fallback"}
        try:
            db.command("ping")
            return {"ok": True, "engine": "mongodb", "name": db.name}
        except PyMongoError as exc:
            self._db = None
            return {"ok": False, "engine": "mongodb", "error": str(exc)}

    def try_acquire_scheduler_lock(self, job_name: str, owner_id: str, ttl_seconds: int = 40) -> bool:
        """Acquire a short-TTL distributed lease so only one worker executes periodic cron ticks."""
        now = datetime.now(UTC)
        lease_until = now + timedelta(seconds=max(5, int(ttl_seconds)))
        db = self._connect()
        if db is None:
            col = self._mem_scheduler_locks
            existing = col.find_one({"job_name": job_name})
            if existing and existing.get("owner_id") != owner_id:
                exp = existing.get("lease_until")
                if isinstance(exp, datetime):
                    if exp.tzinfo is None:
                        exp = exp.replace(tzinfo=UTC)
                    if exp > now:
                        return False
            col.update_one(
                {"job_name": job_name},
                {"$set": {"job_name": job_name, "owner_id": owner_id, "lease_until": lease_until, "updated_at": now}},
                upsert=True,
            )
            return True

        col = db["scheduler_locks"]
        try:
            doc = col.find_one_and_update(
                {
                    "job_name": job_name,
                    "$or": [
                        {"lease_until": {"$lte": now}},
                        {"owner_id": owner_id},
                    ],
                },
                {"$set": {"owner_id": owner_id, "lease_until": lease_until, "updated_at": now}},
                return_document=ReturnDocument.AFTER,
            )
            if doc and doc.get("owner_id") == owner_id:
                return True
            if not col.find_one({"job_name": job_name}):
                col.insert_one(
                    {
                        "job_name": job_name,
                        "owner_id": owner_id,
                        "lease_until": lease_until,
                        "updated_at": now,
                    }
                )
                return True
        except DuplicateKeyError:
            return False
        except PyMongoError:
            return False
        return False

    def reset_memory(self) -> None:
        """Reset in-memory fallback collections (for unit tests)."""
        self._mem_workspaces = _InMemoryCollection((("company_id",),))
        self._mem_members = _InMemoryCollection((("company_id", "email"),))
        self._mem_sessions = _InMemoryCollection((("token_hash",),))
        self._mem_copilot_turns = _InMemoryCollection((("turn_id",),))
        self._mem_scheduler_locks = _InMemoryCollection((("job_name",),))
        self._mem_day3 = {name: _InMemoryCollection(_MEM_UNIQUE_MAP[name]) for name in ALL_COMPANY_COLLECTIONS}


store = WorkspaceStore()
