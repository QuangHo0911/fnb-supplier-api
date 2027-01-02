from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://thucphamnhanh.com/ (Checker 3 Browser, host-verified):
# - CÔNG TY TNHH THỰC PHẨM NHANH (MST: 0311941289)
# - Office: 204/16/5 Quốc Lộ 13, P.26, Q. Bình Thạnh, TP.HCM
# - Primary: +84901805550 | Secondary: +842836021133, +84898115589
# - /checkout/ displays: "Đã bao gồm VAT (nếu có)" -> source_price_includes_vat=True (SP-02).
THUCPHAMNHANH_SUPPLIER: dict[str, Any] = {
    "name": "Thực Phẩm Nhanh (CÔNG TY TNHH THỰC PHẨM NHANH)",
    "supplier_role": "wholesaler",
    "city_code": "HCM",
    "address": "204/16/5 Quốc Lộ 13, Phường 26, Quận Bình Thạnh, TP. Hồ Chí Minh",
    "phone": "+84901805550",
    "secondary_phones": ["+842836021133", "+84898115589"],
    "website_url": "https://thucphamnhanh.com",
    "source_platform": "thucphamnhanh",
    "source_supplier_id": "thucphamnhanh-hcm",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("đà lạt", "việt nam", "lâm đồng", "miền tây", "bến tre", "tiền giang", "hòa lộc", "lai vung", "bắc giang", "ninh thuận")),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
    ("NZ", ("new zealand",)),
    ("KR", ("hàn quốc",)),
    ("JP", ("nhật bản",)),
    ("TH", ("thái lan",)),
    ("TW", ("đài loan",)),
    ("CN", ("trung quốc",)),
    ("FR", ("pháp",)),
)
_FALSE_ORIGIN_PHRASES = (
    "giống nhật", "giống mỹ", "giống thái", "giống đài loan", "ổi đài loan",
    "bắp mỹ", "đậu hà lan", "mít thái", "nam mỹ", "khoai lang nhật", "bí nhật", "xà lách búp mỹ",
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _extract_origin(name: str) -> str | None:
    cleaned = _clean_text(name).lower()
    for p in _FALSE_ORIGIN_PHRASES:
        cleaned = cleaned.replace(p, " ")
    hits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", cleaned) for k in kws)}
    return next(iter(hits)) if len(hits) == 1 else None


def _classify(name: str, raw_cat: str) -> tuple[str, bool]:
    nm = _clean_text(name).lower()
    if "cải dưa tươi" in nm:
        return "fresh_vegetable", False
    if re.search(r"\b(?:đông\s+lạnh|cấp\s+đông)\b", nm):
        return "frozen_produce", True
    if re.search(r"\b(?:cải\s+chua|xá\s+bấu|đồ\s+chua|dưa\s+mắm|măng\s+chua|muối\s+chua|dưa\s+muối|ngâm\s+chua)\b", nm):
        return "pickled_preserved", True
    if re.search(r"\blon\b|\bđóng\s+hộp\b", nm):
        return "canned_veg_fruit", True
    if re.search(r"\bnước\s+dừa\b", nm):
        return "beverage_rtd", True
    if re.search(r"\b(?:hạt\s+d[ổỗ]i|mắc\s+khén)\b", nm):
        return "spice_dry", True
    if re.search(r"\b(?:đậu\s+đen|đậu\s+đỏ|đậu\s+trắng|đậu\s+ngự|đậu\s+xanh\s+(?:cà|hột|không\s+vỏ)|đậu\s+nành|đậu\s+phộng|hạt\s+mè|mè\s+đen|mè\s+trắng|sấy|khô)\b", nm):
        return "dried_legume_nut", True
    if re.search(r"\b(?:me\s+vắt|combo|hoa\s+kim\s+châm)\b", nm):
        return "other_packaged", True
    if raw_cat == "nam" or re.search(r"\bnấm\b", nm):
        return "fresh_mushroom", False
    if re.search(r"\b(?:lá\s+dứa|lá\s+quế|hương\s+thảo|xạ\s+hương|thyme|basil|rosemary|lá\s+giang|lá\s+é|lá\s+mơ|lá\s+mắc\s+mật|rau\s+răm|húng\s+|ngò\s+|thì\s+là|tía\s+tô|kinh\s+giới|hành\s+lá|lá\s+lốt|hẹ|diếp\s+cá|sả\s+|xả\s+|lá\s+chanh)\b", nm):
        return "fresh_herb", False
    if "cù hủ dừa" in nm:
        return "fresh_vegetable", False
    if raw_cat == "trai-cay" or re.search(r"\b(?:cam|quýt|bưởi|chanh|tắc|chuối|xoài|ổi|táo|nho|lê|mận|đào|cherry|dưa\s+hấu|dưa\s+lưới|dưa\s+hoàng\s+kim|hồng\s+giòn|khế|sơ\s+ri|sấu\s+xanh|thanh\s+long|chôm\s+chôm|măng\s+cụt|nhãn|vải|sầu\s+riêng|bơ|mít|đu\s+đủ|dứa|thơm|kiwi|dâu\s+tây|lựu|cóc|mãng\s+cầu|vú\s+sữa|sapoche|hồng\s+xiêm|dừa)\b", nm):
        if re.search(r"\b(?:cà\s+chua|bầu|bí|mướp|dưa\s+leo|cải|rau|khoai|ớt|hành|tỏi|gừng|bắp)\b", nm):
            return "fresh_vegetable", False
        return "fresh_fruit", False
    return "fresh_vegetable", False


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    if re.search(r"\b(?:khay|vỉ)\b", low):
        unit = "tray"
    elif re.search(r"\bhộp\b", low):
        unit = "box"
    elif re.search(r"\blon\b", low):
        unit = "can"
    elif re.search(r"\bbó\b(?!\s+xôi)", low):
        unit = "bunch"
    elif re.search(r"\blít\b", low):
        unit = "l"
    else:
        unit = "pack"
    m = re.search(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gram|gr|g|lít|ml|l)(?!\w)", low)
    if m:
        val_s = m.group(1).replace(",", ".")
        ru = m.group(2)
        nu = "g" if ru in ("gram", "gr", "g") else ("l" if ru in ("lít", "l") else ru)
        if unit == "pack" and nu == "kg" and float(val_s) == 1.0:
            unit = "kg"
        return unit, val_s, nu
    if re.search(r"/\s*kg\b|\bquả/kg\b|\btrái/kg\b", low):
        return "kg", "1", "kg"
    return unit, None, None


class ThucPhamNhanhAdapter(BaseSourceAdapter):
    """Normalize Flatsome WooCommerce HTML records from https://thucphamnhanh.com (HCM)."""

    source_platform = "thucphamnhanh"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = True

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        url = str(raw_record.get("url") or "https://thucphamnhanh.com/rau-cu-qua/").strip()
        slug = url.rstrip("/").split("/")[-1]
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        category_code, is_packaged = _classify(name, raw_cat)
        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": THUCPHAMNHANH_SUPPLIER,
                "distributor": THUCPHAMNHANH_SUPPLIER,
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
                "origin_country": _extract_origin(name),
                "origin_region": None,
                "source": {
                    "platform": "thucphamnhanh_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"TPN-{slug[:60]}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://thucphamnhanh.com/{raw_cat}/",
                    "price_includes_vat": True,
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
