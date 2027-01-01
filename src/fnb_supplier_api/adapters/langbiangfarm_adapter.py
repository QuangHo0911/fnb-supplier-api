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

# Verified directly from https://langbiangfarm.com.vn/lien-he/ (MST 5800456295 NOT stored in phone!)
# 0 public VAT incl/excl/% disclosure -> price_includes_vat=None (SP-02).
LANGBIANGFARM_SUPPLIER: dict[str, Any] = {
    "name": "Công ty Langbiang Farm",
    "supplier_role": "producer",
    "city_code": "HCM",
    "address": "87 Xô Viết Nghệ Tĩnh, Phường Lang Biang - Đà Lạt, Tỉnh Lâm Đồng, Việt Nam",
    "phone": "+84942762123",
    "secondary_phones": ["+84942521123", "+84353317362"],
    "website_url": "https://langbiangfarm.com.vn",
    "source_platform": "langbiangfarm",
    "source_supplier_id": "langbiangfarm-hcm",
}


def is_langbiangfarm_non_fnb(name: str, cat_names: list[str]) -> bool:
    """Seeds and decorative pumpkins are non-culinary F&B discards (HG-SCOPE-01)."""
    low = name.lower()
    cats_low = " ".join(cat_names).lower()
    if "hạt giống" in low or "hạt giống" in cats_low:
        return True
    if "bí kiểng" in cats_low or "decorative pumpkins" in cats_low:
        return True
    return False


def _clean_text(raw: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")).strip()


def _classify_category(name: str, cat_names: list[str]) -> tuple[str, bool | None]:
    low = name.lower()
    cats_low = " ".join(cat_names).lower()
    if "sấy thăng hoa" in low or "trái cây sấy" in cats_low or "freeze dried" in cats_low:
        return "other_packaged", True
    if re.search(r"ớt\s+(?:trái\s*cây|palermo|sweet)", low):
        return "fresh_fruit", False
    if re.search(r"cà\s*chua", low):
        return "fresh_fruit" if "trái cây" in cats_low or "fruit" in cats_low else "fresh_vegetable", False
    if re.search(r"\b(?:combo\s+rau|túi\s+quà|hộp\s+quà)\b", low):
        return "fresh_vegetable", False
    return "fresh_vegetable", False


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>|</tr>|</div>", "\n", raw, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(text)).replace("\xa0", " ")).strip()


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = name.lower()
    m_gr = re.search(r"(?:túi|hộp)\s*(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", low)
    if m_gr:
        u = "bag" if "túi" in m_gr.group(0) else "box"
        return u, m_gr.group(1).replace(",", "."), "g"
    if re.search(r"(?:–|-|\()\s*kg\s*\)?$", low) or re.search(r"\(\s*kg\s*\)", low):
        return "kg", "1", "kg"
    if re.search(r"\bcombo\b", low):
        return "set", None, None
    if re.search(r"\bhộp\s+quà\b", low):
        return "box", None, None
    if re.search(r"\btúi\s+quà\b", low):
        return "bag", None, None
    return "pcs", None, None


class LangbiangFarmAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://langbiangfarm.com.vn."""

    source_platform = "langbiangfarm"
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
        raw_price: int | float | None = None
        if raw_price_str and raw_price_str.isdigit():
            d = Decimal(raw_price_str) / (Decimal(10) ** minor)
            if d > 0:
                raw_price = int(d) if d == int(d) else float(d)

        short_txt = _strip_html(raw_record.get("short_description"))
        short_low = short_txt.lower()
        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        sku = _clean_text(raw_record.get("sku")) or f"LBF-{pid}"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        # Producer's own house_brand only when packaged or explicitly stated in short_description.
        brand: str | None = None
        brand_status = "unbranded"
        if is_packaged is True or re.search(r"bao\s*bì\s+thương\s+hiệu\s+langbiang|thương\s+hiệu\s*:\s*công\s+ty\s+tnhh\s+(?:trang\s+trại\s+)?langbiang", short_low):
            brand = "Langbiang Farm"
            brand_status = "house_brand"
            is_packaged = True
        elif unit == "bag" and nc_val is not None:
            is_packaged = True

        return {
            "supplier": LANGBIANGFARM_SUPPLIER,
            "distributor": LANGBIANGFARM_SUPPLIER,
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
            "origin_country": "VN",
            "origin_region": "Đà Lạt, Lâm Đồng",
            "source": {
                "platform": "langbiangfarm_hcm",
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": raw_cat,
                "url": raw_record.get("permalink"),
                "api_endpoint": "https://langbiangfarm.com.vn/wp-json/wc/store/v1/products",
                "price_includes_vat": None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
