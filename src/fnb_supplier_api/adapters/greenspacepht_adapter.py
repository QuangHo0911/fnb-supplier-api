from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on http://greenspacepht.com/ (Checker 3 Browser, host-verified):
# - Trade name: GreenSpace Store / GSS (no MST/legal entity published)
# - Address: 204D Sư Vạn Hạnh, P.9, Q.5, TP. Hồ Chí Minh
# - Primary: 0969 816 025 | Secondary: 0983 675 375, 0374 060 431
# - /chinh-sach/chinh-sach-xuat-hoa-don-vat-157.html verbatim:
#   "Gía bán lẻ trên toàn hệ thống chuỗi cửa hàng GSS đều đã bao gồm 5% VAT." -> price_includes_vat=True, vat_rate=5!
GREENSPACEPHT_SUPPLIER: dict[str, Any] = {
    "name": "GreenSpace Store (greenspacepht.com)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "204D Sư Vạn Hạnh, Phường 9, Quận 5, TP. Hồ Chí Minh",
    "phone": "+84969816025",
    "secondary_phones": ["+84983675375", "+84374060431"],
    "website_url": "http://greenspacepht.com",
    "source_platform": "greenspacepht",
    "source_supplier_id": "greenspacepht-hcm",
}

_ORIGIN_MAP: dict[str, str] = {
    "việt nam": "VN", "viet nam": "VN", "vn": "VN", "cao lãnh": "VN", "bến tre": "VN", "đà lạt": "VN",
    "mỹ": "US", "mĩ": "US", "usa": "US",
    "úc": "AU", "australia": "AU",
    "new zealand": "NZ", "newzealand": "NZ",
    "hàn quốc": "KR", "korea": "KR",
    "nhật bản": "JP", "nhật": "JP",
    "italia": "IT", "ý": "IT", "pháp": "FR",
    "nam phi": "ZA", "chile": "CL", "peru": "PE", "đài loan": "TW", "thái lan": "TH",
    "trung quốc": "CN", "nội địa trung quốc": "CN", "nội đia trung quốc": "CN",
    "hà lan": "NL", "ai cập": "EG",
    "tuynisia": "TN", "tunisia": "TN", "tunisian": "TN",
    "israel": "IL", "ixrael": "IL",
    "tây ban nha": "ES", "canada": "CA", "campuchia": "KH",
    "ấn độ": "IN", "thổ nhĩ kỳ": "TR", "thổ nhỹ kỳ": "TR",
}
_FALSE_ORIGIN_PHRASES = ("giống nhật", "giống mỹ", "giống úc", "giống thái", "giống đài loan")
_WEIGHT_RE = re.compile(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|g)(?!\w)", re.I)

# Verified live detail-page overrides (Checker 1 R1, host-verified):
_DETAIL_OVERRIDES: dict[str, dict[str, Any]] = {
    "hong-kem-treo-gio-da-lat-1021": {
        "unit": "box",
        "net_content_value": 500,
        "net_content_unit": "g",
    },
    "nho-kho-my-raisins-772": {
        "brand_status": "branded",
        "brand": "Sunview Raisins",
        "unit": "box",
        "net_content_value": 425,
        "net_content_unit": "g",
    },
}


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\ufeff]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _map_origin(raw_origin: str | None, name: str) -> str | None:
    low = _clean_text(raw_origin).lower()
    if low:
        if low in _ORIGIN_MAP:
            return _ORIGIN_MAP[low]
        # Compound origins like "THÁI LAN - VN" or "VN -NHẬT" -> do not guess single country.
        if "-" in low or "/" in low:
            return None
        return None
    nlow = _clean_text(name).lower()
    for p in _FALSE_ORIGIN_PHRASES:
        nlow = nlow.replace(p, " ")
    hits = {code for k, code in _ORIGIN_MAP.items() if re.search(rf"(?<!\w){re.escape(k)}(?!\w)", nlow)}
    return next(iter(hits)) if len(hits) == 1 else None


def _parse_weight(name: str) -> tuple[float | int | None, str | None]:
    matches = _WEIGHT_RE.findall(_clean_text(name))
    if not matches:
        return None, None
    raw_val, raw_unit = matches[-1]
    val_f = float(raw_val.replace(",", "."))
    val: float | int = int(val_f) if val_f.is_integer() else val_f
    unit = "kg" if raw_unit.lower() == "kg" else "g"
    return val, unit


def _classify(name_low: str) -> tuple[str, bool]:
    is_fresh_date = "chà là tươi" in name_low
    if re.search(r"\b(?:nước\s+ép|nước\s+nho|nước\s+cherry|nước\s+thần)\b", name_low):
        return "beverage_rtd", True
    if re.search(r"\b(?:vang\s+trắng|vang\s+đỏ|rượu|sữa\s+chua\s+sấy|lạp\s+xưởng|bánh)\b", name_low):
        return "other_packaged", True
    if "mật ong" in name_low and "vị mật ong" not in name_low:
        return "other_packaged", True
    if re.search(r"\bkẹo\b", name_low) and not re.search(r"\bnho\b.*\bkẹo\b", name_low):
        return "other_packaged", True
    if re.search(r"\b(?:giỏ\s+quà|hộp\s+quà|quà\s+tặng|quà\s+tết|combo\s+gss\d*|combo\s+yêu\s+thương)\b", name_low):
        return "other_packaged", True
    if re.search(
        r"\b(?:sấy|khô|treo\s+gió|sấy\s+treo|hồng\s+táo\s+tân\s+cương|táo\s+tàu|mơ\s+thổ\s+nh[ĩỹ]\s+kỳ|"
        r"hạt\s+macca|macca|hạt\s+chia|hạt\s+điều|hạt\s+bí|hạt\s+mix|hạt\s+dẻ|hạt\s+hạnh\s+nhân|óc\s+chó|kỷ\s+tử)\b",
        name_low,
    ):
        return "dried_legume_nut", True
    if "chà là" in name_low and not is_fresh_date:
        return "dried_legume_nut", True
    if "cà chua" in name_low:
        return "fresh_vegetable", False
    return "fresh_fruit", False


class GreenSpaceAdapter(BaseSourceAdapter):
    """Normalize SSR fruit listings from http://greenspacepht.com (VAT included, 5%)."""

    source_platform = "greenspacepht"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = True

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        slug = str(raw_record["slug"]).strip()
        name = _clean_text(raw_record.get("name"))
        url = str(raw_record.get("url") or f"http://greenspacepht.com/san-pham/{slug}.html").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        name_low = name.lower()
        category_code, is_packaged = _classify(name_low)
        override = _DETAIL_OVERRIDES.get(slug, {})
        net_val, net_unit = _parse_weight(name)
        unit = override.get("unit") or ("box" if (is_packaged and "hộp" in name_low) or "hộp" in name_low else "pack")
        if "net_content_value" in override:
            net_val = override["net_content_value"]
            net_unit = override["net_content_unit"]
        brand_status = override.get("brand_status", "unbranded")
        brand = override.get("brand")
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": GREENSPACEPHT_SUPPLIER,
                "distributor": GREENSPACEPHT_SUPPLIER,
                "category_code": category_code,
                "product_name": name,
                "is_packaged": is_packaged,
                "brand_status": brand_status,
                "brand": brand,
                "unit": unit,
                "net_content_value": net_val,
                "net_content_unit": net_unit,
                "vat_status": "taxable",
                "vat_rate": 5,
                "origin_country": _map_origin(raw_record.get("origin"), name),
                "origin_region": None,
                "source": {
                    "platform": "greenspacepht_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"GSS-{slug[:60]}",
                    "raw_category": "san-pham",
                    "url": url,
                    "api_endpoint": "http://greenspacepht.com/san-pham.html",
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
