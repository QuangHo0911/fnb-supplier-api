from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified from https://zinfood.com/pages/about-us & footer (no MST published on contact block).
ZINFOOD_SUPPLIERS: dict[str, dict[str, Any]] = {
    "HCM": {
        "name": "CÔNG TY TNHH ZIN FOOD SÀI GÒN (HCM)",
        "supplier_role": "wholesaler",
        "city_code": "HCM",
        "address": "Số 69, đường số 18, Phường Hiệp Bình, TP. Hồ Chí Minh",
        "phone": "+84823005005",
        "secondary_phones": ["+84914295005"],
        "website_url": "https://zinfood.com",
        "source_platform": "zinfood",
        "source_supplier_id": "zinfood-hcm",
    },
    "HAN": {
        "name": "CÔNG TY TNHH ZIN FOOD SÀI GÒN — Miền Bắc (Hà Nội)",
        "supplier_role": "wholesaler",
        "city_code": "HAN",
        "address": "C13-LK6, ô số 22, KĐT mới Hai bên đường Lê Trọng Tấn, Phường Dương Nội, TP. Hà Nội",
        "phone": "+84822003003",
        "secondary_phones": [],
        "website_url": "https://zinfood.com",
        "source_platform": "zinfood",
        "source_supplier_id": "zinfood-han",
    },
    "DAD": {
        "name": "CÔNG TY TNHH ZIN FOOD SÀI GÒN — Miền Trung (Đà Nẵng)",
        "supplier_role": "wholesaler",
        "city_code": "DAD",
        "address": "Số 22, Đường Bàu Mạc 23, Phường Liên Chiểu, TP. Đà Nẵng",
        "phone": "+84366005005",
        "secondary_phones": [],
        "website_url": "https://zinfood.com",
        "source_platform": "zinfood",
        "source_supplier_id": "zinfood-dad",
    },
}


def _clean_text(raw: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")).strip()


def _classify_category(title: str, product_type: str) -> str:
    low = title.lower()
    pt = product_type.lower()

    # HG-CAT-01: fast-food / cheese / processed / dried / cured NEVER enter frozen_*_bulk!
    if "phô mai" in low:
        return "butter_cheese"
    if re.search(r"(?:xúc\s+xích|bò\s+viên)", low):
        return "processed_meat"
    if re.search(r"(?:tôm\s+viên|chả\s+cá|cá\s+trích\s+ép\s+trứng|mực\s+khô|mực\s+một\s+nắng)", low):
        return "processed_seafood"
    if "đồ ăn nhanh" in pt or re.search(r"(?:khoai\s+tây|khoai\s+lang\s+kén|rau\s+củ\s+viên|sủi\s+cảo)", low):
        return "frozen_prepared_food"
    if "hải sản" in pt or re.search(r"\b(?:cá|mực|tôm|cua|bạch\s+tuộc|sò|ốc|bào\s+ngư|bè\s+bề)\b", low):
        return "frozen_seafood_bulk"
    if any(k in pt for k in ("thịt bò", "thịt heo", "thịt gà", "thịt trâu", "thịt cừu")):
        return "frozen_meat_bulk"
    return "other_packaged"


def _extract_origin(title: str, product_type: str) -> tuple[str | None, str | None]:
    low = f"{title} {product_type}".lower()
    if "bò úc" in low:
        return "AU", "Úc"
    if re.search(r"trâu\s+ấn\b", low):
        return "IN", "Ấn Độ"
    return None, None


class ZinfoodAdapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records from https://zinfood.com (HCM, HAN, DAD)."""

    source_platform = "zinfood"
    source_type = SourceType.PUBLIC_WEB_API
    # No VAT incl/excl/% policy published on storefront -> price_includes_vat=None (SP-02).
    source_price_includes_vat = False

    def __init__(self, *, region_code: str = "HCM", fetched_at: datetime | None = None) -> None:
        rc = region_code.strip().upper()
        if rc == "HN":
            rc = "HAN"
        if rc not in ZINFOOD_SUPPLIERS:
            raise ValueError(f"Unsupported Zin Food region_code: {region_code!r}")
        self.region_code = rc
        self.supplier = ZINFOOD_SUPPLIERS[rc]
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payloads_for_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        base_title = _clean_text(raw_record.get("title"))
        handle = _clean_text(raw_record.get("handle"))
        product_type = _clean_text(raw_record.get("product_type"))
        url = f"https://zinfood.com/products/{handle}" if handle else "https://zinfood.com"
        category_code = _classify_category(base_title, product_type)
        origin_iso, origin_region = _extract_origin(base_title, product_type)
        # SP-01: vendor="Zin Food" is importer/wholesaler, NOT manufacturer brand.
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        plat = f"zinfood_{'hn' if self.region_code == 'HAN' else self.region_code.lower()}"

        payloads: list[dict[str, Any]] = []
        for v in raw_record.get("variants") or []:
            vid = str(v["id"])
            var_title = _clean_text(v.get("title"))
            name = (
                base_title
                if (not var_title or var_title.lower() in ("default title", base_title.lower()))
                else f"{base_title} ({var_title})"
            )
            raw_sku = _clean_text(v.get("sku"))
            sku = raw_sku if raw_sku else f"ZF-{pid}-V{vid}"
            p_raw = str(v.get("price") or "").strip().split(".")[0]
            raw_price: int | None = int(p_raw) if p_raw.isdigit() and int(p_raw) > 0 else None

            payloads.append(
                {
                    "supplier": self.supplier,
                    "distributor": self.supplier,
                    "category_code": category_code,
                    "product_name": name,
                    # Bulk unbranded raw cuts are NOT pre-branded packaged SKUs.
                    "is_packaged": False if category_code.endswith("_bulk") else True,
                    "brand_status": "unbranded",
                    "brand": None,
                    "unit": "pcs",
                    "net_content_value": None,
                    "net_content_unit": None,
                    "vat_status": None,
                    "vat_rate": None,
                    "origin_country": origin_iso,
                    "origin_region": origin_region,
                    "source": {
                        "platform": plat,
                        "source_type": str(self.source_type),
                        "source_sku": sku,
                        "raw_category": product_type or None,
                        "url": url,
                        "api_endpoint": "https://zinfood.com/collections/all/products.json",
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
