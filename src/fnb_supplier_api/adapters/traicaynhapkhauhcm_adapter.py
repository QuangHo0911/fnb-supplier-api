from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on http://traicaynhapkhauhcm.com/ (Checker 3 Browser, host-verified):
# - CÔNG TY TNHH Chill Fruits Market (MST not published)
# - Address: 234A Huỳnh Văn Bánh, Phường Phú Nhuận, TP. Hồ Chí Minh
# - Primary: 0973394488 | Secondary: 0938297707
# - VAT inclusion not stated -> None (SP-02).
TRAICAYNHAPKHAUHCM_SUPPLIER: dict[str, Any] = {
    "name": "Chill Fruits Market (traicaynhapkhauhcm.com)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "234A Huỳnh Văn Bánh, Phường Phú Nhuận, TP. Hồ Chí Minh",
    "phone": "+84973394488",
    "secondary_phones": ["+84938297707"],
    "website_url": "http://traicaynhapkhauhcm.com",
    "source_platform": "traicaynhapkhauhcm",
    "source_supplier_id": "traicaynhapkhauhcm-hcm",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("việt nam", "đà lạt", "miền tây", "bến tre", "tiền giang")),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
    ("NZ", ("new zealand",)),
    ("KR", ("hàn quốc", "lê hàn")),
    ("JP", ("nhật bản", "nhật")),
    ("CL", ("chile",)),
    ("ZA", ("nam phi",)),
    ("FR", ("pháp",)),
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


class TraiCayNhapKhauHCMAdapter(BaseSourceAdapter):
    """Normalize SSR fruit listings from http://traicaynhapkhauhcm.com (HCM)."""

    source_platform = "traicaynhapkhauhcm"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        path = str(raw_record.get("path") or "").strip()
        slug = path.strip("/")
        url = str(raw_record.get("url") or f"http://traicaynhapkhauhcm.com{path}").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        is_gift = raw_cat in ("gio-qua-trai-cay", "gio-qua-tet") or bool(re.search(r"\b(?:giỏ\s+quà|hộp\s+quà|quà\s+tặng|quà\s+tết)\b", name.lower()))
        category_code = "other_packaged" if is_gift else "fresh_fruit"
        low = name.lower()
        unit = "carton" if "thùng" in low else ("box" if ("hộp" in low or is_gift) else "pack")
        nc_val = nc_unit = None
        m = re.search(r"(?<![\d.\-–])(\d+(?:[.,]\d+)?)\s*(kg|gram|gr|g)(?!\w)", low)
        if m:
            nc_val = m.group(1).replace(",", ".")
            nc_unit = "g" if m.group(2) in ("gram", "gr", "g") else "kg"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": TRAICAYNHAPKHAUHCM_SUPPLIER,
                "distributor": TRAICAYNHAPKHAUHCM_SUPPLIER,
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
                    "platform": "traicaynhapkhauhcm_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"TCNK-{slug[:58]}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"http://traicaynhapkhauhcm.com/{raw_cat}",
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
