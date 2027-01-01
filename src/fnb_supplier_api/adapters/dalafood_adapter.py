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

# Verified directly from https://dalafood.vn/lien-he/ (MST 5801536521 NOT stored in phone!)
# 0 public VAT incl/excl/% disclosure -> price_includes_vat=None (SP-02).
DALAFOOD_SUPPLIER: dict[str, Any] = {
    "name": "Công ty Cổ phần Dala Farm (DaLaFood)",
    "supplier_role": "producer",
    "city_code": "HCM",
    "address": "82 Phù Đổng Thiên Vương, Phường Lâm Viên - Đà Lạt, Tỉnh Lâm Đồng, Việt Nam",
    "phone": "+84961025325",
    "secondary_phones": [],
    "website_url": "https://dalafood.vn",
    "source_platform": "dalafood",
    "source_supplier_id": "dalafood-hcm",
}


def is_dalafood_non_fnb(name: str, cat_names: list[str]) -> bool:
    """Cut ornamental flowers (Hoa Cúc) are non-F&B discards (HG-SCOPE-01)."""
    cats_low = " ".join(cat_names).lower()
    if cats_low.strip() == "hoa" or re.search(r"\bhoa\s+cúc\b", name.lower()):
        return True
    return False


def _clean_text(raw: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")).strip()


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>|</tr>|</div>", "\n", raw, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(text)).replace("\xa0", " ")).strip()


def _classify_category(name: str, cat_names: list[str], desc_txt: str = "") -> tuple[str, bool | None]:
    low = name.lower()
    cats_low = " ".join(cat_names).lower()
    if "sấy dẻo" in low or ("sấy dẻo" in desc_txt.lower() and "hồng dẻo" in low):
        return "other_packaged", True
    if "nấm" in cats_low or re.search(r"\bnấm\s+", low):
        return "fresh_mushroom", False
    if "rau gia vị" in cats_low or re.search(
        r"\b(?:húng\s+cây|húng\s+lủi|húng\s+quế|ngò\s+rí|ngò\s+gai|ngò\s+tây|tía\s+tô|kinh\s+giới|hành\s+lá|thì\s+là|rau\s+răm|hương\s+thảo|bạc\s+hà)\b",
        low,
    ):
        return "fresh_herb", False
    # Never classify root vegetables (e.g. "Khoai tây hồng") as fruit
    if "củ" in cats_low or re.search(r"\bkhoai\s+(?:tây|lang)\b", low):
        return "fresh_vegetable", False
    if re.search(
        r"\b(?:dâu\s+tây|bơ\s+|chanh\s+dây|chanh\s+không\s+hạt|hồng\s+|chuối|cam\s+|táo\s+|nho\s+|lê\s+|xoài|ổi|bưởi|dưa\s+hấu|dưa\s+lưới|sung\s+mỹ|phúc\s+bồn\s+tử|việt\s+quất|thanh\s+long)\b",
        low,
    ):
        return "fresh_fruit", False
    return "fresh_vegetable", False


def _parse_unit_and_content(name: str, desc_txt: str = "") -> tuple[str, str | None, str | None]:
    low = name.lower()
    m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", low)
    if m_kg:
        return "kg", m_kg.group(1).replace(",", "."), "kg"
    m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", low)
    if m_g:
        unit = "bag" if "túi" in low else ("box" if "hộp" in low else "pack")
        return unit, m_g.group(1).replace(",", "."), "g"
    if re.search(r"\bhộp\b", low):
        m_box_kg = re.search(r"thùng\s+rau\s+(\d+(?:[.,]\d+)?)\s*kg\b", desc_txt.lower())
        if m_box_kg:
            return "box", m_box_kg.group(1).replace(",", "."), "kg"
        return "box", None, None
    if re.search(r"\btúi\b", low):
        return "bag", None, None
    return "pcs", None, None


class DalafoodAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://dalafood.vn."""

    source_platform = "dalafood"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        cats = [_clean_text(c.get("name")) for c in (raw_record.get("categories") or []) if isinstance(c, dict)]
        raw_cat = " > ".join(c for c in cats if c) or None
        desc_txt = _strip_html(raw_record.get("description"))
        category_code, is_packaged = _classify_category(name, cats, desc_txt)

        prices = raw_record.get("prices") or {}
        minor = int(prices.get("currency_minor_unit") or 0)
        raw_price_str = str(prices.get("price") or "").strip()
        raw_price: int | float | None = None
        if raw_price_str and raw_price_str.isdigit():
            d = Decimal(raw_price_str) / (Decimal(10) ** minor)
            if d > 0:
                raw_price = int(d) if d == int(d) else float(d)

        unit, nc_val, nc_unit = _parse_unit_and_content(name, desc_txt)
        origin_iso = "VN"
        origin_region = "Đà Lạt, Lâm Đồng"
        if re.search(r"nhập\s+khẩu\s+từ\s+thái\s+lan", desc_txt.lower()):
            origin_iso = "TH"
            origin_region = "Thái Lan"
        sku = _clean_text(raw_record.get("sku")) or f"DLF-{pid}"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        return {
            "supplier": DALAFOOD_SUPPLIER,
            "distributor": DALAFOOD_SUPPLIER,
            "category_code": category_code,
            "product_name": name,
            "is_packaged": is_packaged,
            "brand_status": "unbranded",
            "brand": None,
            "unit": unit,
            "net_content_value": nc_val,
            "net_content_unit": nc_unit,
            "vat_status": None,
            "vat_rate": None,
            "origin_country": origin_iso,
            "origin_region": origin_region,
            "source": {
                "platform": "dalafood_hcm",
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": raw_cat,
                "url": raw_record.get("permalink"),
                "api_endpoint": "https://dalafood.vn/wp-json/wc/store/v1/products",
                "price_includes_vat": None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
