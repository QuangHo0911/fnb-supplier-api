from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified public manufacturer branch offices from https://hutrapack.com/ & /gioi-thieu/
# NOTE: GPKD 0319614685 is a tax ID — NEVER place in phone!
HUTRAPACK_BRANCHES: dict[str, dict[str, Any]] = {
    "HCM": {
        "name": "Công ty TNHH Sản Xuất & Thương Mại HUTRAPACK (TP.HCM)",
        "supplier_role": "manufacturer",
        "city_code": "HCM",
        "address": "79 Lê Cao Lãng, P. Phú Thạnh, TP. Hồ Chí Minh",
        "phone": "+84396095890",
        "secondary_phones": ["+84869600842"],
        "website_url": "https://hutrapack.com",
        "source_platform": "hutrapack",
        "source_supplier_id": "hutrapack-hcm",
    },
    "HAN": {
        "name": "Công ty TNHH Sản Xuất & Thương Mại HUTRAPACK (Hà Nội)",
        "supplier_role": "manufacturer",
        "city_code": "HAN",
        "address": "75A Đường Nông Vụ, P. Phúc Lợi, Q. Long Biên, TP. Hà Nội",
        "phone": "+84396095890",
        "secondary_phones": ["+84869600842"],
        "website_url": "https://hutrapack.com",
        "source_platform": "hutrapack",
        "source_supplier_id": "hutrapack-han",
    },
    "DAD": {
        "name": "Công ty TNHH Sản Xuất & Thương Mại HUTRAPACK (Đà Nẵng)",
        "supplier_role": "manufacturer",
        "city_code": "DAD",
        "address": "260-262 Bắc Sơn, P. Hòa An, Q. Cẩm Lệ, TP. Đà Nẵng",
        "phone": "+84396095890",
        "secondary_phones": ["+84869600842"],
        "website_url": "https://hutrapack.com",
        "source_platform": "hutrapack",
        "source_supplier_id": "hutrapack-dad",
    },
}


def _clean_text(raw: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")).strip()


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>", "\n", raw, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    return unicodedata.normalize("NFC", html.unescape(text)).replace("\xa0", " ")


class HutrapackAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://hutrapack.com (HCM, HAN, DAD).

    HG-PACK-01: Empty paper/plastic cups, bowls, straws, and cold towels NEVER map vessel capacity
    (e.g., 500ml, 700ml, 16oz) into `net_content_value`!
    """

    source_platform = "hutrapack"
    source_type = SourceType.PUBLIC_WEB_API
    # Pages only say "hỗ trợ xuất hóa đơn VAT" without stating included/excluded or % -> price_includes_vat=None.
    source_price_includes_vat = False

    def __init__(self, *, region_code: str = "HCM", fetched_at: datetime | None = None) -> None:
        rc = region_code.strip().upper()
        if rc == "HN":
            rc = "HAN"
        if rc not in HUTRAPACK_BRANCHES:
            raise ValueError(f"Unsupported Hutrapack region_code: {region_code!r}")
        self.region_code = rc
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        full_txt = _strip_html(raw_record.get("short_description")) + "\n" + _strip_html(raw_record.get("description"))
        cats = raw_record.get("categories") or []
        cat_names = [_clean_text(c.get("name")) for c in cats if c.get("name")]
        raw_cat = " > ".join(cat_names) if cat_names else None

        # Zero-fabrication origin: only set VN when description explicitly mentions Việt Nam manufacture/origin.
        origin_iso = (
            "VN"
            if re.search(r"(?:xuất\s*xứ|sản\s*xuất\s+tại)\s*[:\s]+[^.\n]{0,30}việt\s*nam", full_txt, re.IGNORECASE)
            else None
        )

        prices = raw_record.get("prices") or {}
        p_str = str(prices.get("price") or "").strip()
        raw_price: int | None = int(p_str) if p_str.isdigit() and int(p_str) > 0 else None

        sku = _clean_text(raw_record.get("sku")) or f"HTP-{pid}"
        supplier = HUTRAPACK_BRANCHES[self.region_code]
        platform = f"hutrapack_{self.region_code.lower()}"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        return {
            "supplier": supplier,
            "distributor": supplier,
            "category_code": "kitchen_consumable",
            "product_name": name,
            "is_packaged": None,
            "brand_status": "house_brand",
            "brand": "Hutrapack",
            "unit": "pcs",
            "net_content_value": None,
            "net_content_unit": None,
            "vat_status": None,
            "vat_rate": None,
            "origin_country": origin_iso,
            "origin_region": "Việt Nam" if origin_iso == "VN" else None,
            "source": {
                "platform": platform,
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": raw_cat,
                "url": raw_record.get("permalink"),
                "api_endpoint": "https://hutrapack.com/wp-json/wc/store/v1/products",
                "price_includes_vat": None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
