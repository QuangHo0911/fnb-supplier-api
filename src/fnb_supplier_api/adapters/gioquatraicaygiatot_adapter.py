from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://gioquatraicaygiatot.com/ (Checker 3 Browser, host-verified):
# - Storefront: Trần Hồng Fruits (footer MST '09090909090' is a placeholder -> NOT stored!)
# - Address: 106/24 Hà Huy Giáp, P. An Phú Đông, Quận 12, TP.HCM
# - Hotline: 0356 724 093 -> +84356724093
# - VAT inclusion not stated -> None (SP-02).
GIOQUATRAICAYGIATOT_SUPPLIER: dict[str, Any] = {
    "name": "Trần Hồng Fruits (gioquatraicaygiatot.com)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "106/24 Hà Huy Giáp, Phường An Phú Đông, Quận 12, TP. Hồ Chí Minh",
    "phone": "+84356724093",
    "website_url": "https://gioquatraicaygiatot.com",
    "source_platform": "gioquatraicaygiatot",
    "source_supplier_id": "gioquatraicaygiatot-hcm",
}


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


class GioQuaTraiCayGiaTotAdapter(BaseSourceAdapter):
    """Normalize fruit gift trays & baskets from https://gioquatraicaygiatot.com (other_packaged / BRAND_REQUIRED)."""

    source_platform = "gioquatraicaygiatot"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        path = str(raw_record.get("path") or "").strip()
        slug = path.strip("/")
        url = str(raw_record.get("url") or f"https://gioquatraicaygiatot.com{path}").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        unit = "tray" if "khay" in name.lower() else "box"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": GIOQUATRAICAYGIATOT_SUPPLIER,
                "distributor": GIOQUATRAICAYGIATOT_SUPPLIER,
                "category_code": "other_packaged",
                "product_name": name,
                "is_packaged": True,
                "brand_status": "unbranded",
                "brand": None,
                "unit": unit,
                "net_content_value": None,
                "net_content_unit": None,
                "vat_status": None,
                "vat_rate": None,
                "origin_country": None,
                "origin_region": None,
                "source": {
                    "platform": "gioquatraicaygiatot_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"GQTCGT-{slug[:56]}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://gioquatraicaygiatot.com/{raw_cat}",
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
