"""Day 12: Company-Scoped Reusable Business Message Templates & Safe Placeholder Rendering."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from app.core.db import store

DEFAULT_TEMPLATES: tuple[dict[str, str], ...] = (
    {
        "template_key": "po_rate_difference",
        "title": "PO Rate / Qty Difference",
        "category": "PO Check",
        "channel": "whatsapp",
        "body": (
            "Hello {{customer_name}}, thank you for {{po_number}} against {{quote_number}} ({{amount}}). "
            "Before we prepare the Proforma Invoice, please confirm: {{differences}}. "
            "Kindly confirm how you would like us to proceed.\n\nRegards,\n{{sender_name}}\n{{company_name}}"
        ),
    },
    {
        "template_key": "quote_followup",
        "title": "Quotation Follow-up",
        "category": "Follow-up",
        "channel": "whatsapp",
        "body": (
            "Hello {{customer_name}}, following up on Quotation {{quote_number}} ({{amount}}). "
            "Please let us know if you need any adjustments or would like us to proceed with your order.\n\n"
            "Regards,\n{{sender_name}}\n{{company_name}}"
        ),
    },
    {
        "template_key": "dispatch_info",
        "title": "Order & Dispatch Update",
        "category": "Order",
        "channel": "whatsapp",
        "body": (
            "Hello {{customer_name}}, your order for Quotation {{quote_number}} ({{amount}}) is confirmed with our team. "
            "We will share dispatch and tracking details shortly.\n\nRegards,\n{{sender_name}}\n{{company_name}}"
        ),
    },
    {
        "template_key": "payment_po_followup",
        "title": "Hinglish PO & Payment Follow-up",
        "category": "Hinglish",
        "channel": "whatsapp",
        "body": (
            "Namaste {{customer_name}} ji, {{quote_number}} ({{amount}}) ke liye aapke PO / confirmation ka wait hai. "
            "Kripya confirm kar dein taaki hum aaj hi aage process kar sakein.\n\n"
            "Dhanyavaad,\n{{sender_name}}\n{{company_name}}"
        ),
    },
)

_KEY_RE = re.compile(r"^[a-z0-9_]{2,48}$")
_PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-z0-9_]+)\s*\}\}")


def _utc_iso() -> str:
    return datetime.now(UTC).isoformat()


def validate_template_key(raw_key: str) -> str:
    clean = str(raw_key or "").strip().lower()
    if not _KEY_RE.match(clean):
        raise ValueError("Template key must be 2-48 lowercase letters, digits, or underscores.")
    return clean


def list_company_templates(company_id: int) -> list[dict[str, Any]]:
    """Return company-custom templates merged over standard business presets cleanly."""
    cid = int(company_id)
    saved_map: dict[str, dict[str, Any]] = {}
    for doc in store.message_templates.find({"company_id": cid}):
        clean = {k: v for k, v in doc.items() if k != "_id"}
        if clean.get("template_key"):
            saved_map[str(clean["template_key"])] = clean

    ordered: list[dict[str, Any]] = []
    seen: set[str] = set()
    for base in DEFAULT_TEMPLATES:
        key = base["template_key"]
        seen.add(key)
        custom = saved_map.get(key)
        ordered.append(
            {
                **base,
                **(custom or {}),
                "template_key": key,
                "company_id": cid,
                "is_custom": bool(custom),
            }
        )
    for key in sorted(saved_map):
        if key not in seen:
            ordered.append({**saved_map[key], "company_id": cid, "is_custom": True})
    return ordered


def upsert_company_template(
    *,
    company_id: int,
    template_key: str,
    actor_name: str,
    title: str | None = None,
    category: str | None = None,
    channel: str | None = None,
    body: str | None = None,
) -> dict[str, Any]:
    cid = int(company_id)
    key = validate_template_key(template_key)
    defaults = {d["template_key"]: d for d in DEFAULT_TEMPLATES}.get(key, {})
    existing = store.message_templates.find_one({"company_id": cid, "template_key": key}) or {}

    final_title = str(title if title is not None else existing.get("title") or defaults.get("title") or key).strip()[
        :120
    ]
    final_category = str(
        category if category is not None else existing.get("category") or defaults.get("category") or "General"
    ).strip()[:40]
    final_channel = (
        str(channel if channel is not None else existing.get("channel") or defaults.get("channel") or "whatsapp")
        .strip()
        .lower()
    )
    if final_channel not in {"whatsapp", "email"}:
        final_channel = "whatsapp"
    final_body = str(body if body is not None else existing.get("body") or defaults.get("body") or "").strip()[:3000]
    if not final_body:
        raise ValueError("Template message body cannot be empty.")

    doc = {
        "company_id": cid,
        "template_key": key,
        "title": final_title or key,
        "category": final_category or "General",
        "channel": final_channel,
        "body": final_body,
        "updated_by": actor_name.strip() or "Admin",
        "updated_at": _utc_iso(),
    }
    store.message_templates.update_one({"company_id": cid, "template_key": key}, {"$set": doc}, upsert=True)
    return {**doc, "is_custom": True}


def render_template_text(template_body: str, context: dict[str, Any] | None = None) -> str:
    """Substitute allowed template placeholders cleanly without altering CRM figures or eval risk."""
    ctx = context or {}
    replacements = {
        "customer_name": str(ctx.get("customer_name") or "Customer").strip(),
        "quote_number": str(ctx.get("quote_number") or "your quotation").strip(),
        "po_number": str(ctx.get("po_number") or "your PO").strip(),
        "amount": str(ctx.get("amount") or "as quoted").strip(),
        "differences": str(ctx.get("differences") or "the PO details against our quotation").strip(),
        "sender_name": str(ctx.get("sender_name") or "Sales Team").strip(),
        "company_name": str(ctx.get("company_name") or "Our Team").strip(),
    }

    def _sub(match: re.Match[str]) -> str:
        key = match.group(1).lower()
        return replacements.get(key, match.group(0))

    rendered = _PLACEHOLDER_RE.sub(_sub, str(template_body or ""))
    # Clean trailing empty lines if e.g. company_name was blank
    lines = [ln.rstrip() for ln in rendered.splitlines()]
    return "\n".join(lines).strip()
