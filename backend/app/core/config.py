"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from functools import lru_cache
from urllib.parse import urlparse

from pydantic import BaseModel, Field

_DEV_SERVICE_KEY = "".join(["airo_crm_", "secret_token_", "change_in_prod"])


def _origin_of(url: str) -> str:
    raw = str(url or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}"
    return ""


def _parse_bool(val: str | None, default: bool) -> bool:
    if val is None or str(val).strip() == "":
        return default
    return str(val).strip().lower() in {"1", "true", "yes", "on"}


def _parse_csv(val: str | None) -> list[str]:
    if not val:
        return []
    return [item.strip() for item in str(val).split(",") if item.strip()]


class Settings(BaseModel):
    """Runtime settings for Wesal.ai CRM integration and production deployment."""

    app_env: str = "development"
    crm_base_url: str = "http://localhost:8000"
    wesal_public_url: str = ""
    internal_service_key: str = _DEV_SERVICE_KEY
    webhook_hmac_secret: str = ""
    mongodb_uri: str = "mongodb://127.0.0.1:27017"
    mongodb_db: str = "jarvis"
    session_ttl_seconds: int = 86400
    crm_timeout_seconds: float = 6.0
    allowed_origins: list[str] = Field(default_factory=list)
    trusted_hosts: list[str] = Field(default_factory=list)
    allow_standalone_auth: bool = True
    require_mongodb: bool = False
    enable_background_scheduler: bool = True
    entitlement_recheck_seconds: int = 60
    strict_prod_checks: bool = False
    log_level: str = "INFO"

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() in {"production", "prod"}


def validate_production_config(settings: Settings) -> list[str]:
    """Validate production readiness settings and return warnings or raise when strict_prod_checks=True."""
    warnings: list[str] = []
    if not settings.is_production:
        return warnings

    key = settings.internal_service_key.strip()
    if key == _DEV_SERVICE_KEY or "change_in_prod" in key or "change_me" in key or len(key) < 24:
        warnings.append("INTERNAL_SERVICE_KEY must be replaced with a random >=24 char secret in production.")

    wh_secret = settings.webhook_hmac_secret.strip()
    if not wh_secret or wh_secret == _DEV_SERVICE_KEY or "change_me" in wh_secret or len(wh_secret) < 24:
        warnings.append("WEBHOOK_HMAC_SECRET should be a strong unique secret (>=24 chars) in production.")

    pub = settings.wesal_public_url.strip()
    if not pub or "localhost" in pub or "127.0.0.1" in pub:
        warnings.append("WESAL_PUBLIC_URL must be set to your public HTTPS origin in production.")

    crm = settings.crm_base_url.strip()
    if not crm or "localhost" in crm or "127.0.0.1" in crm:
        warnings.append("CRM_BASE_URL should point to your live CRM origin in production.")

    if settings.allow_standalone_auth:
        warnings.append("ALLOW_STANDALONE_AUTH=true bypasses CRM multi-tenant licensing in production.")

    if settings.strict_prod_checks and warnings:
        raise RuntimeError("Production security check failed:\n- " + "\n- ".join(warnings))
    return warnings


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings instance."""
    raw_env = (os.getenv("APP_ENV") or os.getenv("WESAL_ENV") or os.getenv("CI_ENV") or "development").strip().lower()
    is_prod = raw_env in {"production", "prod"}

    internal_key = (os.getenv("INTERNAL_SERVICE_KEY") or _DEV_SERVICE_KEY).strip()
    crm_base = (os.getenv("CRM_BASE_URL") or "http://localhost:8000").strip().rstrip("/")
    wesal_pub = (os.getenv("WESAL_PUBLIC_URL") or os.getenv("PUBLIC_BASE_URL") or "").strip().rstrip("/")

    origins = _parse_csv(os.getenv("CORS_ALLOWED_ORIGINS"))
    for candidate in (_origin_of(wesal_pub), _origin_of(crm_base)):
        if candidate and candidate not in origins:
            origins.append(candidate)
    if not is_prod:
        for dev_orig in (
            "http://localhost:8000",
            "http://127.0.0.1:8000",
            "http://localhost:8765",
            "http://127.0.0.1:8765",
        ):
            if dev_orig not in origins:
                origins.append(dev_orig)

    return Settings(
        app_env=raw_env,
        crm_base_url=crm_base,
        wesal_public_url=wesal_pub,
        internal_service_key=internal_key,
        webhook_hmac_secret=(os.getenv("WEBHOOK_HMAC_SECRET") or internal_key).strip(),
        mongodb_uri=(os.getenv("MONGODB_URI") or "mongodb://127.0.0.1:27017").strip(),
        mongodb_db=(os.getenv("MONGODB_DB") or "jarvis").strip(),
        session_ttl_seconds=max(300, int(os.getenv("WESAL_SESSION_TTL", "86400"))),
        crm_timeout_seconds=max(1.0, float(os.getenv("CRM_TIMEOUT_SECONDS", "6.0"))),
        allowed_origins=origins,
        trusted_hosts=_parse_csv(os.getenv("TRUSTED_HOSTS")),
        allow_standalone_auth=_parse_bool(os.getenv("ALLOW_STANDALONE_AUTH"), default=not is_prod),
        require_mongodb=_parse_bool(os.getenv("REQUIRE_MONGODB"), default=is_prod),
        enable_background_scheduler=_parse_bool(os.getenv("ENABLE_BACKGROUND_SCHEDULER"), default=True),
        entitlement_recheck_seconds=max(0, int(os.getenv("ENTITLEMENT_RECHECK_SECONDS", "60"))),
        strict_prod_checks=_parse_bool(os.getenv("STRICT_PROD_CHECKS"), default=is_prod),
        log_level=(os.getenv("LOG_LEVEL") or ("INFO" if is_prod else "DEBUG")).strip().upper(),
    )
