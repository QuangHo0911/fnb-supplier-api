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

# Verified directly from https://rautuoi247.vn/lien-he (0 VAT disclosure -> SP-02)
RAUTUOI247_SUPPLIER: dict[str, Any] = {
    "name": "Rau Tươi 247",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "1A Nguyễn Mỹ Ca, P. Hiệp Tân, Q. Tân Phú, TP. Hồ Chí Minh",
    "phone": "+84931999365",
    "secondary_phones": [],
    "website_url": "https://rautuoi247.vn",
    "source_platform": "rautuoi247",
    "source_supplier_id": "rautuoi247-hcm",
}


def _clean_text(raw: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")).strip()


def _classify_category(name: str, product_type: str | None) -> tuple[str, bool | None]:
    low = name.lower()
    pt = (product_type or "").lower()
    # Fresh offal & raw pork paste mislabeled under Sapo's "Thịt Heo-Chế biến"
    if re.search(r"\b(?:lá\s+mía\s+tươi|mọc\s+giò\s+sống)\b", low):
        return "fresh_meat", False
    if "chế biến" in pt or re.search(r"chả\s+lụa|giò\s+bắc|lạp\s+xưởng|xúc\s+xích", low):
        return "processed_meat", None
    if "thịt heo" in pt or re.search(r"\b(?:thịt|ba\s+rọi|giò\s+heo|dựng\s+heo|tim\s+heo|bao\s+tử|da\s+heo|lá\s+mía|sườn)\b", low):
        return "fresh_meat", False
    if "gia vị" in pt and "rau" in pt:
        return "fresh_herb", False
    if re.search(r"\bnấm\s+", low):
        return "fresh_mushroom", False
    if re.search(r"\b(?:táo|nho|cam|bưởi|dưa\s+hấu|xoài|ổi|chuối|dâu|chanh\s+dây|bơ)\b", low):
        return "fresh_fruit", False
    return "fresh_vegetable", False


def _parse_single_weight(text: str) -> tuple[str, str | None, str | None] | None:
    low = text.lower()
    # Approximate (~, khoảng) or range weights -> do NOT fabricate exact net_content or per-kg unit
    if (
        re.search(r"\d+\s*-\s*\d+\s*(?:g|gr|gram|kg)\b", low)
        or re.search(r"(?:~|khoảng)\s*\d+(?:[.,]\d+)?\s*(?:g|gr|gram|kg)\b", low)
    ):
        return "pcs", None, None
    m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", low)
    if m_kg:
        return "kg", m_kg.group(1).replace(",", "."), "kg"
    m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", low)
    if m_g:
        unit = "bag" if "túi" in low else ("box" if "hộp" in low else ("bunch" if "bó" in low else "pack"))
        return unit, m_g.group(1).replace(",", "."), "g"
    return None


def _parse_unit_and_content(base_name: str, vtitle: str = "") -> tuple[str, str | None, str | None]:
    vt = vtitle.strip()
    if vt and vt.lower() != "default title":
        parsed = _parse_single_weight(vt)
        if parsed is not None:
            return parsed
    parsed = _parse_single_weight(base_name)
    if parsed is not None:
        return parsed
    low = base_name.lower()
    if re.search(r"\bbó\b", low):
        return "bunch", None, None
    if re.search(r"\bcombo\b", low):
        return "set", None, None
    return "pcs", None, None


class RauTuoi247Adapter(BaseSourceAdapter):
    """Normalize Sapo /products.json records from https://rautuoi247.vn (HCM)."""

    source_platform = "rautuoi247"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payloads_for_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        base_name = _clean_text(raw_record.get("name"))
        ptype = _clean_text(raw_record.get("product_type")) or None
        url_path = str(raw_record.get("url") or f"/{raw_record.get('alias') or pid}").strip()
        if not url_path.startswith("http"):
            url = f"https://rautuoi247.vn{url_path if url_path.startswith('/') else '/' + url_path}"
        else:
            url = url_path

        variants = raw_record.get("variants") or []
        if not variants:
            return []

        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        out: list[dict[str, Any]] = []
        for v in variants:
            vid = str(v["id"])
            vtitle = _clean_text(v.get("title"))
            name = base_name if not vtitle or vtitle.lower() == "default title" else f"{base_name} - {vtitle}"
            category_code, is_packaged = _classify_category(name, ptype)
            unit, nc_val, nc_unit = _parse_unit_and_content(base_name, vtitle)

            raw_price: int | float | None = None
            pv = v.get("price")
            if pv is not None:
                try:
                    d = Decimal(str(pv))
                    if d > 0:
                        raw_price = int(d) if d == int(d) else float(d)
                except Exception:
                    raw_price = None

            sku = _clean_text(v.get("sku")) or f"RT247-{vid}"
            # vendor is "Chợ Đầu Mối" or None -> NEVER set as brand (SP-01)
            out.append(
                {
                    "supplier": RAUTUOI247_SUPPLIER,
                    "distributor": RAUTUOI247_SUPPLIER,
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
                        "platform": "rautuoi247_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": sku,
                        "raw_category": ptype,
                        "url": url,
                        "api_endpoint": "https://rautuoi247.vn/products.json",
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
