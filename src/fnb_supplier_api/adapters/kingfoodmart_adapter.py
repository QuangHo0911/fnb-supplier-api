from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://kingfoodmart.com/ (Checker 3 Browser, host-verified):
# - CÔNG TY CỔ PHẦN KING FOOD MARKET (ĐKKD: 0313403198)
# - Address: 436 - 438 Nguyễn Thị Thập, Phường Tân Hưng, TP. Hồ Chí Minh
# - No public hotline published (email: hotro@kingfoodmart.com) -> phone=None (SP-02).
# - /terms-and-conditions mục 1.6 states prices include VAT -> price_includes_vat=True.
KINGFOODMART_SUPPLIER: dict[str, Any] = {
    "name": "Kingfoodmart (Công ty Cổ phần King Food Market)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "436 - 438 Nguyễn Thị Thập, Phường Tân Hưng, TP. Hồ Chí Minh",
    "phone": None,
    "website_url": "https://kingfoodmart.com",
    "source_platform": "kingfoodmart",
    "source_supplier_id": "kingfoodmart-hcm",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("đà lạt", "việt nam", "lâm đồng", "miền tây", "bến tre", "tiền giang", "ninh thuận", "bình thuận", "vĩnh châu", "hải dương", "tây ninh", "an phước", "hòa lộc", "lai vung")),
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
    ("PE", ("peru",)),
    ("FR", ("pháp",)),
    ("IT", ("ý",)),
    ("IN", ("ấn độ",)),
    ("EG", ("ai cập",)),
)
_FALSE_ORIGIN_PHRASES = (
    "giống nam mỹ", "giống mỹ", "giống úc", "giống nhật", "giống thái", "giống đài loan",
    "hà lan", "ổi đài loan", "bắp mỹ", "đậu hà lan", "mít thái",
    "bí nhật", "khoai lang nhật", "hắc mỹ nhân", "dưa hấu mỹ", "nhật bản style",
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


_MIXED_PROTEIN_OR_GROCERY_RE = re.compile(
    r"\b(?:"
    r"thịt|cá\s+(?:hồi|mó|sặc|diêu|basa|viên|ngừ|thu|lóc|rô|nục|trê)|heo|bò|tôm|cua|mực|sò\s+điệp|lươn|nghêu|huyết\s+hấp|vịt\s+om|tim\s+mề|chân\s+gà|cánh\s+gà|cánh\s+tỏi\s+gà|đùi\s+tỏi\s+gà|lòng\s+gà|xương\s+(?:hầm|ống)|"
    r"trứng\s+(?:gà|vịt|cút)|xúc\s+xích|sữa\s+(?:tươi|thanh\s+trùng|chua|tiệt\s+trùng)|phô\s+mai|yến\s+mạch|mật\s+ong|gạo\s+|"
    r"bánh\s+(?:tráng|pizza|mì|sandwich)|mì\s+(?:đen|hảo\s+hảo|gói)|miến|phở|bún|nui|"
    r"tương\s+(?:cà|ớt)|nước\s+mắm|hạt\s+nêm|giò\s+lụa|chả\s+(?:giò|lá\s+lốt)|"
    r"nước\s+ép|ngũ\s+cốc|đậu\s+hũ|đậu\s+phụ|cá\s+viên|bò\s+viên|sườn\s+non|ba\s+rọi|diềm\s+thăn|ức\s+gà|sụn\s+gà|chân\s+giò|"
    r"hộp\s+quà|giỏ\s+quà|quà\s+tết|quà\s+tặng|set\s+nguyên\s+liệu|set\s+nướng|set\s+cồi"
    r")\b",
    re.I,
)


def _classify(name: str, raw_cat: str) -> tuple[str, bool]:
    nm = _clean_text(name).lower()
    # Rescue fresh cut soup pack "Vỉ canh chua Vườn Lài 600g"
    if "vỉ canh chua" in nm:
        return "fresh_vegetable", False
    # Mixed meal-kits / grocery combos / gift baskets -> packaged (quarantine pending BRAND_REQUIRED)
    if _MIXED_PROTEIN_OR_GROCERY_RE.search(nm):
        return "other_packaged", True
    if re.search(
        r"\b(?:gà\s+chiên|gà\s+áp\s+chảo|gà\s+tươi|đùi\s+gà\s+chiên|cá\s+hồi|lườn\s+cá|nướng\s+hàn\s+quốc|"
        r"canh\s+chua|canh\s+tiềm|canh\s+khổ\s+qua\s+chay|canh\s+rau\s+củ\s+ngũ\s+sắc|lẩu\s+rau\s+nấm\s+chay|"
        r"măng\s+xào|gia\s+vị\s+cơ\s+bản|xào\s+bơ|xào\s+sả\s+ớt|xào\s+cải\s+thìa|chiên\s+giòn|kho\s+quẹt|kho\s+xì\s+dầu|"
        r"chè\s+hạt\s+sen|chè\s+sâm|xào\s+chay|lagu\s+chay|sinh\s+tố)\b",
        nm,
    ):
        return "other_packaged", True
    if re.search(r"\b(?:cấp\s+đông|đông\s+lạnh)\b", nm):
        return "frozen_produce", True
    if re.search(r"\b(?:chua\s+ngọt|ngâm\s+chua|muối\s+chua|măng\s+chua|măng\s+le\s+chua|măng\s+le\s+luộc|măng\s+trúc\s+luộc|kim\s+chi|lên\s+men)\b", nm):
        return "pickled_preserved", True
    if re.search(r"\b(?:ớt\s+xay|hành\s+(?:lý\s+sơn|tím)\s+xay|tỏi\s+lý\s+sơn\s+xay|sả\s+xay|me\s+vắt)\b", nm):
        return "sauce_condiment", True
    if re.search(r"\b(?:chà\s+là|sấy|khô|treo\s+gió|nước\s+mát|khoai\s+lang\s+sữa\s+dẻo)\b", nm):
        if "nước mát" in nm:
            return "other_packaged", True
        return "dried_legume_nut", True
    # Pure produce checks (note: "nấm đùi gà" is a mushroom, NOT poultry!)
    if re.search(r"\bnấm\b", nm):
        return "fresh_mushroom", False
    if raw_cat == "trai-cay" or re.search(r"\b(?:thơm\s+gọt\s+vỏ|đu\s+đủ|me\s+vườn|trái\s+tắc|chanh\s+không\s+hạt|chanh\s+vàng)\b", nm):
        return "fresh_fruit", False
    if re.search(r"\b(?:lá\s+é|lá\s+dứa|rau\s+nêm|húng|ngò|thì\s+là|tía\s+tô|kinh\s+giới|hành\s+lá|lá\s+lốt|hẹ|diếp\s+cá|sả|xả|rau\s+răm|rau\s+thơm|mùi\s+tàu|cần\s+tây)\b", nm):
        if re.search(r"\b(?:cải|khoai|cà\s+rốt|đậu|bí|bầu|nấm|tỏi)\b", nm):
            return "fresh_vegetable", False
        return "fresh_herb", False
    return "fresh_vegetable", False


def _parse_unit_and_content(name: str, raw_unit: str | None) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    if "combo" in low:
        return "pack", None, None
    if "hũ" in low:
        unit = "jar"
    elif "hộp" in low or "thùng" in low:
        unit = "box"
    elif "vỉ" in low or "khay" in low:
        unit = "tray"
    elif re.search(r"\bbó\b", low) and "bó xôi" not in low:
        unit = "bunch"
    elif "cặp" in low or "túi" in low or "gói" in low or "bịch" in low:
        unit = "pack"
    elif re.search(r"\b(?:trái|quả)\b", low):
        unit = "pcs"
    else:
        unit = "pack"
    # Skip any weight range (e.g., "1.4-1.5Kg", "1-1.1kg", "950g-1kg", "800g-1.1Kg")
    if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|gram|gr|g|ml|l)?\s*[-–]\s*\d+(?:[.,]\d+)?\s*(?:kg|gram|gr|g|ml|l)(?!\w)", low):
        return unit, None, None
    m = re.search(r"(?<![\d.\-–])(\d+(?:[.,]\d+)?)\s*(kg|gram|gr|g|ml|l)(?!\w)", low)
    if m:
        val_s = m.group(1).replace(",", ".")
        ru = m.group(2)
        nu = "g" if ru in ("gram", "gr", "g") else ru
        if unit == "pack" and ((nu == "kg" and float(val_s) == 1.0) or (nu == "g" and float(val_s) == 1000.0)):
            unit = "kg"
        return unit, val_s, nu
    return unit, None, None


class KingFoodMartAdapter(BaseSourceAdapter):
    """Normalize Next.js __NEXT_DATA__ produce catalog from https://kingfoodmart.com."""

    source_platform = "kingfoodmart"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = True

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"]).strip()
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        slug = _clean_text(raw_record.get("slug"))
        url = f"https://kingfoodmart.com/{slug}" if slug else f"https://kingfoodmart.com/{raw_cat}"
        dp = raw_record.get("discountPrice")
        op = raw_record.get("originalPrice")
        raw_price = dp if (dp is not None and float(dp) > 0) else op
        if raw_price is not None and float(raw_price) <= 10:
            raw_price = None
        elif raw_price is not None and float(raw_price) == int(float(raw_price)):
            raw_price = int(float(raw_price))
        category_code, is_packaged = _classify(name, raw_cat)
        unit, nc_val, nc_unit = _parse_unit_and_content(name, raw_record.get("unit"))
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": KINGFOODMART_SUPPLIER,
                "distributor": KINGFOODMART_SUPPLIER,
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
                    "platform": "kingfoodmart_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"KFM-{pid}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://kingfoodmart.com/{raw_cat}",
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
