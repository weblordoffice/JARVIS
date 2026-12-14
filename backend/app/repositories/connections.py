"""Company-scoped repository for CRM integration_connections."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.core.db import store

VALID_CONNECTION_STATUSES = {"active", "paused", "revoked"}


class IntegrationConnectionRepository:
    """Manages company-scoped workspace links between CRM and Wesal.ai."""

    def get_by_company(self, company_id: int) -> dict[str, Any] | None:
        doc = store.workspaces.find_one({"company_id": int(company_id)})
        if not doc:
            return None
        doc.setdefault("connection_status", "active")
        return doc

    def upsert_connection(
        self,
        *,
        company_id: int,
        workspace_id: str,
        company_name: str,
        slug: str,
        plan_slug: str,
        selected_ai: str,
        monthly_run_limit: int,
        subscription_status: str = "active",
        subscription_expires_at: str = "",
        crm_base_url: str = "",
        connection_status: str = "active",
    ) -> dict[str, Any]:
        now = datetime.now(UTC)
        status = connection_status if connection_status in VALID_CONNECTION_STATUSES else "active"
        sub_status = str(subscription_status or "active").strip().lower() or "active"
        fields: dict[str, Any] = {
            "company_id": int(company_id),
            "workspace_id": workspace_id,
            "company_name": company_name,
            "slug": slug,
            "plan_slug": plan_slug,
            "selected_ai": selected_ai,
            "monthly_run_limit": int(monthly_run_limit),
            "subscription_status": sub_status,
            "subscription_expires_at": str(subscription_expires_at or "").strip(),
            "connection_status": status,
            "updated_at": now,
        }
        if crm_base_url:
            fields["crm_base_url"] = crm_base_url.rstrip("/")

        store.workspaces.update_one(
            {"company_id": int(company_id)},
            {"$set": fields, "$setOnInsert": {"created_at": now}},
            upsert=True,
        )
        return self.get_by_company(company_id) or fields

    def set_status(self, company_id: int, status: str, reason: str = "") -> dict[str, Any] | None:
        if status not in VALID_CONNECTION_STATUSES:
            raise ValueError(f"Unsupported connection status: {status}")
        existing = self.get_by_company(company_id)
        if not existing:
            return None
        now = datetime.now(UTC)
        store.workspaces.update_one(
            {"company_id": int(company_id)},
            {
                "$set": {
                    "connection_status": status,
                    "status_reason": reason,
                    "updated_at": now,
                }
            },
        )
        return self.get_by_company(company_id)


connection_repo = IntegrationConnectionRepository()
