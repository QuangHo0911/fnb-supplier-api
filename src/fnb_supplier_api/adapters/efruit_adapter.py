from __future__ import annotations

from datetime import UTC, datetime
import hashlib
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on http://www.efruit.vn/vi/ (Checker 3 Browser, host-verified):
# - Công Ty TNHH Thương Mại Dịch Vụ eFruit (ĐKKD: 0312974791)
# - Address: 305/9 Nguyễn Trọng Tuyển, P. Phú Nhuận, TP.HCM
# - Primary: 0938.70.70.15 | Secondary: 0906.70.70.15
# - Cart sidebar verbatim: "Giá khi thanh toán sẽ có 8% VAT." -> price_includes_vat=False, vat_rate=8!
EFRUIT_SUPPLIER: dict[str, Any] = {
    "name": "eFruit (Công ty TNHH Thương mại Dịch vụ eFruit)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "305/9 Nguyễn Trọng Tuyển, Phường Phú Nhuận, TP. Hồ Chí Minh",
    "phone": "+84938707015",
    "secondary_phones": ["+84906707015"],
    "website_url": "http://www.efruit.vn/vi/",
    "source_platform": "efruit",
    "source_supplier_id": "efruit-hcm",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("đà lạt", "phan rang", "việt nam", "lâm đồng", "hòa lộc", "bến tre", "tiền giang", "miền tây")),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
    ("NZ", ("new zealand",)),
    ("KR", ("hàn quốc",)),
    ("JP", ("nhật bản",)),
    ("TH", ("thái lan",)),
    ("TW", ("đài loan",)),
    ("ZA", ("nam phi",)),
    ("CL", ("chile",)),
)
_FALSE_ORIGIN_PHRASES = (
    "giống nhật", "giống mỹ", "giống úc", "giống thái", "giống đài loan",
    "hắc mĩ nhân", "hắc mỹ nhân", "mít thái", "ổi đài loan", "xoài đài loan", "xoài úc", "dưa hấu mỹ",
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
    if "muối sấy" in nm or "muối ớt" in nm or "muối tôm" in nm:
        return "salt", True
    if raw_cat == "hop-trai-cay" or re.search(r"\b(?:giỏ\s+quà|hộp\s+quà|hộp\s+trái\s+cây|deluxe\s+box|happy\s+box|smiling\s+box|combo|sấy|khô|mứt|kẹo|bánh|nước\s+ép)\b", nm):
        return "other_packaged", True
    if "củ sắn" in nm:
        return "fresh_vegetable", False
    return "fresh_fruit", False


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    if "thùng" in low:
        unit = "carton"
    elif "hộp" in low or re.search(r"\bbox\b", low):
        unit = "box"
    elif "khay" in low or "vỉ" in low:
        unit = "tray"
    elif re.search(r"\bquả\b", low) and "10 quả" not in low:
        unit = "pcs"
    else:
        unit = "pack"
    m = re.search(r"(?<![\d.\-–])(\d+(?:[.,]\d+)?)\s*(kg|gram|gr|g)(?!\w)", low)
    if m:
        val_s = m.group(1).replace(",", ".")
        ru = m.group(2)
        nu = "g" if ru in ("gram", "gr", "g") else "kg"
        if unit == "pack" and ((nu == "kg" and float(val_s) == 1.0) or (nu == "g" and float(val_s) == 1000.0)):
            unit = "kg"
        return unit, val_s, nu
    if "(kg)" in low:
        return "kg", "1", "kg"
    return unit, None, None


class EFruitAdapter(BaseSourceAdapter):
    """Normalize public fruit listings from http://www.efruit.vn/vi/ (VAT excluded, 8%)."""

    source_platform = "efruit"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        pid = str(raw_record.get("product_id") or "").strip()
        h = hashlib.sha1(f"{pid}:{name.lower()}".encode("utf-8")).hexdigest()[:6]
        url = str(raw_record.get("url") or f"http://www.efruit.vn/vi/{raw_cat}").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        category_code, is_packaged = _classify(name, raw_cat)
        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": EFRUIT_SUPPLIER,
                "distributor": EFRUIT_SUPPLIER,
                "category_code": category_code,
                "product_name": name,
                "is_packaged": is_packaged,
                "brand_status": "unbranded",
                "brand": None,
                "unit": unit,
                "net_content_value": nc_val,
                "net_content_unit": nc_unit,
                "vat_status": "taxable",
                "vat_rate": 8,
                "origin_country": _extract_origin(name),
                "origin_region": None,
                "source": {
                    "platform": "efruit_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"EFRUIT-{pid}-{h}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": url,
                    "price_includes_vat": False,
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
