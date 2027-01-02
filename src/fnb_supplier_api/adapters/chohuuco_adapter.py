from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://chohuuco.vn/ (Checker 3 Browser, host-verified):
# - No MST/legal entity name published
# - Address: 16 Trần Văn Mầu, X. Phước Hải, TP.HCM (post-2025 TP.HCM merger)
# - Hotline: +84836443000
# - VAT inclusion/exclusion not stated -> None (SP-02).
CHOHUUCO_SUPPLIER: dict[str, Any] = {
    "name": "Chợ Hữu Cơ (chohuuco.vn)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "16 Trần Văn Mầu, Xã Phước Hải, TP. Hồ Chí Minh",
    "phone": "+84836443000",
    "website_url": "https://chohuuco.vn",
    "source_platform": "chohuuco",
    "source_supplier_id": "chohuuco-hcm",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("đà lạt", "lâm đồng", "việt nam", "miền tây", "bến tre", "ninh thuận", "tiền giang", "hòa lộc", "lai vung")),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
    ("NZ", ("new zealand",)),
    ("KR", ("hàn quốc",)),
    ("JP", ("nhật bản",)),
    ("CN", ("trung quốc", "nội địa trung")),
    ("TW", ("đài loan",)),
    ("TH", ("thái lan",)),
    ("ZA", ("nam phi",)),
    ("CL", ("chile",)),
)
_FALSE_ORIGIN_PHRASES = (
    "giống nhật", "giống mỹ", "giống thái", "giống đài loan",
    "bắp mỹ", "đậu hà lan", "mít thái", "bí nhật", "khoai lang nhật", "ổi đài loan", "dưa hấu mỹ", "xoài úc",
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _extract_origin(name: str) -> str | None:
    raw_low = _clean_text(name).lower()
    if "nội địa trung" in raw_low:
        return "CN"
    cleaned = raw_low
    for p in _FALSE_ORIGIN_PHRASES:
        cleaned = cleaned.replace(p, " ")
    hits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", cleaned) for k in kws)}
    return next(iter(hits)) if len(hits) == 1 else None


def _classify(name: str, raw_cat: str) -> tuple[str, bool]:
    nm = _clean_text(name).lower()
    if re.search(r"\b(?:sấy|khô|treo\s+gió|mứt|kẹo|bột|trà|giỏ\s+quà|hộp\s+quà|combo|nước\s+ép|mật\s+ong|đông\s+lạnh)\b", nm):
        if "sấy" in nm or "khô" in nm or "treo gió" in nm:
            return "dried_legume_nut", True
        return "other_packaged", True
    if re.search(r"\bnấm\b", nm):
        return "fresh_mushroom", False
    if raw_cat.startswith("trai-cay"):
        return "fresh_fruit", False
    if re.search(r"\b(?:húng|ngò|thì\s+là|tía\s+tô|kinh\s+giới|hành\s+lá|lá\s+lốt|hẹ|diếp\s+cá|sả|rau\s+răm|rau\s+thơm)\b", nm):
        return "fresh_herb", False
    return "fresh_vegetable", False


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    unit = "carton" if "thùng" in low else ("box" if "hộp" in low else ("tray" if ("khay" in low or "vỉ" in low) else ("bunch" if "bó" in low else "pack")))
    m = re.search(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gram|gr|g|ml|l)(?!\w)", low)
    if m:
        val_s = m.group(1).replace(",", ".")
        ru = m.group(2)
        nu = "g" if ru in ("gram", "gr", "g") else ru
        if unit == "pack" and ((nu == "kg" and float(val_s) == 1.0) or (nu == "g" and float(val_s) == 1000.0)):
            unit = "kg"
        return unit, val_s, nu
    return unit, None, None


class ChoHuuCoAdapter(BaseSourceAdapter):
    """Normalize SSR HTML produce listings from https://chohuuco.vn."""

    source_platform = "chohuuco"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        path = str(raw_record.get("path") or "").strip()
        slug = path.rstrip("/").split("/")[-1]
        url = f"https://chohuuco.vn{path}" if path.startswith("/") else f"https://chohuuco.vn/c/{raw_cat}"
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        category_code, is_packaged = _classify(name, raw_cat)
        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": CHOHUUCO_SUPPLIER,
                "distributor": CHOHUUCO_SUPPLIER,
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
                    "platform": "chohuuco_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"CHC-{slug[:60]}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://chohuuco.vn/c/{raw_cat}",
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
