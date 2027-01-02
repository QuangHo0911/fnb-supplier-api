from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://cooponline.vn/ (Checker 3 Browser, host-verified):
# - LIÊN HIỆP HỢP TÁC XÃ THƯƠNG MẠI TP. HỒ CHÍ MINH (CN ĐKHTX: 0301175691)
# - HQ: 199-205 Nguyễn Thái Học, Phường Bến Thành, TP. Hồ Chí Minh
# - Hotline: 1900555568
# - VAT inclusion/exclusion not stated on product/category pages -> None (SP-02).
COOPONLINE_SUPPLIER: dict[str, Any] = {
    "name": "Co.op Online (Liên Hiệp HTX TM TP.HCM - Saigon Co.op)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "199-205 Nguyễn Thái Học, Phường Bến Thành, TP. Hồ Chí Minh",
    "phone": "1900555568",
    "website_url": "https://cooponline.vn",
    "source_platform": "cooponline",
    "source_supplier_id": "cooponline-hcm",
}

_UNIT_MAP: dict[str, str] = {
    "kg": "kg", "g": "pack", "gr": "pack", "gói": "pack", "túi": "pack", "bịch": "pack",
    "bó": "bunch", "hộp": "box", "giỏ": "box", "khay": "tray", "vỉ": "tray",
    "trái": "pcs", "quả": "pcs", "cây": "pcs", "củ": "pcs", "chai": "bottle", "lốc": "box",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("đà lạt", "việt nam", "lâm đồng", "miền tây", "bến tre", "tiền giang", "ninh thuận", "bình thuận", "hòa lộc", "lai vung")),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
    ("NZ", ("new zealand",)),
    ("KR", ("hàn quốc",)),
    ("JP", ("nhật bản",)),
    ("CN", ("trung quốc", "nội địa trung")),
    ("TW", ("đài loan",)),
    ("TH", ("thái lan",)),
    ("ZA", ("nam phi",)),
    ("CL", ("chile",)),
)
_FALSE_ORIGIN_PHRASES = (
    "giống nhật", "giống mỹ", "giống thái", "giống đài loan", "ổi đài loan",
    "bắp mỹ", "đậu hà lan", "mít thái", "bí nhật", "khoai lang nhật", "hắc mỹ nhân",
    "dưa hấu mỹ",
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _extract_origin(name: str) -> str | None:
    raw_low = _clean_text(name).lower()
    if "nội địa trung" in raw_low:
        return "CN"
    cleaned = raw_low
    for p in _FALSE_ORIGIN_PHRASES:
        cleaned = cleaned.replace(p, " ")
    hits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", cleaned) for k in kws)}
    return next(iter(hits)) if len(hits) == 1 else None


def _classify(name: str, raw_cat: str) -> tuple[str, bool]:
    nm = _clean_text(name).lower()
    # Rescue fresh fruit literally named "lồng mứt" (do NOT match \bmứt\b!)
    if re.search(r"\blồng\s+mứt\b", nm):
        return "fresh_fruit", False
    # Non-fresh / processed / dried / semi-dried / pickled / cooked
    if raw_cat == "gio-qua-hop-qua-trai-cay" or re.search(
        r"\b(?:giỏ\s+quà|hộp\s+quà|quà\s+tặng|combo|sấy|khô|treo\s+gió|mứt|đông\s+lạnh|muối\s+chua|ngâm\s+chua|măng\s+chua|me\s+vắt|kỷ\s+tử|bún\s+tươi|nước\s+rửa)\b",
        nm,
    ):
        if "bún tươi" in nm:
            return "noodle_pasta", True
        if "măng chua" in nm:
            return "pickled_preserved", True
        if "me vắt" in nm:
            return "sauce_condiment", True
        if "kỷ tử" in nm or "treo gió" in nm or "sấy" in nm or "khô" in nm:
            return "dried_legume_nut", True
        return "other_packaged", True
    # Explicit mushroom before herb/veg
    if re.search(r"\bnấm\b", nm):
        return "fresh_mushroom", False
    # Explicit cross-category fixes caught by C1
    if re.search(r"\b(?:ot\s+chuong|ớt\s+chuông|bắp\s+cải|cải\s+xoăn|kale|dưa\s+leo|giá\s+sống|rau\s+dền|rau\s+tần\s+ô|tần\s+ô|bắp\s+chuối|cải\s+mầm)\b", nm):
        return "fresh_vegetable", False
    if re.search(r"\bmãng\s+cầu\b", nm):
        return "fresh_fruit", False
    if re.search(r"\b(?:húng|ngò|thì\s+là|tía\s+tô|kinh\s+giới|hành\s+lá|lá\s+lốt|hẹ|diếp\s+cá|sả|xả|rau\s+răm|rau\s+thơm|húng\s+quế|húng\s+lủi|rau\s+mùi)\b", nm):
        return "fresh_herb", False
    if "trai-cay" in raw_cat and "rau-cu" not in raw_cat:
        return "fresh_fruit", False
    if re.search(r"\b(?:bưởi|cam\s+|quýt\s+|chanh\s+|táo\s+|nho\s+|lê\s+|xoài\s+|ổi\s+|chuối\s+|dưa\s+hấu|dưa\s+lưới|thanh\s+long|chôm\s+chôm|măng\s+cụt|nhãn\s+|vải\s+|sầu\s+riêng|bơ\s+|mít\s+|đu\s+đủ|dứa|thơm|kiwi|dâu\s+|lựu|mận|đào|vú\s+sữa|dừa)\b", nm):
        if re.search(r"\b(?:cà\s+chua|bầu|bí|mướp|dưa\s+leo|cải|rau|khoai|ớt|hành|tỏi|gừng|bắp|khổ\s+qua|đậu)\b", nm):
            return "fresh_vegetable", False
        return "fresh_fruit", False
    return "fresh_vegetable", False


def _parse_unit_and_content(name: str, uom: str) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    ulow = _clean_text(uom).lower()
    unit = _UNIT_MAP.get(ulow, "pack")
    m = re.search(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gram|gr|g|ml|l)(?!\w)", low)
    if m:
        val_s = m.group(1).replace(",", ".")
        ru = m.group(2)
        nu = "g" if ru in ("gram", "gr", "g") else ru
        if unit == "kg" and not ((nu == "kg" and float(val_s) == 1.0) or (nu == "g" and float(val_s) == 1000.0)):
            unit = "pack"
        return unit, val_s, nu
    if unit == "kg":
        return "kg", "1", "kg"
    return unit, None, None


class CoopOnlineAdapter(BaseSourceAdapter):
    """Normalize Next.js SSR produce items from https://cooponline.vn (Saigon Co.op HCM)."""

    source_platform = "cooponline"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        sku = str(raw_record["sku"]).strip()
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        path = str(raw_record.get("path") or "").strip()
        url = f"https://cooponline.vn{path}" if path.startswith("/") else f"https://cooponline.vn/products/{sku}"
        raw_price = raw_record.get("price")
        if raw_price is not None and float(raw_price) <= 10:
            raw_price = None
        elif raw_price is not None and float(raw_price) == int(float(raw_price)):
            raw_price = int(float(raw_price))
        category_code, is_packaged = _classify(name, raw_cat)
        # Fresh produce stays unbranded; discard placeholder strings like "Giỏ quà" / "Đang cập nhật"
        raw_brand = _clean_text(raw_record.get("brand"))
        _BAD_BRANDS = {"no brand", "nobrand", "khác", "không có", "giỏ quà", "đang cập nhật", "hộp quà", "quà tặng"}
        if is_packaged and raw_brand and raw_brand.lower() not in _BAD_BRANDS:
            brand_status, brand = "branded", raw_brand
        else:
            brand_status, brand = "unbranded", None
        unit, nc_val, nc_unit = _parse_unit_and_content(name, str(raw_record.get("uom") or ""))
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": COOPONLINE_SUPPLIER,
                "distributor": COOPONLINE_SUPPLIER,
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
                "origin_country": _extract_origin(name),
                "origin_region": None,
                "source": {
                    "platform": "cooponline_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"COOP-{sku}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://cooponline.vn/c/{raw_cat}",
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
