"""Per-tenant and per-user persisted CRM Copilot card threads for Wesal.ai Desk."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime
from typing import Any

from app.core.db import store


def _utc_iso() -> str:
    return datetime.now(UTC).isoformat()


def _sanitize_doc(doc: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in doc.items() if k != "_id"}


class CrmCopilotStore:
    """Strict (company_id, crm_user_id) isolated storage for CRM Copilot turns."""

    MAX_TURNS_PER_USER = 60

    def append_turn(
        self,
        *,
        company_id: int,
        crm_user_id: int,
        query: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        cid = int(company_id)
        uid = int(crm_user_id)
        turn_id = f"turn_{secrets.token_hex(8)}"
        crm_session_id = int(payload.get("session_id") or 0) or None

        confirm_card = payload.get("action_confirmation_card") or {}
        if not confirm_card:
            for blk in payload.get("response_blocks") or []:
                if isinstance(blk, dict) and isinstance(blk.get("action_confirmation_card"), dict):
                    confirm_card = blk["action_confirmation_card"]
                    break
        confirm_token = str(confirm_card.get("token") or confirm_card.get("confirmation_token") or "")

        doc: dict[str, Any] = {
            "turn_id": turn_id,
            "company_id": cid,
            "crm_user_id": uid,
            "crm_session_id": crm_session_id,
            "query": query,
            "payload": payload,
            "confirm_token": confirm_token,
            "confirm_status": "pending" if confirm_token else "",
            "confirm_message": "",
            "created_at": _utc_iso(),
        }
        store.copilot_turns.insert_one(doc)
        self._prune_old_turns(cid, uid)
        return _sanitize_doc(doc)

    def _prune_old_turns(self, company_id: int, crm_user_id: int) -> None:
        rows = list(store.copilot_turns.find({"company_id": int(company_id), "crm_user_id": int(crm_user_id)}))
        if len(rows) <= self.MAX_TURNS_PER_USER:
            return
        rows.sort(key=lambda r: str(r.get("created_at") or ""))
        stale_ids = [r.get("turn_id") for r in rows[: len(rows) - self.MAX_TURNS_PER_USER] if r.get("turn_id")]
        if stale_ids:
            store.copilot_turns.delete_many(
                {"company_id": int(company_id), "crm_user_id": int(crm_user_id), "turn_id": {"$in": stale_ids}}
            )

    def list_turns(self, *, company_id: int, crm_user_id: int, limit: int = 30) -> list[dict[str, Any]]:
        rows = list(store.copilot_turns.find({"company_id": int(company_id), "crm_user_id": int(crm_user_id)}))
        rows.sort(key=lambda r: str(r.get("created_at") or ""))
        capped = rows[-max(1, min(int(limit), self.MAX_TURNS_PER_USER)) :]
        return [_sanitize_doc(r) for r in capped]

    def get_latest_crm_session_id(self, *, company_id: int, crm_user_id: int) -> int | None:
        turns = self.list_turns(company_id=company_id, crm_user_id=crm_user_id, limit=10)
        for turn in reversed(turns):
            sid = turn.get("crm_session_id")
            if sid:
                return int(sid)
        return None

    def mark_confirmation_status(
        self,
        *,
        company_id: int,
        crm_user_id: int,
        token: str,
        status: str,
        result_message: str = "",
    ) -> None:
        if not token:
            return
        store.copilot_turns.update_one(
            {
                "company_id": int(company_id),
                "crm_user_id": int(crm_user_id),
                "confirm_token": str(token),
            },
            {
                "$set": {
                    "confirm_status": status,
                    "confirm_message": result_message,
                    "resolved_at": _utc_iso(),
                }
            },
        )

    def clear_turns(self, *, company_id: int, crm_user_id: int) -> int:
        return int(store.copilot_turns.delete_many({"company_id": int(company_id), "crm_user_id": int(crm_user_id)}))


copilot_store = CrmCopilotStore()
