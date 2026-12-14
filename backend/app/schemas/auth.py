"""Authentication and workspace provisioning schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class WorkspaceUserIn(BaseModel):
    """Single active CRM organization user to sync into Wesal.ai."""

    crm_user_id: int
    email: str
    fullname: str = ""
    role_id: int = 0
    role_name: str = "Member"
    is_active: bool = True


class WorkspaceProvisionIn(BaseModel):
    """Tenant provisioning payload sent by CRM when a workspace activates Wesal.ai."""

    company_id: int = Field(gt=0)
    company_name: str
    slug: str = ""
    plan_slug: str = "starter"
    selected_ai: str = "both"
    monthly_run_limit: int = 500
    subscription_status: str = "active"
    subscription_expires_at: str = ""
    crm_base_url: str = ""
    users: list[WorkspaceUserIn] = Field(default_factory=list)


class SsoExchangeIn(BaseModel):
    """Short-lived CRM SSO token exchange payload."""

    sso_token: str = Field(min_length=16)
