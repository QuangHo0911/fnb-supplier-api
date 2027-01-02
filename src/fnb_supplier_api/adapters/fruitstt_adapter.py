from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://fruitstt.vn/ (Checker 3 Browser, host-verified):
# - CÔNG TY TNHH THƯƠNG MẠI VINA H&T (MST not published)
# - Address: 79 Trần Huy Liệu, Phường 11, Quận Phú Nhuận, TP. Hồ Chí Minh
# - Hotline: 1900 27 27 69 -> 1900272769
# - VAT inclusion not stated -> None (SP-02).
FRUITSTT_SUPPLIER: dict[str, Any] = {
    "name": "Fruits T&T (Công ty TNHH Thương mại Vina H&T)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "79 Trần Huy Liệu, Phường 11, Quận Phú Nhuận, TP. Hồ Chí Minh",
    "phone": "1900272769",
    "website_url": "https://fruitstt.vn",
    "source_platform": "fruitstt",
    "source_supplier_id": "fruitstt-hcm",
}


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


class FruitsTTAdapter(BaseSourceAdapter):
    """Normalize public WooCommerce SSR produce listings from https://fruitstt.vn (HCM)."""

    source_platform = "fruitstt"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        slug = str(raw_record["slug"]).strip()
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        url = str(raw_record.get("url") or f"https://fruitstt.vn/shop/{slug}/").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        name_low = name.lower()
        is_combo = raw_cat == "combo-rau-cu-qua" or bool(re.search(r"\bcombo\b", name_low))
        if is_combo:
            category_code = "other_packaged"
        elif raw_cat == "trai-cay-xuat-khau":
            category_code = "fresh_fruit"
        else:
            category_code = "fresh_vegetable"
        suf = _clean_text(raw_record.get("suffix")).lower()
        if is_combo:
            unit = "box"
            nc_val, nc_unit = (None, None)
        elif "kg" in suf:
            unit = "kg"
            nc_val, nc_unit = ("1", "kg")
        else:
            unit = "pack"
            nc_val, nc_unit = (None, None)
        origin = "VN" if any(k in name_low for k in ("đà lạt", "đắc lắc", "đắk lắk", "phan rang")) else None
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": FRUITSTT_SUPPLIER,
                "distributor": FRUITSTT_SUPPLIER,
                "category_code": category_code,
                "product_name": name,
                "is_packaged": is_combo,
                "brand_status": "unbranded",
                "brand": None,
                "unit": unit,
                "net_content_value": nc_val,
                "net_content_unit": nc_unit,
                "vat_status": None,
                "vat_rate": None,
                "origin_country": origin,
                "origin_region": None,
                "source": {
                    "platform": "fruitstt_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"FTT-{slug[:60]}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://fruitstt.vn/danh-muc-san-pham/{raw_cat}/",
                    "price_includes_vat": None,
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
