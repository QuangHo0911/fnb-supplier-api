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

# Verified live on https://traicay130.vn/ (Checker 3 Browser, host-verified):
# - Công ty TNHH Thương Mại Một Ba Không (MST: 0317873356)
# - Address: 582 Bà Hạt, Phường 06, Quận 10, TP. Hồ Chí Minh
# - Hotline: 0935 000 088 -> +84935000088
# - VAT inclusion not stated -> None (SP-02).
TRAICAY130_SUPPLIER: dict[str, Any] = {
    "name": "Trái Cây 130 (Công ty TNHH Thương mại Một Ba Không)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "582 Bà Hạt, Phường 06, Quận 10, TP. Hồ Chí Minh",
    "phone": "+84935000088",
    "website_url": "https://traicay130.vn",
    "source_platform": "traicay130",
    "source_supplier_id": "traicay130-hcm",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("việt nam", "đà lạt", "lâm đồng", "miền tây", "bến tre", "tiền giang", "ninh thuận")),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia", "tasmania")),
    ("NZ", ("new zealand", "newzealand")),
    ("KR", ("hàn quốc",)),
    ("JP", ("nhật bản", "nhật")),
    ("CN", ("trung quốc",)),
    ("TW", ("đài loan",)),
    ("TH", ("thái lan",)),
    ("ZA", ("nam phi",)),
    ("CL", ("chile",)),
    ("IT", ("ý",)),
    ("FR", ("pháp",)),
)
_FALSE_ORIGIN_PHRASES = (
    "giống nhật", "giống mỹ", "giống úc", "giống thái", "giống đài loan", "giống hàn quốc",
    "thanh mỹ nhân", "hắc mỹ nhân", "ổi đài loan", "xoài đài loan", "mít thái", "xoài úc", "dưa hấu mỹ",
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
    if re.search(r"\b(?:nho\s+.*\bkẹo\b|lựu\s+.*hạt\s+(?:mềm|đen))\b", nm):
        return "fresh_fruit", False
    if "khoai lang" in nm:
        return "fresh_vegetable", False
    if raw_cat == "gio-qua-trai-cay" or re.search(r"\b(?:giỏ\s+quà|hộp\s+quà|set\s+quà|quà\s+tặng|quà\s+tết|combo|sấy|khô|mứt|kẹo|bánh|trà\s+|chà\s+là|hạt\s+)\b", nm):
        if "sấy" in nm or "khô" in nm or "chà là" in nm:
            return "dried_legume_nut", True
        return "other_packaged", True
    return "fresh_fruit", False


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    if "thùng" in low:
        unit = "carton"
    elif "hộp" in low or "giỏ" in low or "cup" in low:
        unit = "box"
    elif "khay" in low or "vỉ" in low:
        unit = "tray"
    else:
        unit = "pack"
    if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|gram|gr|g)?\s*[-–]\s*\d+(?:[.,]\d+)?\s*(?:kg|gram|gr|g)(?!\w)", low):
        return unit, None, None
    m = re.search(r"(?<![\d.\-–])(\d+(?:[.,]\d+)?)\s*(kg|gram|gr|g)(?!\w)", low)
    if m:
        nu = "g" if m.group(2) in ("gram", "gr", "g") else "kg"
        val_s = m.group(1).replace(",", ".")
        if unit == "pack" and ((nu == "kg" and float(val_s) == 1.0) or (nu == "g" and float(val_s) == 1000.0)):
            unit = "kg"
        return unit, val_s, nu
    return unit, None, None


class TraiCay130Adapter(BaseSourceAdapter):
    """Normalize WooCommerce SSR listings from https://traicay130.vn (HCM)."""

    source_platform = "traicay130"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        slug = str(raw_record["slug"]).strip()
        sh = hashlib.sha1(slug.encode("utf-8")).hexdigest()[:6]
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        url = str(raw_record.get("url") or f"https://traicay130.vn/san-pham/{slug}/").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        category_code, is_packaged = _classify(name, raw_cat)
        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": TRAICAY130_SUPPLIER,
                "distributor": TRAICAY130_SUPPLIER,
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
                    "platform": "traicay130_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"TC130-{slug[:50]}-{sh}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://traicay130.vn/danh-muc-san-pham/{raw_cat}/",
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
