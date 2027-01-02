from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://foodmap.asia/ (Checker 3 Browser, host-verified):
# - CÔNG TY TNHH CÔNG NGHỆ VÀ THƯƠNG MẠI UFO (ĐKKD/MST: 0314592854)
# - Office: 262/3 Lũy Bán Bích, Phường Tân Phú, TP. Hồ Chí Minh
# - Warehouse: 284/11 Lũy Bán Bích, Phường Tân Phú, TP. Hồ Chí Minh
# - Hotline: 02877702614 -> +842877702614
# - VAT inclusion/exclusion not stated on public pages -> None (SP-02).
FOODMAP_SUPPLIER: dict[str, Any] = {
    "name": "Foodmap (Công ty TNHH Công nghệ và Thương mại UFO)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "262/3 Lũy Bán Bích, Phường Tân Phú, TP. Hồ Chí Minh",
    "phone": "+842877702614",
    "website_url": "https://foodmap.asia",
    "source_platform": "foodmap",
    "source_supplier_id": "foodmap-hcm",
}


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _classify(name: str, raw_cat: str) -> tuple[str, bool]:
    nm = _clean_text(name).lower()
    if raw_cat == "trai-cay-say" or re.search(r"\b(?:sấy|khô|treo\s+gió|mứt|kẹo|bánh|dẻo)\b", nm):
        return "dried_legume_nut", True
    if re.search(r"\b(?:cấp\s+đông|đông\s+lạnh)\b", nm):
        return "frozen_produce", True
    return "fresh_fruit", False


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    if "hộp" in low:
        unit = "box"
    elif "túi" in low or "gói" in low:
        unit = "pack"
    elif "trái" in low:
        unit = "pcs"
    else:
        unit = "pack"
    m = re.search(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gram|gr|g)(?!\w)", low)
    if m:
        nu = "g" if m.group(2) in ("gram", "gr", "g") else "kg"
        return unit, m.group(1).replace(",", "."), nu
    return unit, None, None


class FoodMapAdapter(BaseSourceAdapter):
    """Normalize SSR fruit listings from https://foodmap.asia (UFO Co., Ltd. HCM)."""

    source_platform = "foodmap"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["product_id"]).strip()
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        url = str(raw_record.get("url") or f"https://foodmap.asia/category/{raw_cat}").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        category_code, is_packaged = _classify(name, raw_cat)
        raw_brand = _clean_text(raw_record.get("brand"))
        if is_packaged and raw_brand:
            brand_status, brand = "branded", raw_brand
        else:
            brand_status, brand = "unbranded", None
        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": FOODMAP_SUPPLIER,
                "distributor": FOODMAP_SUPPLIER,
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
                "origin_country": None,
                "origin_region": None,
                "source": {
                    "platform": "foodmap_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"FMAP-{pid}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://foodmap.asia/category/{raw_cat}",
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
