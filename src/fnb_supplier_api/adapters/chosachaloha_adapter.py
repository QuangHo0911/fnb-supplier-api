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

# Verified directly from https://chosachaloha.vn/lien-he/
# 0 public VAT disclosure -> price_includes_vat=None (SP-02).
ALOHA_SUPPLIER: dict[str, Any] = {
    "name": "Chợ sạch Aloha (chosachaloha.vn)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "CC Lê Thành, 35 Đường Số 4 nối dài, Phường An Lạc, Quận Bình Tân, TP. Hồ Chí Minh",
    "phone": "+84937080704",
    "secondary_phones": [],
    "website_url": "https://chosachaloha.vn",
    "source_platform": "chosachaloha",
    "source_supplier_id": "chosachaloha-hcm",
}


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_chosachaloha_non_fnb(name: str) -> bool:
    return "nhang quế" in name.lower() or "nhang " in name.lower()


def _classify_category(name: str, cats: list[str]) -> tuple[str, bool | None]:
    low = name.lower()
    cl = " ".join(cats).lower()
    if "nước ép" in cl or "đồ uống" in cl or "nước ép" in low:
        return "beverage_rtd", True
    if "nước tương" in low:
        return "sauce_condiment", True
    if "dầu " in low and "gia vị" in cl:
        return "cooking_oil", True
    if "gia vị" in cl:
        return "spice_dry", True
    if "giò sống" in low:
        return "processed_meat", True
    if "nếp cái hoa vàng" in low:
        return "rice_grain", True
    if any(k in low for k in ("bún gạo khô", "nui ngũ sắc", "phở khô", "mì lứt")):
        return "noodle_pasta", True
    if "măng chua" in low:
        return "pickled_preserved", True
    if any(k in low for k in ("đậu đỏ", "đậu phộng", "đậu xanh nguyên hạt", "đậu đen xanh lòng")):
        return "dried_legume_nut", True
    if "chè bưởi" in low or "bánh mứt" in cl or "ăn vặt" in cl or "thực phẩm chế biến" in cl or "món mặn" in cl or "món chay" in cl or "combo cơm" in cl or "combo ăn sáng" in cl or "món đặc sản" in cl:
        return "other_packaged", True
    if "hải sản cấp đông" in cl or "cấp đông" in low:
        return "frozen_seafood_bulk", False
    if "hải sản khô" in cl or "một nắng" in cl:
        return "processed_seafood", True
    if "hải sản tươi" in cl or "cá sông" in cl:
        return "fresh_seafood", False
    if "thịt bò" in cl or "thịt heo" in cl:
        return "fresh_meat", False
    if "gia cầm" in cl:
        return "fresh_poultry", False
    if "khoai lang" in low:
        return "fresh_vegetable", False
    if "trái cây" in cl:
        return "fresh_fruit", False
    if "rau " in cl or "củ quả" in cl or "combo canh" in cl:
        return "fresh_vegetable", False
    if any(k in low for k in ("mực", "cá ", "tôm", "cua", "ốc", "nghêu", "sò")):
        return "fresh_seafood", False
    if any(k in low for k in ("bò ", "heo ", "thịt ")):
        return "fresh_meat", False
    if any(k in low for k in ("gà ", "vịt ")):
        return "fresh_poultry", False
    return "fresh_vegetable", False


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = name.lower().strip()
    if re.search(r"[–\-]\s*kg\s*$", low):
        return "kg", "1", "kg"
    # Match trailing weight after dash/em-dash first (e.g. "Mực ống câu (2-3 con/1kg) – 500gr" -> 500g, NOT 1kg!)
    m_tail = re.search(r"[–\-]\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|ml|l)(?:\b|má\b)\s*$", low)
    if m_tail:
        val_s = m_tail.group(1).replace(",", ".")
        ru = m_tail.group(2)
        if ru == "kg":
            return ("kg" if Decimal(val_s) == Decimal("1") else "pack"), val_s, "kg"
        if ru in ("ml", "l"):
            return "bottle", val_s, ru
        return "pack", val_s, "g"
    # Skip ratios like "2-3 con/1kg"
    scrub = re.sub(r"\([^)]*/\s*\d*\s*kg[^)]*\)", " ", low)
    m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", scrub)
    if m_kg:
        val_s = m_kg.group(1).replace(",", ".")
        return ("kg" if Decimal(val_s) == Decimal("1") else "pack"), val_s, "kg"
    m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)(?:\b|má\b)", scrub)
    if m_g:
        return "pack", m_g.group(1).replace(",", "."), "g"
    return "pcs", None, None


class ChoSachAlohaAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://chosachaloha.vn (HCM)."""

    source_platform = "chosachaloha"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        cats = [_clean_text(c.get("name")) for c in (raw_record.get("categories") or []) if c.get("name")]
        raw_cat = " > ".join(cats) if cats else None
        url = str(raw_record.get("permalink") or f"https://chosachaloha.vn/?p={pid}").strip()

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

        category_code, is_packaged = _classify_category(name, cats)
        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        brand: str | None = None
        brand_status = "unbranded"
        if is_packaged is True and "tâm hiền" in name.lower():
            brand, brand_status = "Tâm Hiền", "branded"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return {
            "supplier": ALOHA_SUPPLIER,
            "distributor": ALOHA_SUPPLIER,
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
                "platform": "chosachaloha_hcm",
                "source_type": str(self.source_type),
                "source_sku": f"ALH-{pid}",
                "raw_category": raw_cat,
                "url": url,
                "api_endpoint": "https://chosachaloha.vn/wp-json/wc/store/v1/products",
                "price_includes_vat": None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
