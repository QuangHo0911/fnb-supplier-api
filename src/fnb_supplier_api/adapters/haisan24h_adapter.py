from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter, resolve_frozen_protein_category, resolve_manufacturing_origin_iso2

# Verified public retailer contact details from https://haisan24h.com.vn/lien-he/
HAISAN24H_RETAILER: dict[str, Any] = {
    "name": "Công ty TNHH Hải Sản 24H",
    "supplier_role": "retailer",
    "city_code": "HAN",
    "address": "106 Đường Khương Đình, Q. Thanh Xuân, TP. Hà Nội",
    "phone": "+84978281862",
    "secondary_phones": [],
    "website_url": "https://haisan24h.com.vn",
    "source_platform": "haisan24h",
    "source_supplier_id": "haisan24h-han",
}

_ORIGIN_LINE_RE = re.compile(r"xuất\s*xứ\s*:\s*([^\n<|•]+)", re.IGNORECASE)
_PER_KG_RE = re.compile(r"(?:đ/kg|/kg|1\s*kg|mỗi\s*kg|bán\s*theo\s*kg)", re.IGNORECASE)

_TITLE_ORIGIN_MAP: tuple[tuple[re.Pattern[str], str, str], ...] = tuple(
    (re.compile(pat, re.IGNORECASE), iso, label)
    for pat, iso, label in (
        (r"\bcà\s+mau\b", "VN", "Cà Mau"),
        (r"\bquảng\s+ninh\b", "VN", "Quảng Ninh"),
        (r"\bphú\s+quốc\b", "VN", "Phú Quốc"),
        (r"\bsapa\b|\bsa\s+pa\b", "VN", "Sa Pa"),
        (r"\bsông\s+đà\b", "VN", "Sông Đà"),
        (r"\bkhánh\s+hòa\b", "VN", "Khánh Hòa"),
        (r"\bhạ\s+long\b", "VN", "Hạ Long"),
        (r"\bhàn\s+quốc\b", "KR", "Hàn Quốc"),
        (r"\bnhật\s+bản\b|\bhokkaido\b", "JP", "Nhật Bản"),
        (r"\bcanada\b", "CA", "Canada"),
        (r"\búc\b", "AU", "Úc"),
    )
)


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>", "\n", raw, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    return unicodedata.normalize("NFC", html.unescape(text)).replace("\xa0", " ")


def _clean_text(raw: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")).strip()


def _classify_category(name: str, cat_names: list[str], short_txt: str = "") -> str:
    nl = name.lower()
    sl = short_txt.lower()
    cats_low = {c.lower() for c in cat_names}
    if "chả mực" in nl or "mực 1 nắng" in nl or "mực một nắng" in nl:
        return "processed_seafood"
    # HG-CAT-01: pre-boiled frozen seafood ("đã luộc chín rồi cấp đông") belongs in processed_seafood (REQUIRED).
    if re.search(r"đã\s+luộc\s+chín|luộc\s+chín\s+rồi\s+cấp\s+đông", sl):
        return "processed_seafood"
    if (
        "hải sản đông lạnh" in cats_low
        or "đông lạnh" in nl
        or "ngộp" in nl
        or re.search(r"hàng\s+đông\s+lạnh,\s*cấp\s+đông", sl)
    ):
        return resolve_frozen_protein_category("frozen_seafood", name, None) or "frozen_seafood_bulk"
    return "fresh_seafood"


def _extract_origin(name: str, short_txt: str, full_txt: str = "") -> tuple[str | None, str | None]:
    # Never guess country for "Alaska" (crab/lobster sold as Canada/Russia/Norway/US mix).
    # Also guard "kiểu Hạ Long" (culinary style, NOT verified origin).
    if "kiểu hạ long" in full_txt.lower():
        return None, None
    m = _ORIGIN_LINE_RE.search(short_txt)
    if m:
        raw_o = re.sub(r"\s+", " ", m.group(1)).strip(" .;,")[:160]
        iso = resolve_manufacturing_origin_iso2(raw_o)
        return iso, raw_o
    for pat, iso, lbl in _TITLE_ORIGIN_MAP:
        if pat.search(name):
            return iso, lbl
    if re.search(r"bào\s+ngư\s+đông\s+lạnh\s+hàn\s+quốc", short_txt, re.IGNORECASE):
        return "KR", "Hàn Quốc"
    if re.search(r"khánh\s+hòa", short_txt, re.IGNORECASE) and "hùm xanh" in name.lower():
        return "VN", "Khánh Hòa"
    return None, None


class HaiSan24HAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records (simple + variations) from https://haisan24h.com.vn (Hà Nội)."""

    source_platform = "haisan24h"
    source_type = SourceType.PUBLIC_WEB_API
    # No VAT declaration for Hải Sản 24H itself (mentions inside descriptions compare competitor prices).
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def _build_payload(
        self,
        *,
        record: dict[str, Any],
        parent: dict[str, Any] | None,
    ) -> dict[str, Any]:
        meta_src = parent if parent is not None else record
        rid = str(record["id"])
        base_name = _clean_text(meta_src.get("name") or record.get("name"))
        var_label = _clean_text(record.get("variation")) if parent is not None else ""
        var_short = re.sub(r"^(?:size\s+cua|cỡ\s+cá)\s*:\s*", "", var_label, flags=re.IGNORECASE).strip()
        full_name = f"{base_name} ({var_short})" if var_short else base_name

        short_txt = _strip_html(meta_src.get("short_description"))
        full_txt = short_txt + "\n" + _strip_html(meta_src.get("description"))
        cats = meta_src.get("categories") or []
        cat_names = [_clean_text(c.get("name")) for c in cats if c.get("name")]
        raw_cat = " > ".join(cat_names) if cat_names else None

        cat_code = _classify_category(base_name, cat_names, short_txt)
        origin_iso, origin_region = _extract_origin(base_name, short_txt, full_txt)

        # Live audit confirmed 52/52 parents price per kg (variation labels describe fish/crab size grades per kg).
        if _PER_KG_RE.search(short_txt):
            unit, net_val, net_unit = "kg", 1.0, "kg"
        else:
            unit, net_val, net_unit = "pcs", None, None

        prices = record.get("prices") or {}
        p_str = str(prices.get("price") or "").strip()
        raw_price: int | None = int(p_str) if p_str.isdigit() and int(p_str) > 0 else None

        sku = _clean_text(record.get("sku")) or f"HS24-{rid}"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        return {
            "supplier": HAISAN24H_RETAILER,
            "distributor": HAISAN24H_RETAILER,
            "category_code": cat_code,
            "product_name": full_name,
            "is_packaged": None,
            "brand_status": "unbranded",
            "brand": None,
            "unit": unit,
            "net_content_value": net_val,
            "net_content_unit": net_unit,
            "vat_status": None,
            "vat_rate": None,
            "origin_country": origin_iso,
            "origin_region": origin_region,
            "source": {
                "platform": "haisan24h_han",
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": raw_cat,
                "url": record.get("permalink"),
                "api_endpoint": "https://haisan24h.com.vn/wp-json/wc/store/v1/products",
                "price_includes_vat": None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_raw_payloads_for_catalog(
        self,
        parents: list[dict[str, Any]],
        variations: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        parent_map = {int(p["id"]): p for p in parents}
        out: list[dict[str, Any]] = []
        for p in parents:
            if p.get("type") != "variable":
                out.append(self._build_payload(record=p, parent=None))
        for v in variations:
            parent_id = v.get("parent")
            parent = parent_map.get(int(parent_id)) if parent_id is not None else None
            if parent is None:
                continue
            out.append(self._build_payload(record=v, parent=parent))
        return out

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self._build_payload(record=raw_record, parent=None))
