from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified public wholesaler contact details from https://tongkhonuockhoang.vn/lien-he/
TKNK_WHOLESALER: dict[str, Any] = {
    "name": "Công ty TNHH Thương Mại và Dịch Vụ Sơn Hùng Phát",
    "supplier_role": "wholesaler",
    "city_code": "HAN",
    "address": "104 Nhà D7 Tập thể Thành Công, P. Thành Công, Q. Ba Đình, TP. Hà Nội",
    "phone": "+84916426968",
    "secondary_phones": ["+842437726697"],
    "website_url": "https://tongkhonuockhoang.vn",
    "source_platform": "tongkhonuockhoang",
    "source_supplier_id": "tongkhonuockhoang-han",
}

_BRAND_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pat, re.IGNORECASE), canonical)
    for pat, canonical in (
        (r"\bla\s*vie\b", "La Vie"),
        (r"\baquafina\b", "Aquafina"),
        (r"\brevive\b", "Revive"),
        (r"\bth\s+true\s+water\b|\bth\s+premium\b", "TH True Water"),
        (r"\bquang\s+hanh\b", "Quang Hanh"),
        (r"\btiền\s+hải\b", "Tiền Hải"),
        (r"\bvital\b", "Vital"),
        (r"\bmiru\b", "Miru"),
        (r"\bocany\b", "Ocany"),
        (r"\b(?:chanh\s+(?:dây|tươi|muối)\s+)?leo\b", "Leo"),
        (r"\bheineken\b|\bheiniken\b", "Heineken"),
        (r"\btiger\b", "Tiger"),
        (r"\bbia\s+sài\s+gòn\b|\b333\b", "Bia Sài Gòn"),
        (r"\bbia\s+(?:lon\s+)?hà\s+nội\b", "Bia Hà Nội"),
        (r"\bkarofi\b", "Karofi"),
        (r"\bkangaroo\b", "Kangaroo"),
        (r"\bsakerama\b", "Sakerama"),
    )
)

_SIZE_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(ml|lít|l)\b", re.IGNORECASE)
_CARTON_COUNT_RE = re.compile(
    r"(?:đóng\s*gói\s*:\s*thùng\s*|thùng\s*|[(]|số\s*lượng\s*[:\s]*)(\d+)\s*(?:chai|lon|bình)(?:\s*/\s*thùng)?",
    re.IGNORECASE,
)
_PER_CARTON_RE = re.compile(r"(\d+)\s*(?:chai|lon|bình)\s*/\s*thùng", re.IGNORECASE)
_SLUG_CARTON_RE = re.compile(r"(\d+)-chai-thung", re.IGNORECASE)
_VAT_INCL_RE = re.compile(r"đã\s+bao\s+gồm\s+thuế", re.IGNORECASE)
_ORIGIN_VN_RE = re.compile(
    r"(?:nhà\s*sản\s*xuất|sản\s*xuất\s+tại|xuất\s*xứ)\s*[:\s]+[^.\n]{0,40}việt\s*nam",
    re.IGNORECASE,
)


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>", "\n", raw, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    return unicodedata.normalize("NFC", html.unescape(text)).replace("\xa0", " ")


def _clean_text(raw: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")).strip()


def _detect_brand(name: str, cat_names: list[str]) -> str | None:
    text = f"{name}\n{' '.join(cat_names)}"
    for pat, canonical in _BRAND_PATTERNS:
        if pat.search(text):
            return canonical
    return None


def _classify_category(name: str, cat_names: list[str]) -> str | None:
    nl = name.lower()
    cats_low = {c.lower() for c in cat_names}
    if "quà tết" in nl or "đông trùng hạ thảo" in nl or "đông trùng hạ thảo" in cats_low:
        return None
    if "cây nước nóng lạnh" in nl or "cây nóng lạnh" in cats_low:
        return "office_household"
    if nl.startswith("bia ") or any(c.startswith("bia ") for c in cats_low):
        return "alcohol_spirits"
    if any(k in nl for k in ("nước ", "lavie", "aquafina", "miru", "vital", "revive", "ocany")):
        return "beverage_rtd"
    return None


def _extract_pack(
    name: str,
    full_txt: str,
    category_code: str | None,
    *,
    short_txt: str = "",
    permalink: str = "",
) -> tuple[str, float | None, str | None]:
    if category_code == "office_household":
        return "pcs", None, None
    if category_code is None:
        return "set" if "quà tết" in name.lower() else "pcs", None, None

    # Parse individual unit size from product title first; fallback to explicit "Dung tích:" in short_description (e.g. TKNK-596).
    ms = _SIZE_RE.search(name)
    if ms is None:
        md = re.search(r"dung\s*tích\s*:\s*(\d+(?:[.,]\d+)?)\s*(ml|lít|l)\b", short_txt, re.IGNORECASE)
        ms = md
    unit_val: float | None = None
    unit_u: str | None = None
    if ms:
        unit_val = float(ms.group(1).replace(",", "."))
        unit_u = "ml" if ms.group(2).lower() == "ml" else "l"

    # Large carboy jugs (18.5L, 18.9L, 19L) are always sold per single jug (NEVER multiply by 24!).
    if unit_val is not None and unit_u == "l" and unit_val >= 15.0:
        return "bottle", unit_val, "l"

    # Avoid mislabeling 5L/6L single-jug prices (e.g. Lavie 5L = 48,000đ) as cartons unless title explicitly says THÙNG!
    title_carton = name.lower().startswith("thùng ")
    if unit_val is not None and unit_u == "l" and unit_val in (5.0, 6.0) and not title_carton:
        return "bottle", unit_val, "l"

    # Guard copy-paste mismatch: e.g. Tiền Hải 330ml title whose description says 500ml.
    if unit_val == 330.0 and unit_u == "ml" and re.search(r"\b500\s*ml\b", full_txt, re.IGNORECASE) and not re.search(r"\b330\s*ml\b", full_txt, re.IGNORECASE):
        return "carton", None, None

    m_cnt = _PER_CARTON_RE.search(full_txt) or _CARTON_COUNT_RE.search(full_txt) or _SLUG_CARTON_RE.search(permalink)
    cnt = int(m_cnt.group(1)) if m_cnt else None

    if cnt and cnt in (4, 6, 12, 20, 24) and unit_val is not None and unit_u is not None:
        if unit_u == "l" and unit_val >= 4.0 and cnt > 6:
            return "carton" if title_carton else "bottle", None, None
        total = unit_val * cnt
        if unit_u == "ml" and total >= 1000.0:
            return "carton", round(total / 1000.0, 4), "l"
        return "carton", round(total, 4), unit_u

    if title_carton:
        return "carton", None, None
    return "carton", None, None


class TongKhoNuocKhoangAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://tongkhonuockhoang.vn (Hà Nội)."""

    source_platform = "tongkhonuockhoang"
    source_type = SourceType.PUBLIC_WEB_API
    # Only Revive SKUs explicitly state "Giá sản phẩm đã bao gồm thuế theo luật hiện hành"; all others stay None.
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        short_txt = _strip_html(raw_record.get("short_description"))
        full_txt = short_txt + "\n" + _strip_html(raw_record.get("description"))
        cats = raw_record.get("categories") or []
        cat_names = [_clean_text(c.get("name")) for c in cats if c.get("name")]
        raw_cat = " > ".join(cat_names) if cat_names else None

        cat_code = _classify_category(name, cat_names)
        brand = _detect_brand(name, cat_names)
        brand_status = "branded" if brand else "unbranded"
        unit, net_val, net_unit = _extract_pack(
            name, full_txt, cat_code, short_txt=short_txt, permalink=str(raw_record.get("permalink") or "")
        )

        prices = raw_record.get("prices") or {}
        p_str = str(prices.get("price") or "").strip()
        raw_price: int | None = int(p_str) if p_str.isdigit() and int(p_str) > 0 else None

        price_includes_vat: bool | None = None
        if raw_price is not None and _VAT_INCL_RE.search(full_txt):
            price_includes_vat = True

        origin_iso = "VN" if _ORIGIN_VN_RE.search(full_txt) else None
        sku = _clean_text(raw_record.get("sku")) or f"TKNK-{pid}"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        return {
            "supplier": TKNK_WHOLESALER,
            "distributor": TKNK_WHOLESALER,
            "category_code": cat_code,
            "product_name": name,
            "is_packaged": True if cat_code is not None else None,
            "brand_status": brand_status,
            "brand": brand,
            "unit": unit,
            "net_content_value": net_val,
            "net_content_unit": net_unit,
            "vat_status": None,
            "vat_rate": None,
            "origin_country": origin_iso,
            "origin_region": "Việt Nam" if origin_iso == "VN" else None,
            "source": {
                "platform": "tongkhonuockhoang_han",
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": raw_cat,
                "url": raw_record.get("permalink"),
                "api_endpoint": "https://tongkhonuockhoang.vn/wp-json/wc/store/v1/products",
                "price_includes_vat": price_includes_vat,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
