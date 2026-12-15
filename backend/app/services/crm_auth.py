"""CRM authentication, workspace provisioning, and multi-tenant session services."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from fastapi import HTTPException
from pymongo.errors import PyMongoError

from app.core.config import get_settings
from app.core.db import ALL_COMPANY_COLLECTIONS, store
from app.core.utils import safe_json_response, utc_now
from app.repositories.connections import connection_repo
from app.schemas.auth import WorkspaceProvisionIn


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _utc_now() -> datetime:
    return utc_now()


def _upsert_workspace_and_member(ctx: dict[str, Any]) -> None:
    """Persist CRM tenant workspace and active member record idempotently."""
    now = _utc_now()
    company_id = int(ctx["company_id"])
    email = str(ctx["email"]).strip().lower()
    workspace_id = str(ctx.get("wesal_workspace_id") or f"wesal_co_{company_id}")

    connection_repo.upsert_connection(
        company_id=company_id,
        workspace_id=workspace_id,
        company_name=str(ctx.get("company_name") or f"Company {company_id}"),
        slug=str(ctx.get("company_slug") or ""),
        plan_slug=str(ctx.get("plan_slug") or "starter"),
        selected_ai=str(ctx.get("selected_ai") or "both"),
        monthly_run_limit=int(ctx.get("monthly_run_limit") or 500),
        subscription_status=str(ctx.get("subscription_status") or "active"),
        subscription_expires_at=str(ctx.get("subscription_expires_at") or ""),
        crm_base_url=str(ctx.get("crm_base_url") or ""),
        connection_status="active",
    )

    store.workspace_members.update_one(
        {"company_id": company_id, "email": email},
        {
            "$set": {
                "company_id": company_id,
                "workspace_id": workspace_id,
                "crm_user_id": int(ctx["user_id"]),
                "email": email,
                "fullname": str(ctx.get("fullname") or email),
                "role_id": int(ctx.get("role_id") or 0),
                "role_name": str(ctx.get("role_name") or "Member"),
                "is_active": True,
                "updated_at": now,
            },
            "$setOnInsert": {"created_at": now},
        },
        upsert=True,
    )


def _parse_iso_datetime(raw: Any) -> datetime | None:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError:
        return None


def check_workspace_subscription_active(conn: dict[str, Any] | None) -> None:
    """Ensure the synced CRM workspace subscription is active/trial and not expired."""
    if not conn:
        return
    sub_status = str(conn.get("subscription_status") or "active").strip().lower()
    if sub_status and sub_status not in {"active", "trial"}:
        raise HTTPException(
            status_code=403,
            detail=f"Subscription {sub_status}: Organization plan is not active. Please renew in CRM.",
        )
    exp = _parse_iso_datetime(conn.get("subscription_expires_at"))
    if exp is not None and exp < _utc_now():
        raise HTTPException(
            status_code=403,
            detail="Organization CRM subscription has expired. Please renew your plan in CRM to continue.",
        )


def is_workspace_member_active(company_id: int, email: str) -> bool:
    """Verify workspace member record has not been explicitly deactivated or permission-revoked."""
    norm_email = str(email or "").strip().lower()
    if not norm_email or int(company_id or 0) <= 0:
        return True
    member = store.workspace_members.find_one({"company_id": int(company_id), "email": norm_email})
    if not member:
        return True
    return bool(member.get("is_active", True))


def _create_session_from_context(ctx: dict[str, Any], crm_token: str = "") -> dict[str, Any]:
    """Mint a Wesal session bound strictly to the authenticated user's company_id."""
    selected_ai = str(ctx.get("selected_ai") or "both")
    if selected_ai not in {"wesal_ai", "both"}:
        raise HTTPException(
            status_code=403,
            detail="Entitlement Denied: Organization plan does not include Wesal.ai.",
        )

    sub_status = str(ctx.get("subscription_status") or "active").strip().lower()
    if sub_status and sub_status not in {"active", "trial"}:
        raise HTTPException(
            status_code=403,
            detail="Organization CRM subscription is expired or suspended.",
        )

    company_id = int(ctx["company_id"])
    existing_conn = connection_repo.get_by_company(company_id)
    if existing_conn and existing_conn.get("connection_status") == "paused":
        raise HTTPException(status_code=403, detail="Workspace connection is paused by CRM Administrator.")

    settings = get_settings()
    _upsert_workspace_and_member(ctx)

    raw_token = secrets.token_urlsafe(32)
    now = _utc_now()
    expires_at = now + timedelta(seconds=settings.session_ttl_seconds)

    session_doc = {
        "token_hash": _hash_token(raw_token),
        "crm_token": crm_token,
        "auth_mode": "crm",
        "company_id": int(ctx["company_id"]),
        "workspace_id": str(ctx.get("wesal_workspace_id") or f"wesal_co_{ctx['company_id']}"),
        "company_name": str(ctx.get("company_name") or ""),
        "company_slug": str(ctx.get("company_slug") or ""),
        "crm_user_id": int(ctx["user_id"]),
        "email": str(ctx["email"]).strip().lower(),
        "name": str(ctx.get("fullname") or ctx["email"]),
        "role_name": str(ctx.get("role_name") or "Member"),
        "plan_slug": str(ctx.get("plan_slug") or "starter"),
        "selected_ai": str(ctx.get("selected_ai") or "both"),
        "last_verified_at": now,
        "expires_at": expires_at,
        "revoked_at": None,
        "created_at": now,
    }
    store.workspace_sessions.update_one(
        {"token_hash": session_doc["token_hash"]},
        {"$set": session_doc},
        upsert=True,
    )

    return {
        "token": raw_token,
        "email": session_doc["email"],
        "name": session_doc["name"],
        "company_id": session_doc["company_id"],
        "crm_user_id": session_doc["crm_user_id"],
        "workspace_id": session_doc["workspace_id"],
        "company_name": session_doc["company_name"],
        "company_slug": session_doc["company_slug"],
        "role_name": session_doc["role_name"],
        "plan_slug": session_doc["plan_slug"],
        "selected_ai": session_doc["selected_ai"],
        "auth_mode": "crm",
    }


def provision_workspace(payload: WorkspaceProvisionIn) -> dict[str, Any]:
    """Upsert tenant workspace metadata and synced CRM staff members."""
    if payload.selected_ai not in {"wesal_ai", "both"}:
        raise HTTPException(
            status_code=403,
            detail="Entitlement Denied: Organization plan does not include Wesal.ai.",
        )

    now = _utc_now()
    workspace_id = f"wesal_co_{payload.company_id}"
    connection_repo.upsert_connection(
        company_id=payload.company_id,
        workspace_id=workspace_id,
        company_name=payload.company_name,
        slug=payload.slug,
        plan_slug=payload.plan_slug,
        selected_ai=payload.selected_ai,
        monthly_run_limit=payload.monthly_run_limit,
        subscription_status=payload.subscription_status,
        subscription_expires_at=payload.subscription_expires_at,
        crm_base_url=payload.crm_base_url,
        connection_status="active",
    )

    synced = 0
    for user in payload.users:
        email = user.email.strip().lower()
        if not email:
            continue
        store.workspace_members.update_one(
            {"company_id": payload.company_id, "email": email},
            {
                "$set": {
                    "company_id": payload.company_id,
                    "workspace_id": workspace_id,
                    "crm_user_id": user.crm_user_id,
                    "email": email,
                    "fullname": user.fullname or email,
                    "role_id": user.role_id,
                    "role_name": user.role_name,
                    "is_active": bool(user.is_active),
                    "updated_at": now,
                },
                "$setOnInsert": {"created_at": now},
            },
            upsert=True,
        )
        synced += 1

    return {
        "success": True,
        "workspace_id": workspace_id,
        "company_id": payload.company_id,
        "users_synced": synced,
    }


def _add_loopback_variants(url: str, target: list[str]) -> None:
    cleaned = url.strip().rstrip("/")
    if not cleaned:
        return
    variants = [cleaned]
    if cleaned.startswith("http://localhost"):
        variants.append(cleaned.replace("http://localhost", "http://[::1]", 1))
        variants.append(cleaned.replace("http://localhost", "http://127.0.0.1", 1))
    elif cleaned.startswith("http://127.0.0.1"):
        variants.append(cleaned.replace("http://127.0.0.1", "http://localhost", 1))
        variants.append(cleaned.replace("http://127.0.0.1", "http://[::1]", 1))
    for item in variants:
        if item not in target:
            target.append(item)


def _candidate_crm_urls(company_id: int | None = None) -> list[str]:
    """Return prioritized CRM base URLs from config and, when scoped, the target company's workspace."""
    settings = get_settings()
    candidates: list[str] = []
    if settings.crm_base_url:
        _add_loopback_variants(settings.crm_base_url, candidates)
    if company_id is not None and int(company_id) > 0:
        try:
            ws = store.workspaces.find_one({"company_id": int(company_id)})
            if ws:
                url = str(ws.get("crm_base_url") or "").strip().rstrip("/")
                if url.startswith(("http://127.0.0.1", "http://localhost")):
                    _add_loopback_variants(url, candidates)
        except PyMongoError:
            pass
    return candidates


def authenticate_with_crm(email: str, password: str) -> dict[str, Any] | None:
    """
    Verify user credentials against CRM `/api/v1/integration/authenticate`.

    Returns session payload dict if CRM verified the user.
    Returns None ONLY when CRM is unreachable (allowing local standalone fallback).
    Raises HTTPException for explicit 401/403/423 auth denials from CRM.
    """
    settings = get_settings()
    urls = _candidate_crm_urls()
    if not urls:
        return None

    last_response: httpx.Response | None = None
    req_timeout = httpx.Timeout(2.0, read=settings.crm_timeout_seconds)
    for base_url in urls:
        try:
            with httpx.Client(timeout=req_timeout) as client:
                response = client.post(
                    f"{base_url}/api/v1/integration/authenticate",
                    headers={
                        "X-Internal-API-Key": settings.internal_service_key,
                        "Accept": "application/json",
                    },
                    json={"email": email.strip().lower(), "password": password, "audience": "wesal_ai"},
                )
        except httpx.HTTPError:
            continue
        last_response = response
        if response.status_code in (200, 401, 403, 422, 423):
            break

    if last_response is None:
        return None

    response = last_response
    body = safe_json_response(response)
    if response.status_code == 200 and body.get("success") and isinstance(body.get("context"), dict):
        return _create_session_from_context(body["context"], crm_token=str(body.get("token") or ""))

    if response.status_code in (401, 403, 422, 423):
        detail = str(body.get("detail") or "Invalid CRM credentials or workspace access denied.")
        raise HTTPException(status_code=response.status_code, detail=detail)

    return None


def exchange_crm_sso_token(sso_token: str) -> dict[str, Any]:
    """Validate a one-click CRM SSO token via `/api/v1/integration/context`."""
    settings = get_settings()
    last_response: httpx.Response | None = None
    req_timeout = httpx.Timeout(2.0, read=settings.crm_timeout_seconds)
    for base_url in _candidate_crm_urls():
        try:
            with httpx.Client(timeout=req_timeout) as client:
                response = client.get(
                    f"{base_url}/api/v1/integration/context",
                    params={"token": sso_token, "audience": "wesal_ai"},
                    headers={
                        "X-Internal-API-Key": settings.internal_service_key,
                        "Accept": "application/json",
                    },
                )
        except httpx.HTTPError:
            continue
        last_response = response
        if response.status_code in (200, 401, 403, 422, 423):
            break

    if last_response is None:
        raise HTTPException(status_code=503, detail="CRM identity server unavailable.")

    response = last_response
    body = safe_json_response(response)
    if response.status_code != 200 or not body.get("success") or not isinstance(body.get("context"), dict):
        detail = str(body.get("detail") or "Invalid or expired CRM SSO token.")
        raise HTTPException(status_code=response.status_code if response.status_code >= 400 else 401, detail=detail)

    session_crm_token = str(body.get("crm_token") or sso_token)
    return _create_session_from_context(body["context"], crm_token=session_crm_token)


def _doc_to_public_account(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "email": doc.get("email", ""),
        "name": doc.get("name", ""),
        "company_id": doc.get("company_id"),
        "crm_user_id": doc.get("crm_user_id"),
        "workspace_id": doc.get("workspace_id", ""),
        "company_name": doc.get("company_name", ""),
        "company_slug": doc.get("company_slug", ""),
        "role_name": doc.get("role_name", "Member"),
        "plan_slug": doc.get("plan_slug", "starter"),
        "selected_ai": doc.get("selected_ai", "both"),
        "auth_mode": doc.get("auth_mode", "crm"),
    }


def _active_session_doc(raw_token: str) -> dict[str, Any] | None:
    token = raw_token.strip()
    if not token:
        return None
    doc = store.workspace_sessions.find_one({"token_hash": _hash_token(token)})
    if not doc or doc.get("revoked_at") is not None:
        return None
    expires_at = doc.get("expires_at")
    if isinstance(expires_at, datetime):
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at < _utc_now():
            return None
    return doc


def get_session_account(raw_token: str) -> dict[str, Any] | None:
    """Resolve an active non-revoked multi-tenant Wesal session from bearer token."""
    doc = _active_session_doc(raw_token)
    return _doc_to_public_account(doc) if doc else None


def get_session_with_crm_token(raw_token: str) -> tuple[dict[str, Any] | None, str]:
    """Single-query session + linked CRM token resolver (avoids duplicate session DB lookups)."""
    doc = _active_session_doc(raw_token)
    if not doc:
        return None, ""
    return _doc_to_public_account(doc), str(doc.get("crm_token") or "")


def verify_runtime_crm_entitlement(raw_token: str) -> dict[str, Any] | None:
    """
    Re-check live CRM entitlement during execution using stored CRM token.

    If CRM rejects the token or revokes wesal_ai access (401/403), the local session
    is revoked immediately and HTTPException(403) is raised.
    Returns updated session dict or None when CRM cannot be reached.
    """
    raw_token = raw_token.strip()
    if not raw_token:
        return None
    token_hash = _hash_token(raw_token)
    doc = store.workspace_sessions.find_one({"token_hash": token_hash})
    if not doc or doc.get("revoked_at") is not None:
        raise HTTPException(status_code=401, detail="Session revoked or expired.")

    crm_token = str(doc.get("crm_token") or "")
    if not crm_token:
        return get_session_account(raw_token)

    settings = get_settings()
    req_timeout = httpx.Timeout(2.0, read=settings.crm_timeout_seconds)
    last_response: httpx.Response | None = None
    doc_cid = int(doc.get("company_id") or 0) or None
    for base_url in _candidate_crm_urls(company_id=doc_cid):
        try:
            with httpx.Client(timeout=req_timeout) as client:
                response = client.get(
                    f"{base_url}/api/v1/integration/context",
                    params={"token": crm_token, "audience": "wesal_ai"},
                    headers={
                        "X-Internal-API-Key": settings.internal_service_key,
                        "Accept": "application/json",
                    },
                )
        except httpx.HTTPError:
            continue
        last_response = response
        if response.status_code in (200, 401, 403):
            break

    if last_response is None:
        return get_session_account(raw_token)

    if last_response.status_code in (401, 403):
        store.workspace_sessions.update_one(
            {"token_hash": token_hash},
            {"$set": {"revoked_at": _utc_now()}},
        )
        body = safe_json_response(last_response)
        detail = str(body.get("detail") or "Workspace entitlement revoked by CRM.")
        raise HTTPException(status_code=403, detail=detail)

    body = safe_json_response(last_response)
    ctx = body.get("context")
    if last_response.status_code == 200 and isinstance(ctx, dict):
        selected_ai = str(ctx.get("selected_ai") or "both")
        if selected_ai not in {"wesal_ai", "both"} or not ctx.get("can_access_wesal", True):
            store.workspace_sessions.update_one(
                {"token_hash": token_hash},
                {"$set": {"revoked_at": _utc_now()}},
            )
            raise HTTPException(status_code=403, detail="Entitlement Denied: Wesal.ai disabled in CRM.")
        _upsert_workspace_and_member(ctx)
        store.workspace_sessions.update_one(
            {"token_hash": token_hash},
            {
                "$set": {
                    "plan_slug": str(ctx.get("plan_slug") or "starter"),
                    "selected_ai": selected_ai,
                    "last_verified_at": _utc_now(),
                }
            },
        )
    else:
        store.workspace_sessions.update_one(
            {"token_hash": token_hash},
            {"$set": {"last_verified_at": _utc_now()}},
        )

    return get_session_account(raw_token)


def verify_session_crm_entitlement_if_stale(raw_token: str) -> dict[str, Any] | None:
    """Re-verify CRM entitlement at most once every `entitlement_recheck_seconds` in live runtime."""
    import os

    if os.getenv("PYTEST_CURRENT_TEST"):
        return None
    settings = get_settings()
    ttl = int(getattr(settings, "entitlement_recheck_seconds", 0) or 0)
    if ttl <= 0:
        return None
    doc = _active_session_doc(raw_token)
    if not doc or not doc.get("crm_token"):
        return None
    last_verified = doc.get("last_verified_at")
    if isinstance(last_verified, datetime):
        if last_verified.tzinfo is None:
            last_verified = last_verified.replace(tzinfo=UTC)
        if (_utc_now() - last_verified).total_seconds() < ttl:
            return None
    return verify_runtime_crm_entitlement(raw_token)


def get_crm_token_for_session(raw_token: str) -> str:
    """Return active linked CRM token for an authenticated Wesal session, or empty string."""
    raw_token = raw_token.strip()
    if not raw_token:
        return ""
    doc = store.workspace_sessions.find_one({"token_hash": _hash_token(raw_token)})
    if not doc or doc.get("revoked_at") is not None:
        return ""
    expires_at = doc.get("expires_at")
    if isinstance(expires_at, datetime):
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at < _utc_now():
            return ""
    return str(doc.get("crm_token") or "")


def revoke_session(raw_token: str) -> bool:
    """Revoke Wesal session and notify CRM revoke endpoint if linked."""
    raw_token = raw_token.strip()
    if not raw_token:
        return False

    token_hash = _hash_token(raw_token)
    doc = store.workspace_sessions.find_one({"token_hash": token_hash})
    if not doc:
        return False

    store.workspace_sessions.update_one(
        {"token_hash": token_hash},
        {"$set": {"revoked_at": _utc_now()}},
    )

    crm_token = str(doc.get("crm_token") or "")
    if crm_token:
        settings = get_settings()
        for base_url in _candidate_crm_urls():
            try:
                with httpx.Client(timeout=2.0) as client:
                    client.post(
                        f"{base_url}/api/v1/integration/revoke",
                        headers={"X-Internal-API-Key": settings.internal_service_key},
                        json={"token": crm_token},
                    )
                break
            except httpx.HTTPError:
                continue

    return True


def purge_company_data(company_id: int) -> dict[str, int]:
    """
    §12 Rule #10 Tenant Deletion & Offboarding:
    Remove all persisted company records, workflows, findings, caches, and sessions
    for `company_id` strictly without touching any other tenant.
    """
    cid = int(company_id)
    deleted_counts: dict[str, int] = {}

    for col_name in ALL_COMPANY_COLLECTIONS:
        res = store._col(col_name).delete_many({"company_id": cid})
        deleted_counts[col_name] = int(getattr(res, "deleted_count", res) or 0)

    for attr_name in ("copilot_turns", "workspace_sessions", "workspace_members", "workspaces"):
        res = getattr(store, attr_name).delete_many({"company_id": cid})
        deleted_counts[attr_name] = int(getattr(res, "deleted_count", res) or 0)

    # Clear per-tenant in-memory identity lookup cache entries cleanly
    from app.services.inbox_ai import _IDENTITY_CACHE

    stale_keys = [k for k in list(_IDENTITY_CACHE.keys()) if isinstance(k, tuple) and k[0] == cid]
    for k in stale_keys:
        _IDENTITY_CACHE.pop(k, None)
    deleted_counts["identity_cache_entries"] = len(stale_keys)
    return deleted_counts


def revoke_workspace_access(
    *,
    company_id: int,
    crm_user_id: int | None = None,
    reason: str = "",
    update_connection_status: bool = False,
) -> dict[str, Any]:
    """Immediately revoke active Wesal sessions (and optionally company workspace access) from CRM control."""
    cid = int(company_id)
    now = _utc_now()
    sess_filt: dict[str, Any] = {"company_id": cid}
    if crm_user_id and int(crm_user_id) > 0:
        uid = int(crm_user_id)
        sess_filt["crm_user_id"] = uid
        store.workspace_members.update_many(
            {"company_id": cid, "crm_user_id": uid},
            {"$set": {"is_active": False, "updated_at": now}},
        )
    else:
        uid = None
        if update_connection_status:
            connection_repo.set_status(cid, "revoked", reason=reason.strip() or "Revoked by CRM administrator")

    revoked_count = int(store.workspace_sessions.update_many(sess_filt, {"$set": {"revoked_at": now}}) or 0)
    return {
        "success": True,
        "company_id": cid,
        "crm_user_id": uid,
        "sessions_revoked": revoked_count,
    }
