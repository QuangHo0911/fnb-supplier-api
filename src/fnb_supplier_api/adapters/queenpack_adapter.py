from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter, resolve_manufacturing_origin_iso2

# Verified from https://www.queenpack.com.vn/lien-he/
# NOTE: GPDKKD 0108316471 is a business registration/tax code — NEVER place in phone!
QUEENPACK_BRANCHES: dict[str, dict[str, Any]] = {
    "HAN": {
        "name": "CÔNG TY TNHH QUEEN PACK (Hà Nội)",
        "supplier_role": "manufacturer",
        "city_code": "HAN",
        "address": "24 Nguyễn Văn Hưởng, tổ 6, phường Giang Biên, Long Biên, Hà Nội",
        "phone": "+84853886622",
        "secondary_phones": ["+84983868514", "+84985213855"],
        "website_url": "https://www.queenpack.com.vn",
        "source_platform": "queenpack",
        "source_supplier_id": "queenpack-han",
    },
    "HCM": {
        "name": "CÔNG TY TNHH QUEEN PACK (CN TP.HCM)",
        "supplier_role": "manufacturer",
        "city_code": "HCM",
        "address": "127 Lê Văn Chí, Linh Xuân, TP. Hồ Chí Minh",
        "phone": "+84853886622",
        "secondary_phones": ["+84983868514", "+84985213855"],
        "website_url": "https://www.queenpack.com.vn",
        "source_platform": "queenpack",
        "source_supplier_id": "queenpack-hcm",
    },
}

_ORIGIN_LINE_RE = re.compile(r"(?:xuất\s*xứ|sản\s*xuất\s+tại)\s*[:\s]+([^\n.,;]{2,40})", re.I)
_VAT_EXCL_RE = re.compile(r"chưa\s+(?:bao\s+)?gồm[^.\n]{0,45}vat[^.\n]{0,15}", re.I)
_MADE_IN_VN_RE = re.compile(r"made\s+in\s+viet\s*nam", re.I)


def _clean_text(raw: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")).strip()


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>|</tr>|</div>", "\n", raw, flags=re.I)
    text = re.sub(r"</?(?:span|strong|b|em|i|a|u|small)[^>]*>", "", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return unicodedata.normalize("NFC", html.unescape(text)).replace("\xa0", " ")


class QueenpackAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://www.queenpack.com.vn (HAN, HCM).

    HG-PACK-01: Empty paper/bagasse/aluminum/mica cups, bowls, food boxes, bags, and molds
    NEVER map vessel capacity (e.g., 250ml, 480ml, 1000ml, 1400ml) into `net_content_value`.
    """

    source_platform = "queenpack"
    source_type = SourceType.PUBLIC_WEB_API
    # No VAT incl/excl or % disclosed in API/lien-he -> price_includes_vat=None (SP-02).
    source_price_includes_vat = False

    def __init__(self, *, region_code: str = "HAN", fetched_at: datetime | None = None) -> None:
        rc = region_code.strip().upper()
        if rc == "HN":
            rc = "HAN"
        if rc not in QUEENPACK_BRANCHES:
            raise ValueError(f"Unsupported Queenpack region_code: {region_code!r}")
        self.region_code = rc
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        full_txt = _strip_html(raw_record.get("short_description")) + "\n" + _strip_html(raw_record.get("description"))
        cats = raw_record.get("categories") or []
        cat_names = [_clean_text(c.get("name")) for c in cats if c.get("name")]
        raw_cat = " > ".join(cat_names) if cat_names else None

        origin_iso = None
        origin_region = None
        for m in _ORIGIN_LINE_RE.finditer(full_txt):
            cand = _clean_text(m.group(1)).strip(" .,;")
            code = resolve_manufacturing_origin_iso2(cand)
            if code is not None:
                origin_iso = code
                origin_region = "Việt Nam" if code == "VN" else cand
                break
        if origin_iso is None and _MADE_IN_VN_RE.search(full_txt):
            origin_iso = "VN"
            origin_region = "Việt Nam"

        short_txt = _strip_html(raw_record.get("short_description"))
        is_per_kg_bag = bool(re.match(r"^1\s*kg\b", name, re.I) or re.search(r"giá\s*/\s*kg", short_txt, re.I))
        unit = "kg" if is_per_kg_bag else "pcs"
        nc_val = "1" if is_per_kg_bag else None
        nc_unit = "kg" if is_per_kg_bag else None

        prices = raw_record.get("prices") or {}
        p_str = str(prices.get("price") or "").strip()
        raw_price: int | None = int(p_str) if p_str.isdigit() and int(p_str) > 0 else None

        price_includes_vat: bool | None = None
        vat_status: str | None = None
        vat_rate: int | None = None
        if raw_price is not None:
            vm = _VAT_EXCL_RE.search(full_txt)
            if vm:
                vtxt = vm.group(0)
                price_includes_vat = False
                if re.search(r"\b10\s*%", vtxt):
                    vat_status = "taxable"
                    vat_rate = 10
                elif re.search(r"\b8\s*%", vtxt):
                    vat_status = "taxable"
                    vat_rate = 8

        raw_sku = _clean_text(raw_record.get("sku"))
        sku = f"{raw_sku}-P{pid}" if raw_sku else f"QP-{pid}"
        supplier = QUEENPACK_BRANCHES[self.region_code]
        platform = f"queenpack_{self.region_code.lower()}"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        return {
            "supplier": supplier,
            "distributor": supplier,
            "category_code": "kitchen_consumable",
            "product_name": name,
            "is_packaged": None,
            "brand_status": "house_brand",
            "brand": "Queen Pack",
            "unit": unit,
            "net_content_value": nc_val,
            "net_content_unit": nc_unit,
            "vat_status": vat_status,
            "vat_rate": vat_rate,
            "origin_country": origin_iso,
            "origin_region": origin_region,
            "source": {
                "platform": platform,
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": raw_cat,
                "url": raw_record.get("permalink"),
                "api_endpoint": "https://www.queenpack.com.vn/wp-json/wc/store/v1/products",
                "price_includes_vat": price_includes_vat,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
