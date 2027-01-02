from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://chuyensitraicay.com/ (Checker 3 Browser, host-verified):
# - Trade name: Ngọc Huyền Fruits / Vựa trái cây Thủ Đức (no MST/legal entity published)
# - Address: 11 Đường số 13, KP 5, P. Tam Bình, TP. Thủ Đức, TP.HCM
# - Primary: 0901 201 020 | Secondary: 0765 104 892
# - VAT inclusion/exclusion not stated -> None (SP-02).
CHUYENSITRAICAY_SUPPLIER: dict[str, Any] = {
    "name": "Chuyên Sỉ Trái Cây Thủ Đức (Ngọc Huyền Fruits)",
    "supplier_role": "wholesaler",
    "city_code": "HCM",
    "address": "11 Đường số 13, KP 5, Phường Tam Bình, TP. Thủ Đức, TP. Hồ Chí Minh",
    "phone": "+84901201020",
    "secondary_phones": ["+84765104892"],
    "website_url": "https://chuyensitraicay.com",
    "source_platform": "chuyensitraicay",
    "source_supplier_id": "chuyensitraicay-hcm",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("CL", ("chile",)),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
    ("NZ", ("new zealand",)),
    ("KR", ("hàn quốc",)),
    ("JP", ("nhật bản",)),
    ("CN", ("trung quốc",)),
    ("VN", ("việt nam", "đà lạt", "miền tây")),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _extract_origin(name: str) -> str | None:
    cleaned = _clean_text(name).lower()
    hits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", cleaned) for k in kws)}
    return next(iter(hits)) if len(hits) == 1 else None


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    if "thùng" in low:
        unit = "carton"
    elif "rổ" in low or "xách" in low or "hộp" in low:
        unit = "box"
    else:
        unit = "pack"
    m = re.search(r"(?<![\d.\-–])(\d+(?:[.,]\d+)?)\s*(kg|gram|gr|g)(?!\w)", low)
    if m:
        nu = "g" if m.group(2) in ("gram", "gr", "g") else "kg"
        return unit, m.group(1).replace(",", "."), nu
    return unit, None, None


class ChuyenSiTraiCayAdapter(BaseSourceAdapter):
    """Normalize wholesale fruit box listings from https://chuyensitraicay.com (raw prices kept verbatim per C2)."""

    source_platform = "chuyensitraicay"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        slug = str(raw_record["slug"]).strip()
        name = _clean_text(raw_record.get("name"))
        url = str(raw_record.get("url") or f"https://chuyensitraicay.com/{slug}").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": CHUYENSITRAICAY_SUPPLIER,
                "distributor": CHUYENSITRAICAY_SUPPLIER,
                "category_code": "fresh_fruit",
                "product_name": name,
                "is_packaged": False,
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
                    "platform": "chuyensitraicay_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"CSTC-{slug[:60]}",
                    "raw_category": "san-pham",
                    "url": url,
                    "api_endpoint": "https://chuyensitraicay.com/san-pham",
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
