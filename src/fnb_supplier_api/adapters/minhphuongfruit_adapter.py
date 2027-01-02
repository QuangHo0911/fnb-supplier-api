from __future__ import annotations

from datetime import UTC, datetime
import hashlib
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://minhphuongfruit.com/ (Checker 3 Browser, host-verified):
# - HKD Minh Phương Fruit (MST: 0313948360, ĐKKD: 41A8040369)
# - Address: 13 Trần Hưng Đạo, Phường Bến Thành, TP. Hồ Chí Minh
# - Primary: 0834 70 11 55 | Secondary: 0908 70 11 55, 02838222855
# - VAT inclusion not stated -> None (SP-02).
MINHPHUONGFRUIT_SUPPLIER: dict[str, Any] = {
    "name": "Minh Phương Fruit (HKD Minh Phương Fruit)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "13 Trần Hưng Đạo, Phường Bến Thành, TP. Hồ Chí Minh",
    "phone": "+84834701155",
    "secondary_phones": ["+84908701155", "+842838222855"],
    "website_url": "https://minhphuongfruit.com",
    "source_platform": "minhphuongfruit",
    "source_supplier_id": "minhphuongfruit-hcm",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("việt nam", "đà lạt", "lâm đồng", "đồng tháp", "cao lãnh", "hòa lộc", "bến tre", "tiền giang", "ninh thuận", "mộc châu", "sóc trăng", "tân triều")),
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
    ("FR", ("pháp",)),
)
_FALSE_ORIGIN_PHRASES = (
    "giống nhật", "giống mỹ", "giống úc", "giống thái", "giống đài loan", "giống hàn quốc",
    "sung mỹ", "nam mỹ", "ổi đài loan", "xoài đài loan", "mít thái", "xoài úc", "dưa hấu mỹ", "nhật bản style",
)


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
    if "nho kẹo" in nm:
        return "fresh_fruit", False
    if raw_cat in ("gio-qua-trai-cay-cao-cap", "hop-qua-trai-cay-cao-cap") or re.search(r"\b(?:giỏ\s+quà|hộp\s+quà|combo|hồng\s+dẻo|sấy|khô|mứt|kẹo|trà\s+|mật\s+ong|nước\s+ép|chà\s+là)\b", nm):
        if "hồng dẻo" in nm or "sấy" in nm or "khô" in nm or "chà là" in nm:
            return "dried_legume_nut", True
        return "other_packaged", True
    if raw_cat == "rau-cu-qua":
        return "fresh_vegetable", False
    return "fresh_fruit", False


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    if "thùng" in low:
        unit = "carton"
    elif "hộp" in low or "giỏ" in low:
        unit = "box"
    elif "khay" in low or "vỉ" in low:
        unit = "tray"
    else:
        unit = "pack"
    if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|gram|gr|g)?\s*[-–]\s*\d+(?:[.,]\d+)?\s*(?:kg|gram|gr|g)(?!\w)", low):
        return unit, None, None
    m = re.search(r"(?<![\d.\-–])(\d+(?:[.,]\d+)?)\s*(kg|gram|gr|g)(?!\w)", low)
    if m:
        nu = "g" if m.group(2) in ("gram", "gr", "g") else "kg"
        return unit, m.group(1).replace(",", "."), nu
    return unit, None, None


class MinhPhuongFruitAdapter(BaseSourceAdapter):
    """Normalize SSR produce & gift-basket listings from https://minhphuongfruit.com (HCM)."""

    source_platform = "minhphuongfruit"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        path = str(raw_record.get("path") or "").strip()
        slug = path.split("/")[-1].removesuffix(".html")
        sh = hashlib.sha1(path.encode("utf-8")).hexdigest()[:6]
        url = str(raw_record.get("url") or f"https://minhphuongfruit.com/{path}").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        category_code, is_packaged = _classify(name, raw_cat)
        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": MINHPHUONGFRUIT_SUPPLIER,
                "distributor": MINHPHUONGFRUIT_SUPPLIER,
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
                    "platform": "minhphuongfruit_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"MPF-{slug[:52]}-{sh}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://minhphuongfruit.com/san-pham/{raw_cat}",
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
