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

# Verified directly from https://nambonmua.com/pages/thong-tin-chu-so-huu-website & /pages/thong-tin-lien-he.
# MST 8866174603-001 NOT stored in phone. 0 public VAT disclosure -> price_includes_vat=None (SP-02).
NAMBONMUA_SUPPLIER: dict[str, Any] = {
    "name": "Làng Nấm Bốn Mùa (nambonmua.com)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "116 Thới An 10, Phường Thới An, Quận 12, TP. Hồ Chí Minh",
    "phone": "+84832358359",
    "secondary_phones": ["+84945671688"],
    "website_url": "https://nambonmua.com",
    "source_platform": "nambonmua",
    "source_supplier_id": "nambonmua-hcm",
}


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_nambonmua_non_fnb(name: str, product_type: str | None) -> bool:
    pt = (product_type or "").lower()
    low = name.lower()
    if "phôi nấm" in pt or "phôi nấm" in low or "meo giống" in low:
        return True
    return False


def _classify_category(name: str, product_type: str | None) -> tuple[str, bool | None]:
    low = name.lower()
    pt = (product_type or "").lower()
    if "nấm khô" in pt or "trà nấm" in pt or any(k in low for k in ("sấy", "khô", "thăng hoa", "đông trùng hạ thảo", "linh chi", "mộc nhĩ", "mèo đen", "nấm tuyết", "đông cô")):
        return "other_packaged", True
    if "nấm tươi" in pt or "nấm lẩu" in pt or "tươi" in low or "nấm rơm" in low or "nấm hương" in low or "nấm mối" in low or "nấm chân dài" in low or "nấm hầu thủ" in low:
        return "fresh_mushroom", False
    return "fresh_mushroom", False


def _parse_single_weight(text: str) -> tuple[str, str | None, str | None] | None:
    low = text.lower().strip()
    # Ignore physical box dimensions like "15x25 cm" or "18.5x9.5x9.5 cm"
    if re.search(r"\d+(?:[.,]\d+)?\s*x\s*\d+(?:[.,]\d+)?\s*cm\b", low):
        return None
    if re.search(r"\d+-\d+-\d+\s*(?:g|gr|gram)\b", low):
        return None
    if low == "kg":
        return "kg", "1", "kg"
    m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", low)
    if m_kg:
        val_s = m_kg.group(1).replace(",", ".")
        unit = "kg" if Decimal(val_s) == Decimal("1") else "pack"
        return unit, val_s, "kg"
    m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", low)
    if m_g:
        unit = "bag" if "túi" in low else ("box" if "hộp" in low else "pack")
        return unit, m_g.group(1).replace(",", "."), "g"
    return None


def _parse_unit_and_content(base_name: str, vtitle: str = "") -> tuple[str, str | None, str | None]:
    vt = vtitle.strip()
    if vt and vt.lower() != "default title":
        p = _parse_single_weight(vt)
        if p is not None:
            return p
    p = _parse_single_weight(base_name)
    if p is not None:
        return p
    return "pcs", None, None


class NamBonMuaAdapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records from https://nambonmua.com (HCM)."""

    source_platform = "nambonmua"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payloads_for_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        base_name = _clean_text(raw_record.get("title"))
        ptype = _clean_text(raw_record.get("product_type")) or None
        vendor = _clean_text(raw_record.get("vendor")) or ""
        handle = str(raw_record.get("handle") or pid).strip()
        url = f"https://nambonmua.com/products/{handle}"

        variants = raw_record.get("variants") or []
        if not variants:
            return []

        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        out: list[dict[str, Any]] = []
        for v in variants:
            vid = str(v["id"])
            vtitle = _clean_text(v.get("title"))
            vlabel = re.sub(r"^Default Title\s*/?\s*", "", vtitle, flags=re.I).strip()
            name = base_name if not vlabel else f"{base_name} - {vlabel}"
            category_code, is_packaged = _classify_category(name, ptype)
            unit, nc_val, nc_unit = _parse_unit_and_content(base_name, vlabel)

            raw_price: int | float | None = None
            pv = v.get("price")
            if pv is not None:
                try:
                    d = Decimal(str(pv))
                    if d > 10:
                        raw_price = int(d) if d == int(d) else float(d)
                except Exception:
                    raw_price = None

            brand: str | None = None
            brand_status = "unbranded"
            if is_packaged is True and "làng nấm bốn mùa" in vendor.lower():
                brand, brand_status = "Làng Nấm Bốn Mùa", "branded"

            sku = f"NBM-{vid}"
            out.append(
                {
                    "supplier": NAMBONMUA_SUPPLIER,
                    "distributor": NAMBONMUA_SUPPLIER,
                    "category_code": category_code,
                    "product_name": name,
                    "is_packaged": is_packaged,
                    "brand_status": brand_status,
                    "brand": brand,
                    "unit": unit,
                    "net_content_value": nc_val,
                    "net_content_unit": nc_unit,
                    "vat_status": None,
                    "vat_rate": None,
                    "origin_country": None,
                    "origin_region": None,
                    "source": {
                        "platform": "nambonmua_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": sku,
                        "raw_category": ptype,
                        "url": url,
                        "api_endpoint": "https://nambonmua.com/collections/all/products.json",
                        "price_includes_vat": None,
                        "raw_price": raw_price,
                        "fetched_at": fetched_iso,
                        "http_status": 200,
                    },
                }
            )
        return out

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        return self.to_raw_payloads_for_product(raw_record)[0]

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
