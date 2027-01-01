from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified directly from https://casana.vn/lien-he/
# 0 public VAT disclosure -> price_includes_vat=None (SP-02).
CASANA_SUPPLIER: dict[str, Any] = {
    "name": "CASANA (casana.vn)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "82 Nguyễn Công Trứ, Phường Bến Thành, TP. Hồ Chí Minh",
    "phone": "+84988356239",
    "secondary_phones": [],
    "website_url": "https://casana.vn",
    "source_platform": "casana",
    "source_supplier_id": "casana-hcm",
}


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


class CasanaAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://casana.vn (HCM)."""

    source_platform = "casana"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        cats = [_clean_text(c.get("name")) for c in (raw_record.get("categories") or []) if c.get("name")]
        raw_cat = " > ".join(cats) if cats else None
        url = str(raw_record.get("permalink") or f"https://casana.vn/?p={pid}").strip()

        prices = raw_record.get("prices") or {}
        minor = int(prices.get("currency_minor_unit") or 0)
        raw_price: int | float | None = None
        ps = prices.get("price")
        if ps is not None and str(ps).strip() != "":
            try:
                d = Decimal(str(ps)) / (Decimal(10) ** minor)
                if d > 10:
                    raw_price = int(d) if d == int(d) else float(d)
            except Exception:
                raw_price = None

        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return {
            "supplier": CASANA_SUPPLIER,
            "distributor": CASANA_SUPPLIER,
            "category_code": "fresh_fruit",
            "product_name": name,
            "is_packaged": False,
            "brand_status": "unbranded",
            "brand": None,
            "unit": "pcs",
            "net_content_value": None,
            "net_content_unit": None,
            "vat_status": None,
            "vat_rate": None,
            "origin_country": None,
            "origin_region": None,
            "source": {
                "platform": "casana_hcm",
                "source_type": str(self.source_type),
                "source_sku": f"CSN-{pid}",
                "raw_category": raw_cat,
                "url": url,
                "api_endpoint": "https://casana.vn/wp-json/wc/store/v1/products",
                "price_includes_vat": None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
