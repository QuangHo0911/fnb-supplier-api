from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified on https://thefarmhouse.vn/, /pages/lien-he, and /pages/co-hoi-viec-lam:
# - CÔNG TY CỔ PHẦN THƯƠNG MẠI DỊCH VỤ THE FARM HOUSE (MST: 0314269851, 07/03/2017)
# - Address: 76 Đường số 7, Khu phố 5, Phường Bình Trưng, TP. Hồ Chí Minh
# - Phone: +84907635105, secondary: +84908913485 | VAT not published -> None (SP-02).
THEFARMHOUSE_SUPPLIER: dict[str, Any] = {
    "name": "The Farm House (CTCP TM DV THE FARM HOUSE)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "76 Đường số 7, Khu phố 5, Phường Bình Trưng, TP. Hồ Chí Minh",
    "phone": "+84907635105",
    "secondary_phones": ["+84908913485"],
    "website_url": "https://thefarmhouse.vn",
    "source_platform": "thefarmhouse",
    "source_supplier_id": "thefarmhouse-hcm",
}


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _extract_origin(name: str, body_html: str | None = None) -> str | None:
    low = name.lower()
    if any(k in low for k in ("daklak", "đắk lắk", "đăk lăk", "đà lạt", "việt nam")):
        return "VN"
    if body_html:
        body = _clean_text(body_html)
        m = re.search(r"(?:nguồn\s*gốc|xuất\s*xứ(?:\s*/\s*origin)?|origin)\s*[:：]\s*([^|;\n]{2,100})", body, re.I)
        if m:
            val = m.group(1).lower()
            if any(k in val for k in ("đắk lắk", "đăk lăk", "daklak", "đà lạt", "việt nam", "vietnam")):
                return "VN"
    return None


def _classify_category(name: str, ptype: str) -> tuple[str, bool]:
    low = name.lower()
    if "sữa ong chúa" in low:
        return "other_packaged", True
    if "mật ong" in low:
        return "sugar_sweetener", True
    # All 44 items under "Hoa Lá Trang Trí" are edible microgreens / culinary garnish herbs & edible flowers!
    return "fresh_herb", False


def _parse_unit_and_content(name: str, *, is_packaged: bool) -> tuple[str, str | None, str | None]:
    nm = _clean_text(name).lower()
    m_l = re.search(r"\b(\d+(?:[.,]\d+)?)\s*(?:lít|l)\b", nm)
    if m_l:
        return ("bottle" if "mật ong" in nm else "pack"), m_l.group(1).replace(",", "."), "l"
    m_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\b", nm)
    if m_ml:
        return ("bottle" if "mật ong" in nm else "pack"), m_ml.group(1).replace(",", "."), "ml"
    m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", nm)
    if m_g:
        u = "jar" if "sữa ong chúa" in nm else "pack"
        return u, m_g.group(1).replace(",", "."), "g"
    return ("jar" if is_packaged else "pack"), None, None


class TheFarmHouseAdapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records from https://thefarmhouse.vn (HCM)."""

    source_platform = "thefarmhouse"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("title") or raw_record.get("name"))
        ptype = _clean_text(raw_record.get("product_type"))
        handle = str(raw_record.get("handle") or "").strip("/")
        url = f"https://thefarmhouse.vn/products/{handle}" if handle else f"https://thefarmhouse.vn/?p={pid}"

        category_code, is_packaged = _classify_category(parent_name, ptype)
        brand_status = "branded" if is_packaged else "unbranded"
        brand = "The Farm House" if is_packaged else None
        origin_country = _extract_origin(parent_name, raw_record.get("body_html"))
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        variants = raw_record.get("variants") or [{"id": pid, "title": "Default Title", "price": 0}]

        out: list[dict[str, Any]] = []
        for v in variants:
            vid = str(v["id"])
            vt = _clean_text(v.get("title"))
            vname = f"{parent_name} - {vt}" if vt and vt.lower() != "default title" and vt.lower() not in parent_name.lower() else parent_name
            raw_price: int | float | None = None
            ps = v.get("price")
            if ps is not None and str(ps).strip() != "":
                try:
                    d = Decimal(str(ps))
                    if d > 10:
                        raw_price = int(d) if d == int(d) else float(d)
                except (InvalidOperation, ValueError):
                    raw_price = None
            unit, nc_val, nc_unit = _parse_unit_and_content(vname, is_packaged=is_packaged)
            out.append(
                {
                    "supplier": THEFARMHOUSE_SUPPLIER,
                    "distributor": THEFARMHOUSE_SUPPLIER,
                    "category_code": category_code,
                    "product_name": vname,
                    "is_packaged": is_packaged,
                    "brand_status": brand_status,
                    "brand": brand,
                    "unit": unit,
                    "net_content_value": nc_val,
                    "net_content_unit": nc_unit,
                    "vat_status": None,
                    "vat_rate": None,
                    "origin_country": origin_country,
                    "origin_region": None,
                    "source": {
                        "platform": "thefarmhouse_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"TFH-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://thefarmhouse.vn/collections/all/products.json",
                        "price_includes_vat": None,
                        "raw_price": raw_price,
                        "fetched_at": fetched_iso,
                        "http_status": 200,
                    },
                }
            )
        return out

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        return self.expand_product(raw_record)[0]

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
