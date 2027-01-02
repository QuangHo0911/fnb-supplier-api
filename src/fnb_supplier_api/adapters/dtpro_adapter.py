from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://dt-pro.vn/ (Checker 3 Browser, host-verified):
# - CÔNG TY TNHH DT-PRO (MST: 0314820412)
# - Address: 309-311 Hoàng Diệu, Phường Khánh Hội, TP.HCM
# - Primary: 0989503794 | Secondary: 0917181794
# - https://dt-pro.vn/chinh-sach-viet-hoa-don-vat-5 verbatim:
#   "(giá bán hàng trên web chưa bao gồm 5% VAT)" -> price_includes_vat=False, vat_rate=0.05!
DTPRO_SUPPLIER: dict[str, Any] = {
    "name": "DT-PRO (Công ty TNHH DT-PRO)",
    "supplier_role": "wholesaler",
    "city_code": "HCM",
    "address": "309-311 Hoàng Diệu, Phường Khánh Hội, TP. Hồ Chí Minh",
    "phone": "+84989503794",
    "secondary_phones": ["+84917181794"],
    "website_url": "https://dt-pro.vn",
    "source_platform": "dtpro",
    "source_supplier_id": "dtpro-hcm",
}

_UNIT_MAP: dict[str, str] = {
    "kg": "kg", "g": "pack", "hộp": "box", "thùng": "carton", "khay": "tray",
    "vỉ": "tray", "túi": "pack", "gói": "pack", "trái": "pcs", "quả": "pcs",
    "giỏ": "box", "chai": "bottle", "lon": "can", "lốc": "box",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("việt nam", "đà lạt", "lâm đồng", "hòa lộc", "tân triều", "bến tre", "tiền giang", "ninh thuận")),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
    ("NZ", ("new zealand",)),
    ("KR", ("hàn quốc", "hq")),
    ("JP", ("nhật bản", "nhật")),
    ("FR", ("pháp",)),
    ("TH", ("thái lan",)),
    ("IL", ("israel",)),
    ("MY", ("malaysia",)),
    ("ZA", ("nam phi",)),
    ("IN", ("ấn độ",)),
    ("EG", ("ai cập",)),
    ("BE", ("bỉ",)),
    ("CL", ("chile",)),
    ("TR", ("thổ nhĩ kỳ",)),
    ("CN", ("trung quốc",)),
    ("TW", ("đài loan",)),
)
_FALSE_ORIGIN_PHRASES = (
    "giống mỹ", "giống nhật", "giống úc", "giống thái", "giống đài loan",
    "ổi đài loan", "bắp mỹ", "mít thái", "dưa hấu mỹ", "xoài úc", "hồng giòn nhật",
    "lê hàn quốc", "nho mỹ",
)
# Wait — keep "hàn quốc" / "mỹ" on imported fruits! Only remove cultivar phrases.
_FALSE_ORIGIN_PHRASES = (
    "giống mỹ", "giống nhật", "giống úc", "giống thái", "giống đài loan",
    "ổi đài loan", "bắp mỹ", "mít thái", "dưa hấu mỹ", "xoài úc",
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


def _classify(name: str) -> tuple[str, bool]:
    nm = _clean_text(name).lower()
    if "nho kẹo" in nm:
        return "fresh_fruit", False
    if re.search(r"\b(?:giỏ\s+quà|hộp\s+quà|quà\s+tặng|quà\s+tết|combo|set\s+|sấy|khô|hạt\s+dinh\s+dưỡng|hạt\s+hạnh\s+nhân|hạt\s+óc\s+chó|hạt\s+điều|hạt\s+macca|hạt\s+dẻ\s+cười|chà\s+là|mứt|kẹo|nước\s+ép|mật\s+ong|đông\s+lạnh|cấp\s+đông)\b", nm):
        if re.search(r"\b(?:sấy|khô|chà\s+là|hạt\s+)\b", nm):
            return "dried_legume_nut", True
        return "other_packaged", True
    return "fresh_fruit", False


def _parse_unit_and_content(name: str, uom: str | None) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    ulow = _clean_text(uom).lower()
    unit = _UNIT_MAP.get(ulow, "pack")
    if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|gram|gr|g)?\s*[-–]\s*\d+(?:[.,]\d+)?\s*(?:kg|gram|gr|g)(?!\w)", low):
        return unit, None, None
    m = re.search(r"(?<![\d.\-–])(\d+(?:[.,]\d+)?)\s*(kg|gram|gr|g)(?!\w)", low)
    if m:
        val_s = m.group(1).replace(",", ".")
        ru = m.group(2)
        nu = "g" if ru in ("gram", "gr", "g") else "kg"
        return unit, val_s, nu
    if unit == "kg":
        return "kg", "1", "kg"
    return unit, None, None


class DtProAdapter(BaseSourceAdapter):
    """Normalize SSR fruit catalog from https://dt-pro.vn (VAT excluded, 5%)."""

    source_platform = "dtpro"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        slug = str(raw_record["slug"]).strip()
        name = _clean_text(raw_record.get("name"))
        url = str(raw_record.get("url") or f"https://dt-pro.vn/{slug}").strip()
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        category_code, is_packaged = _classify(name)
        unit, nc_val, nc_unit = _parse_unit_and_content(name, raw_record.get("uom"))
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": DTPRO_SUPPLIER,
                "distributor": DTPRO_SUPPLIER,
                "category_code": category_code,
                "product_name": name,
                "is_packaged": is_packaged,
                "brand_status": "unbranded",
                "brand": None,
                "unit": unit,
                "net_content_value": nc_val,
                "net_content_unit": nc_unit,
                "vat_status": "taxable",
                "vat_rate": 5,
                "origin_country": _extract_origin(name),
                "origin_region": None,
                "source": {
                    "platform": "dtpro_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"DTPRO-{slug[:60]}",
                    "raw_category": "san-pham",
                    "url": url,
                    "api_endpoint": "https://dt-pro.vn/san-pham",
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
