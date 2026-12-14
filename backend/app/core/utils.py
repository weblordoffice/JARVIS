"""Shared time, sanitization, JSON, role, and CRM client utilities."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import Any

import httpx

_ADMIN_ROLE_NAMES: frozenset[str] = frozenset({"super admin", "admin", "owner", "company admin", "workspace admin"})
_MANAGER_ROLE_RE = re.compile(r"\bmanager\b", re.IGNORECASE)


def utc_now() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(UTC)


def utc_iso(dt: datetime | None = None) -> str:
    """Return ISO-8601 UTC timestamp string."""
    return (dt or utc_now()).isoformat()


def parse_iso_dt(raw: Any) -> datetime | None:
    """Safely parse ISO datetime string into timezone-aware UTC datetime."""
    txt = str(raw or "").strip()
    if not txt:
        return None
    try:
        dt = datetime.fromisoformat(txt.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def strip_mongo_id(doc: dict[str, Any] | None) -> dict[str, Any]:
    """Return shallow copy without MongoDB internal `_id` field."""
    if not isinstance(doc, dict):
        return {}
    return {k: v for k, v in doc.items() if k != "_id"}


def safe_json_response(resp: httpx.Response | None) -> dict[str, Any]:
    """Decode JSON HTTP response safely without throwing JSONDecodeError."""
    if resp is None:
        return {}
    ctype = (resp.headers.get("content-type") or "").lower()
    if "json" not in ctype and not (resp.text or "").lstrip().startswith("{"):
        return {}
    try:
        parsed = resp.json()
        return parsed if isinstance(parsed, dict) else {}
    except (ValueError, json.JSONDecodeError):
        return {}


def sanitize_external_url(url: str | None) -> str:
    """Allow only safe relative paths or http/https URLs."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    if raw.startswith("/") and not raw.startswith("//"):
        return raw
    low = raw.lower()
    if low.startswith(("http://", "https://")):
        return raw
    return ""


def role_tier(account: dict[str, Any]) -> str:
    """Map CRM role_name to strict workspace tier: `admin`, `manager`, or `member`."""
    role = str(account.get("role_name") or "").strip().lower()
    if role in _ADMIN_ROLE_NAMES:
        return "admin"
    if role and _MANAGER_ROLE_RE.search(role):
        return "manager"
    return "member"


def is_admin_or_manager(role_name: str | None) -> bool:
    """True only for explicit Admin or Manager CRM roles (empty returns False)."""
    role = str(role_name or "").strip().lower()
    return role in _ADMIN_ROLE_NAMES or bool(role and _MANAGER_ROLE_RE.search(role))


def is_admin_role(role_name: str | None) -> bool:
    """True only for explicit Admin roles."""
    return str(role_name or "").strip().lower() in _ADMIN_ROLE_NAMES
