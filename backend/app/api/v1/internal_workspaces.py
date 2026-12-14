"""Internal workspace provisioning & CRM SSO integration endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel

from app.core.security import extract_bearer_token, verify_internal_api_key
from app.schemas.auth import SsoExchangeIn, WorkspaceProvisionIn
from app.services.crm_auth import (
    exchange_crm_sso_token,
    provision_workspace,
    purge_company_data,
    revoke_session,
    revoke_workspace_access,
)

router = APIRouter(tags=["CRM Integration"])


class WorkspaceRevokeIn(BaseModel):
    company_id: int
    crm_user_id: int | None = None
    reason: str = ""
    update_connection_status: bool = False


@router.post("/api/v1/internal/workspaces/provision")
def internal_provision_workspace(
    body: WorkspaceProvisionIn,
    x_internal_api_key: str | None = Header(default=None, alias="X-Internal-API-Key"),
) -> dict:
    """Idempotently provision a CRM company workspace and active org members."""
    verify_internal_api_key(x_internal_api_key)
    return provision_workspace(body)


@router.post("/api/v1/auth/sso-exchange")
def sso_exchange(body: SsoExchangeIn) -> dict:
    """Exchange a short-lived CRM SSO launch token for a Wesal.ai workspace session."""
    return exchange_crm_sso_token(body.sso_token)


@router.post("/api/v1/auth/logout")
def logout_session(request: Request) -> dict:
    """Revoke active bearer token session across Wesal.ai and CRM."""
    token = extract_bearer_token(request)
    revoked = revoke_session(token)
    return {"success": True, "revoked": revoked}


@router.delete("/api/v1/internal/workspaces/{company_id}")
def internal_purge_workspace(
    company_id: int,
    x_internal_api_key: str | None = Header(default=None, alias="X-Internal-API-Key"),
) -> dict:
    """Offboard and purge all Wesal.ai records and sessions for a deleted CRM company."""
    verify_internal_api_key(x_internal_api_key)
    deleted = purge_company_data(company_id)
    return {"success": True, "company_id": int(company_id), "deleted": deleted}


@router.post("/api/v1/internal/workspaces/revoke")
def internal_revoke_workspace(
    body: WorkspaceRevokeIn,
    x_internal_api_key: str | None = Header(default=None, alias="X-Internal-API-Key"),
) -> dict:
    """Revoke active Wesal sessions for a CRM user or whole organization immediately."""
    verify_internal_api_key(x_internal_api_key)
    if int(body.company_id or 0) <= 0:
        raise HTTPException(status_code=422, detail="Valid company_id is required.")
    return revoke_workspace_access(
        company_id=int(body.company_id),
        crm_user_id=body.crm_user_id,
        reason=body.reason,
        update_connection_status=bool(body.update_connection_status),
    )
