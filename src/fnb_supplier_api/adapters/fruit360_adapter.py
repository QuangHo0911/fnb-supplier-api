from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://360fruit.vn/ (Checker 3 Browser, host-verified):
# - Công ty Cổ Phần XNK Hoa Tươi 360 (MST not published)
# - HQ: 413 Lê Văn Sỹ, P.2, Q. Tân Bình, TP.HCM | Branch: Lô C Hồ Thị Kỷ, P.1, Q.10, TP.HCM
# - Primary: (028)22 298 398 | Secondary: 0936 65 27 27, 0977 301 303
# - Product pages say "Giá chưa bao gồm hoá đơn điện tử" (VAT wording not explicitly stated) -> None (SP-02).
FRUIT360_SUPPLIER: dict[str, Any] = {
    "name": "360 Fruit (Công ty Cổ phần XNK Hoa Tươi 360)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "413 Lê Văn Sỹ, Phường 2, Quận Tân Bình, TP. Hồ Chí Minh",
    "phone": "+842822298398",
    "secondary_phones": ["+84936652727", "+84977301303"],
    "website_url": "https://360fruit.vn",
    "source_platform": "360fruit",
    "source_supplier_id": "360fruit-hcm",
}


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


class Fruit360Adapter(BaseSourceAdapter):
    """Normalize fruit gift basket listings from https://360fruit.vn (all pre-arranged baskets -> other_packaged / BRAND_REQUIRED)."""

    source_platform = "360fruit"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        path = str(raw_record.get("path") or "").strip()
        slug = path.strip("/").removesuffix(".html")
        url = str(raw_record.get("url") or f"https://360fruit.vn{path}").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": FRUIT360_SUPPLIER,
                "distributor": FRUIT360_SUPPLIER,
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
                    "platform": "360fruit_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"F360-{slug[:60]}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://360fruit.vn/{raw_cat}/",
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
