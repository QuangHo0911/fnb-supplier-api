from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://traicaytonyteo.com/ (Checker 3 Browser, host-verified):
# - CÔNG TY TNHH XNK K & H (ĐKKD: 0317221671)
# - Address: 153/12 Quốc Lộ 13, Phường 26, Quận Bình Thạnh, TP. Hồ Chí Minh
# - Primary: 0963 913 132 | Secondary: 096 1817 881, 0777998859
# - VAT inclusion not stated -> None (SP-02).
TONYTEO_SUPPLIER: dict[str, Any] = {
    "name": "Tony Tèo Fruit (Công ty TNHH XNK K & H)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "153/12 Quốc Lộ 13, Phường 26, Quận Bình Thạnh, TP. Hồ Chí Minh",
    "phone": "+84963913132",
    "secondary_phones": ["+84961817881", "+84777998859"],
    "website_url": "https://traicaytonyteo.com",
    "source_platform": "traicaytonyteo",
    "source_supplier_id": "traicaytonyteo-hcm",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("việt nam", "đà lạt", "lâm đồng", "miền tây", "bến tre", "tiền giang", "ninh thuận")),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
    ("NZ", ("new zealand",)),
    ("KR", ("hàn quốc",)),
    ("JP", ("nhật bản", "nhật")),
    ("CN", ("trung quốc",)),
    ("TW", ("đài loan",)),
    ("TH", ("thái lan",)),
    ("ZA", ("nam phi",)),
    ("CL", ("chile",)),
    ("EG", ("ai cập",)),
)
_FALSE_ORIGIN_PHRASES = (
    "giống nhật", "giống mỹ", "giống úc", "giống thái", "giống đài loan", "giống hàn quốc",
    "ổi đài loan", "xoài đài loan", "mít thái", "xoài úc", "dưa hấu mỹ", "hắc mỹ nhân",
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


class TonyTeoAdapter(BaseSourceAdapter):
    """Normalize fruit & gift-basket listings from https://traicaytonyteo.com (HCM)."""

    source_platform = "traicaytonyteo"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        slug = str(raw_record["slug"]).strip()
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        url = str(raw_record.get("url") or f"https://traicaytonyteo.com/{slug}").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        is_gift = raw_cat == "gio-trai-cay-nhap-khau" or bool(re.search(r"\b(?:giỏ\s+|hộp\s+quà|quà\s+tặng|quà\s+tết|sấy|khô)\b", name.lower()))
        category_code = ("dried_legume_nut" if ("sấy" in name.lower() or "khô" in name.lower()) else "other_packaged") if is_gift else "fresh_fruit"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": TONYTEO_SUPPLIER,
                "distributor": TONYTEO_SUPPLIER,
                "category_code": category_code,
                "product_name": name,
                "is_packaged": is_gift,
                "brand_status": "unbranded",
                "brand": None,
                "unit": "box" if is_gift else "pack",
                "net_content_value": None,
                "net_content_unit": None,
                "vat_status": None,
                "vat_rate": None,
                "origin_country": _extract_origin(name),
                "origin_region": None,
                "source": {
                    "platform": "traicaytonyteo_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"TONY-{slug[:58]}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://traicaytonyteo.com/{raw_cat}",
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
