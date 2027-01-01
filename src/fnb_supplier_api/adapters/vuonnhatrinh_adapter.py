from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified directly from https://vuonnhatrinh.com/ footer (no /lien-he/ page; 0 VAT disclosure -> SP-02)
VUONNHATRINH_SUPPLIER: dict[str, Any] = {
    "name": "Vườn nhà Trinh",
    "supplier_role": "producer",
    "city_code": "HCM",
    "address": "36 Đường 112, Phước Long A, Quận 9, Thành phố Hồ Chí Minh",
    "phone": "+84886121042",
    "secondary_phones": ["+84903778115"],
    "website_url": "https://vuonnhatrinh.com",
    "source_platform": "vuonnhatrinh",
    "source_supplier_id": "vuonnhatrinh-hcm",
}


def _clean_text(raw: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")).strip()


def _classify_category(name: str, cat_names: list[str]) -> tuple[str, bool | None]:
    """Title-first classification so coffee/jam/dried fruit under wrong WP categories route accurately."""
    low = name.lower()
    if re.search(r"\bcà\s*phê\b|\bcoffee\b|\barabica\b", low):
        return "coffee_tea", True
    if re.search(r"\bmứt\b|sấy\s+dẻo", low):
        return "other_packaged", True
    if re.search(r"khoai\s+lang|rau\s|củ\s|xà\s+lách|bắp\s+cải|cà\s+chua", low):
        return "fresh_vegetable", False
    cats_low = " ".join(cat_names).lower()
    if "rau củ" in cats_low:
        return "fresh_vegetable", False
    return "other_packaged", None


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>|</tr>|</div>", "\n", raw, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(text)).replace("\xa0", " ")).strip()


def _parse_unit_and_content(name: str, short_txt: str = "", desc_txt: str = "") -> tuple[str, str | None, str | None]:
    low = name.lower()
    m_gram = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gram|gr|g)\b", low)
    if re.search(r"\btúi\b", low):
        if m_gram:
            return "bag", m_gram.group(1).replace(",", "."), "g"
        return "bag", None, None
    if re.search(r"\bhộp\b", low) or re.search(r"\bhộp\s+\d+\s*(?:gram|gr|g)\b", short_txt.lower()):
        if m_gram:
            return "box", m_gram.group(1).replace(",", "."), "g"
        return "box", None, None
    if m_gram:
        return "pack", m_gram.group(1).replace(",", "."), "g"
    if re.search(r"\b1\s*kg\b|\(\s*kg\s*\)", low):
        return "kg", "1", "kg"
    # Description-backed per-kg check (e.g. "giá 40k/kg" on khoai lang mật)
    if re.search(r"(?:\b\d+\s*k|\b\d{2,3}[.,]\d{3}\s*(?:đ|₫)?)\s*/\s*kg\b", f"{short_txt} {desc_txt}".lower()):
        return "kg", "1", "kg"
    return "pcs", None, None


class VuonNhaTrinhAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://vuonnhatrinh.com (HCM)."""

    source_platform = "vuonnhatrinh"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        cats = [_clean_text(c.get("name")) for c in (raw_record.get("categories") or []) if isinstance(c, dict)]
        raw_cat = " > ".join(c for c in cats if c) or None
        category_code, is_packaged = _classify_category(name, cats)

        prices = raw_record.get("prices") or {}
        minor = int(prices.get("currency_minor_unit") or 0)
        raw_price_str = str(prices.get("price") or "").strip()
        raw_price: Decimal | int | None = None
        if raw_price_str and raw_price_str.isdigit():
            d = Decimal(raw_price_str) / (Decimal(10) ** minor)
            if d > 0:
                raw_price = int(d) if d == int(d) else float(d)

        short_txt = _strip_html(raw_record.get("short_description"))
        desc_txt = _strip_html(raw_record.get("description"))
        unit, nc_val, nc_unit = _parse_unit_and_content(name, short_txt, desc_txt)
        origin_iso: str | None = None
        origin_region: str | None = None
        if re.search(r"đà\s*lạt|cầu\s*đất|tà\s*nung", name.lower()):
            origin_iso = "VN"
            origin_region = "Đà Lạt, Lâm Đồng"

        # Never infer house_brand without explicit packaged branding (C2/SP-01/SP-05).
        brand: str | None = None
        brand_status = "unbranded"

        sku = _clean_text(raw_record.get("sku")) or f"VNT-{pid}"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        return {
            "supplier": VUONNHATRINH_SUPPLIER,
            "distributor": VUONNHATRINH_SUPPLIER,
            "category_code": category_code,
            "product_name": name,
            "is_packaged": is_packaged,
            "brand_status": brand_status,
            "brand": brand,
            "unit": unit,
            "net_content_value": nc_val,
            "net_content_unit": nc_unit,
            "vat_status": None,
            "vat_rate": None,
            "origin_country": origin_iso,
            "origin_region": origin_region,
            "source": {
                "platform": "vuonnhatrinh_hcm",
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": raw_cat,
                "url": raw_record.get("permalink"),
                "api_endpoint": "https://vuonnhatrinh.com/wp-json/wc/store/v1/products",
                "price_includes_vat": None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
