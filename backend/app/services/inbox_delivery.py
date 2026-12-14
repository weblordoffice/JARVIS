"""Strong error-handling & real-time CRM channel delivery engine for AI Inbox replies."""

from __future__ import annotations

import re
import time
from collections.abc import AsyncIterator, Callable
from typing import Any

from app.connectors.crm_client import CrmApiClient, CrmClientError
from app.core.config import get_settings

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _crm_base_url() -> str:
    return get_settings().crm_base_url.rstrip("/")


def build_delivery_error(
    *,
    error_code: str,
    title: str,
    message: str,
    detail: str = "",
    channel: str = "",
    action_label: str = "",
    action_url: str = "",
    retryable: bool = False,
    step: str = "error",
    progress: int = 100,
) -> dict[str, Any]:
    """Return a consistent structured error payload for the real-time delivery modal."""
    return {
        "type": "error",
        "error_code": error_code,
        "title": title,
        "message": message,
        "detail": detail or message,
        "channel": channel,
        "action_label": action_label,
        "action_url": action_url,
        "retryable": retryable,
        "step": step,
        "progress": progress,
    }


def _classify_crm_exception(exc: CrmClientError, channel: str, crm_channel: str) -> dict[str, Any]:
    base = _crm_base_url()
    ch_label = "WhatsApp" if crm_channel == "whatsapp" else "Gmail / Email"
    connect_path = "/integrations/whatsapp" if crm_channel == "whatsapp" else "/integrations/email"
    msg_lower = str(exc.detail or "").lower()

    if exc.status_code == 401 or (exc.status_code == 403 and "session" in msg_lower):
        return build_delivery_error(
            error_code="crm_session_expired",
            title="CRM Session Expired",
            message="Your CRM session has expired. Please reconnect via CRM and try sending again.",
            detail=exc.detail,
            channel=channel,
            action_label="Reconnect CRM Workspace",
            action_url=f"{base}/wesal-ai/launch?sso=1",
            retryable=False,
            step="channel_check",
            progress=50,
        )

    if exc.status_code == 422 and ("not connected" in msg_lower or "connect" in msg_lower):
        return build_delivery_error(
            error_code="channel_not_connected",
            title=f"{ch_label} Not Connected in CRM",
            message=f"Your {ch_label} channel is not connected in your CRM workspace. Please connect it in CRM Integrations before sending.",
            detail=exc.detail,
            channel=channel,
            action_label=f"Connect {ch_label} in CRM",
            action_url=f"{base}{connect_path}",
            retryable=True,
            step="channel_check",
            progress=50,
        )

    if exc.status_code == 403:
        return build_delivery_error(
            error_code="permission_denied",
            title="Permission Denied in CRM",
            message=f"Your CRM account does not have permission to dispatch via {ch_label}.",
            detail=exc.detail,
            channel=channel,
            retryable=False,
            step="dispatch",
            progress=80,
        )

    if exc.status_code >= 500 or exc.retryable:
        return build_delivery_error(
            error_code="provider_send_failed",
            title=f"{ch_label} Delivery Failed",
            message=f"CRM could not deliver the message via {ch_label}. Please review the error below and retry.",
            detail=exc.detail,
            channel=channel,
            retryable=True,
            step="dispatch",
            progress=80,
        )

    return build_delivery_error(
        error_code="dispatch_rejected",
        title="Could Not Send Message",
        message=str(exc.detail or "CRM rejected this message request."),
        detail=exc.detail,
        channel=channel,
        retryable=False,
        step="dispatch",
        progress=80,
    )


def _validate_send_preconditions(
    *,
    item: dict[str, Any],
    draft_text: str,
    emergency_stop: bool,
    crm_token: str | None,
) -> tuple[dict[str, Any] | None, str, str]:
    """Validate safety rules, channel type, draft text, recipient format, and CRM session."""
    base = _crm_base_url()
    source_channel = str(item.get("channel") or "whatsapp").strip().lower()

    if emergency_stop:
        return (
            build_delivery_error(
                error_code="emergency_stop_active",
                title="Emergency Stop Is On",
                message="All automated and manual outbound replies are paused. Turn off Emergency Stop to send messages.",
                channel=source_channel,
                action_label="Open Safety & Stop",
                action_url="/admin/security",
                retryable=False,
                step="validate",
                progress=20,
            ),
            "",
            "",
        )

    if source_channel == "notification":
        return (
            build_delivery_error(
                error_code="alert_channel_no_outbound",
                title="System Alerts Cannot Be Replied",
                message="This item is an internal system alert, not a customer email or WhatsApp thread.",
                channel=source_channel,
                retryable=False,
                step="validate",
                progress=20,
            ),
            "",
            "",
        )

    if item.get("decision") != "reply":
        return (
            build_delivery_error(
                error_code="sender_not_approved",
                title="Sender Not on Approved List",
                message="Add this sender to your Approved Business Contacts list before sending a reply.",
                channel=source_channel,
                retryable=False,
                step="validate",
                progress=20,
            ),
            "",
            "",
        )

    text = draft_text.strip()
    if not text:
        return (
            build_delivery_error(
                error_code="empty_draft",
                title="Reply Text Is Empty",
                message="Please write or generate a reply message before clicking Approve & Queue.",
                channel=source_channel,
                retryable=False,
                step="validate",
                progress=20,
            ),
            "",
            "",
        )
    if len(text) > 2000:
        return (
            build_delivery_error(
                error_code="draft_too_long",
                title="Reply Exceeds 2000 Characters",
                message="Please shorten your reply to under 2000 characters before sending.",
                channel=source_channel,
                retryable=False,
                step="validate",
                progress=20,
            ),
            "",
            "",
        )

    crm_channel = "email" if source_channel in {"gmail", "email"} else "whatsapp"
    recipient = str(item.get("handle") or "").strip()
    if (
        not recipient
        or (crm_channel == "email" and not _EMAIL_RE.match(recipient))
        or (crm_channel == "whatsapp" and len(re.sub(r"\D+", "", recipient)) < 7)
    ):
        need = "valid email address" if crm_channel == "email" else "valid WhatsApp phone number (at least 7 digits)"
        return (
            build_delivery_error(
                error_code="invalid_recipient",
                title="Missing or Invalid Recipient",
                message=f"Cannot send via {source_channel.title()}: customer does not have a {need} ('{recipient or 'missing'}').",
                channel=source_channel,
                retryable=False,
                step="validate",
                progress=20,
            ),
            "",
            "",
        )

    if not crm_token:
        return (
            build_delivery_error(
                error_code="crm_session_required",
                title="CRM Workspace Connection Required",
                message="Sign in from your CRM workspace so Wesal.ai can verify and send replies using your connected Email or WhatsApp channel.",
                channel=source_channel,
                action_label="Launch via CRM",
                action_url=f"{base}/wesal-ai/launch?sso=1",
                retryable=False,
                step="validate",
                progress=20,
            ),
            "",
            "",
        )

    return None, crm_channel, recipient


async def _stream_crm_dispatch(
    *,
    source_channel: str,
    crm_channel: str,
    recipient: str,
    recipient_name: str,
    subject: str,
    clean_text: str,
    crm_token: str,
    case_id: str,
    run_id: str,
    step_id: str,
    action: str,
    approval_title: str,
    approval_reason: str,
    lead_id: Any = None,
    quote_id: Any = None,
    attempt_key: str = "",
    in_reply_to: str = "",
    thread_id: str = "",
    template_name: str = "",
    template_language: str = "en_US",
    template_params: list[str] | None = None,
    item_snapshot: dict[str, Any] | None = None,
    on_success: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Shared CRM channel check, approval creation/decision, and message dispatch stream."""
    ch_label = "WhatsApp" if crm_channel == "whatsapp" else "Gmail / Email"
    yield {
        "type": "progress",
        "step": "channel_check",
        "progress": 50,
        "label": f"Verifying connected {ch_label} channel in CRM...",
        "channel": source_channel,
    }

    client = CrmApiClient(crm_token=str(crm_token))
    base = _crm_base_url()
    connect_path = "/integrations/whatsapp" if crm_channel == "whatsapp" else "/integrations/email"
    from_account = ""

    try:
        ch_res = await client.get_channel_status()
        ch_data = (ch_res.get("data") or {}) if isinstance(ch_res, dict) else {}
        ch_info = ch_data.get(crm_channel) if isinstance(ch_data.get(crm_channel), dict) else {}
        if not ch_info.get("connected"):
            connect_url = str(ch_info.get("connect_url") or f"{base}{connect_path}")
            yield build_delivery_error(
                error_code="channel_not_connected",
                title=f"{ch_label} Not Connected in CRM",
                message=f"Please connect your {ch_label} channel in CRM Integrations first. Once connected, click Retry below.",
                detail=f"Workspace CRM channel '{crm_channel}' reported connected=false.",
                channel=source_channel,
                action_label=f"Connect {ch_label} in CRM",
                action_url=connect_url,
                retryable=True,
                step="channel_check",
                progress=50,
            )
            return
        from_account = str(
            ch_info.get("email") or ch_info.get("display_phone") or ch_info.get("display_name") or ch_label
        )
    except CrmClientError as exc:
        yield _classify_crm_exception(exc, source_channel, crm_channel)
        return
    except Exception as exc:
        yield build_delivery_error(
            error_code="crm_unreachable",
            title="Could Not Reach CRM Server",
            message="Wesal.ai could not verify your CRM channel connection. Please ensure CRM is running and try again.",
            detail=str(exc),
            channel=source_channel,
            retryable=True,
            step="channel_check",
            progress=50,
        )
        return

    yield {
        "type": "progress",
        "step": "dispatch",
        "progress": 80,
        "label": f"Sending message via connected CRM {ch_label} ({from_account})...",
        "channel": source_channel,
    }

    try:
        appr_res = await client.create_approval(
            {
                "case_id": case_id,
                "run_id": run_id,
                "step_id": step_id,
                "action": action,
                "title": approval_title,
                "payload": {
                    "channel": crm_channel,
                    "recipient": recipient,
                    "body": clean_text,
                    "lead_id": lead_id,
                    "quote_id": quote_id,
                },
                "eligible_role": "Any_Member",
                "diff": {"channel": crm_channel, "to": recipient, "message": clean_text},
            }
        )
        approval_id = str(((appr_res.get("data") or {}).get("approval_id")) or "").strip()
        if not approval_id:
            raise CrmClientError(502, "CRM did not return an approval_id for dispatch.")

        await client.decide_approval(
            approval_id,
            decision="approved",
            reason=approval_reason,
        )

        msg_payload: dict[str, Any] = {
            "channel": crm_channel,
            "recipient": recipient,
            "recipient_name": recipient_name,
            "subject": subject[:250],
            "body": clean_text,
            "lead_id": lead_id,
            "quote_id": quote_id,
            "case_id": case_id,
            "approval_id": approval_id,
            "external_ref": attempt_key,
            "require_connected": True,
        }
        if crm_channel == "email":
            if in_reply_to:
                msg_payload["in_reply_to"] = in_reply_to
            if thread_id:
                msg_payload["thread_id"] = thread_id
        elif crm_channel == "whatsapp" and template_name:
            msg_payload["template_name"] = template_name
            msg_payload["template_language"] = template_language or "en_US"
            if template_params:
                msg_payload["template_params"] = [str(p) for p in template_params]

        msg_res = await client.send_message(msg_payload)
        msg_data = msg_res.get("data") or {}
        if msg_data.get("delivery_status") == "failed":
            yield build_delivery_error(
                error_code="provider_send_failed",
                title=f"{ch_label} Delivery Failed",
                message=str(msg_data.get("error_message") or f"CRM {ch_label} failed to deliver the reply."),
                detail=str(msg_data.get("error_message") or ""),
                channel=source_channel,
                retryable=True,
                step="dispatch",
                progress=80,
            )
            return
    except CrmClientError as exc:
        yield _classify_crm_exception(exc, source_channel, crm_channel)
        return
    except Exception as exc:
        yield build_delivery_error(
            error_code="provider_send_failed",
            title=f"{ch_label} Delivery Failed",
            message="Unexpected error while sending through CRM. Your draft has been preserved safely.",
            detail=str(exc),
            channel=source_channel,
            retryable=True,
            step="dispatch",
            progress=80,
        )
        return

    provider_msg_id = str(msg_data.get("provider_message_id") or msg_data.get("message_id") or "")
    updated_item = (
        on_success(
            {
                "draft": clean_text,
                "crm_channel": crm_channel,
                "from_account": from_account,
                "provider_message_id": provider_msg_id,
                "message_id": str(msg_data.get("message_id") or ""),
                "template_name": template_name,
                "template_language": template_language,
            }
        )
        if on_success
        else (item_snapshot or {})
    )

    yield {
        "type": "done",
        "progress": 100,
        "step": "completed",
        "label": f"Sent via CRM {ch_label}",
        "channel": crm_channel,
        "recipient": recipient,
        "from_account": from_account,
        "provider_message_id": provider_msg_id,
        "item": updated_item,
    }


async def stream_inbox_reply_delivery(
    *,
    item: dict[str, Any],
    draft_text: str,
    emergency_stop: bool,
    crm_token: str | None,
    on_success: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Verify source CRM channel connection, create approval, dispatch via CRM, and stream progress."""
    source_channel = str(item.get("channel") or "whatsapp").strip().lower()
    yield {
        "type": "progress",
        "step": "validate",
        "progress": 20,
        "label": "Checking safety rules, recipient format & reply draft...",
        "channel": source_channel,
    }

    err, crm_channel, recipient = _validate_send_preconditions(
        item=item,
        draft_text=draft_text,
        emergency_stop=emergency_stop,
        crm_token=crm_token,
    )
    if err:
        yield err
        return

    identity = item.get("crm_identity") if isinstance(item.get("crm_identity"), dict) else {}
    lead_id = identity.get("lead_id")
    quote_info = identity.get("latest_quote") if isinstance(identity.get("latest_quote"), dict) else {}
    quote_id = quote_info.get("id")
    item_id = int(item.get("id") or 0)
    clean_text = draft_text.strip()
    ch_label = "WhatsApp" if crm_channel == "whatsapp" else "Gmail / Email"
    orig_subject = str(item.get("subject") or "").strip()
    if orig_subject:
        reply_subject = orig_subject if orig_subject.lower().startswith("re:") else f"Re: {orig_subject}"
    else:
        reply_subject = f"Re: Message from {item.get('sender') or 'Customer'}"

    async for ev in _stream_crm_dispatch(
        source_channel=source_channel,
        crm_channel=crm_channel,
        recipient=recipient,
        recipient_name=str(item.get("sender") or ""),
        subject=reply_subject,
        clean_text=clean_text,
        crm_token=str(crm_token),
        case_id=f"inbox_{item_id}",
        run_id=f"inbox_send_{item_id}",
        step_id="inbox_reply",
        action="send_customer_reply",
        approval_title=f"Approve {ch_label} Reply to {item.get('sender') or recipient}",
        approval_reason="Approved in Wesal.ai AI Inbox",
        lead_id=lead_id,
        quote_id=quote_id,
        attempt_key=f"inbox_{item_id}_{crm_channel}_{int(time.time() // 2)}",
        in_reply_to=str(item.get("external_message_id") or "") if crm_channel == "email" else "",
        thread_id=str(item.get("external_thread_id") or "") if crm_channel == "email" else "",
        item_snapshot=item,
        on_success=on_success,
    ):
        yield ev


async def stream_referral_outreach_delivery(
    *,
    item: dict[str, Any],
    prospect_index: int,
    channel: str,
    recipient: str,
    recipient_name: str,
    subject: str,
    body_text: str,
    lead_id: Any,
    emergency_stop: bool,
    crm_token: str | None,
    on_success: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Stream real-time CRM channel verification & dispatch for referred client Email or WhatsApp outreach."""
    req_channel = (channel or "email").strip().lower()
    crm_channel = "email" if req_channel in {"email", "gmail"} else "whatsapp"
    source_channel = "gmail" if crm_channel == "email" else "whatsapp"
    ch_label = "WhatsApp" if crm_channel == "whatsapp" else "Gmail / Email"

    yield {
        "type": "progress",
        "step": "validate",
        "progress": 20,
        "label": f"Checking safety rules, recipient format & {ch_label} intro draft...",
        "channel": source_channel,
    }

    base = _crm_base_url()
    if emergency_stop:
        yield build_delivery_error(
            error_code="emergency_stop_active",
            title="Emergency Stop Is On",
            message="All automated and manual outbound messages are paused. Turn off Emergency Stop before sending.",
            channel=source_channel,
            action_label="Open Safety & Stop",
            action_url="/admin/security",
            retryable=False,
            step="validate",
            progress=20,
        )
        return

    clean_text = (body_text or "").strip()
    if not clean_text:
        yield build_delivery_error(
            error_code="empty_draft",
            title="Intro Message Is Empty",
            message="Please review or type an intro message before sending to the referred client.",
            channel=source_channel,
            retryable=False,
            step="validate",
            progress=20,
        )
        return

    if len(clean_text) > 2000:
        yield build_delivery_error(
            error_code="draft_too_long",
            title="Message Exceeds 2000 Characters",
            message="Please shorten your intro message to under 2000 characters before sending.",
            channel=source_channel,
            retryable=False,
            step="validate",
            progress=20,
        )
        return

    clean_recipient = (recipient or "").strip()
    if (
        not clean_recipient
        or (crm_channel == "email" and not _EMAIL_RE.match(clean_recipient))
        or (crm_channel == "whatsapp" and len(re.sub(r"\D+", "", clean_recipient)) < 7)
    ):
        need = "valid email address" if crm_channel == "email" else "valid WhatsApp phone number (at least 7 digits)"
        yield build_delivery_error(
            error_code="invalid_recipient",
            title="Missing or Invalid Client Contact",
            message=f"Cannot send via {ch_label}: referred client does not have a {need} ('{clean_recipient or 'missing'}').",
            channel=source_channel,
            retryable=False,
            step="validate",
            progress=20,
        )
        return

    if not crm_token:
        yield build_delivery_error(
            error_code="crm_session_required",
            title="CRM Workspace Connection Required",
            message="Sign in from your CRM workspace so Wesal.ai can verify and send via your connected Email or WhatsApp channel.",
            channel=source_channel,
            action_label="Launch via CRM",
            action_url=f"{base}/wesal-ai/launch?sso=1",
            retryable=False,
            step="validate",
            progress=20,
        )
        return

    item_id = int(item.get("id") or 0)
    async for ev in _stream_crm_dispatch(
        source_channel=source_channel,
        crm_channel=crm_channel,
        recipient=clean_recipient,
        recipient_name=recipient_name or "Referred Client",
        subject=subject or f"Connecting with you — {recipient_name or 'Introduction'}",
        clean_text=clean_text,
        crm_token=str(crm_token),
        case_id=f"referral_outreach_{item_id}_{prospect_index}",
        run_id=f"referral_outreach_{item_id}_{prospect_index}",
        step_id="referral_client_intro",
        action="send_referral_outreach",
        approval_title=f"Approve {ch_label} Intro to {recipient_name or clean_recipient}",
        approval_reason="Approved referred client intro in Wesal.ai AI Inbox",
        lead_id=lead_id,
        quote_id=None,
        attempt_key=f"wesal_ref_out_{item_id}_{prospect_index}_{crm_channel}_{int(time.time() // 2)}",
        item_snapshot=item,
        on_success=on_success,
    ):
        yield ev


async def stream_followup_whatsapp_delivery(
    *,
    followup_key: str,
    recipient: str,
    recipient_name: str,
    body_text: str,
    template_name: str = "",
    template_language: str = "en_US",
    template_params: list[str] | None = None,
    lead_id: Any = None,
    quote_id: Any = None,
    emergency_stop: bool = False,
    crm_token: str | None = None,
    on_success: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Stream real-time CRM WhatsApp Business follow-up delivery (Meta template or free-form text)."""
    mode_label = f"template '{template_name}'" if template_name else "WhatsApp follow-up message"
    yield {
        "type": "progress",
        "step": "validate",
        "progress": 20,
        "label": f"Checking safety rules, recipient phone & {mode_label}...",
        "channel": "whatsapp",
    }

    base = _crm_base_url()
    if emergency_stop:
        yield build_delivery_error(
            error_code="emergency_stop_active",
            title="Emergency Stop Is On",
            message="All automated and manual outbound WhatsApp messages are paused. Turn off Emergency Stop before sending.",
            channel="whatsapp",
            action_label="Open Safety & Stop",
            action_url="/admin/security",
            retryable=False,
            step="validate",
            progress=20,
        )
        return

    clean_text = (body_text or "").strip()
    if not clean_text and not template_name:
        yield build_delivery_error(
            error_code="empty_draft",
            title="Follow-Up Message Is Empty",
            message="Choose a WhatsApp Business template or write a follow-up message before sending.",
            channel="whatsapp",
            retryable=False,
            step="validate",
            progress=20,
        )
        return
    if len(clean_text) > 2000:
        yield build_delivery_error(
            error_code="draft_too_long",
            title="Message Exceeds 2000 Characters",
            message="Shorten your WhatsApp follow-up message to under 2000 characters.",
            channel="whatsapp",
            retryable=False,
            step="validate",
            progress=20,
        )
        return

    clean_recipient = (recipient or "").strip()
    if not clean_recipient or len(re.sub(r"\D+", "", clean_recipient)) < 7:
        yield build_delivery_error(
            error_code="invalid_recipient",
            title="Missing or Invalid WhatsApp Phone",
            message=f"Cannot send WhatsApp follow-up: lead does not have a valid phone number ('{clean_recipient or 'missing'}').",
            channel="whatsapp",
            retryable=False,
            step="validate",
            progress=20,
        )
        return

    if not crm_token:
        yield build_delivery_error(
            error_code="crm_session_required",
            title="CRM Workspace Connection Required",
            message="Sign in from your CRM workspace so Wesal.ai can verify and dispatch via your connected WhatsApp Business channel.",
            channel="whatsapp",
            action_label="Launch via CRM",
            action_url=f"{base}/wesal-ai/launch?sso=1",
            retryable=False,
            step="validate",
            progress=20,
        )
        return

    effective_body = clean_text or f"[WhatsApp Template: {template_name}]"
    async for ev in _stream_crm_dispatch(
        source_channel="whatsapp",
        crm_channel="whatsapp",
        recipient=clean_recipient,
        recipient_name=recipient_name or "Customer",
        subject=f"WhatsApp Follow-up — {recipient_name or clean_recipient}",
        clean_text=effective_body,
        crm_token=str(crm_token),
        case_id=f"followup_{followup_key}",
        run_id=f"followup_{followup_key}_{int(time.time())}",
        step_id="whatsapp_followup",
        action="send_whatsapp_followup",
        approval_title=f"Approve WhatsApp Follow-Up to {recipient_name or clean_recipient}",
        approval_reason="Approved in Wesal.ai WhatsApp Follow-Ups Sheet",
        lead_id=lead_id,
        quote_id=quote_id,
        attempt_key=f"wesal_wa_fu_{followup_key}_{int(time.time() // 2)}",
        template_name=(template_name or "").strip(),
        template_language=(template_language or "en_US").strip(),
        template_params=template_params,
        item_snapshot={"followup_key": followup_key, "template_name": template_name},
        on_success=on_success,
    ):
        yield ev


async def stream_appointment_share_delivery(
    *,
    channel: str,
    recipient: str,
    recipient_name: str,
    subject: str,
    body_text: str,
    lead_id: int | None = None,
    appointment_id: str = "booking",
    mode: str = "invite",
    emergency_stop: bool = False,
    crm_token: str | None = None,
    on_success: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Stream CRM WhatsApp or Email delivery for booking link invites & AI meeting reminders."""
    crm_channel = "email" if str(channel or "").strip().lower() in {"email", "gmail"} else "whatsapp"
    ch_label = "Email / Gmail" if crm_channel == "email" else "WhatsApp"
    is_reminder = str(mode or "").strip().lower() == "reminder"
    kind_phrase = f"{ch_label} meeting reminder" if is_reminder else f"{ch_label} booking invite"
    yield {
        "type": "progress",
        "step": "validate",
        "progress": 20,
        "label": f"Checking safety rules, recipient & {kind_phrase}...",
        "channel": crm_channel,
    }

    base = _crm_base_url()
    if emergency_stop:
        yield build_delivery_error(
            error_code="emergency_stop_active",
            title="Emergency Stop Is On",
            message=f"All automated and manual {ch_label} dispatches are paused. Turn off Emergency Stop before sending.",
            channel=crm_channel,
            action_label="Open Safety & Stop",
            action_url="/admin/security",
            retryable=False,
            step="validate",
            progress=20,
        )
        return

    clean_text = (body_text or "").strip()
    if not clean_text:
        yield build_delivery_error(
            error_code="empty_draft",
            title="Booking Message Is Empty",
            message="Please enter your booking invite or confirmation text before sending.",
            channel=crm_channel,
            retryable=False,
            step="validate",
            progress=20,
        )
        return

    clean_recipient = (recipient or "").strip()
    bad_email = crm_channel == "email" and not _EMAIL_RE.match(clean_recipient)
    bad_wa = crm_channel == "whatsapp" and (not clean_recipient or len(re.sub(r"\D+", "", clean_recipient)) < 7)
    if bad_email or bad_wa:
        yield build_delivery_error(
            error_code="invalid_recipient",
            title=f"Invalid {ch_label} Recipient",
            message=f"Please enter a valid customer {'email address' if crm_channel == 'email' else 'WhatsApp phone number'}.",
            channel=crm_channel,
            retryable=False,
            step="validate",
            progress=20,
        )
        return

    if not crm_token:
        yield build_delivery_error(
            error_code="crm_session_required",
            title="CRM Workspace Connection Required",
            message=f"Sign in from your CRM workspace so Wesal.ai can send via your connected {ch_label} channel.",
            channel=crm_channel,
            action_label="Launch via CRM",
            action_url=f"{base}/wesal-ai/launch?sso=1",
            retryable=False,
            step="validate",
            progress=20,
        )
        return

    safe_key = re.sub(r"[^a-zA-Z0-9_-]+", "_", appointment_id or "booking")[:40]
    async for ev in _stream_crm_dispatch(
        source_channel=crm_channel,
        crm_channel=crm_channel,
        recipient=clean_recipient,
        recipient_name=recipient_name or "Customer",
        subject=(subject or f"1-2-1 Booking Link — {recipient_name or clean_recipient}").strip()[:180],
        clean_text=clean_text[:2000],
        crm_token=str(crm_token),
        case_id=f"appt_{safe_key}",
        run_id=f"appt_{safe_key}_{int(time.time())}",
        step_id="appointment_reminder" if is_reminder else "appointment_share",
        action=f"send_{crm_channel}_meeting_reminder" if is_reminder else f"send_{crm_channel}_booking_invite",
        approval_title=(
            f"Approve {ch_label} Meeting Reminder to {recipient_name or clean_recipient}"
            if is_reminder
            else f"Approve {ch_label} Booking Message to {recipient_name or clean_recipient}"
        ),
        approval_reason="Approved in Wesal.ai Appointments & 1-2-1s Tracker",
        lead_id=lead_id,
        attempt_key=f"wesal_apt_{crm_channel}_{safe_key}_{int(time.time() // 2)}",
        item_snapshot={"appointment_id": appointment_id, "channel": crm_channel},
        on_success=on_success,
    ):
        yield ev
