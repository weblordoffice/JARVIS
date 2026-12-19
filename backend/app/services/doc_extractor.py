"""J-102 Deterministic Customer PO & Message Document Extractor (Text & PDF)."""

from __future__ import annotations

import io
import re
from collections.abc import Callable
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, Field
from pypdf import PdfReader

from app.services.case_linker import QUOTE_LABEL_RE, QUOTE_REF_RE

PO_NO_RE = re.compile(
    r"(?:customer\s+po|purchase\s+order|p\.?\s*o\.?\s*(?:no\.?|number|#))\s*[:#-]?\s*([A-Z0-9][A-Z0-9\-/]{2,32})",
    re.IGNORECASE,
)
GST_RE = re.compile(r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b")
DATE_KV_RE = re.compile(
    r"(?:delivery\s*date|required\s*by|dispatch\s*date)\s*[:=-]\s*([0-9]{1,4}[\-/][0-9A-Za-z]{1,3}[\-/][0-9]{2,4})",
    re.IGNORECASE,
)
PO_DATE_RE = re.compile(
    r"(?:po\s*date|order\s*date|date)\s*[:=-]\s*([0-9]{1,4}[\-/][0-9A-Za-z]{1,3}[\-/][0-9]{2,4})",
    re.IGNORECASE,
)
PAYMENT_TERMS_RE = re.compile(r"(?:payment\s*terms?|terms\s*of\s*payment)\s*[:=-]\s*([^\r\n]{3,100})", re.IGNORECASE)
ADDRESS_RE = re.compile(r"(?:delivery\s*address|ship\s*to)\s*[:=-]\s*([^\r\n]{4,180})", re.IGNORECASE)
CUSTOMER_RE = re.compile(r"(?:customer(?:\s*name)?|buyer|bill\s*to|from)\s*[:=-]\s*([^\r\n]{2,100})", re.IGNORECASE)
DISCOUNT_RE = re.compile(r"(?:discount)\s*[:=-]?\s*([0-9]+(?:\.[0-9]+)?)\s*%", re.IGNORECASE)
TAX_RE = re.compile(r"(?:gst|tax(?:\s*rate)?)\s*[:=-]?\s*([0-9]+(?:\.[0-9]+)?)\s*%", re.IGNORECASE)

KNOWN_UNITS = (
    "nos",
    "no",
    "pcs",
    "pc",
    "pieces",
    "piece",
    "units",
    "unit",
    "box",
    "boxes",
    "set",
    "sets",
    "kg",
    "kgs",
    "ltr",
    "mtr",
    "pack",
)
UNIT_ALT = "|".join(KNOWN_UNITS)

# Line item patterns covering pipe/tab tables and common business PO text formats
LINE_PIPE_RE = re.compile(
    rf"^(?:(?P<code>[A-Z0-9][A-Z0-9\-_]{{2,24}})\s*\|\s*)?"
    rf"(?P<desc>[^|]{{2,90}}?)\s*\|\s*"
    rf"(?P<qty>[0-9]+(?:\.[0-9]+)?)\s*(?P<unit>{UNIT_ALT})?\s*\|\s*"
    rf"(?:₹|Rs\.?|INR|USD|\$|EUR|€)?\s*(?P<rate>[0-9][0-9,]*(?:\.[0-9]+)?)"
    rf"(?:\s*\|\s*(?:₹|Rs\.?|INR|USD|\$|EUR|€)?\s*(?P<total>[0-9][0-9,]*(?:\.[0-9]+)?))?$",
    re.IGNORECASE,
)

LINE_AT_RE = re.compile(
    rf"^(?:\d+[.)]\s*)?(?:(?P<code>[A-Z]{{2,6}}-\d+[A-Z0-9-]*)\s+[-–]?\s*)?"
    rf"(?P<desc>[A-Za-z0-9][A-Za-z0-9\s\-/,().]{{2,80}}?)\s+"
    rf"(?:qty\s*[:=]?\s*)?(?P<qty>[0-9]+(?:\.[0-9]+)?)\s*(?P<unit>{UNIT_ALT})?\s*"
    rf"(?:@|at|rate\s*[:=]?|price\s*[:=]?|unit\s*price\s*[:=]?)\s*"
    rf"(?:₹|Rs\.?|INR|USD|\$|EUR|€)?\s*(?P<rate>[0-9][0-9,]*(?:\.[0-9]+)?)"
    rf"(?:\s*(?:=|total\s*[:=]?)\s*(?:₹|Rs\.?|INR|USD|\$|EUR|€)?\s*(?P<total>[0-9][0-9,]*(?:\.[0-9]+)?))?$",
    re.IGNORECASE,
)


class SourceEvidence(BaseModel):
    page: int = 1
    line: int = 1
    snippet: str = ""


class ExtractedLineItem(BaseModel):
    line_index: int
    product_code: str = ""
    description: str
    quantity: str
    unit: str = ""
    unit_price: str
    line_total: str = ""
    evidence: SourceEvidence


class ExtractedPoDocument(BaseModel):
    readable: bool = True
    needs_review: bool = False
    review_reason: str = ""
    source_kind: str = "text"
    page_count: int = 1
    po_number: str = ""
    quote_reference: str = ""
    customer_name: str = ""
    gst_number: str = ""
    currency: str = ""
    po_date: str = ""
    delivery_date: str = ""
    delivery_address: str = ""
    payment_terms: str = ""
    discount_percent: str = ""
    tax_rate: str = ""
    items: list[ExtractedLineItem] = Field(default_factory=list)
    field_evidence: dict[str, SourceEvidence] = Field(default_factory=dict)
    raw_lines_preview: list[str] = Field(default_factory=list)


def _to_decimal_str(raw: str | None) -> str:
    if not raw:
        return ""
    cleaned = str(raw).replace(",", "").strip()
    try:
        val = Decimal(cleaned)
    except InvalidOperation:
        return ""
    return format(val.quantize(Decimal("0.01")), "f")


def _detect_currency(text: str) -> str:
    low = (text or "").lower()
    if "₹" in text or re.search(r"\b(?:inr|rs\.?)\b", low):
        return "INR"
    if "$" in text or re.search(r"\busd\b", low):
        return "USD"
    if "€" in text or re.search(r"\beur\b", low):
        return "EUR"
    return ""


def _parse_pages_into_document(
    pages: list[tuple[int, str]],
    *,
    source_kind: str,
) -> ExtractedPoDocument:
    all_text = "\n".join(txt for _, txt in pages)
    printable_chars = len(re.sub(r"\s+", "", all_text))
    if source_kind == "pdf" and printable_chars < 15:
        return ExtractedPoDocument(
            readable=False,
            needs_review=True,
            review_reason=(
                "Uploaded PDF appears to be scanned or image-only without a readable text layer. "
                "Routed to manual review without guessing or fabricating values."
            ),
            source_kind="pdf",
            page_count=max(1, len(pages)),
        )

    doc = ExtractedPoDocument(
        readable=True,
        needs_review=False,
        source_kind=source_kind,
        page_count=max(1, len(pages)),
        currency=_detect_currency(all_text),
    )

    preview_lines: list[str] = []
    line_seq = 0

    for page_num, page_text in pages:
        for line_no, raw_line in enumerate(page_text.splitlines(), start=1):
            line = raw_line.strip()
            if not line:
                continue
            if len(preview_lines) < 40:
                preview_lines.append(f"P{page_num}:L{line_no} {line[:180]}")

            ev = SourceEvidence(page=page_num, line=line_no, snippet=line[:220])

            if not doc.po_number:
                m = PO_NO_RE.search(line)
                if m:
                    doc.po_number = m.group(1).upper()
                    doc.field_evidence["po_number"] = ev

            if not doc.quote_reference:
                qm = QUOTE_REF_RE.search(line) or QUOTE_LABEL_RE.search(line)
                if qm:
                    doc.quote_reference = qm.group(1).upper()
                    doc.field_evidence["quote_reference"] = ev

            if not doc.gst_number:
                gm = GST_RE.search(line)
                if gm:
                    doc.gst_number = gm.group(1).upper()
                    doc.field_evidence["gst_number"] = ev

            if not doc.delivery_date:
                dm = DATE_KV_RE.search(line)
                if dm:
                    doc.delivery_date = dm.group(1).strip()
                    doc.field_evidence["delivery_date"] = ev

            if not doc.po_date:
                pm = PO_DATE_RE.search(line)
                if pm and not DATE_KV_RE.search(line):
                    doc.po_date = pm.group(1).strip()
                    doc.field_evidence["po_date"] = ev

            if not doc.payment_terms:
                ptm = PAYMENT_TERMS_RE.search(line)
                if ptm:
                    doc.payment_terms = ptm.group(1).strip()
                    doc.field_evidence["payment_terms"] = ev

            if not doc.delivery_address:
                am = ADDRESS_RE.search(line)
                if am:
                    doc.delivery_address = am.group(1).strip()
                    doc.field_evidence["delivery_address"] = ev

            if not doc.customer_name:
                cm = CUSTOMER_RE.search(line)
                if cm:
                    doc.customer_name = cm.group(1).strip()
                    doc.field_evidence["customer_name"] = ev

            if not doc.discount_percent:
                dsm = DISCOUNT_RE.search(line)
                if dsm:
                    doc.discount_percent = _to_decimal_str(dsm.group(1))
                    doc.field_evidence["discount_percent"] = ev

            if not doc.tax_rate:
                txm = TAX_RE.search(line)
                if txm:
                    doc.tax_rate = _to_decimal_str(txm.group(1))
                    doc.field_evidence["tax_rate"] = ev

            # Parse line items
            lm = LINE_PIPE_RE.match(line) or LINE_AT_RE.match(line)
            if lm:
                gd = lm.groupdict()
                qty_str = _to_decimal_str(gd.get("qty"))
                rate_str = _to_decimal_str(gd.get("rate"))
                desc = (gd.get("desc") or "").strip()
                if qty_str and rate_str and desc and not desc.lower().startswith(("sku", "item", "description")):
                    line_seq += 1
                    total_str = _to_decimal_str(gd.get("total"))
                    if not total_str:
                        total_str = format((Decimal(qty_str) * Decimal(rate_str)).quantize(Decimal("0.01")), "f")
                    doc.items.append(
                        ExtractedLineItem(
                            line_index=line_seq,
                            product_code=(gd.get("code") or "").strip().upper(),
                            description=desc,
                            quantity=qty_str,
                            unit=(gd.get("unit") or "").strip(),
                            unit_price=rate_str,
                            line_total=total_str,
                            evidence=ev,
                        )
                    )

    doc.raw_lines_preview = preview_lines
    return doc


def extract_from_text(text: str) -> ExtractedPoDocument:
    """Parse plain customer message or pasted PO text cleanly via strict Pydantic schema."""
    return _parse_pages_into_document([(1, text or "")], source_kind="text")


def extract_from_pdf_bytes(
    pdf_bytes: bytes,
    *,
    ocr_hook: Callable[[bytes], str] | None = None,
) -> ExtractedPoDocument:
    """
    Extract text page-by-page from a PDF using pypdf.
    Never invents values if a scanned PDF lacks text and no OCR hook provides text.
    """
    if not pdf_bytes:
        return ExtractedPoDocument(
            readable=False,
            needs_review=True,
            review_reason="Uploaded PDF file is empty. Routed to manual review.",
            source_kind="pdf",
        )
    if not pdf_bytes.lstrip().startswith(b"%PDF"):
        return ExtractedPoDocument(
            readable=False,
            needs_review=True,
            review_reason="Uploaded file is not a valid PDF document (%PDF header missing). Routed to manual review.",
            source_kind="pdf",
        )

    pages: list[tuple[int, str]] = []
    encrypted_pdf = False
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        if getattr(reader, "is_encrypted", False):
            encrypted_pdf = True
        else:
            for idx, page in enumerate(reader.pages, start=1):
                pages.append((idx, page.extract_text() or ""))
    except Exception:
        pages = []

    if encrypted_pdf:
        return ExtractedPoDocument(
            readable=False,
            needs_review=True,
            review_reason=(
                "Uploaded PDF is password-protected / encrypted. Please unlock and re-upload or enter values manually."
            ),
            source_kind="pdf",
        )

    combined = "".join(t for _, t in pages).strip()
    if len(re.sub(r"\s+", "", combined)) < 15 and ocr_hook is not None:
        ocr_text = (ocr_hook(pdf_bytes) or "").strip()
        if ocr_text:
            pages = [(1, ocr_text)]

    if not pages:
        return ExtractedPoDocument(
            readable=False,
            needs_review=True,
            review_reason=(
                "PDF could not be parsed cleanly into text. Routed to manual review without fabricating values."
            ),
            source_kind="pdf",
        )

    return _parse_pages_into_document(pages, source_kind="pdf")


def build_simple_po_pdf(lines: list[str]) -> bytes:
    """Build a valid single-page A4 Customer PO PDF from text lines (reused by sample generator & tests)."""
    text_cmds = ["BT", "/F1 11 Tf", "48 756 Td"]
    for idx, line in enumerate(lines or []):
        escaped = str(line).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if idx > 0:
            text_cmds.append("0 -18 Td")
        text_cmds.append(f"({escaped}) Tj")
    text_cmds.append("ET")
    stream_bytes = "\n".join(text_cmds).encode("latin-1", errors="replace")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        (
            f"5 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        ),
    ]

    buf = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    buf.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1"))
    return bytes(buf)
