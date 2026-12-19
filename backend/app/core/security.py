"""Security guards, internal API key verification, and tenant entitlement checks."""

from __future__ import annotations

import secrets
from typing import Any

from fastapi import HTTPException, Request

from app.connectors.crm_client import CrmApiClient
from app.core.config import get_settings
from app.repositories.connections import connection_repo
from app.services.crm_auth import (
    check_workspace_subscription_active,
    get_session_with_crm_token,
    is_workspace_member_active,
    verify_runtime_crm_entitlement,
    verify_session_crm_entitlement_if_stale,
)


def verify_internal_api_key(provided_key: str | None) -> None:
    """Validate internal X-Internal-API-Key header using constant-time comparison."""
    expected = get_settings().internal_service_key
    if not provided_key or not secrets.compare_digest(provided_key.strip(), expected):
        raise HTTPException(status_code=401, detail="Unauthorized internal API key.")


def extract_bearer_token(request: Request) -> str:
    """Extract Bearer token cleanly from Authorization header."""
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        return ""
    return header[7:].strip()


def require_authenticated_context(request: Request) -> dict[str, Any]:
    """Resolve authenticated Wesal session and reject spoofed tenant identifiers."""
    token = extract_bearer_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Sign in required.")

    account, crm_token = get_session_with_crm_token(token)
    if account is None:
        raise HTTPException(status_code=401, detail="Invalid or expired session token.")

    session_cid = account.get("company_id")
    header_cid = request.headers.get("x-company-id")
    query_cid = request.query_params.get("company_id")
    supplied_cid = header_cid or query_cid
    if supplied_cid is not None and str(supplied_cid).strip() != "":
        if session_cid is None or str(supplied_cid).strip() != str(session_cid):
            raise HTTPException(status_code=403, detail="Tenant isolation violation: company_id mismatch.")

    request.state.crm_token_cache = crm_token
    return account


def require_crm_entitled_context(request: Request, *, verify_live: bool = True) -> dict[str, Any]:
    """Verify session is CRM-linked, subscribed, role-active, and entitled to wesal_ai."""
    account = require_authenticated_context(request)
    if account.get("auth_mode") != "crm" or not account.get("company_id"):
        raise HTTPException(status_code=403, detail="No active CRM workspace link for this session.")

    company_id = int(account["company_id"])
    conn = connection_repo.get_by_company(company_id)
    if conn and conn.get("connection_status") in {"paused", "revoked"}:
        raise HTTPException(status_code=403, detail=f"CRM workspace connection is {conn['connection_status']}.")

    check_workspace_subscription_active(conn)

    if not is_workspace_member_active(company_id, str(account.get("email") or "")):
        raise HTTPException(
            status_code=403,
            detail="Your CRM account or role no longer has access to Wesal.ai.",
        )

    selected_ai = str((conn or {}).get("selected_ai") or account.get("selected_ai") or "both")
    if selected_ai not in {"wesal_ai", "both"}:
        raise HTTPException(
            status_code=403,
            detail="Entitlement Denied: Organization plan does not include Wesal.ai.",
        )

    token = extract_bearer_token(request)
    if verify_live:
        account = verify_runtime_crm_entitlement(token) or account
    else:
        refreshed = verify_session_crm_entitlement_if_stale(token)
        if refreshed is not None:
            account = refreshed

    return account


def enforce_wesal_run_quota(
    account: dict[str, Any],
    *,
    action: str,
    units: int = 1,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Enforce monthly AI run allowance for CRM workspaces and record consumption."""
    from app.services.autonomy_policy import enforce_and_record_ai_run

    return enforce_and_record_ai_run(account, action=action, units=units, metadata=metadata)


def resolve_crm_request_client(
    request: Request,
    *,
    verify_live: bool = False,
    require_user_id: bool = False,
    client_cls: type[CrmApiClient] = CrmApiClient,
) -> tuple[dict[str, Any], CrmApiClient]:
    """Shared request auth + CRM API client builder using single-query cached session token."""
    account = require_crm_entitled_context(request, verify_live=verify_live)
    crm_token = str(getattr(request.state, "crm_token_cache", "") or "")
    if not crm_token or not account.get("company_id") or (require_user_id and not account.get("crm_user_id")):
        raise HTTPException(
            status_code=403, detail="CRM access token missing for this session. Please reconnect from CRM."
        )
    req_id = request.headers.get("x-request-id") or None
    bypass_cache = (
        request.query_params.get("refresh") == "1" or request.headers.get("x-bypass-cache", "").strip() == "1"
    )
    client = client_cls(
        crm_token=crm_token,
        company_id=int(account["company_id"]),
        request_id=req_id,
    )
    if bypass_cache:
        client.bypass_cache = True
    return account, client


def is_emergency_stop_active(request: Request, company_id: int | None = None) -> bool:
    """Resolve emergency stop strictly per CRM company when set, falling back to global state."""
    cid = int(company_id or 0)
    per_company = getattr(request.app.state, "company_emergency_stops", None)
    if cid > 0 and isinstance(per_company, dict) and cid in per_company:
        return bool(per_company[cid])
    if cid > 0:
        from app.core.db import store

        ws = store.workspaces.find_one({"company_id": cid})
        if isinstance(ws, dict) and "emergency_stop" in ws:
            return bool(ws.get("emergency_stop"))
    return bool(getattr(request.app.state, "emergency_stop", False))


def set_company_emergency_stop(request: Request, company_id: int, enabled: bool) -> None:
    """Persist isolated per-company emergency stop toggle on app state and workspace store."""
    cid = int(company_id)
    stops = getattr(request.app.state, "company_emergency_stops", None)
    if not isinstance(stops, dict):
        stops = {}
        request.app.state.company_emergency_stops = stops
    stops[cid] = bool(enabled)
    if cid > 0:
        from app.core.db import store

        store.workspaces.update_one({"company_id": cid}, {"$set": {"emergency_stop": bool(enabled)}})
