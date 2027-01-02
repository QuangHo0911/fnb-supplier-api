from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://gioquatraicayhcm.com/ (Checker 3 Browser, host-verified):
# - CÔNG TY TNHH TƯỜNG LAM FRUITS (MST: 0319393933)
# - Address: 01 Nguyễn Đình Chi, Phường 9, Quận 6, TP. Hồ Chí Minh
# - Hotline: 0374 768 899 -> +84374768899 | Secondary: +84938129696
# - /chinh-sach-gia verbatim: "Giá bán được niêm yết trên website gioquatraicayhcm.com là giá bán đã bao gồm thuế giá trị gia tăng (VAT)" -> price_includes_vat=True!
GIOQUATRAICAYHCM_SUPPLIER: dict[str, Any] = {
    "name": "Tường Lam Fruits (Công ty TNHH Tường Lam Fruits)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "01 Nguyễn Đình Chi, Phường 9, Quận 6, TP. Hồ Chí Minh",
    "phone": "+84374768899",
    "secondary_phones": ["+84938129696"],
    "website_url": "https://gioquatraicayhcm.com",
    "source_platform": "gioquatraicayhcm",
    "source_supplier_id": "gioquatraicayhcm-hcm",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("đà lạt", "lâm đồng", "việt nam", "bến tre", "tiền giang", "ninh thuận")),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
    ("NZ", ("new zealand",)),
    ("KR", ("hàn quốc",)),
    ("JP", ("nhật bản",)),
    ("CN", ("trung quốc",)),
    ("TW", ("đài loan",)),
    ("TH", ("thái lan",)),
    ("ZA", ("nam phi",)),
    ("CL", ("chile",)),
    ("FR", ("pháp",)),
)
_FALSE_ORIGIN_PHRASES = (
    "giống nhật", "giống mỹ", "giống úc", "giống thái", "giống đài loan",
    "ổi đài loan", "xoài đài loan", "mít thái", "xoài úc", "dưa hấu mỹ",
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
    if raw_cat == "gio-qua-trai-cay-nhap-khau" or re.search(r"\b(?:giỏ\s+|hộp\s+quà|mâm\s+lễ|tráp|quà\s+tặng|combo|chà\s+là|sấy|khô)\b", nm):
        if "chà là" in nm or "sấy" in nm or "khô" in nm:
            return "dried_legume_nut", True
        return "other_packaged", True
    return "fresh_fruit", False


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    if "thùng" in low:
        unit = "carton"
    elif "hộp" in low or "giỏ" in low:
        unit = "box"
    else:
        unit = "pack"
    if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|gram|gr|g)?\s*[-–]\s*\d+(?:[.,]\d+)?\s*(?:kg|gram|gr|g)(?!\w)", low):
        return unit, None, None
    m = re.search(r"(?<![\d.\-–])(\d+(?:[.,]\d+)?)\s*(kg|gram|gr|g)(?!\w)", low)
    if m:
        val_s = m.group(1).replace(",", ".")
        ru = m.group(2)
        nu = "g" if ru in ("gram", "gr", "g") else "kg"
        if unit == "pack" and ((nu == "kg" and float(val_s) == 1.0) or (nu == "g" and float(val_s) == 1000.0)):
            unit = "kg"
        return unit, val_s, nu
    return unit, None, None


class GioQuaTraiCayHCMAdapter(BaseSourceAdapter):
    """Normalize fruit & gift-basket listings from https://gioquatraicayhcm.com (VAT included)."""

    source_platform = "gioquatraicayhcm"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = True

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        path = str(raw_record.get("path") or "").strip()
        slug = path.strip("/")
        url = str(raw_record.get("url") or f"https://gioquatraicayhcm.com{path}").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        category_code, is_packaged = _classify(name, raw_cat)
        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": GIOQUATRAICAYHCM_SUPPLIER,
                "distributor": GIOQUATRAICAYHCM_SUPPLIER,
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
                    "platform": "gioquatraicayhcm_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"GQTCHCM-{slug[:56]}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://gioquatraicayhcm.com/{raw_cat}",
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
