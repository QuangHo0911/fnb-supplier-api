from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://www.tu-farm.com/ (Checker 3 Browser, host-verified):
# - MST: 0319247731 (brand: Tu Farm)
# - Address: 820 Cách Mạng Tháng 8, Phường Tân Sơn Nhất (Q. Tân Bình), TP. Hồ Chí Minh
# - Hotline: 07777.29600 -> +84777729600
# - VAT inclusion not stated -> None (SP-02).
TUFARM_SUPPLIER: dict[str, Any] = {
    "name": "Tu Farm (tu-farm.com)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "820 Cách Mạng Tháng 8, Phường Tân Sơn Nhất, TP. Hồ Chí Minh",
    "phone": "+84777729600",
    "website_url": "https://www.tu-farm.com",
    "source_platform": "tufarm",
    "source_supplier_id": "tufarm-hcm",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("việt nam", "đà lạt", "miền tây", "bến tre", "tiền giang", "bình thuận")),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
    ("NZ", ("new zealand",)),
    ("KR", ("hàn quốc",)),
    ("JP", ("nhật bản", "nhật")),
    ("CN", ("trung quốc",)),
    ("TW", ("đài loan",)),
    ("TH", ("thái lan",)),
    ("ZA", ("nam phi",)),
    ("CL", ("chile",)),
)
_FALSE_ORIGIN_PHRASES = (
    "giống nhật",
    "giống mỹ",
    "giống úc",
    "giống thái",
    "giống đài loan",
    "ổi đài loan",
    "xoài đài loan",
    "mít thái",
    "xoài úc",
    "dâu nhật hana",
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\ufeff]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _extract_origin(name: str) -> str | None:
    cleaned = _clean_text(name).lower()
    for p in _FALSE_ORIGIN_PHRASES:
        cleaned = cleaned.replace(p, " ")
    hits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", cleaned) for k in kws)}
    return next(iter(hits)) if len(hits) == 1 else None


class TuFarmAdapter(BaseSourceAdapter):
    """Normalize SSR fruit listings from https://www.tu-farm.com (HCM)."""

    source_platform = "tufarm"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        path = str(raw_record.get("path") or "").strip()
        slug = path.rstrip("/").split("/")[-1]
        url = str(raw_record.get("url") or f"https://www.tu-farm.com{path}").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        name_low = name.lower()
        is_frozen = "cấp đông" in name_low or "đông lạnh" in name_low
        is_dried = bool(re.search(r"\b(?:sấy|khô)\b", name_low))
        is_processed_or_promo = bool(
            re.search(
                r"\b(?:pizza|gelato|kem|bánh|nướng|mua\s+\d+\s+tặng\s+\d+|tặng\s+\d+\s+bánh|combo)\b",
                name_low,
            )
        )
        is_gift = raw_cat == "gio-trai-cay" or bool(
            re.search(r"\b(?:giỏ\s+quà|hộp\s+quà|quà\s+tặng|quà\s+tết|giỏ\s+trái\s+cây)\b", name_low)
        )
        is_packaged = is_gift or is_dried or is_frozen or is_processed_or_promo
        if is_frozen:
            category_code = "frozen_produce"
        elif is_dried:
            category_code = "dried_legume_nut"
        elif is_gift or is_processed_or_promo:
            category_code = "other_packaged"
        elif re.search(r"\bcủ\s+sắn\b", name_low):
            category_code = "fresh_vegetable"
        else:
            category_code = "fresh_fruit"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": TUFARM_SUPPLIER,
                "distributor": TUFARM_SUPPLIER,
                "category_code": category_code,
                "product_name": name,
                "is_packaged": is_packaged,
                "brand_status": "unbranded",
                "brand": None,
                "unit": "box" if is_gift else "pack",
                "net_content_value": None,
                "net_content_unit": None,
                "vat_status": None,
                "vat_rate": None,
                "origin_country": _extract_origin(name),
                "origin_region": None,
                "source": {
                    "platform": "tufarm_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"TFM-{slug[:60]}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://www.tu-farm.com/categories/{raw_cat}",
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
