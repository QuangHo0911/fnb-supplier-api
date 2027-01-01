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

# Verified directly from https://vuatraicaynhapkhau.com/lien-he/ (MST 0319770571 NOT stored in phone!)
# Product pages explicitly print "(chưa VAT)" (19/19); live /gio-hang/ & /thanh-toan/ add 8% VAT (72k on 900k = 972k).
VUATRAICAYNHAPKHAU_SUPPLIER: dict[str, Any] = {
    "name": "CÔNG TY TNHH GIANG PHƯƠNG NHI GROUP (vuatraicaynhapkhau.com)",
    "supplier_role": "wholesaler",
    "city_code": "HCM",
    "address": "1/31A Nguyễn Thị Sóc, Ấp Hưng Lân, Xã Bà Điểm, Huyện Hóc Môn, TP. Hồ Chí Minh",
    "phone": "+84962494936",
    "secondary_phones": [],
    "website_url": "https://vuatraicaynhapkhau.com",
    "source_platform": "vuatraicaynhapkhau",
    "source_supplier_id": "vuatraicaynhapkhau-hcm",
}


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _parse_carton_weight(text: str) -> tuple[str, str | None, str | None]:
    m = re.search(r"(?:đóng\s+thùng(?:\s+nguyên\s+đai)?|/\s*thùng|quy\s*cách\s*:\s*thùng)\s*(\d+(?:[.,]\d+)?)\s*kg\b", text, re.I)
    if m:
        return "carton", m.group(1).replace(",", "."), "kg"
    return "pcs", None, None


class VuaTraiCayNhapKhauAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://vuatraicaynhapkhau.com (Chợ đầu mối Hóc Môn, HCM)."""

    source_platform = "vuatraicaynhapkhau"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        cats = [_clean_text(c.get("name")) for c in (raw_record.get("categories") or []) if c.get("name")]
        raw_cat = " > ".join(cats) if cats else None
        url = str(raw_record.get("permalink") or f"https://vuatraicaynhapkhau.com/?p={pid}").strip()
        short_desc = _clean_text(raw_record.get("short_description"))
        html_text = _clean_text(raw_record.get("_html_text"))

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

        unit, nc_val, nc_unit = _parse_carton_weight(short_desc)
        if unit == "pcs" and html_text:
            unit, nc_val, nc_unit = _parse_carton_weight(html_text)

        # "(chưa VAT)" is verified across 19/19 product pages; checkout adds 8% VAT automatically.
        is_excl_vat = False if ("chưa vat" in html_text.lower() or not html_text) else False
        vat_status = "taxable" if raw_price is not None else None
        vat_rate = 8 if raw_price is not None else None
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return {
            "supplier": VUATRAICAYNHAPKHAU_SUPPLIER,
            "distributor": VUATRAICAYNHAPKHAU_SUPPLIER,
            "category_code": "fresh_fruit",
            "product_name": name,
            "is_packaged": False,
            "brand_status": "unbranded",
            "brand": None,
            "unit": unit,
            "net_content_value": nc_val,
            "net_content_unit": nc_unit,
            "vat_status": vat_status,
            "vat_rate": vat_rate,
            "origin_country": None,
            "origin_region": None,
            "source": {
                "platform": "vuatraicaynhapkhau_hcm",
                "source_type": str(self.source_type),
                "source_sku": f"VTN-{pid}",
                "raw_category": raw_cat,
                "url": url,
                "api_endpoint": "https://vuatraicaynhapkhau.com/wp-json/wc/store/v1/products",
                "price_includes_vat": is_excl_vat if raw_price is not None else None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
