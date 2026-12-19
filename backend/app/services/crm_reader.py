"""Live authorized CRM query handler for Wesal.ai Command Desk & Chat (Day 2)."""

from __future__ import annotations

import re
from typing import Any

from app.connectors.crm_client import CrmApiClient, CrmClientError
from app.services.crm_auth import get_crm_token_for_session, get_session_account
from app.services.crm_copilot_store import copilot_store

_CRM_INTENT_RE = re.compile(
    r"\b(lead|leads|quotation|quotations|quote|quotes|order|orders|proforma|pi|qt-|ld-|ord-|pending|customer|client|pipeline|status|search|details|dikhao|batao)\b",
    re.IGNORECASE,
)
_REF_CODE_RE = re.compile(r"\b((?:QT|LD|PI|ORD)-[A-Z0-9-]+)\b", re.IGNORECASE)
_STOPWORDS = {
    "show",
    "me",
    "my",
    "mere",
    "mujhe",
    "dikhao",
    "batao",
    "details",
    "detail",
    "ka",
    "ke",
    "ki",
    "of",
    "for",
    "the",
    "all",
    "list",
    "pending",
    "quotation",
    "quotations",
    "quote",
    "quotes",
    "lead",
    "leads",
    "order",
    "orders",
    "search",
    "find",
    "please",
    "crm",
    "status",
    "with",
    "what",
    "is",
    "are",
    "recent",
    "latest",
}


def _extract_search_term(text: str) -> str:
    ref_match = _REF_CODE_RE.search(text)
    if ref_match:
        return ref_match.group(1)
    tokens = [re.sub(r"[^a-zA-Z0-9@._-]", "", w) for w in text.split()]
    keywords = [w for w in tokens if w and w.lower() not in _STOPWORDS]
    return " ".join(keywords[:3])


def _format_citations(items: list[dict[str, Any]], kind: str) -> str:
    lines: list[str] = []
    for item in items[:5]:
        if kind == "quotations":
            totals = item.get("totals") or {}
            lines.append(
                f"- **{item.get('quote_number')}** (ID #{item.get('id')}, v{item.get('record_version', 1)}): "
                f"{item.get('customer_name') or item.get('customer_company') or 'Customer'} · "
                f"Status `{item.get('status')}` · Total ₹{totals.get('grand_total', 0):,.2f} · Valid until `{item.get('valid_until')}`"
            )
        elif kind == "leads":
            lines.append(
                f"- **{item.get('lead_code')}** (ID #{item.get('id')}, v{item.get('record_version', 1)}): "
                f"{item.get('name')} ({item.get('company') or '-'}) · {item.get('mobile')} · Stage `{item.get('status')}`"
            )
        elif kind == "orders":
            lines.append(
                f"- **{item.get('order_number')}** (ID #{item.get('id')}, v{item.get('record_version', 1)}): "
                f"{item.get('customer_name') or 'Customer'} · PO `{item.get('pono') or '-'}` · "
                f"Delivery `{item.get('delivery_status')}` · Payment `{item.get('payment_status')}`"
            )
    return "\n".join(lines)


async def try_answer_crm_read_query(query_text: str, raw_bearer_token: str) -> dict[str, Any] | None:
    """
    Execute an authorized live CRM read when the message asks about CRM entities
    and the caller holds an active CRM-linked session.
    """
    if not raw_bearer_token or not _CRM_INTENT_RE.search(query_text):
        return None

    crm_token = get_crm_token_for_session(raw_bearer_token)
    if not crm_token:
        return None
    account = get_session_account(raw_bearer_token) or {}
    cid = int(account.get("company_id") or 0)
    client = CrmApiClient(crm_token=crm_token, company_id=cid or None)
    lower = query_text.lower()
    term = _extract_search_term(query_text)
    pending_filter = "pending" if "pending" in lower else ""

    try:
        if any(tok in lower for tok in ("quotation", "quote", "qt-")) and not term:
            res = await client.list_quotations(limit=8, status=pending_filter)
            items = (res.get("data") or {}).get("items") or []
            if not items:
                label = "pending quotations" if pending_filter else "quotations"
                return {
                    "reply": f"No {label} found within your CRM workspace permissions.",
                    "citations": [],
                    "source": "crm_api",
                }
            summary = _format_citations(items, "quotations")
            return {
                "reply": f"Authorized CRM Quotations ({len(items)} found):\n{summary}",
                "citations": items[:5],
                "source": "crm_api",
            }

        if any(tok in lower for tok in ("lead", "ld-")) and not term:
            res = await client.list_leads(limit=8, status=pending_filter)
            items = (res.get("data") or {}).get("items") or []
            if not items:
                return {
                    "reply": "No matching leads found in your authorized CRM scope.",
                    "citations": [],
                    "source": "crm_api",
                }
            summary = _format_citations(items, "leads")
            return {
                "reply": f"Authorized CRM Leads ({len(items)} found):\n{summary}",
                "citations": items[:5],
                "source": "crm_api",
            }

        if any(tok in lower for tok in ("order", "ord-")) and not term:
            res = await client.list_orders(limit=8, status=pending_filter)
            items = (res.get("data") or {}).get("items") or []
            if not items:
                return {
                    "reply": "No orders found within your authorized CRM scope.",
                    "citations": [],
                    "source": "crm_api",
                }
            summary = _format_citations(items, "orders")
            return {
                "reply": f"Authorized CRM Orders ({len(items)} found):\n{summary}",
                "citations": items[:5],
                "source": "crm_api",
            }

        search_res = await client.search_entities(term or query_text, limit=6)
        grouped = ((search_res.get("data") or {}).get("results")) or {}
        sections: list[str] = []
        citations: list[dict[str, Any]] = []

        if grouped.get("quotations"):
            q_items = grouped["quotations"]
            # Fetch full commercial item count/details for top quotation match
            top_id = q_items[0].get("id")
            if top_id:
                full_q = (await client.get_quotation(int(top_id))).get("data")
                if isinstance(full_q, dict):
                    q_items[0] = full_q
            sections.append("Quotations:\n" + _format_citations(q_items, "quotations"))
            citations.extend(q_items[:3])

        if grouped.get("leads"):
            sections.append("Leads:\n" + _format_citations(grouped["leads"], "leads"))
            citations.extend(grouped["leads"][:3])

        if grouped.get("orders"):
            sections.append("Orders:\n" + _format_citations(grouped["orders"], "orders"))
            citations.extend(grouped["orders"][:3])

        if not sections:
            return {
                "reply": f"No authorized CRM records matched '{term or query_text}'.",
                "citations": [],
                "source": "crm_api",
            }

        return {"reply": "CRM Search Results:\n" + "\n\n".join(sections), "citations": citations, "source": "crm_api"}

    except CrmClientError as exc:
        return {
            "reply": f"CRM lookup blocked ({exc.status_code}): {exc.detail}",
            "citations": [],
            "source": "crm_api_error",
        }


def _clean_plain_summary(payload: dict[str, Any]) -> str:
    raw = str(payload.get("answer") or payload.get("message") or "").strip()
    if raw:
        return re.sub(r"<[^>]+>", "", raw).strip()
    tool_call = payload.get("tool_call") or {}
    if isinstance(tool_call, dict) and tool_call.get("summary"):
        return str(tool_call["summary"])
    return "CRM Copilot response ready."


async def try_answer_crm_copilot_query(query_text: str, raw_bearer_token: str) -> dict[str, Any] | None:
    """Route any CRM-authenticated user message through the 96-tool CRM Management Copilot engine."""
    if not raw_bearer_token:
        return None
    account = get_session_account(raw_bearer_token)
    if not account or account.get("auth_mode") != "crm":
        return None
    crm_token = get_crm_token_for_session(raw_bearer_token)
    if not crm_token or not account.get("company_id") or not account.get("crm_user_id"):
        return None

    company_id = int(account["company_id"])
    crm_user_id = int(account["crm_user_id"])
    session_id = copilot_store.get_latest_crm_session_id(company_id=company_id, crm_user_id=crm_user_id)
    client = CrmApiClient(crm_token=crm_token, company_id=company_id)

    try:
        res = await client.copilot_ask(query_text, session_id=session_id)
    except CrmClientError as exc:
        auth_expired = exc.status_code == 401
        friendly_msg = (
            "Your CRM session expired or was revoked. Please click Reconnect CRM Workspace to continue."
            if auth_expired
            else f"CRM Copilot error ({exc.status_code}): {exc.detail}"
        )
        return {
            "reply": friendly_msg,
            "citations": [],
            "source": "crm_copilot_error",
            "auth_expired": auth_expired,
            "payload": {
                "success": False,
                "auth_expired": auth_expired,
                "answer": friendly_msg,
            },
            "turn": None,
        }

    payload = res.get("data") if isinstance(res.get("data"), dict) else {}
    saved_turn = copilot_store.append_turn(
        company_id=company_id,
        crm_user_id=crm_user_id,
        query=query_text,
        payload=payload,
    )
    reply_text = _clean_plain_summary(payload)
    blocks = payload.get("response_blocks") if isinstance(payload.get("response_blocks"), list) else []
    return {
        "reply": reply_text,
        "citations": blocks[:5],
        "source": "crm_copilot",
        "payload": payload,
        "turn": saved_turn,
    }
