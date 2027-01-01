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

# Verified directly from https://traicaydonglanh.com/lien-he/ (MST 5901204022 NOT stored in phone!)
# HCM distribution warehouse: F16 đường C3, Phường Đông Hưng Thuận, TP. HCM
# 0 public VAT disclosure -> price_includes_vat=None (SP-02).
TRAICAYDONGLANH_SUPPLIER: dict[str, Any] = {
    "name": "Công ty TNHH SX-TM-DV Thực Phẩm Lộc Phát (traicaydonglanh.com)",
    "supplier_role": "wholesaler",
    "city_code": "HCM",
    "address": "F16 đường C3, Phường Đông Hưng Thuận, TP. Hồ Chí Minh",
    "phone": "+84868922968",
    "secondary_phones": ["+84867907868", "+84383798631", "+84868923968"],
    "website_url": "https://traicaydonglanh.com",
    "source_platform": "traicaydonglanh",
    "source_supplier_id": "traicaydonglanh-hcm",
}


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = name.lower()
    m_multi = re.search(r"(\d+)\s*(?:gói|túi|hộp)\s*[x×]\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g)\b", low)
    if m_multi:
        cnt = int(m_multi.group(1))
        qty = Decimal(m_multi.group(2).replace(",", "."))
        u = "g" if m_multi.group(3) in ("gr", "gram", "g") else "kg"
        tot = cnt * qty
        return "pack", str(int(tot)) if tot == int(tot) else str(tot.normalize()), u
    m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", low)
    if m_kg:
        val_s = m_kg.group(1).replace(",", ".")
        unit = "kg" if Decimal(val_s) == Decimal("1") else "bag"
        return unit, val_s, "kg"
    m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", low)
    if m_g:
        unit = "bag" if "túi" in low else "pack"
        return unit, m_g.group(1).replace(",", "."), "g"
    return "pcs", None, None


class TraiCayDongLanhAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://traicaydonglanh.com (HCM warehouse)."""

    source_platform = "traicaydonglanh"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        cats = [_clean_text(c.get("name")) for c in (raw_record.get("categories") or []) if c.get("name")]
        raw_cat = " > ".join(cats) if cats else None
        url = str(raw_record.get("permalink") or f"https://traicaydonglanh.com/?p={pid}").strip()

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

        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        desc_text = _clean_text(str(raw_record.get("short_description") or "") + " " + str(raw_record.get("description") or ""))
        origin_iso = "VN" if ("việt nam" in desc_text.lower() or "đà lạt" in name.lower()) else None
        origin_region = "Đà Lạt" if "đà lạt" in name.lower() else None
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        # Verified by Checker 3 bag sticker ("TRÁI CÂY ĐÔNG LẠNH LỘC PHÁT" / "LP LOC PHAT")
        # and Checker 1 product descriptions (8-22 mentions per SKU).
        return {
            "supplier": TRAICAYDONGLANH_SUPPLIER,
            "distributor": TRAICAYDONGLANH_SUPPLIER,
            "category_code": "frozen_produce",
            "product_name": name,
            "is_packaged": True,
            "brand_status": "branded",
            "brand": "Lộc Phát",
            "unit": unit,
            "net_content_value": nc_val,
            "net_content_unit": nc_unit,
            "vat_status": None,
            "vat_rate": None,
            "origin_country": origin_iso,
            "origin_region": origin_region,
            "source": {
                "platform": "traicaydonglanh_hcm",
                "source_type": str(self.source_type),
                "source_sku": f"TCDL-{pid}",
                "raw_category": raw_cat,
                "url": url,
                "api_endpoint": "https://traicaydonglanh.com/wp-json/wc/store/v1/products",
                "price_includes_vat": None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
