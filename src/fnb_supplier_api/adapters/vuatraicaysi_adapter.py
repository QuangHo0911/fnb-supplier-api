from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://vuatraicaysi.com/ (Checker 3 Browser, host-verified):
# - CÔNG TY TNHH TM DV VIFOOD (ĐKDN/MST: 0318897656)
# - Address: 48 Đường Số 1B, Phường Tân Mỹ, TP. Hồ Chí Minh
# - Primary: 08.77.99.00.55 | Secondary: 0911.000.242
# - VAT inclusion not stated -> None (SP-02).
VUATRAICAYSI_SUPPLIER: dict[str, Any] = {
    "name": "Vua Trái Cây Sỉ (Công ty TNHH TM DV VIFOOD)",
    "supplier_role": "wholesaler",
    "city_code": "HCM",
    "address": "48 Đường Số 1B, Phường Tân Mỹ, TP. Hồ Chí Minh",
    "phone": "+84877990055",
    "secondary_phones": ["+84911000242"],
    "website_url": "https://vuatraicaysi.com",
    "source_platform": "vuatraicaysi",
    "source_supplier_id": "vuatraicaysi-hcm",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("việt nam", "đà lạt", "miền tây", "bến tre", "tiền giang", "an phước", "hòa lộc")),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
    ("NZ", ("new zealand",)),
    ("KR", ("hàn quốc",)),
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


class VuaTraiCaySiAdapter(BaseSourceAdapter):
    """Normalize wholesale fruit listings from https://vuatraicaysi.com (VIFOOD HCM)."""

    source_platform = "vuatraicaysi"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        slug = str(raw_record["slug"]).strip()
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        url = str(raw_record.get("url") or f"http://vuatraicaysi.com/{slug}.html").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": VUATRAICAYSI_SUPPLIER,
                "distributor": VUATRAICAYSI_SUPPLIER,
                "category_code": "fresh_fruit",
                "product_name": name,
                "is_packaged": False,
                "brand_status": "unbranded",
                "brand": None,
                "unit": "pack",
                "net_content_value": None,
                "net_content_unit": None,
                "vat_status": None,
                "vat_rate": None,
                "origin_country": _extract_origin(name),
                "origin_region": None,
                "source": {
                    "platform": "vuatraicaysi_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"VTCS-{slug[:60]}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"http://vuatraicaysi.com/{raw_cat}/",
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
