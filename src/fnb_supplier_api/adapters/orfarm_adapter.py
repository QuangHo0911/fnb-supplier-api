from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://orfarm.com.vn/ (Checker 3 Browser, host-verified):
# - Công ty CP Thủy Thiên Nhu (MST: 0106357507, HQ Hà Nội)
# - HCM online-only warehouse: Đường Sơn Kỳ, phường Sơn Kỳ, quận Tân Phú, TP.HCM
# - HCM phone: +84917079395 | Secondary: +842839305527
# - VAT inclusion/exclusion not published -> None (SP-02).
# - Note: product detail pages sometimes mismatch unit ("Túi 100gr" vs "89.000đ/kg") -> keep unit='pack', net_content=None unless unambiguous in title.
ORFARM_SUPPLIER: dict[str, Any] = {
    "name": "ORFARM - Kho TP.HCM (Công ty CP Thủy Thiên Nhu)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "Đường Sơn Kỳ, Phường Sơn Kỳ, Quận Tân Phú, TP. Hồ Chí Minh",
    "phone": "+84917079395",
    "secondary_phones": ["+842839305527"],
    "website_url": "https://orfarm.com.vn",
    "source_platform": "orfarm",
    "source_supplier_id": "orfarm-hcm",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("đà lạt", "việt nam", "hữu cơ em green", "đà lạt gap", "bình thuận")),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
    ("NZ", ("new zealand", "new zealnd")),
    ("ZA", ("nam phi",)),
    ("KR", ("hàn quốc",)),
    ("JP", ("nhật bản",)),
    ("FR", ("pháp",)),
)
_FALSE_ORIGIN_PHRASES = ("đậu hà lan", "bắp mỹ", "giống nhật", "giống mỹ", "cải bó xôi", "bí nhật")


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


def _classify(name: str, raw_cat: str, url: str = "") -> tuple[str, bool]:
    nm = _clean_text(name).lower()
    rc = _clean_text(raw_cat).lower()
    ul = url.lower()
    if re.search(r"\b(?:đông\s+lạnh|dong-lanh)\b", f"{nm} {ul}"):
        return "frozen_produce", True
    if re.search(r"\bkhô\b", nm):
        return "dried_legume_nut", True
    if "gao-huu-co" in rc or re.search(r"\bgạo\b", nm):
        return "rice_grain", True
    if "hoa-qua" in rc:
        return "fresh_fruit", False
    if "dọc mùng" in nm:
        return "fresh_vegetable", False
    if "rau-thao-duoc" in rc or re.search(r"\b(?:húng|ngò|bạc\s+hà|thì\s+là|hương\s+thảo|tía\s+tô|kinh\s+giới|lá\s+lốt)\b", nm):
        return "fresh_herb", False
    if re.search(r"\bnấm\b", nm):
        return "fresh_mushroom", False
    return "fresh_vegetable", False


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    m = re.search(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g)(?!\w)", low)
    if m:
        val_s = m.group(1).replace(",", ".")
        ru = m.group(2)
        nu = "g" if ru in ("gr", "gram", "g") else "kg"
        unit = "kg" if (nu == "kg" and float(val_s) == 1.0) else "pack"
        return unit, val_s, nu
    return "pack", None, None


class OrfarmAdapter(BaseSourceAdapter):
    """Normalize Schema.org produce records from https://orfarm.com.vn (HCM warehouse)."""

    source_platform = "orfarm"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        url = str(raw_record.get("url") or "https://orfarm.com.vn").strip()
        m_id = re.search(r"-p(\d+)\.html", url)
        pid = m_id.group(1) if m_id else re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40]
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        category_code, is_packaged = _classify(name, raw_cat, url)
        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": ORFARM_SUPPLIER,
                "distributor": ORFARM_SUPPLIER,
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
                    "platform": "orfarm_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"ORF-{pid}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": f"https://orfarm.com.vn/{raw_cat}",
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
