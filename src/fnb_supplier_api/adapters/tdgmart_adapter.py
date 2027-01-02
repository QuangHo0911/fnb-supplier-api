from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://tdgmart.com/ (Checker 3 Browser, host-verified):
# - CHI NHÁNH CÔNG TY CỔ PHẦN TRẦN DOÃN
# - Address: 52 Bờ Bao 1, Phường Tân Sơn Nhì, TP. Hồ Chí Minh
# - Primary: +84972751339 | Secondary: +842838160790, +84355272727
# - VAT inclusive confirmed by C3 -> price_includes_vat=True.
TDGMART_SUPPLIER: dict[str, Any] = {
    "name": "TDG Mart (Chi nhánh Công ty Cổ phần Trần Doãn)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "52 Bờ Bao 1, Phường Tân Sơn Nhì, TP. Hồ Chí Minh",
    "phone": "+84972751339",
    "secondary_phones": ["+842838160790", "+84355272727"],
    "website_url": "https://tdgmart.com",
    "source_platform": "tdgmart",
    "source_supplier_id": "tdgmart-hcm",
}


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _classify(name: str) -> tuple[str, bool]:
    nm = _clean_text(name).lower()
    if "đông trùng hạ thảo" in nm:
        return "other_packaged", True
    if re.search(r"\b(?:heo\s+rừng|ba\s+rọi|đùi\s+trước|đùi\s+sau|thịt\s+mông|nạc\s+vai|ruột\s+nguyên\s+con)\b", nm):
        return "fresh_meat", False
    if re.search(r"\bgà\s+thả\s+vườn\b", nm):
        return "fresh_poultry", False
    if "nấm" in nm:
        return "fresh_mushroom", False
    if re.search(r"\b(?:dưa\s+lưới|đu\s+đủ|chuối)\b", nm):
        return "fresh_fruit", False
    if re.search(r"\b(?:sả\s+cây|tía\s+tô)\b", nm):
        return "fresh_herb", False
    return "fresh_vegetable", False


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    if "hộp" in low:
        m = re.search(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|g|gr)(?!\w)", low)
        if m:
            nu = "g" if m.group(2) in ("g", "gr") else "kg"
            return "box", m.group(1).replace(",", "."), nu
        return "box", None, None
    if "(kg)" in low or re.search(r"\bkg\b", low):
        return "kg", "1", "kg"
    return "pack", None, None


class TdgMartAdapter(BaseSourceAdapter):
    """Normalize SSR HTML produce listings from https://tdgmart.com (HCM)."""

    source_platform = "tdgmart"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = True

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        url = str(raw_record.get("url") or "https://tdgmart.com/rau-cu-qua-22-11.html").strip()
        slug = url.rstrip("/").split("/")[-1].removesuffix(".html")
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        category_code, is_packaged = _classify(name)
        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": TDGMART_SUPPLIER,
                "distributor": TDGMART_SUPPLIER,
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
                "origin_country": None,
                "origin_region": None,
                "source": {
                    "platform": "tdgmart_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"TDG-{slug[:60]}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://tdgmart.com/{raw_cat}",
                    "price_includes_vat": True,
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
