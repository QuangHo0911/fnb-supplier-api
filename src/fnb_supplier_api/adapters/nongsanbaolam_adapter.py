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

# Verified live on https://nongsanbaolam.vn/ (Checker 3 Browser, host-verified):
# - Brand: Nông Sản Bảo Lâm – Nông Trại Xanh Tiêu Chuẩn (legal entity/MST not published on site)
# - 2 TP.HCM branches:
#   CN Gò Vấp: 148/56 đường 59, P.14 (P. An Hội Tây mới), Q. Gò Vấp, TP. Hồ Chí Minh (0968.3333.81)
#   CN Q10: 389A Lý Thái Tổ, P.9 (P. Vườn Lài mới), Q.10, TP. Hồ Chí Minh (090 261 35 77)
# - VAT inclusion/exclusion not published -> None (SP-02).
NONGSANBAOLAM_SUPPLIER: dict[str, Any] = {
    "name": "Nông Sản Bảo Lâm (TP.HCM)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "148/56 đường 59, Phường 14, Quận Gò Vấp, TP. Hồ Chí Minh",
    "phone": "+84968333381",
    "secondary_phones": ["+84902613577"],
    "website_url": "https://nongsanbaolam.vn",
    "source_platform": "nongsanbaolam",
    "source_supplier_id": "nongsanbaolam-hcm",
}

_NON_FNB_TITLE_RE = re.compile(
    r"\b(?:nước\s+giặt|bột\s+giặt|viên\s+giặt|xả\s+vải|nước\s+rửa\s+chén|túi\s+vải|giỏ\s+rỗng|hộp\s+rỗng|bình\s+hoa|chậu\s+cây|tinh\s+dầu|nước\s+rửa|xà\s+bông|kem\s+dưỡng|dầu\s+gội|sữa\s+tắm|thiệp\b)\b",
    re.I,
)

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("việt nam", "đà lạt", "lâm đồng", "hà nội", "bắc giang", "hưng yên", "miền tây", "bến tre", "tiền giang", "sơn la", "đắk lắk", "ninh thuận", "bình thuận", "phú quốc", "phan thiết")),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
    ("NZ", ("new zealand", "newzealand")),
    ("KR", ("hàn quốc",)),
    ("JP", ("nhật bản",)),
    ("TH", ("thái lan", "thái")),
    ("TW", ("đài loan",)),
    ("CN", ("trung quốc", "nội địa trung", "nđt")),
    ("ID", ("indo", "indonesia")),
    ("CL", ("chile", "chi lê")),
    ("PE", ("peru",)),
    ("ZA", ("nam phi",)),
    ("FR", ("pháp",)),
)
_FALSE_ORIGIN_PHRASES = (
    "giống nhật", "giống mỹ", "giống úc", "giống đài loan", "giống thái",
    "ổ đài loan", "ổi đài loan", "sầu thái", "sầu riêng thái", "chôm chôm thái",
    "nhãn thái", "thơm thái", "me dẻo thái", "bơ booth", "bắp mỹ", "đậu hà lan",
    "quýt đường thái", "mây thái", "vú sữa", "lê đường",
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_nongsanbaolam_non_fnb(name: str, _raw_cat: str = "") -> bool:
    return bool(_NON_FNB_TITLE_RE.search(name))


def _parse_woo_price(prices: dict[str, Any] | None) -> int | float | None:
    if not isinstance(prices, dict):
        return None
    raw = prices.get("price")
    if raw is None or str(raw).strip() == "":
        return None
    try:
        minor = int(prices.get("currency_minor_unit") or 0)
        d = Decimal(str(raw)) / (Decimal(10) ** minor)
    except (InvalidOperation, ValueError):
        return None
    if d <= 10:
        return None
    return int(d) if d == int(d) else float(d)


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
    rc = _clean_text(raw_cat).lower()
    if re.search(r"\b(?:tỏi\s+đen|dẻo\s+thái|me\s+dẻo|khoai\s+lang\s+dẻo|treo\s+gió|sấy|khô|nước\s+ép|mật\s+ong|yến|quà\s+tặng|giỏ\s+trái\s+cây|hộp\s+trái\s+cây|hoa\s+trái\s+cây|combo)\b", nm) or any(
        k in rc for k in ("quà tặng", "giỏ trái cây", "hộp trái cây", "hoa trái cây", "bánh")
    ):
        return "other_packaged", True
    if (re.search(r"\bbánh\b", nm) and "hồng bánh xe" not in nm) or (re.search(r"\bkẹo\b", nm) and "nho kẹo" not in nm):
        return "other_packaged", True
    if "hải sản" in rc or "cá" in rc or re.search(r"\b(?:cá\s+|tôm\s+|mực\s+|hàu\s+|cua\s+|ghẹ\s+)\b", nm):
        if re.search(r"\b(?:một\s+nắng|1\s+nắng|khô|chả\s+cá|đông\s+lạnh)\b", nm):
            return "processed_seafood", True
        return "fresh_seafood", False
    # Check fruit BEFORE "rau - củ - quả" & "bắp " so "Chanh Dây Ngọt" and "Nhãn Bắp cải" stay fresh_fruit!
    if re.search(r"\b(?:kiwi|dâu|cam|quýt|me\s+|cherry|chôm\s+chôm|sầu\s+|bơ\s+|mây|mận|nho|táo|lê|xoài|ổi|bưởi|dưa\s+hấu|dưa\s+lưới|dưa\s+đài|vú\s+sữa|vải|thơm|măng\s+cụt|chanh|quất|tắc|hồng\s+|lựu|việt\s+quất|mâm\s+xôi|thanh\s+long|mít|nhãn|đào|chuối|đu\s+đủ|cóc|mãng\s+cầu|sapoche|hồng\s+xiêm|dừa|bòn\s+bon|thanh\s+mai|musan)\b", nm) or any(
        k in rc for k in ("dâu", "bơ", "mận", "nho", "sầu riêng", "cam", "cherry", "dưa", "táo", "chôm chôm", "vú sữa", "lê", "quất", "kiwi", "vải", "thơm", "măng cụt", "chanh", "mây")
    ):
        return "fresh_fruit", False
    if "rau - củ - quả" in rc or re.search(r"\b(?:bí\s+|cải\s+|khoai\s+|bắp\s+|cà\s+chua|dưa\s+leo|hành\s+|tỏi\s+|gừng\s+|ớt\s+|măng\s+tây|măng\s+nứa|rau\s+hữu\s+cơ|sâm\s+đất)\b", nm):
        return "fresh_vegetable", False
    if re.search(r"\b(?:nấm\s+)\b", nm):
        return "fresh_mushroom", False
    if re.search(r"\b(?:thịt\s+|gà\s+|heo\s+|lợn\s+|trứng\s+)\b", nm) or (re.search(r"\bbò\s+\b", nm) and "chuồng bò" not in nm):
        return "other_packaged", True
    return "other_packaged", True


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    if re.search(r"\b(?:khay|vỉ)\b", low):
        unit = "tray"
    elif re.search(r"\b(?:thùng|hộp|set|combo|giỏ)\b", low):
        unit = "box"
    elif re.search(r"\bchai\b", low):
        unit = "bottle"
    elif re.search(r"\b(?:hũ|lọ)\b", low):
        unit = "jar"
    elif re.search(r"\b(?:trái(?!\s+tim)|quả|cây)\b", low) and not re.search(r"\btrái/\d*\s*kg\b", low):
        unit = "pcs"
    else:
        unit = "pack"
    sanitized = re.sub(
        r"(?<![a-zà-ỹ0-9])(\d+(?:[.,]\d+)?)\s*(?:kg|gr|gram|g|lít|l|ml)?\s*[-–~]\s*(\d+(?:[.,]\d+)?)\s*(?:kg|gr|gram|g|lít|l|ml)(?:/[a-zà-ỹ]+)?\b",
        " ",
        low,
    )
    m = re.search(r"(?<!loại\s)(?<!size\s)(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)(?!\w)", sanitized)
    if m:
        val_s = m.group(1).replace(",", ".")
        ru = m.group(2)
        nu = "g" if ru in ("gr", "gram", "g") else ("kg" if ru == "kg" else ("ml" if ru == "ml" else "l"))
        return unit, val_s, nu
    return unit, None, None


class NongSanBaoLamAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://nongsanbaolam.vn (HCM)."""

    source_platform = "nongsanbaolam"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        cats = raw_record.get("categories") or []
        raw_cat = " | ".join(_clean_text(c.get("name")) for c in cats if c.get("name")) or ""
        url = str(raw_record.get("permalink") or f"https://nongsanbaolam.vn/?p={pid}").split("?")[0]
        category_code, is_packaged = _classify(name, raw_cat)
        origin_country = _extract_origin(name)
        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": NONGSANBAOLAM_SUPPLIER,
                "distributor": NONGSANBAOLAM_SUPPLIER,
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
                "origin_country": origin_country,
                "origin_region": None,
                "source": {
                    "platform": "nongsanbaolam_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"NSBL-{pid}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": "https://nongsanbaolam.vn/wp-json/wc/store/v1/products",
                    "price_includes_vat": None,
                    "raw_price": _parse_woo_price(raw_record.get("prices")),
                    "fetched_at": fetched_iso,
                    "http_status": 200,
                },
            }
        ]

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        return self.expand_product(raw_record)[0]

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
