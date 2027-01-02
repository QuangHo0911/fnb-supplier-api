from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://dalatfarm.net/ (Checker 3 Browser, host-verified):
# - HỘ KINH DOANH DALAT FARM (MST/ĐKKD not published)
# - Address: 535/51 Đường Thống Nhất, Phường An Hội Đông, Q. Gò Vấp, TP. Hồ Chí Minh
# - Primary: +84937485779 | Secondary: +84961924778
# - VAT inclusion/exclusion not published -> None (SP-02).
DALATFARM_SUPPLIER: dict[str, Any] = {
    "name": "Dalat Farm (Hộ Kinh Doanh Dalat Farm)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "535/51 Đường Thống Nhất, Phường An Hội Đông, Quận Gò Vấp, TP. Hồ Chí Minh",
    "phone": "+84937485779",
    "secondary_phones": ["+84961924778"],
    "website_url": "https://dalatfarm.net",
    "source_platform": "dalatfarm",
    "source_supplier_id": "dalatfarm-hcm",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("đà lạt", "lâm đồng", "việt nam", "miền tây", "bến tre", "ninh thuận")),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
    ("NZ", ("new zealand",)),
    ("KR", ("hàn quốc",)),
    ("JP", ("nhật bản",)),
    ("TH", ("thái lan",)),
    ("TW", ("đài loan",)),
)
_FALSE_ORIGIN_PHRASES = ("giống nhật", "giống mỹ", "giống thái", "bắp mỹ", "đậu hà lan", "ổi đài loan", "bí nhật", "khoai lang nhật")


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _extract_origin(name: str) -> str | None:
    cleaned = _clean_text(name).lower()
    for p in _FALSE_ORIGIN_PHRASES:
        cleaned = cleaned.replace(p, " ")
    hits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", cleaned) for k in kws)}
    return next(iter(hits)) if len(hits) == 1 else None


def _classify(name: str, raw_cat: str) -> tuple[str, bool]:
    nm = _clean_text(name).lower()
    if raw_cat == "rau-cu-qua-say" or re.search(r"\b(?:rau\s+tiến\s+vua|sấy|khô|treo\s+gió|bột\s+|kẹo\s+|mứt\s+|trà\s+|giỏ\s+quà|hộp\s+quà|quà\s+tết|combo|mật\s+ong|nước\s+ép|siro|đông\s+lạnh|lên\s+men)\b", nm):
        if "bột " in nm:
            return "flour_starch", True
        if "trà " in nm:
            return "coffee_tea", True
        if "sấy" in nm or "khô" in nm or "treo gió" in nm or "rau tiến vua" in nm:
            return "dried_legume_nut", True
        return "other_packaged", True
    if re.search(r"\b(?:cà\s+chua\s+cherry|khoai\s+tây\s+hồng|rong\s+nho)\b", nm):
        return "fresh_vegetable", False
    if re.search(r"\b(?:chanh\s+vàng|dưa\s+pepino|dâu\s+tây|dâu\s+|hồng\s+|bơ\s+|táo\s+|nho\s+|lê\s+|cam\s+|quýt\s+|xoài\s+|chuối\s+|bưởi\s+|kiwi|cherry|việt\s+quất|chanh\s+dây|sung\s+mỹ|dưa\s+lưới|dưa\s+hấu)\b", nm):
        return "fresh_fruit", False
    if re.search(r"\bnấm\b", nm):
        return "fresh_mushroom", False
    if re.search(r"\b(?:húng|ngò|thì\s+là|tía\s+tô|kinh\s+giới|hành\s+lá|lá\s+lốt|lá\s+basil|lá\s+é|lá\s+mè|lá\s+vừng|lá\s+ngải\s+giấm|lá\s+xô\s+thơm|hương\s+thảo|xạ\s+hương|bạc\s+hà)\b", nm):
        return "fresh_herb", False
    return "fresh_vegetable", False


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    unit = "box" if "hộp" in low else ("tray" if ("khay" in low or "vỉ" in low) else "pack")
    m = re.search(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gram|gr|g)(?!\w)", low)
    if m:
        val_s = m.group(1).replace(",", ".")
        ru = m.group(2)
        nu = "g" if ru in ("gram", "gr", "g") else "kg"
        if unit == "pack" and nu == "kg" and float(val_s) == 1.0:
            unit = "kg"
        return unit, val_s, nu
    return unit, None, None


class DalatFarmAdapter(BaseSourceAdapter):
    """Normalize WooCommerce HTML listings from https://dalatfarm.net (HCM)."""

    source_platform = "dalatfarm"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        url = str(raw_record.get("url") or "https://dalatfarm.net/rau-cu-qua-tuoi/").strip()
        slug = url.rstrip("/").split("/")[-1]
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        category_code, is_packaged = _classify(name, raw_cat)
        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": DALATFARM_SUPPLIER,
                "distributor": DALATFARM_SUPPLIER,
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
                "origin_country": _extract_origin(name),
                "origin_region": None,
                "source": {
                    "platform": "dalatfarm_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"DLF-{slug[:60]}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://dalatfarm.net/{raw_cat}/",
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
