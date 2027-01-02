from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on http://lovelyfruits.vn/ (Checker 3 Browser, host-verified):
# - Storefront: Lovely Fruits (no MST/legal entity published)
# - Address: 226 An Dương Vương, Phường Bình Phú, TP. Hồ Chí Minh (Phường 16, Quận 8 cũ)
# - Primary: 0385993301 | Secondary: 0969237840
# - VAT inclusion not stated -> None (SP-02).
LOVELYFRUITS_SUPPLIER: dict[str, Any] = {
    "name": "Lovely Fruits (lovelyfruits.vn)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "226 An Dương Vương, Phường Bình Phú, TP. Hồ Chí Minh",
    "phone": "+84385993301",
    "secondary_phones": ["+84969237840"],
    "website_url": "http://lovelyfruits.vn",
    "source_platform": "lovelyfruits",
    "source_supplier_id": "lovelyfruits-hcm",
}


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


class LovelyFruitsAdapter(BaseSourceAdapter):
    """Normalize fruit gift baskets from http://lovelyfruits.vn (other_packaged / BRAND_REQUIRED)."""

    source_platform = "lovelyfruits"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        slug = str(raw_record["slug"]).strip()
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        url = str(raw_record.get("url") or f"http://lovelyfruits.vn/{slug}").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": LOVELYFRUITS_SUPPLIER,
                "distributor": LOVELYFRUITS_SUPPLIER,
                "category_code": "other_packaged",
                "product_name": name,
                "is_packaged": True,
                "brand_status": "unbranded",
                "brand": None,
                "unit": "box",
                "net_content_value": None,
                "net_content_unit": None,
                "vat_status": None,
                "vat_rate": None,
                "origin_country": None,
                "origin_region": None,
                "source": {
                    "platform": "lovelyfruits_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"LVFR-{slug[:60]}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"http://lovelyfruits.vn/{raw_cat}",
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
