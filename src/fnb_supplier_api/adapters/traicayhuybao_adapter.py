from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on http://traicayhuybao.com/ (Checker 3 Browser, host-verified):
# - Trade name: Trái Cây Huy Bảo Hóc Môn (no MST/legal entity published)
# - Address: 3/111 Lê Thị Hà, Xã Hóc Môn, TP. Hồ Chí Minh
# - Hotline: 0908 126 156 -> +84908126156
# - VAT inclusion not stated -> None (SP-02).
TRAICAYHUYBAO_SUPPLIER: dict[str, Any] = {
    "name": "Trái Cây Huy Bảo Hóc Môn (traicayhuybao.com)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "3/111 Lê Thị Hà, Xã Hóc Môn, TP. Hồ Chí Minh",
    "phone": "+84908126156",
    "website_url": "http://traicayhuybao.com",
    "source_platform": "traicayhuybao",
    "source_supplier_id": "traicayhuybao-hcm",
}

_UNIT_MAP: dict[str, str] = {
    "kg": "kg", "hộp": "box", "giỏ": "box", "thùng": "carton", "khay": "tray", "vỉ": "tray", "túi": "pack", "gói": "pack",
}
_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("việt nam", "đà lạt", "miền tây", "bến tre", "tiền giang")),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
    ("NZ", ("new zealand",)),
    ("KR", ("hàn quốc",)),
    ("JP", ("nhật bản", "nhật")),
    ("CL", ("chile",)),
    ("PE", ("peru",)),
    ("ZA", ("nam phi",)),
    ("CN", ("trung quốc",)),
    ("TW", ("đài loan",)),
    ("TH", ("thái lan",)),
)
_FALSE_ORIGIN_PHRASES = ("giống nhật", "giống mỹ", "giống úc", "giống thái", "giống đài loan", "ổi đài loan", "xoài đài loan", "mít thái", "xoài úc")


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


class TraiCayHuyBaoAdapter(BaseSourceAdapter):
    """Normalize fruit & gift-basket listings from http://traicayhuybao.com (Hóc Môn, HCM)."""

    source_platform = "traicayhuybao"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        path = str(raw_record.get("path") or "").strip()
        slug = path.strip("/")
        url = str(raw_record.get("url") or f"http://traicayhuybao.com{path}").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        is_gift = raw_cat in ("gio-qua-tang", "gio-qua-tet") or bool(re.search(r"\b(?:giỏ\s+quà|hộp\s+quà|quà\s+tặng|quà\s+tết)\b", name.lower()))
        category_code = "other_packaged" if is_gift else "fresh_fruit"
        ulow = _clean_text(raw_record.get("uom")).lower()
        unit = _UNIT_MAP.get(ulow, "box" if is_gift else "pack")
        nc_val, nc_unit = ("1", "kg") if unit == "kg" else (None, None)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": TRAICAYHUYBAO_SUPPLIER,
                "distributor": TRAICAYHUYBAO_SUPPLIER,
                "category_code": category_code,
                "product_name": name,
                "is_packaged": is_gift,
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
                    "platform": "traicayhuybao_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"TCHB-{slug[:60]}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"http://traicayhuybao.com/{raw_cat}",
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
