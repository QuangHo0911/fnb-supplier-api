from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://nongsansachphuongnam.com/ (Checker 3 Browser, host-verified):
# - CÔNG TY CỔ PHẦN LƯƠNG THỰC PHƯƠNG NAM (MST/ĐKKD not published as text on site)
# - 3 HCM branches: 453/86 Lê Văn Sỹ, P.12, Q.3 | 644/4/3 Ba Tháng Hai, P.14, Q.10 | TP. Thủ Đức
# - Hotline/Zalo: +84902581717 | Branch phones: +84909349988, +84931109395, +84763736999
# - VAT note inconsistent across templates ("Phí VAT: 20%" with unchanged price) -> None (SP-02).
NONGSANSACHPHUONGNAM_SUPPLIER: dict[str, Any] = {
    "name": "Nông Sản Sạch Phương Nam (CTCP Lương Thực Phương Nam)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "453/86 Lê Văn Sỹ, Phường 12, Quận 3, TP. Hồ Chí Minh",
    "phone": "+84902581717",
    "secondary_phones": ["+84909349988", "+84931109395", "+84763736999"],
    "website_url": "https://nongsansachphuongnam.com",
    "source_platform": "nongsansachphuongnam",
    "source_supplier_id": "nongsansachphuongnam-hcm",
}

_BRAND_LIST: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (canon, re.compile(rf"(?<!\w){re.escape(pat)}(?!\w)", re.I))
    for canon, pat in [
        ("Ông Cua", "Ông Cua"),
        ("Vibigaba", "Vibigaba"),
        ("Hạt Ngọc Trời", "Hạt Ngọc Trời"),
        ("Ms Slim", "Ms Slim"),
        ("Briêt", "Briêt"),
        ("584 Nha Trang", "584 Nha Trang"),
        ("Nam Phan", "Nam Phan"),
    ]
)

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("việt nam", "đà lạt", "sóc trăng", "điện biên", "tây bắc", "vĩnh long", "tam bình", "nha trang")),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _parse_vnd(raw: str | None) -> int | None:
    s = _clean_text(raw).lower()
    if not s or "liên hệ" in s:
        return None
    m = re.search(r"(\d[\d.,]*)", s)
    if not m:
        return None
    digits = m.group(1).replace(".", "").replace(",", "")
    if not digits.isdigit():
        return None
    val = int(digits)
    return val if val > 10 else None


def _extract_origin(name: str) -> str | None:
    low = _clean_text(name).lower()
    hits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", low) for k in kws)}
    return next(iter(hits)) if len(hits) == 1 else None


def _classify(name: str, raw_cat: str) -> tuple[str, bool]:
    nm = _clean_text(name).lower()
    rc = _clean_text(raw_cat).lower()
    if "combo" in nm:
        return "other_packaged", True
    if "nước mắm" in nm or rc == "kho-dac-san-vung-mien":
        return "sauce_condiment", True
    if "bún gạo" in nm:
        return "noodle_pasta", True
    if "cơm gạo lứt tím nấu sẵn" in nm:
        return "other_packaged", True
    if rc.startswith("kho-gao"):
        return "rice_grain", True
    if "trái nhàu khô" in nm:
        return "dried_legume_nut", True
    if re.search(r"\b(?:lá\s+nhàu|hành\s+lá|rau\s+diếp\s+cá|rau\s+ngò\s+gai|thì\s+là)\b", nm):
        return "fresh_herb", False
    if re.search(r"\b(?:cam\s+sành|trái\s+nhàu|chanh\b)\b", nm):
        return "fresh_fruit", False
    return "fresh_vegetable", False


def _extract_brand(name: str, *, is_packaged: bool) -> tuple[str, str | None]:
    if not is_packaged:
        return "unbranded", None
    for canon, pat in _BRAND_LIST:
        if pat.search(name):
            return "branded", canon
    return "unbranded", None


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    if "khay" in low:
        unit = "tray"
    elif "hộp" in low:
        unit = "box"
    elif "chai" in low or "nước mắm" in low:
        unit = "bottle"
    elif re.search(r"-\s*trái\b", low):
        unit = "pcs"
    elif re.search(r"-\s*kg\b", low):
        return "kg", "1", "kg"
    else:
        unit = "pack"
    m = re.search(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gram|gr|g|ml|l)(?!\w)", low)
    if m:
        val_s = m.group(1).replace(",", ".")
        ru = m.group(2)
        nu = "g" if ru in ("gram", "gr", "g") else ru
        if unit == "pack" and nu == "kg" and float(val_s) == 1.0:
            unit = "kg"
        return unit, val_s, nu
    return unit, None, None


class NongSanPhuongNamAdapter(BaseSourceAdapter):
    """Normalize SSR product cards from https://nongsansachphuongnam.com (HCM)."""

    source_platform = "nongsansachphuongnam"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        url = str(raw_record.get("url") or "https://nongsansachphuongnam.com/kho-rau-cu-qua").strip()
        slug = url.rstrip("/").split("/")[-1]
        category_code, is_packaged = _classify(name, raw_cat)
        brand_status, brand = _extract_brand(name, is_packaged=is_packaged)
        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": NONGSANSACHPHUONGNAM_SUPPLIER,
                "distributor": NONGSANSACHPHUONGNAM_SUPPLIER,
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
                    "platform": "nongsansachphuongnam_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"NSPN-{slug[:60]}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://nongsansachphuongnam.com/{raw_cat}",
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
