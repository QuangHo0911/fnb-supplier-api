from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter, resolve_manufacturing_origin_iso2

# Verified from https://biogreen.com.vn/lien-he/
BIOGREEN_BRANCHES: dict[str, dict[str, Any]] = {
    "HCM": {
        "name": "Công ty TNHH Biogreen (TP.HCM)",
        "supplier_role": "manufacturer",
        "city_code": "HCM",
        "address": "1469/1A Khu phố 4, đường An Phú Đông 10, Phường An Phú Đông, TP. Hồ Chí Minh",
        "phone": "+84937016985",
        "secondary_phones": ["+84903836758"],
        "website_url": "https://biogreen.com.vn",
        "source_platform": "biogreen",
        "source_supplier_id": "biogreen-hcm",
    },
    "DAD": {
        "name": "Công ty TNHH Biogreen (Đà Nẵng)",
        "supplier_role": "manufacturer",
        "city_code": "DAD",
        "address": "167/ Tô Hiệu, TP. Đà Nẵng",
        "phone": "+84346822852",
        "secondary_phones": [],
        "website_url": "https://biogreen.com.vn",
        "source_platform": "biogreen",
        "source_supplier_id": "biogreen-dad",
    },
}

_ORIGIN_LINE_RE = re.compile(r"(?:xuất\s*xứ|sản\s*xuất\s+tại)\s*[:\s]+([^\n.,;]{2,40})", re.I)


def _clean_text(raw: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")).strip()


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>|</tr>|</div>", "\n", raw, flags=re.I)
    text = re.sub(r"</?(?:span|strong|b|em|i|a|u|small)[^>]*>", "", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return unicodedata.normalize("NFC", html.unescape(text)).replace("\xa0", " ")


def expand_biogreen_skus(
    items: list[dict[str, Any]],
    variations: list[dict[str, Any]],
) -> list[tuple[dict[str, Any], dict[str, Any] | None]]:
    """Expand variable parents into (parent, variation) pairs; keep simple items as (item, None)."""
    by_parent: dict[int, list[dict[str, Any]]] = {}
    for v in variations:
        pid = v.get("parent")
        if pid is not None:
            by_parent.setdefault(int(pid), []).append(v)

    expanded: list[tuple[dict[str, Any], dict[str, Any] | None]] = []
    for parent in items:
        pid = int(parent["id"])
        pvars = by_parent.get(pid)
        if pvars:
            for v in pvars:
                expanded.append((parent, v))
        elif parent.get("type") != "variable":
            expanded.append((parent, None))
    return expanded


class BiogreenAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://biogreen.com.vn (HCM, DAD).

    HG-PACK-01: Empty paper/bagasse cups, bowls, boxes, straws, bags, and cutlery NEVER map vessel
    capacity (e.g., 500ml, 750ml, 1500ml, 12oz) into `net_content_value`.
    Duplicate variation SKUs upstream (e.g. `ong-hut-giay-nau-6x200mm`) are always disambiguated
    with the Woo variation ID (`{sku}-V{vid}`).
    """

    source_platform = "biogreen"
    source_type = SourceType.PUBLIC_WEB_API
    # No VAT incl/excl or % disclosed in API/policies -> price_includes_vat=None (SP-02).
    source_price_includes_vat = False

    def __init__(self, *, region_code: str = "HCM", fetched_at: datetime | None = None) -> None:
        rc = region_code.strip().upper()
        if rc not in BIOGREEN_BRANCHES:
            raise ValueError(f"Unsupported Biogreen region_code: {region_code!r}")
        self.region_code = rc
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any], variation: dict[str, Any] | None = None) -> dict[str, Any]:
        pid = str(raw_record["id"])
        base_name = _clean_text(raw_record.get("name"))
        if variation is not None:
            vid = str(variation["id"])
            var_label = _clean_text(variation.get("variation"))
            name = f"{base_name} ({var_label})" if var_label else base_name
            raw_sku = _clean_text(variation.get("sku"))
            # Always append variation ID to guarantee uniqueness against duplicate upstream SKUs.
            sku = f"{raw_sku}-V{vid}" if raw_sku else f"BGR-{pid}-V{vid}"
            prices = variation.get("prices") or {}
            url = variation.get("permalink") or raw_record.get("permalink")
        else:
            name = base_name
            raw_sku = _clean_text(raw_record.get("sku"))
            sku = f"{raw_sku}-P{pid}" if raw_sku else f"BGR-{pid}"
            prices = raw_record.get("prices") or {}
            url = raw_record.get("permalink")

        full_txt = _strip_html(raw_record.get("short_description")) + "\n" + _strip_html(raw_record.get("description"))
        cats = raw_record.get("categories") or []
        cat_names = [_clean_text(c.get("name")) for c in cats if c.get("name")]
        raw_cat = " > ".join(cat_names) if cat_names else None

        category_code = "kitchen_equipment" if re.search(r"\bthớt\b", base_name, re.I) else "kitchen_consumable"

        # Zero-fabrication origin: only emit ISO-2 when explicit Xuất xứ / Sản xuất tại matches 1 country.
        origin_iso = None
        origin_region = None
        for m in _ORIGIN_LINE_RE.finditer(full_txt):
            cand = _clean_text(m.group(1)).strip(" .,;")
            code = resolve_manufacturing_origin_iso2(cand)
            if code is not None:
                origin_iso = code
                origin_region = "Việt Nam" if code == "VN" else cand
                break

        p_str = str(prices.get("price") or "").strip()
        raw_price: int | None = int(p_str) if p_str.isdigit() and int(p_str) > 0 else None

        supplier = BIOGREEN_BRANCHES[self.region_code]
        platform = f"biogreen_{self.region_code.lower()}"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        return {
            "supplier": supplier,
            "distributor": supplier,
            "category_code": category_code,
            "product_name": name,
            "is_packaged": None,
            "brand_status": "house_brand",
            "brand": "Biogreen",
            "unit": "pcs",
            "net_content_value": None,
            "net_content_unit": None,
            "vat_status": None,
            "vat_rate": None,
            "origin_country": origin_iso,
            "origin_region": origin_region,
            "source": {
                "platform": platform,
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": raw_cat,
                "url": url,
                "api_endpoint": "https://biogreen.com.vn/wp-json/wc/store/v1/products",
                "price_includes_vat": None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
