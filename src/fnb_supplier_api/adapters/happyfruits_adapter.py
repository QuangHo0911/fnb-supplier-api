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

# Verified live on http://www.happyfruits.vn/vi/ (Checker 3 Browser, host-verified):
# - Công Ty TNHH Thương Mại Dịch Vụ eFruit (ĐKKD: 0312974791)
# - Address: 388 Huỳnh Văn Bánh, P.13, Q. Phú Nhuận, TP.HCM
# - Primary: 0938.70.70.15 | Secondary: 0906.70.70.15
# - VAT inclusion not stated on public pages -> None (SP-02).
HAPPYFRUITS_SUPPLIER: dict[str, Any] = {
    "name": "Happy Fruits (Công ty TNHH Thương mại Dịch vụ eFruit)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "388 Huỳnh Văn Bánh, Phường 13, Quận Phú Nhuận, TP. Hồ Chí Minh",
    "phone": "+84938707015",
    "secondary_phones": ["+84906707015"],
    "website_url": "http://www.happyfruits.vn/vi/",
    "source_platform": "happyfruits",
    "source_supplier_id": "happyfruits-hcm",
}


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


class HappyFruitsAdapter(BaseSourceAdapter):
    """Normalize fruit gift baskets/boxes from http://www.happyfruits.vn/vi/ (other_packaged / BRAND_REQUIRED)."""

    source_platform = "happyfruits"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        pid = str(raw_record.get("product_id") or "").strip()
        h = hashlib.sha1(f"{pid}:{name.lower()}".encode("utf-8")).hexdigest()[:6]
        url = str(raw_record.get("url") or f"http://www.happyfruits.vn/vi/{raw_cat}").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": HAPPYFRUITS_SUPPLIER,
                "distributor": HAPPYFRUITS_SUPPLIER,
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
                    "platform": "happyfruits_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"HPFR-{pid}-{h}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": url,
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
