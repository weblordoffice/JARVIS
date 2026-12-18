"""Typed async CRM API client with bounded retry on 429/503 only."""

from __future__ import annotations

import asyncio
import logging
import re
import secrets
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.utils import safe_json_response
from app.services.crm_auth import _candidate_crm_urls
from app.services.crm_cache import crm_read_cache

logger = logging.getLogger(__name__)
RETRYABLE_STATUS_CODES = {429, 503}
_CALENDAR_EVENT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,160}$")


class CrmClientError(Exception):
    """Structured error raised when CRM `/api/v1/*` rejects or fails a request."""

    def __init__(self, status_code: int, detail: str, *, retryable: bool = False) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
        self.retryable = retryable


class CrmApiClient:
    """Async client calling authenticated CRM `/api/v1/*` APIs on behalf of a CRM user."""

    def __init__(
        self,
        *,
        crm_token: str,
        company_id: int | None = None,
        request_id: str | None = None,
        max_retries: int = 2,
        backoff_seconds: float = 0.15,
        bypass_cache: bool = False,
    ) -> None:
        self.crm_token = crm_token.strip()
        self.company_id = int(company_id) if company_id else None
        self.request_id = request_id or f"req_{secrets.token_hex(8)}"
        self.max_retries = max(0, max_retries)
        self.backoff_seconds = max(0.0, backoff_seconds)
        self.bypass_cache = bool(bypass_cache)
        self.settings = get_settings()

    def _headers(self, extra_headers: dict[str, str] | None = None) -> dict[str, str]:
        headers = {
            "X-Internal-API-Key": self.settings.internal_service_key,
            "Authorization": f"Bearer {self.crm_token}",
            "X-Request-Id": self.request_id,
            "Accept": "application/json",
        }
        if extra_headers:
            headers.update(extra_headers)
        return headers

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        allow_retry: bool = True,
        read_timeout_seconds: float | None = None,
        extra_headers: dict[str, str] | None = None,
        use_cache: bool = True,
    ) -> dict[str, Any]:
        norm_method = str(method or "GET").upper()
        if norm_method == "GET" and use_cache and not self.bypass_cache:
            cached = crm_read_cache.get(
                company_id=self.company_id,
                crm_token=self.crm_token,
                path=path,
                params=params,
            )
            if cached is not None:
                return cached

        urls = _candidate_crm_urls(company_id=self.company_id)
        if not urls:
            raise CrmClientError(503, "CRM URL is not configured.", retryable=True)

        read_timeout = read_timeout_seconds or self.settings.crm_timeout_seconds
        timeout = httpx.Timeout(2.0, read=read_timeout)
        last_exc: CrmClientError | None = None
        max_attempts = (self.max_retries + 1) if allow_retry else 1

        for attempt in range(max_attempts):
            saw_retryable = False
            async with httpx.AsyncClient(timeout=timeout) as client:
                for base_url in urls:
                    try:
                        resp = await client.request(
                            norm_method,
                            f"{base_url}{path}",
                            params=params,
                            json=json_body,
                            headers=self._headers(extra_headers),
                        )
                    except httpx.ConnectError as exc:
                        # Safe to try alternate loopback address before request leaves socket.
                        logger.warning("CRM connection attempt failed (%s): %s", base_url, exc)
                        last_exc = CrmClientError(
                            503,
                            "Unable to reach CRM right now. Please try again in a moment.",
                            retryable=allow_retry,
                        )
                        saw_retryable = allow_retry
                        continue
                    except httpx.HTTPError as exc:
                        logger.warning("CRM HTTP request error (%s %s): %s", norm_method, path, exc)
                        exc_err = CrmClientError(
                            503,
                            "Temporary connection issue while talking to CRM. Please try again.",
                            retryable=allow_retry,
                        )
                        if not allow_retry:
                            raise exc_err from exc
                        last_exc = exc_err
                        saw_retryable = True
                        break

                    body = safe_json_response(resp)
                    if resp.status_code in (200, 201):
                        if norm_method == "GET":
                            crm_read_cache.set(
                                company_id=self.company_id,
                                crm_token=self.crm_token,
                                path=path,
                                params=params,
                                data=body,
                            )
                        elif path not in {"/api/v1/copilot/ask", "/api/v1/calendar/busy-slots"}:
                            crm_read_cache.invalidate_company(self.company_id)
                        return body

                    err_list = body.get("errors") if isinstance(body.get("errors"), list) else []
                    err_msg = err_list[0].get("message") if err_list and isinstance(err_list[0], dict) else ""
                    detail = str(
                        body.get("detail") or err_msg or body.get("message") or f"CRM API error HTTP {resp.status_code}"
                    )
                    if resp.status_code in RETRYABLE_STATUS_CODES and allow_retry:
                        last_exc = CrmClientError(resp.status_code, detail, retryable=True)
                        saw_retryable = True
                        break

                    # Fail fast cleanly without retrying 401/403/404/409/422 or non-idempotent POSTs
                    raise CrmClientError(resp.status_code, detail, retryable=False)

            if not saw_retryable or attempt >= max_attempts - 1:
                break
            await asyncio.sleep(self.backoff_seconds * (attempt + 1))

        raise last_exc or CrmClientError(503, "CRM service temporarily unavailable.", retryable=allow_retry)

    async def search_entities(self, query: str, types: list[str] | None = None, limit: int = 20) -> dict[str, Any]:
        params: dict[str, Any] = {"q": query, "limit": max(1, min(200, int(limit or 20)))}
        if types:
            params["types"] = ",".join(types)
        return await self._request("GET", "/api/v1/entities/search", params=params)

    async def list_leads(
        self, *, limit: int = 100, status: str = "", query: str = "", offset: int = 0
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": max(1, min(500, int(limit or 100))), "status": status, "q": query}
        if int(offset or 0) > 0:
            params["offset"] = int(offset)
        return await self._request("GET", "/api/v1/leads", params=params)

    async def get_lead(self, lead_id: int) -> dict[str, Any]:
        return await self._request("GET", f"/api/v1/leads/{int(lead_id)}")

    async def list_quotations(self, *, limit: int = 100, status: str = "", query: str = "") -> dict[str, Any]:
        params = {"limit": max(1, min(500, int(limit or 100))), "status": status, "q": query}
        return await self._request("GET", "/api/v1/quotations", params=params)

    async def get_quotation(self, quote_id: int) -> dict[str, Any]:
        return await self._request("GET", f"/api/v1/quotations/{int(quote_id)}")

    async def get_quotation_items(self, quote_id: int) -> dict[str, Any]:
        return await self._request("GET", f"/api/v1/quotations/{int(quote_id)}/items")

    async def list_orders(self, *, limit: int = 100, status: str = "", query: str = "") -> dict[str, Any]:
        params = {"limit": max(1, min(500, int(limit or 100))), "status": status, "q": query}
        return await self._request("GET", "/api/v1/orders", params=params)

    async def get_order(self, order_id: int) -> dict[str, Any]:
        return await self._request("GET", f"/api/v1/orders/{int(order_id)}")

    async def get_document(self, doc_id: int) -> dict[str, Any]:
        return await self._request("GET", f"/api/v1/documents/{int(doc_id)}")

    async def copilot_tools(self) -> dict[str, Any]:
        return await self._request("GET", "/api/v1/copilot/tools")

    async def copilot_ask(self, query: str, *, session_id: int | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"query": query}
        if session_id and int(session_id) > 0:
            payload["session_id"] = int(session_id)
        return await self._request(
            "POST",
            "/api/v1/copilot/ask",
            json_body=payload,
            allow_retry=False,
            read_timeout_seconds=max(self.settings.crm_timeout_seconds, 45.0),
        )

    async def copilot_confirm(
        self,
        *,
        token: str,
        nonce: str = "",
        decision: str = "execute",
        action_name: str = "",
        entity_id: int = 0,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "token": token,
            "nonce": nonce,
            "decision": decision or "execute",
            "action_name": action_name,
            "entity_id": int(entity_id or 0),
            "params": params or {},
        }
        return await self._request(
            "POST",
            "/api/v1/copilot/confirm",
            json_body=payload,
            allow_retry=False,
            read_timeout_seconds=max(self.settings.crm_timeout_seconds, 30.0),
        )

    async def get_lead_meta(self) -> dict[str, Any]:
        return await self._request("GET", "/api/v1/leads/meta")

    async def create_lead(self, payload: dict[str, Any], *, idempotency_key: str) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/v1/leads",
            json_body=payload,
            allow_retry=False,
            extra_headers={"Idempotency-Key": idempotency_key},
        )

    async def update_lead(self, lead_id: int, payload: dict[str, Any], *, idempotency_key: str) -> dict[str, Any]:
        return await self._request(
            "PATCH",
            f"/api/v1/leads/{int(lead_id)}",
            json_body=payload,
            allow_retry=False,
            extra_headers={"Idempotency-Key": idempotency_key},
        )

    async def list_tasks(self, *, limit: int = 50, status: str = "", query: str = "") -> dict[str, Any]:
        params: dict[str, Any] = {"limit": max(1, min(100, int(limit or 50)))}
        if status.strip():
            params["status"] = status.strip()
        if query.strip():
            params["q"] = query.strip()
        return await self._request("GET", "/api/v1/tasks", params=params)

    async def create_task(self, payload: dict[str, Any], *, idempotency_key: str) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/v1/tasks",
            json_body=payload,
            allow_retry=False,
            extra_headers={"Idempotency-Key": idempotency_key},
        )

    async def get_task(self, task_id: int) -> dict[str, Any]:
        return await self._request("GET", f"/api/v1/tasks/{int(task_id)}")

    async def update_task(self, task_id: int, payload: dict[str, Any], *, idempotency_key: str) -> dict[str, Any]:
        return await self._request(
            "PATCH",
            f"/api/v1/tasks/{int(task_id)}",
            json_body=payload,
            allow_retry=False,
            extra_headers={"Idempotency-Key": idempotency_key},
        )

    async def create_activity(self, payload: dict[str, Any], *, idempotency_key: str) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/v1/activities",
            json_body=payload,
            allow_retry=False,
            extra_headers={"Idempotency-Key": idempotency_key},
        )

    async def fetch_events_cursor(self, *, cursor: int = 0, limit: int = 50) -> dict[str, Any]:
        return await self._request(
            "GET",
            "/api/v1/integration/events",
            params={"cursor": int(cursor), "limit": int(limit)},
        )

    async def preview_proforma_invoice(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", "/api/v1/proforma-invoices/preview", json_body=payload)

    async def create_proforma_invoice(self, payload: dict[str, Any], *, idempotency_key: str) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/v1/proforma-invoices",
            json_body=payload,
            allow_retry=False,
            extra_headers={"Idempotency-Key": idempotency_key},
        )

    async def get_proforma_invoice(self, pi_id: int) -> dict[str, Any]:
        return await self._request("GET", f"/api/v1/proforma-invoices/{int(pi_id)}")

    async def preview_order(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", "/api/v1/orders/preview", json_body=payload)

    async def create_order(self, payload: dict[str, Any], *, idempotency_key: str) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/v1/orders",
            json_body=payload,
            allow_retry=False,
            extra_headers={"Idempotency-Key": idempotency_key},
        )

    async def get_operation(self, operation_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/api/v1/operations/{operation_id}")

    async def list_approvals(self, *, case_id: str = "", decision: str = "", limit: int = 30) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": limit}
        if case_id:
            params["case_id"] = case_id
        if decision:
            params["decision"] = decision
        return await self._request("GET", "/api/v1/approvals", params=params)

    async def create_approval(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", "/api/v1/approvals", json_body=payload, allow_retry=False)

    async def decide_approval(
        self,
        approval_id: str,
        *,
        decision: str,
        reason: str = "",
        payload_hash: str = "",
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"decision": decision, "reason": reason}
        if payload_hash:
            body["payload_hash"] = payload_hash
        return await self._request(
            "POST",
            f"/api/v1/approvals/{approval_id}/decision",
            json_body=body,
            allow_retry=False,
        )

    async def send_message(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", "/api/v1/messages", json_body=payload, allow_retry=False)

    async def list_messages(self, *, case_id: str = "", limit: int = 30) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": limit}
        if case_id:
            params["case_id"] = case_id
        return await self._request("GET", "/api/v1/messages", params=params)

    async def get_message(self, message_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/api/v1/messages/{message_id}")

    async def get_channel_status(self) -> dict[str, Any]:
        return await self._request("GET", "/api/v1/messages/channel-status")

    async def list_whatsapp_templates(self) -> dict[str, Any]:
        return await self._request("GET", "/api/v1/messages/whatsapp-templates")

    async def fetch_email_inbox(self, *, limit: int = 15) -> dict[str, Any]:
        return await self._request(
            "GET",
            "/api/v1/messages/email-inbox",
            params={"limit": max(1, min(25, int(limit or 15)))},
            read_timeout_seconds=max(self.settings.crm_timeout_seconds, 25.0),
        )

    async def get_calendar_events(
        self,
        *,
        time_min: str = "",
        time_max: str = "",
        limit: int = 40,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": max(1, min(100, int(limit or 40)))}
        if time_min:
            params["time_min"] = time_min
        if time_max:
            params["time_max"] = time_max
        return await self._request(
            "GET",
            "/api/v1/calendar/events",
            params=params,
            read_timeout_seconds=max(self.settings.crm_timeout_seconds, 20.0),
        )

    async def create_calendar_event(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/v1/calendar/events",
            json_body=payload,
            read_timeout_seconds=max(self.settings.crm_timeout_seconds, 20.0),
        )

    async def update_calendar_event(self, event_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        clean_id = str(event_id or "").strip()
        if not _CALENDAR_EVENT_ID_RE.match(clean_id):
            raise CrmClientError(422, "Invalid Google Calendar event_id.")
        return await self._request(
            "PATCH",
            f"/api/v1/calendar/events/{clean_id}",
            json_body=payload,
            read_timeout_seconds=max(self.settings.crm_timeout_seconds, 20.0),
        )

    async def delete_calendar_event(self, event_id: str) -> dict[str, Any]:
        clean_id = str(event_id or "").strip()
        if not _CALENDAR_EVENT_ID_RE.match(clean_id):
            raise CrmClientError(422, "Invalid Google Calendar event_id.")
        return await self._request(
            "DELETE",
            f"/api/v1/calendar/events/{clean_id}",
            read_timeout_seconds=max(self.settings.crm_timeout_seconds, 20.0),
        )

    async def get_calendar_freebusy(
        self,
        *,
        time_min: str,
        time_max: str,
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/v1/calendar/freebusy",
            json_body={"time_min": time_min, "time_max": time_max},
            read_timeout_seconds=max(self.settings.crm_timeout_seconds, 20.0),
        )

    async def download_whatsapp_media(self, media_id: str, *, max_bytes: int = 10 * 1024 * 1024) -> bytes:
        """Download inbound WhatsApp media binary securely via CRM tenant proxy."""
        clean_id = str(media_id or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{5,100}", clean_id):
            raise CrmClientError(422, "Invalid WhatsApp media ID.")

        urls = _candidate_crm_urls(company_id=self.company_id)
        if not urls:
            raise CrmClientError(503, "CRM URL is not configured.", retryable=True)

        timeout = httpx.Timeout(3.0, read=max(self.settings.crm_timeout_seconds, 20.0))
        path = f"/api/v1/messages/whatsapp-media/{clean_id}"
        last_exc: CrmClientError | None = None

        async with httpx.AsyncClient(timeout=timeout) as client:
            for base_url in urls:
                try:
                    resp = await client.get(
                        f"{base_url}{path}",
                        headers=self._headers({"Accept": "application/pdf,application/octet-stream,*/*"}),
                    )
                except httpx.ConnectError as exc:
                    last_exc = CrmClientError(503, f"CRM connection error: {exc}", retryable=True)
                    continue
                except httpx.HTTPError as exc:
                    raise CrmClientError(503, f"Failed downloading WhatsApp media: {exc}", retryable=True) from exc

                if resp.status_code == 200:
                    raw = bytes(resp.content or b"")
                    if len(raw) > max_bytes:
                        raise CrmClientError(413, "WhatsApp PDF exceeds maximum 10 MB size limit.")
                    if not raw:
                        raise CrmClientError(422, "Downloaded WhatsApp media file is empty.")
                    return raw

                body = safe_json_response(resp)
                detail = str(body.get("detail") or body.get("message") or f"CRM media error HTTP {resp.status_code}")
                raise CrmClientError(resp.status_code, detail, retryable=resp.status_code in RETRYABLE_STATUS_CODES)

        raise last_exc or CrmClientError(503, "CRM service unavailable while fetching WhatsApp media.", retryable=True)


async def mint_service_crm_token(company_id: int) -> str | None:
    """Request a short-lived tenant-scoped service Bearer token from CRM for background/webhook tasks."""
    cid = int(company_id or 0)
    if cid <= 0:
        return None
    settings = get_settings()
    urls = _candidate_crm_urls(company_id=cid)
    if not urls:
        return None
    timeout = httpx.Timeout(2.5, read=max(settings.crm_timeout_seconds, 8.0))
    headers = {
        "X-Internal-API-Key": settings.internal_service_key,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    async with httpx.AsyncClient(timeout=timeout) as client:
        for base_url in urls:
            try:
                resp = await client.post(
                    f"{base_url}/api/v1/integration/service-token",
                    json={"company_id": cid},
                    headers=headers,
                )
            except httpx.ConnectError:
                continue
            except httpx.HTTPError as exc:
                logger.warning("mint_service_crm_token failed for company %s: %s", cid, exc)
                return None
            if resp.status_code == 200:
                data = safe_json_response(resp)
                tok = str(data.get("token") or "").strip()
                if tok:
                    return tok
            return None
    return None


async def trigger_crm_outbox_dispatch(*, limit: int = 25) -> dict[str, Any]:
    """Nudge CRM outbox dispatcher so any queued webhooks are delivered even after transient restarts."""
    settings = get_settings()
    urls = _candidate_crm_urls()
    if not urls:
        return {"success": False, "delivered": 0}
    timeout = httpx.Timeout(2.5, read=8.0)
    headers = {
        "X-Internal-API-Key": settings.internal_service_key,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    async with httpx.AsyncClient(timeout=timeout) as client:
        for base_url in urls:
            try:
                resp = await client.post(
                    f"{base_url}/api/v1/integration/outbox/dispatch",
                    json={"limit": max(1, min(50, int(limit)))},
                    headers=headers,
                )
                if resp.status_code == 200:
                    return safe_json_response(resp)
                return {"success": False, "status_code": resp.status_code}
            except httpx.ConnectError:
                continue
            except httpx.HTTPError:
                return {"success": False}
    return {"success": False}
