from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter, resolve_manufacturing_origin_iso2

# Verified from https://bactom.com/he-thong-cua-hang/ and /lien-he/
BACTOM_SUPPLIER: dict[str, Any] = {
    "name": "Bác Tôm & Farms (Nguyễn Công Trứ)",
    "supplier_role": "retailer",
    "city_code": "HAN",
    "address": "Số 6 Nguyễn Công Trứ, P. Phạm Đình Hổ, Q. Hai Bà Trưng, TP. Hà Nội",
    "phone": "+84911008006",
    "secondary_phones": ["+84907007108", "+84913227755"],
    "website_url": "https://bactom.com",
    "source_platform": "bactom",
    "source_supplier_id": "bactom-han",
}

_BRAND_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bsokfarm\b", re.I), "Sokfarm"),
    (re.compile(r"\bmục\s+đồng\b", re.I), "Mục Đồng"),
    (re.compile(r"\bnapro\b", re.I), "Napro"),
    (re.compile(r"\bpoloong\b", re.I), "Poloong"),
)

_VN_PROVINCE_RE = re.compile(
    r"(?:đà\s*lạt|lào\s*cai|bắc\s*hà|hà\s*giang|hòa\s*bình|hưng\s*yên|nghệ\s*an|nam\s*đàn|"
    r"nam\s*định|hà\s*tĩnh|phú\s*thọ|tuyên\s*quang|kinh\s*môn|măng\s*đen|năm\s*căn|"
    r"phúc\s*trạch|tây\s*bắc|y\s*tý|sông\s*đà|kiến\s*thụy|bàng\s*la|ba\s*mọi|liên\s*khê|"
    r"hàm\s*yên|thượng\s*lộc|suối\s*hai|kẻ\s*gỗ|thanh\s*lãng|việt\s*nam)",
    re.I,
)
_ORIGIN_LINE_RE = re.compile(r"(?:xuất\s*xứ|sản\s*xuất\s+tại|nhập\s+(?:khẩu\s+)?(?:trực\s+tiếp\s+)?từ)\s*[:\s]+([^\n.,;]{2,45})", re.I)


def _clean_text(raw: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")).strip()


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>|</tr>|</div>", "\n", raw, flags=re.I)
    text = re.sub(r"</?(?:span|strong|b|em|i|a|u|small)[^>]*>", "", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return unicodedata.normalize("NFC", html.unescape(text)).replace("\xa0", " ")


def _classify_category(name: str, cat_names: list[str]) -> tuple[str, bool | None]:
    """Title-first category mapping so broken WP categories (e.g. Chả/Giò under Rau an toàn) cannot leak."""
    low = name.lower()
    cats_low = " ".join(cat_names).lower()

    # Fruit guard before milk_cream so "Nho sữa Y Tý" never matches \bsữa\b!
    if "nho sữa" in low:
        return "fresh_fruit", False

    # Dairy & beverages
    if re.search(r"\bsữa\b|\bsữa\s+chua\b", low):
        return "milk_cream", True
    if re.search(r"\bkombucha\b|nước\s+uống", low):
        return "beverage_rtd", True
    if "mật hoa dừa cô đặc" in low:
        return "sugar_sweetener", True
    if "nước tương" in low:
        return "sauce_condiment", True
    if "mỡ nước" in low:
        return "shortening_lard", None

    # Processed foods (STRICT: must beat fresh/rau WP categories!)
    if re.search(r"\b(?:chả\s+mỡ|giò\s+xào|giò\s+thịt|xúc\s+xích)\b", low):
        return "processed_meat", None
    if re.search(r"(?:tôm\s+rừng\s+hấp|cá\s+rói\s+chiên|cá\s+nhồng\s+xiên|nem\s+hải\s+sản)", low):
        return "processed_seafood", None
    if re.search(r"(?:pizza|nem\s+cuốn|kem\s+dừa)", low):
        return "frozen_prepared_food", None
    if re.search(r"(?:trứng\s+muối|cà\s+muối|măng\s+cà\s+rừng|ớt\s+cà\s+rừng)", low):
        return "pickled_preserved", None
    if re.search(r"(?:bánh\s+tẻ|bánh\s+chưng|bánh\s+da\s+lợn|bánh\s+bao|bánh\s+giò|quẩy\s+nếp)", low):
        return "bread_bakery", False
    if re.search(r"(?:bỏng\s+ngô|ngô\s+nếp\s+mèo|đậu\s+phụ)", low):
        return "other_packaged", None
    if re.search(r"(?:bánh\s+đa\s+nem|bánh\s+ram|miến\s+gạo)", low):
        return "noodle_pasta", None
    if re.search(r"\bgạo\b", low):
        return "rice_grain", False
    if re.search(r"\blạc\s+đỏ\b", low):
        return "dried_legume_nut", False

    # Eggs (fresh)
    if re.search(r"\btrứng\s+gà\b", low):
        return "fresh_egg", False

    # Herbs & aromatic bulbs
    if re.search(r"\b(?:thì\s+là|rau\s+mùi|hành\s+lá|rau\s+thơm|tỏi\s+kinh\s+môn|hành\s+khô)\b", low):
        return "fresh_herb", False

    # Seafood (fresh/regional)
    if re.search(r"\b(?:cá|tôm|mực|tép|cua\s+đồng|cua\s+cốm|rô\s+phi)\b", low):
        return "fresh_seafood", False

    # Poultry
    if re.search(r"\b(?:gà|vịt|ngan|chim\s+câu)\b", low):
        return "fresh_poultry", False

    # Meat
    if re.search(r"\b(?:thịt\s+lợn|lợn\s+nít|thịt\s+bò|thịt\s+bê|thịt\s+diềm|dê\s+núi|sườn\s+thịt|nạc\s+vai|ba\s+chỉ)\b", low):
        return "fresh_meat", False

    # Fruit
    if "trái cây" in cats_low or re.search(
        r"\b(?:na\s+bở|ổi|đu\s+đủ|hồng\s+trứng|bưởi|sầu\s+riêng|nho|táo|cam|xoài|dưa\s+hấu|chôm\s+chôm|quýt|mận|nhãn|chuối)\b",
        low,
    ):
        return "fresh_fruit", False

    return "fresh_vegetable", False


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = name.lower()
    if re.search(r"\(\s*1\s*kg\s*\)|\(\s*kg\s*\)", low):
        return "kg", "1", "kg"
    mm = re.search(r"chai\s*(\d+(?:[.,]\d+)?)\s*ml\b", low)
    if mm:
        return "bottle", mm.group(1).replace(",", "."), "ml"
    if re.search(r"\(\s*túi\s*\)", low):
        return "bag", None, None
    if re.search(r"\(\s*thùng\s*\)", low):
        return "carton", None, None
    return "pcs", None, None


def _extract_origin(name: str, short_txt: str) -> tuple[str | None, str | None]:
    # Explicit Xuất xứ / nhập khẩu từ in short description wins first.
    m = _ORIGIN_LINE_RE.search(short_txt)
    if m:
        raw_o = _clean_text(m.group(1)).strip(" .,;")
        code = resolve_manufacturing_origin_iso2(raw_o)
        if code is not None:
            return code, raw_o
    # Guard varietal phrases ("giống Nhật", "Hà Lan") from triggering fake imported origin.
    title_no_var = re.sub(r"giống\s+\w+", "", name, flags=re.I)
    if re.search(r"cà\s+chua\s+hà\s+lan", title_no_var, re.I):
        return None, None
    pm = _VN_PROVINCE_RE.search(title_no_var)
    if pm:
        return "VN", _clean_text(pm.group(0))
    for tok, iso in ((r"\bnauy\b|\bna\s*uy\b", "NO"), (r"\bmỹ\b", "US")):
        mm = re.search(tok, title_no_var, re.I)
        if mm:
            return iso, _clean_text(mm.group(0))
    return None, None


class BactomAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://bactom.com (HAN)."""

    source_platform = "bactom"
    source_type = SourceType.PUBLIC_WEB_API
    # No VAT incl/excl or % disclosed in API/policies -> price_includes_vat=None (SP-02).
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        short_txt = _strip_html(raw_record.get("short_description"))
        cats = raw_record.get("categories") or []
        cat_names = [_clean_text(c.get("name")) for c in cats if c.get("name")]
        raw_cat = " > ".join(cat_names) if cat_names else None

        category_code, is_packaged = _classify_category(name, cat_names)
        brand = None
        for pat, canonical in _BRAND_RULES:
            if pat.search(name):
                brand = canonical
                break
        brand_status = "branded" if brand else "unbranded"
        if brand is not None:
            is_packaged = True

        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        origin_iso, origin_region = _extract_origin(name, short_txt)

        prices = raw_record.get("prices") or {}
        p_str = str(prices.get("price") or "").strip()
        raw_price: int | None = int(p_str) if p_str.isdigit() and int(p_str) > 0 else None

        sku = _clean_text(raw_record.get("sku")) or f"BT-{pid}"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        return {
            "supplier": BACTOM_SUPPLIER,
            "distributor": BACTOM_SUPPLIER,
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
            "origin_country": origin_iso,
            "origin_region": origin_region,
            "source": {
                "platform": "bactom_han",
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": raw_cat,
                "url": raw_record.get("permalink"),
                "api_endpoint": "https://bactom.com/wp-json/wc/store/v1/products",
                "price_includes_vat": None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
