from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://kingfruit.net/ (Checker 3 Browser, host-verified):
# - CTY CỔ PHẦN KING FRUIT (MST not published)
# - HQ: Hẻm 229 Bùi Thị Xuân, P.1, Q. Tân Bình, TP.HCM
# - Primary: 0966 341 493 | Secondary: (028) 22 298 398, 0962 794 486
# - Product pages state "Có xuất hoá đơn đỏ" (VAT inclusion not stated) -> None (SP-02).
KINGFRUIT_SUPPLIER: dict[str, Any] = {
    "name": "King Fruit (Công ty Cổ phần King Fruit)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "Hẻm 229 Bùi Thị Xuân, Phường 1, Quận Tân Bình, TP. Hồ Chí Minh",
    "phone": "+84966341493",
    "secondary_phones": ["+842822298398", "+84962794486"],
    "website_url": "https://kingfruit.net",
    "source_platform": "kingfruit",
    "source_supplier_id": "kingfruit-hcm",
}


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


class KingFruitAdapter(BaseSourceAdapter):
    """Normalize pre-arranged fruit gift baskets from https://kingfruit.net (other_packaged / BRAND_REQUIRED)."""

    source_platform = "kingfruit"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        path = str(raw_record.get("path") or "").strip()
        slug = path.strip("/").removesuffix(".html")
        url = str(raw_record.get("url") or f"https://kingfruit.net{path}").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": KINGFRUIT_SUPPLIER,
                "distributor": KINGFRUIT_SUPPLIER,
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
                    "platform": "kingfruit_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"KFR-{slug[:60]}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://kingfruit.net/{raw_cat}/",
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
