from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://grandmarket.vn/ (Checker 3 Browser, host-verified):
# - HỘ KINH DOANH GRAND MARKET (MST: 8348122964-002, ĐKKD: 41X8050325)
# - Address: 581/36/12 Trường Chinh, P. Tân Sơn Nhì, Q. Tân Phú, TP.HCM
# - Hotline: 0907962833 -> +84907962833
# - VAT inclusion not stated -> None (SP-02).
GRANDMARKET_SUPPLIER: dict[str, Any] = {
    "name": "Grand Market (Hộ Kinh Doanh Grand Market)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "581/36/12 Trường Chinh, Phường Tân Sơn Nhì, Quận Tân Phú, TP. Hồ Chí Minh",
    "phone": "+84907962833",
    "website_url": "https://grandmarket.vn",
    "source_platform": "grandmarket",
    "source_supplier_id": "grandmarket-hcm",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("việt nam", "đà lạt", "lâm đồng", "miền tây")),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
    ("NZ", ("new zealand",)),
    ("KR", ("hàn quốc",)),
    ("JP", ("nhật bản", "nhật")),
    ("ZA", ("nam phi",)),
    ("CL", ("chile",)),
    ("FR", ("pháp",)),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _extract_origin(name: str) -> str | None:
    cleaned = _clean_text(name).lower()
    hits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", cleaned) for k in kws)}
    return next(iter(hits)) if len(hits) == 1 else None


def _classify(name: str, raw_cat: str) -> tuple[str, bool]:
    if raw_cat in ("trai-cay-say-dac-biet", "cac-loai-hat-dinh-duong"):
        return "dried_legume_nut", True
    if raw_cat in ("gio-trai-cay-nhap-khau-cao-cap", "khay-hop-trai-cay-nhap-khau"):
        return "other_packaged", True
    return "fresh_fruit", False


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    unit = "box" if ("hộp" in low or "giỏ" in low) else ("tray" if "khay" in low else "pack")
    m = re.search(r"(?<![\d.\-–])(\d+(?:[.,]\d+)?)\s*(kg|gram|gr|g)(?!\w)", low)
    if m:
        nu = "g" if m.group(2) in ("gram", "gr", "g") else "kg"
        return unit, m.group(1).replace(",", "."), nu
    return unit, None, None


class GrandMarketAdapter(BaseSourceAdapter):
    """Normalize static SSR produce listings from https://grandmarket.vn (HCM)."""

    source_platform = "grandmarket"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        slug = str(raw_record["slug"]).strip()
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        url = str(raw_record.get("url") or f"https://grandmarket.vn/{slug}").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        category_code, is_packaged = _classify(name, raw_cat)
        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": GRANDMARKET_SUPPLIER,
                "distributor": GRANDMARKET_SUPPLIER,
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
                    "platform": "grandmarket_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"GMKT-{slug[:58]}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://grandmarket.vn/{raw_cat}",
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
