from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://emartmall.com.vn/ (Checker 3 Browser, host-verified):
# - CÔNG TY TNHH THISO RETAIL (MST/ĐKKD: 0316940306)
# - Address: 366 Phan Văn Trị, Phường An Nhơn, TP. Hồ Chí Minh
# - Hotline: (028) 3622 4567 -> +842836224567
# - VAT inclusion/exclusion not stated on public pages -> None (SP-02).
EMARTMALL_SUPPLIER: dict[str, Any] = {
    "name": "Emart Mall (Công ty TNHH Thiso Retail)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "366 Phan Văn Trị, Phường An Nhơn, TP. Hồ Chí Minh",
    "phone": "+842836224567",
    "website_url": "https://emartmall.com.vn",
    "source_platform": "emartmall",
    "source_supplier_id": "emartmall-hcm",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("đà lạt", "lâm đồng", "việt nam", "miền tây", "bến tre", "tiền giang", "ninh thuận", "bình thuận", "tây ninh", "an phước", "hòa lộc", "lai vung")),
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
    ("CA", ("canada",)),
    ("FR", ("pháp",)),
    ("IT", ("ý",)),
    ("IN", ("ấn độ",)),
)
_FALSE_ORIGIN_PHRASES = (
    "giống nhật", "giống mỹ", "giống thái", "giống đài loan", "giống nam mỹ",
    "hà lan", "bắp mỹ", "đậu hà lan", "mít thái", "bí nhật", "khoai lang nhật",
    "ổi đài loan", "hắc mỹ nhân", "dưa hấu mỹ", "chôm chôm thái", "nhãn thái",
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
    if re.search(
        r"\b(?:đậu\s+hũ|đậu\s+phụ|tàu\s+hũ|sấy|khô|treo\s+gió|kim\s+chi|măng\s+chua|dưa\s+muối|ngâm\s+chua|muối\s+chua|me\s+vắt|me\s+nấu\s+canh|đông\s+lạnh|mứt|kẹo|bột\s+|trà\s+|giỏ\s+quà|hộp\s+quà|set\s+quà|set\s+chè|set\s+nguyên\s+liệu|quà\s+tặng|nước\s+rửa|nước\s+ép|bún\s+|miến\s+|mì\s+|sốt\s+|tương\s+)\b",
        nm,
    ):
        if "kim chi" in nm or "măng chua" in nm or "dưa muối" in nm or "ngâm chua" in nm or "muối chua" in nm:
            return "pickled_preserved", True
        if "sấy" in nm or "khô" in nm or "treo gió" in nm:
            return "dried_legume_nut", True
        return "other_packaged", True
    if "lẩu rau nấm" in nm:
        return "fresh_vegetable", False
    if re.search(r"\bnấm\b", nm):
        return "fresh_mushroom", False
    if raw_cat == "8_9" or re.search(r"\b(?:chanh\s+không\s+hạt|trái\s+tắc|chanh\s+giấy)\b", nm):
        return "fresh_fruit", False
    if re.search(r"\b(?:cần\s+tàu|lá\s+mè|củ\s+gừng|gừng\s+tươi|củ\s+nghệ|tiêu\s+xanh|húng|ngò|thì\s+là|tía\s+tô|kinh\s+giới|hành\s+lá|lá\s+lốt|lá\s+chanh|lá\s+giang|hẹ|diếp\s+cá|sả|rau\s+răm|rau\s+thơm|rau\s+om|hương\s+thảo|cần\s+tây)\b", nm):
        if re.search(r"\b(?:cải|bắp|dưa|khoai|cà\s+rốt|đậu|bí|bầu|nấm|tỏi|giá)\b", nm):
            return "fresh_vegetable", False
        return "fresh_herb", False
    return "fresh_vegetable", False


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    # Explicit "(Kg)" products are sold per kg — never let per-piece "~200G/Trái" override unit/content!
    if "(kg)" in low:
        return "kg", "1", "kg"
    if "hộp" in low or "thùng" in low:
        unit = "box"
    elif "vỉ" in low or "khay" in low:
        unit = "tray"
    elif re.search(r"\bbó\b", low) and "bó xôi" not in low:
        unit = "bunch"
    elif "túi" in low or "gói" in low or "bịch" in low:
        unit = "pack"
    else:
        unit = "pack"
    if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|gram|gr|g)?\s*[-–~]\s*\d+(?:[.,]\d+)?\s*(?:kg|gram|gr|g)(?!\w)", low):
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


class EmartMallAdapter(BaseSourceAdapter):
    """Normalize OpenCart SSR produce listings from https://emartmall.com.vn (Thiso Retail HCM)."""

    source_platform = "emartmall"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["product_id"]).strip()
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        url = str(raw_record.get("url") or f"https://emartmall.com.vn/index.php?route=product/product&product_id={pid}").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        category_code, is_packaged = _classify(name, raw_cat)
        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": EMARTMALL_SUPPLIER,
                "distributor": EMARTMALL_SUPPLIER,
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
                    "platform": "emartmall_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"EMART-{pid}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://emartmall.com.vn/index.php?route=product/category&path={raw_cat}",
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
