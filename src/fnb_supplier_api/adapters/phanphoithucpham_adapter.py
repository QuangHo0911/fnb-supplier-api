from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://phanphoithucpham.com.vn/ (Checker 3 Browser, host-verified):
# - CÔNG TY TNHH TM DV VIFOOD (MST/ĐKKD not published on website)
# - Address: 48 Đường Số 1B, Phường Tân Mỹ, TP. Hồ Chí Minh
# - Phone: +84877990055 | Hotline: +84911000242
# - VAT invoice supported, but inclusion/exclusion on listed VND prices not stated -> None (SP-02).
PHANPHOITHUCPHAM_SUPPLIER: dict[str, Any] = {
    "name": "Phân Phối Thực Phẩm VIFOOD (CÔNG TY TNHH TM DV VIFOOD)",
    "supplier_role": "wholesaler",
    "city_code": "HCM",
    "address": "48 Đường Số 1B, Phường Tân Mỹ, TP. Hồ Chí Minh",
    "phone": "+84877990055",
    "secondary_phones": ["+84911000242"],
    "website_url": "https://phanphoithucpham.com.vn",
    "source_platform": "phanphoithucpham",
    "source_supplier_id": "phanphoithucpham-hcm",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("việt nam", "đà lạt", "đồng tháp", "lai vung", "an phước", "tiền giang", "lò rèn", "hòa lộc")),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
    ("KR", ("hàn", "hàn quốc")),
    ("JP", ("nhật", "nhật bản")),
    ("TW", ("đài loan",)),
    ("TH", ("thái lan",)),
)
_FALSE_ORIGIN_PHRASES = (
    "bí nhật", "khoai lang nhật", "mít thái", "rầu riêng thái", "sầu riêng thái",
    "đậu hà lan", "bắp mỹ", "tại hcm", "tại tphcm", "tp hồ chí minh", "tp hcm",
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _parse_vnd(raw: str | None) -> int | None:
    s = _clean_text(raw).lower()
    if not s or "liên hệ" in s:
        return None
    s = s.replace(".", "").replace(",", "").replace("₫", "").replace("đ", "").strip()
    m = re.fullmatch(r"(\d+)", s)
    if not m:
        return None
    val = int(m.group(1))
    return val if val > 10 else None


def _extract_origin(name: str) -> str | None:
    cleaned = _clean_text(name).lower()
    for p in _FALSE_ORIGIN_PHRASES:
        cleaned = cleaned.replace(p, " ")
    hits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", cleaned) for k in kws)}
    return next(iter(hits)) if len(hits) == 1 else None


def _classify(name: str, raw_cat: str) -> tuple[str, bool]:
    nm = _clean_text(name).lower()
    rc = _clean_text(raw_cat).lower()
    if re.search(r"\b(?:top\s+\d+|sấy\s+khô|sấy\s+dẻo|trái\s+cây\s+sấy|rau\s+tiến\s+vua|đậu\s+phộng|dong\s+biển|combo)\b", nm) or rc == "combo-rau-cu-qua":
        if "bào ngư" in nm:
            return "fresh_seafood", False
        return "other_packaged", True
    if "bào ngư" in nm:
        return "fresh_seafood", False
    if "trà xanh" in nm:
        return "coffee_tea", True
    if re.search(r"\b(?:sâm\s+đất)\b", nm):
        return "fresh_vegetable", False
    if re.search(r"\b(?:lá\s+bạc\s+hà|lá\s+hẹ|lá\s+sorrel|lá\s+xạ\s+hương|hành\s+lá|cây\s+xả)\b", nm):
        return "fresh_herb", False
    if re.search(r"\b(?:chanh\s+vàng|chanh\s+không\s+hạt|chuối\s+cau|chuối\s+xiêm|cam\s+|quýt\s+|nho\s+|ổi\s+|mãng\s+cầu|xoài\s+|dưa\s+hấu|dưa\s+lưới|đu\s+đủ|nhãn\s+|măng\s+cụt|vú\s+sữa|chôm\s+chôm|roi\s+đỏ|mít\s+|bưởi\s+|lê\s+|táo\s+|lựu\s+|bơ\s+sáp|rầu\s+riêng)\b", nm):
        return "fresh_fruit", False
    if rc == "trai-cay":
        return "fresh_fruit", False
    return "fresh_vegetable", False


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    low = re.sub(r"\(\s*giá\s+sản\s+phẩm.*$", " ", low).strip()
    sanitized = re.sub(
        r"(?<![a-zà-ỹ0-9])(\d+(?:[.,]\d+)?)\s*(?:kg|gr|gram|g|lít|l|ml)?\s*[-–~]\s*(\d+(?:[.,]\d+)?)\s*(?:kg|gr|gram|g|lít|l|ml)(?:/[a-zà-ỹ]+)?\b",
        " ",
        low,
    )
    m = re.search(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g)(?!\w)", sanitized)
    if m:
        val_s = m.group(1).replace(",", ".")
        ru = m.group(2)
        nu = "g" if ru in ("gr", "gram", "g") else "kg"
        unit = "kg" if (nu == "kg" and float(val_s) == 1.0) else "pack"
        return unit, val_s, nu
    return "pack", None, None


class PhanPhoiThucPhamAdapter(BaseSourceAdapter):
    """Normalize produce category cards from https://phanphoithucpham.com.vn (VIFOOD HCM)."""

    source_platform = "phanphoithucpham"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        url = str(raw_record.get("url") or "https://phanphoithucpham.com.vn/rau-cu-qua/").strip()
        slug = re.sub(r"\.html$", "", url.rstrip("/").split("/")[-1])
        category_code, is_packaged = _classify(name, raw_cat)
        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": PHANPHOITHUCPHAM_SUPPLIER,
                "distributor": PHANPHOITHUCPHAM_SUPPLIER,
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
                    "platform": "phanphoithucpham_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"PPTP-{slug[:60]}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://phanphoithucpham.com.vn/{raw_cat}/",
                    "price_includes_vat": None,
                    "raw_price": _parse_vnd(raw_record.get("price_raw")),
                    "fetched_at": fetched_iso,
                    "http_status": 200,
                },
            }
        ]

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        return self.expand_product(raw_record)[0]

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
