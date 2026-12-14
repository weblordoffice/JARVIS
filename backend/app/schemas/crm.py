"""Pydantic schemas for CRM §9 API envelopes and commercial entities."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CrmErrorItem(BaseModel):
    """Structured error entry inside CRM API response envelopes."""

    code: str = "error"
    message: str


class CrmEnvelope(BaseModel):
    """Standard CRM `/api/v1/*` envelope metadata."""

    operation_id: str = ""
    request_id: str = ""
    status: str = "ok"
    id: int | None = None
    version: int | None = None
    retryable: bool = False
    errors: list[CrmErrorItem] = Field(default_factory=list)
    data: Any = None


class LeadActivityOut(BaseModel):
    """Lead activity timeline entry."""

    id: int
    activity_type: str
    title: str
    description: str = ""
    activity_date: str = ""
    actor_name: str = ""


class LeadOut(BaseModel):
    """Authorized CRM lead summary/detail."""

    id: int
    lead_code: str
    record_version: int = 1
    company_id: int
    name: str
    company: str = ""
    mobile: str = ""
    email: str = ""
    status: str = "Pending"
    lead_value: str = ""
    assigned_to: int | None = None
    assigned_to_name: str = ""
    ai_score: int | None = None
    ai_tier: str = ""
    activities: list[LeadActivityOut] = Field(default_factory=list)


class QuotationTotalsOut(BaseModel):
    """Normalized commercial totals for a quotation."""

    item_count: int = 0
    subtotal: float = 0.0
    tax_amount: float = 0.0
    grand_total: float = 0.0


class QuotationItemOut(BaseModel):
    """Single commercial quotation line item."""

    id: int
    product_id: int
    product_name: str = ""
    product_code: str = ""
    description: str = ""
    hsn: str = ""
    quantity: float = 1.0
    unit: str = ""
    rate: float = 0.0
    discount: float = 0.0
    tax_amount: float = 0.0
    grand_total: float = 0.0


class QuotationOut(BaseModel):
    """Authorized CRM quotation header and optional line items."""

    id: int
    quote_number: str
    record_version: int = 1
    company_id: int
    lead_id: int
    customer_name: str = ""
    customer_company: str = ""
    quote_date: str = ""
    valid_until: str = ""
    status: str = "Pending"
    totals: QuotationTotalsOut = Field(default_factory=QuotationTotalsOut)
    items: list[QuotationItemOut] = Field(default_factory=list)


class OrderOut(BaseModel):
    """Authorized CRM confirmed order summary/detail."""

    id: int
    order_number: str
    pono: str = ""
    piid: int
    pi_number: str = ""
    quotation_number: str = ""
    lead_id: int | None = None
    customer_name: str = ""
    customer_company: str = ""
    record_version: int = 1
    advance: float = 0.0
    delivery_date: str = ""
    delivery_status: str = "Pending"
    payment_status: str = "Pending"
    total_paid: float = 0.0
