from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on http://traicay4u.vn/ (Checker 3 Browser, host-verified):
# - Trade name: Trái cây 4U (no MST/legal entity published)
# - Address: 20 Trần Cao Vân, Quận 1, TP. Hồ Chí Minh
# - Hotline: 0977 881 107 -> +84977881107
# - VAT inclusion not stated -> None (SP-02).
TRAICAY4U_SUPPLIER: dict[str, Any] = {
    "name": "Trái Cây 4U (traicay4u.vn)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "20 Trần Cao Vân, Quận 1, TP. Hồ Chí Minh",
    "phone": "+84977881107",
    "website_url": "http://traicay4u.vn",
    "source_platform": "traicay4u",
    "source_supplier_id": "traicay4u-hcm",
}


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


class TraiCay4UAdapter(BaseSourceAdapter):
    """Normalize cut fruit, juices & smoothies from http://traicay4u.vn (HCM)."""

    source_platform = "traicay4u"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        slug = str(raw_record["slug"]).strip()
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        url = str(raw_record.get("url") or f"http://traicay4u.vn/shop/{slug}/").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        if raw_cat in ("nuoc-ep-trai-cay", "sinh-to"):
            category_code, is_packaged = "beverage_rtd", True
        elif raw_cat == "trai-cay-dam":
            category_code, is_packaged = "other_packaged", True
        else:
            category_code, is_packaged = "fresh_fruit", False
        low = name.lower()
        unit = "bottle" if "chai" in low else "pack"
        nc_val = nc_unit = None
        m = re.search(r"(?<![\d.\-–])(\d+(?:[.,]\d+)?)\s*(kg|gram|gr|g|ml)(?!\w)", low)
        if m:
            nc_val = m.group(1).replace(",", ".")
            nc_unit = "g" if m.group(2) in ("gram", "gr", "g") else m.group(2)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": TRAICAY4U_SUPPLIER,
                "distributor": TRAICAY4U_SUPPLIER,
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
                "origin_country": None,
                "origin_region": None,
                "source": {
                    "platform": "traicay4u_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"TC4U-{slug[:58]}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"http://traicay4u.vn/danh-muc/{raw_cat}/",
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
