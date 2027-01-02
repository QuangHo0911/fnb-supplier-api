from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://giotraicaynhapkhau.vn/ (Checker 3 Browser, host-verified):
# - CÔNG TY TNHH ĐẦU TƯ QUỐC TẾ CITI FRUIT (MST: 0316276036)
# - Office: 25/21 Đường Số 22, P. Long Bình, TP.HCM (Stores: Bình Thạnh, Q.3, Gò Vấp)
# - Primary: 0938045276 | Secondary: 0909922375, 0909179375
# - Product pages state "Có xuất VAT" (VAT inclusion not stated) -> None (SP-02).
GIOTRAICAYNHAPKHAU_SUPPLIER: dict[str, Any] = {
    "name": "Citi Fruit (Công ty TNHH Đầu tư Quốc tế Citi Fruit)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "25/21 Đường Số 22, Phường Long Bình, TP. Hồ Chí Minh",
    "phone": "+84938045276",
    "secondary_phones": ["+84909922375", "+84909179375"],
    "website_url": "https://giotraicaynhapkhau.vn",
    "source_platform": "giotraicaynhapkhau",
    "source_supplier_id": "giotraicaynhapkhau-hcm",
}


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


class GioTraiCayNhapKhauAdapter(BaseSourceAdapter):
    """Normalize fruit gift baskets/boxes from https://giotraicaynhapkhau.vn (other_packaged / BRAND_REQUIRED)."""

    source_platform = "giotraicaynhapkhau"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        slug = str(raw_record["slug"]).strip()
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        url = str(raw_record.get("url") or f"https://giotraicaynhapkhau.vn/products/{slug}").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": GIOTRAICAYNHAPKHAU_SUPPLIER,
                "distributor": GIOTRAICAYNHAPKHAU_SUPPLIER,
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
                    "platform": "giotraicaynhapkhau_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"CITI-{slug[:58]}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://giotraicaynhapkhau.vn/collections/{raw_cat}",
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
