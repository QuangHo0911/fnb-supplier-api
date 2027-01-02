from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified on https://giotraicaytphcm.com/lien-he/ and homepage:
# - Brand: EUS FRUIT QUẬN 1 / Legal entity: CÔNG TY TNHH TM-DV CAO SANG (MST: 0318777454)
# - Address: 82 Nguyễn Công Trứ, P. Bến Thành (P. Nguyễn Thái Bình cũ), Quận 1, TP. Hồ Chí Minh
# - Phone: +84988356239 | Site says "Hóa đơn VAT đầy đủ" without stating price VAT inclusion -> None (SP-02).
GIOTRAICAYTPHCM_SUPPLIER: dict[str, Any] = {
    "name": "EUS Fruit Quận 1 (CÔNG TY TNHH TM-DV CAO SANG)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "82 Nguyễn Công Trứ, P. Bến Thành, Quận 1, TP. Hồ Chí Minh",
    "phone": "+84988356239",
    "secondary_phones": [],
    "website_url": "https://giotraicaytphcm.com",
    "source_platform": "giotraicaytphcm",
    "source_supplier_id": "giotraicaytphcm-hcm",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("NZ", ("new zealand", "newzealand")),
    ("US", ("mỹ", "usa", "hoa kỳ")),
    ("AU", ("úc", "australia")),
    ("KR", ("hàn quốc",)),
    ("JP", ("nhật bản",)),
    ("TW", ("đài loan",)),
    ("ZA", ("nam phi",)),
    ("CL", ("chile", "chi lê")),
    ("PE", ("peru",)),
    ("TH", ("thái lan",)),
    ("IN", ("ấn độ",)),
    ("EG", ("ai cập",)),
    ("FR", ("pháp",)),
    ("CN", ("trung quốc",)),
)

# Multi-brand or alcohol-inclusive Tết / fruit hampers verified from description text.
_NON_FRESH_BASKET_RE = re.compile(r"hộp\s+quà\s+tết|rượu\s+vang|vang\s+pháp", re.I)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _extract_origin(name: str, desc_text: str, *, is_basket: bool) -> str | None:
    if is_basket:
        return None
    low = name.lower()
    hits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", low) for k in kws)}
    if len(hits) == 1:
        return next(iter(hits))
    if len(hits) > 1:
        return None
    # Explicit labeled single-country fallback in product description for unpriced catalog items
    d = desc_text.lower()
    if "táo juliet" in low and "nhập khẩu pháp" in d:
        return "FR"
    m = re.search(r"(?:xuất\s*xứ|nguồn\s*gốc)\s*[:：]\s*([^–—|\n]{2,60})", d, re.I)
    if m:
        val = m.group(1)
        dhits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", val) for k in kws)}
        if len(dhits) == 1:
            return next(iter(dhits))
    return None


def _parse_woo_price(prices: dict[str, Any] | None) -> int | float | None:
    if not isinstance(prices, dict):
        return None
    raw = prices.get("price")
    if raw is None or str(raw).strip() == "":
        return None
    try:
        minor = int(prices.get("currency_minor_unit") or 0)
        d = Decimal(str(raw)) / (Decimal(10) ** minor)
    except (InvalidOperation, ValueError):
        return None
    if d <= 10:
        return None
    return int(d) if d == int(d) else float(d)


def _classify(name: str, categories: list[dict[str, Any]], desc_text: str) -> tuple[str, bool, str, str | None, str | None]:
    low = name.lower()
    cat_names = " ".join(_clean_text(c.get("name")) for c in categories).lower()
    # Non-fruit hampers containing wine/chocolate/cookies
    if _NON_FRESH_BASKET_RE.search(low) or (
        "giỏ" in low and re.search(r"\brượu\s+vang\s+nhập\s+khẩu\b", desc_text.lower())
    ):
        return "other_packaged", True, "box", None, None
    # Fresh fruit gift baskets / boxes
    if "giỏ" in low or "hộp quà trái cây" in low or "giỏ" in cat_names:
        return "fresh_fruit", False, "pcs", None, None
    # Unpriced single imported fruit items
    if "táo ống rockit" in low:
        return "fresh_fruit", False, "pcs", "372", "g"
    if "nho kẹo mỹ" in low and re.search(r"đóng\s+hộp\s+454\s*g\b", desc_text.lower()):
        return "fresh_fruit", False, "pcs", "454", "g"
    return "fresh_fruit", False, "pcs", None, None


class GioTraiCayTPHCMAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://giotraicaytphcm.com (HCM)."""

    source_platform = "giotraicaytphcm"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        desc_text = _clean_text((raw_record.get("short_description") or "") + " " + (raw_record.get("description") or ""))
        cats = raw_record.get("categories") or []
        raw_cat = " | ".join(_clean_text(c.get("name")) for c in cats if c.get("name")) or None
        url = str(raw_record.get("permalink") or f"https://giotraicaytphcm.com/?p={pid}")
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        category_code, is_packaged, unit, nc_val, nc_unit = _classify(name, cats, desc_text)
        is_basket = "giỏ" in name.lower() or "hộp quà" in name.lower()
        origin_country = _extract_origin(name, desc_text, is_basket=is_basket)
        raw_price = _parse_woo_price(raw_record.get("prices"))
        desc_low = desc_text.lower()
        price_inc_vat: bool | None = (
            False if ("chưa bao gồm vat" in desc_low or "chưa gồm vat" in desc_low) else None
        )

        return [
            {
                "supplier": GIOTRAICAYTPHCM_SUPPLIER,
                "distributor": GIOTRAICAYTPHCM_SUPPLIER,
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
                "origin_country": origin_country,
                "origin_region": None,
                "source": {
                    "platform": "giotraicaytphcm_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"GTC-{pid}",
                    "raw_category": raw_cat,
                    "url": url,
                    "api_endpoint": "https://giotraicaytphcm.com/wp-json/wc/store/v1/products",
                    "price_includes_vat": price_inc_vat,
                    "raw_price": raw_price,
                    "fetched_at": fetched_iso,
                    "http_status": 200,
                },
            }
        ]

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        return self.expand_product(raw_record)[0]

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
