from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified from https://mrrocoffee.vn homepage & JSON-LD (MST 0401919383 excluded per HG-CONTACT-01).
MRROCOFFEE_SUPPLIER: dict[str, Any] = {
    "name": "Công ty TNHH Sản xuất & Thương mại Vitali (Mr.Ro Coffee)",
    "supplier_role": "producer",
    "city_code": "DAD",
    "address": "Lô 46 B2-25 Phạm Đình Bân, P. Ngũ Hành Sơn, TP. Đà Nẵng",
    "phone": "+84905666911",
    "secondary_phones": [],
    "website_url": "https://mrrocoffee.vn",
    "source_platform": "mrrocoffee",
    "source_supplier_id": "mrrocoffee-dad",
}

_MEASURE_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(kg|g|gr)(?=$|[\s).,;/|*×x+\-])", re.I)
_MULTIPACK_SKU_RE = re.compile(r"(\d+)X(\d+(?:\.\d+)?)G\b", re.I)


def _clean_text(raw: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")).strip()


def _parse_coffee_pack(title: str, var_title: str, sku: str, category_code: str) -> tuple[str, str | None, str | None]:
    # HG-PACK-01: Phin inox equipment NEVER maps 170ml capacity or 20g shipping weight to net_content.
    if category_code == "kitchen_equipment":
        return "pcs", None, None
    # Drip-bag box: SKU encodes 8X10G = 80 g (avoid shipping weight grams=300 / 135).
    mp = _MULTIPACK_SKU_RE.search(sku)
    if mp and "phin giấy" in title.lower():
        from decimal import Decimal
        total = Decimal(mp.group(1)) * Decimal(mp.group(2))
        return "box", format(total.normalize(), "f"), "g"
    # Combo packs contain phin/glass alongside 1kg coffee -> parse coffee net weight only (NOT shipping grams 1025/1225!).
    if "combo" in title.lower():
        mm = _MEASURE_RE.search(var_title) or _MEASURE_RE.search(title)
        if mm:
            qty = mm.group(1).replace(",", ".")
            u = "kg" if mm.group(2).lower() == "kg" else "g"
            return "set", qty, u
        return "set", None, None
    mm = _MEASURE_RE.search(var_title) or _MEASURE_RE.search(title)
    if mm:
        qty = mm.group(1).replace(",", ".")
        u = "kg" if mm.group(2).lower() == "kg" else "g"
        return "bag", qty, u
    return "bag", None, None


class MrrocoffeeAdapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records from https://mrrocoffee.vn (DAD)."""

    source_platform = "mrrocoffee"
    source_type = SourceType.PUBLIC_WEB_API
    # No explicit VAT incl/excl or % policy found on mrrocoffee.vn -> price_includes_vat=None (SP-02).
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payloads_for_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        base_title = _clean_text(raw_record.get("title"))
        handle = _clean_text(raw_record.get("handle"))
        product_type = _clean_text(raw_record.get("product_type")) or None
        url = f"https://mrrocoffee.vn/products/{handle}" if handle else "https://mrrocoffee.vn"
        is_equipment = handle == "phin-inox-cao-cap" or base_title.lower().startswith("phin pha cà phê")
        category_code = "kitchen_equipment" if is_equipment else "coffee_tea"
        # Own roastery / manufacturer brand (verified on homepage legal docs).
        brand = "Mr.Ro Coffee"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        variants = raw_record.get("variants") or []
        payloads: list[dict[str, Any]] = []
        for v in variants:
            vid = str(v["id"])
            var_title = _clean_text(v.get("title"))
            name = (
                base_title
                if (not var_title or var_title.lower() == "default title" or var_title.lower() == base_title.lower())
                else f"{base_title} ({var_title})"
            )
            raw_sku = _clean_text(v.get("sku"))
            sku = raw_sku if raw_sku else f"MR-{pid}-V{vid}"
            unit, nc_val, nc_unit = _parse_coffee_pack(base_title, var_title, sku, category_code)
            p_raw = str(v.get("price") or "").strip().split(".")[0]
            raw_price: int | None = int(p_raw) if p_raw.isdigit() and int(p_raw) > 0 else None

            payloads.append(
                {
                    "supplier": MRROCOFFEE_SUPPLIER,
                    "distributor": MRROCOFFEE_SUPPLIER,
                    "category_code": category_code,
                    "product_name": name,
                    "is_packaged": True,
                    "brand_status": "branded",
                    "brand": brand,
                    "unit": unit,
                    "net_content_value": nc_val,
                    "net_content_unit": nc_unit,
                    "vat_status": None,
                    "vat_rate": None,
                    "origin_country": None if is_equipment else "VN",
                    "origin_region": None if is_equipment else "Việt Nam (rang đóng gói tại Đà Nẵng)",
                    "source": {
                        "platform": "mrrocoffee_dad",
                        "source_type": str(self.source_type),
                        "source_sku": sku,
                        "raw_category": product_type,
                        "url": url,
                        "api_endpoint": "https://mrrocoffee.vn/collections/all/products.json",
                        "price_includes_vat": None,
                        "raw_price": raw_price,
                        "fetched_at": fetched_iso,
                        "http_status": 200,
                    },
                }
            )
        return payloads

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        return self.to_raw_payloads_for_product(raw_record)[0]

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
