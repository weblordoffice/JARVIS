"""Company-scoped PO Checker setup mode (Automated vs Manual) & preferences."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.core.db import store

VALID_SETUP_MODES = ("automated", "manual")

_DEFAULT_SETTINGS: dict[str, Any] = {
    "setup_mode": "automated",
    "auto_ingest_whatsapp": True,
    "auto_ingest_text_po": True,
    "strict_pdf_only": False,
    "notify_on_ready": True,
    "notify_on_mismatch": True,
    "updated_by": "",
    "updated_at": "",
}


def get_po_checker_settings(company_id: int) -> dict[str, Any]:
    """Return company PO Checker mode (automated vs manual) with safe defaults."""
    cid = int(company_id)
    doc = store.po_checker_settings.find_one({"company_id": cid})
    if not doc:
        return {"company_id": cid, **_DEFAULT_SETTINGS}
    merged = {**_DEFAULT_SETTINGS, **{k: v for k, v in doc.items() if k != "_id"}, "company_id": cid}
    mode = str(merged.get("setup_mode") or "automated").strip().lower()
    merged["setup_mode"] = mode if mode in VALID_SETUP_MODES else "automated"
    merged["auto_ingest_whatsapp"] = bool(merged.get("auto_ingest_whatsapp", True))
    merged["auto_ingest_text_po"] = bool(merged.get("auto_ingest_text_po", True))
    merged["strict_pdf_only"] = bool(merged.get("strict_pdf_only", False))
    merged["notify_on_ready"] = bool(merged.get("notify_on_ready", True))
    merged["notify_on_mismatch"] = bool(merged.get("notify_on_mismatch", True))
    return merged


def upsert_po_checker_settings(
    company_id: int,
    updates: dict[str, Any],
    *,
    actor_name: str = "Workspace Admin",
) -> dict[str, Any]:
    """Persist company-scoped PO Checker setup preferences."""
    cid = int(company_id)
    current = get_po_checker_settings(cid)
    mode = str(updates.get("setup_mode") or current.get("setup_mode") or "automated").strip().lower()
    if mode not in VALID_SETUP_MODES:
        raise ValueError("Invalid setup_mode. Choose 'automated' or 'manual'.")

    next_doc: dict[str, Any] = {
        "company_id": cid,
        "setup_mode": mode,
        "auto_ingest_whatsapp": bool(
            updates["auto_ingest_whatsapp"]
            if "auto_ingest_whatsapp" in updates and updates["auto_ingest_whatsapp"] is not None
            else current.get("auto_ingest_whatsapp", True)
        ),
        "auto_ingest_text_po": bool(
            updates["auto_ingest_text_po"]
            if "auto_ingest_text_po" in updates and updates["auto_ingest_text_po"] is not None
            else current.get("auto_ingest_text_po", True)
        ),
        "strict_pdf_only": bool(
            updates["strict_pdf_only"]
            if "strict_pdf_only" in updates and updates["strict_pdf_only"] is not None
            else current.get("strict_pdf_only", False)
        ),
        "notify_on_ready": bool(
            updates["notify_on_ready"]
            if "notify_on_ready" in updates and updates["notify_on_ready"] is not None
            else current.get("notify_on_ready", True)
        ),
        "notify_on_mismatch": bool(
            updates["notify_on_mismatch"]
            if "notify_on_mismatch" in updates and updates["notify_on_mismatch"] is not None
            else current.get("notify_on_mismatch", True)
        ),
        "updated_by": str(actor_name or "Workspace Admin")[:120],
        "updated_at": datetime.now(UTC).isoformat(),
    }

    store.po_checker_settings.update_one(
        {"company_id": cid},
        {"$set": next_doc},
        upsert=True,
    )
    return get_po_checker_settings(cid)
