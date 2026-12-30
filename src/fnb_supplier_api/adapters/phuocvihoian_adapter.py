from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter, resolve_manufacturing_origin_iso2

# Verified public producer contact details from https://phuocvihoian.com/lien-he/
PHUOCVIHOIAN_PRODUCER: dict[str, Any] = {
    "name": "Phước Vị Hội An",
    "supplier_role": "producer",
    "city_code": "DAD",
    "address": "Chợ Quảng Huế, Xã Đại Lộc, TP. Đà Nẵng",
    "phone": "+84983060912",
    "secondary_phones": [],
    "website_url": "https://phuocvihoian.com",
    "source_platform": "phuocvihoian",
    "source_supplier_id": "phuocvihoian-dad",
}

_ORIGIN_LINE_RE = re.compile(r"xuất\s*xứ\s*:\s*([^\n<|•]+)", re.IGNORECASE)
_CARTON_COUNT_RE = re.compile(r"(?:thùng|quy\s*cách\s*:\s*thùng)\s*(\d+)\s*chai", re.IGNORECASE)
_COMBO_COUNT_RE = re.compile(r"(?:combo|bộ)\s*(\d+)\s*chai", re.IGNORECASE)
_VOLUME_LINE_RE = re.compile(r"dung\s*tích\s*:\s*(\d+(?:[.,]\d+)?)\s*(lít|ml|l)\b", re.IGNORECASE)
_ML_PER_BOTTLE_RE = re.compile(r"(\d+(?:\.\d{3})?(?:[.,]\d+)?)\s*(ml|lít|l)\s*/\s*chai", re.IGNORECASE)
_LINE_BOTTLE_MIX_RE = re.compile(r"(\d+)\s*chai\s+[^0-9\n]{2,40}?(\d+(?:\.\d{3})?(?:[.,]\d+)?)\s*(ml|lít|l)\s*/\s*chai", re.IGNORECASE)


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>", "\n", raw, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    return unicodedata.normalize("NFC", html.unescape(text)).replace("\xa0", " ")


def _parse_vn_number_to_ml(raw_num: str, unit_raw: str) -> Decimal:
    # Handle Vietnamese thousands separator like "1.200ml" vs decimal "1.2 lít"
    if unit_raw.lower() == "ml":
        if re.fullmatch(r"\d+\.\d{3}", raw_num):
            val = Decimal(raw_num.replace(".", ""))
        else:
            val = Decimal(raw_num.replace(",", "."))
        return val
    val = Decimal(raw_num.replace(",", "."))
    return val * Decimal("1000")


def _extract_unit_and_net(title: str, short_txt: str, full_txt: str) -> tuple[str, float | None, str | None]:
    tl = title.lower()
    if tl.startswith("thùng ") or "(8 chai)" in tl:
        unit = "carton"
    elif tl.startswith("combo ") or tl.startswith("bộ "):
        unit = "set"
    else:
        unit = "bottle"

    # Mixed bottle combo (e.g., "2 chai ... 1.200ml/chai, 2 chai ... 330ml/chai, 2 chai ... 330ml/chai")
    mix_matches = _LINE_BOTTLE_MIX_RE.findall(short_txt)
    if len(mix_matches) >= 2:
        total_ml = sum(Decimal(cnt) * _parse_vn_number_to_ml(num, u) for cnt, num, u in mix_matches)
        if total_ml >= Decimal("1000"):
            return unit, float((total_ml / Decimal("1000")).quantize(Decimal("0.0001"))), "l"
        return unit, float(total_ml.quantize(Decimal("0.0001"))), "ml"

    if unit == "carton":
        m_cnt = _CARTON_COUNT_RE.search(full_txt)
        m_vol = _VOLUME_LINE_RE.search(full_txt)
        if m_cnt and m_vol:
            total_ml = Decimal(m_cnt.group(1)) * _parse_vn_number_to_ml(m_vol.group(1), m_vol.group(2))
            if total_ml >= Decimal("1000"):
                return unit, float((total_ml / Decimal("1000")).quantize(Decimal("0.0001"))), "l"
            return unit, float(total_ml), "ml"
        return unit, None, None

    if unit == "set":
        m_cnt = _COMBO_COUNT_RE.search(title)
        m_b = _ML_PER_BOTTLE_RE.search(title)
        if m_cnt and m_b:
            total_ml = Decimal(m_cnt.group(1)) * _parse_vn_number_to_ml(m_b.group(1), m_b.group(2))
            if total_ml >= Decimal("1000"):
                return unit, float((total_ml / Decimal("1000")).quantize(Decimal("0.0001"))), "l"
            return unit, float(total_ml), "ml"
        return unit, None, None

    m_vol = _VOLUME_LINE_RE.search(full_txt)
    if m_vol:
        ml = _parse_vn_number_to_ml(m_vol.group(1), m_vol.group(2))
        if ml >= Decimal("1000"):
            return unit, float((ml / Decimal("1000")).quantize(Decimal("0.0001"))), "l"
        return unit, float(ml), "ml"
    return unit, None, None


class PhuocViHoiAnAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://phuocvihoian.com (Đà Nẵng)."""

    source_platform = "phuocvihoian"
    source_type = SourceType.PUBLIC_WEB_API
    # No VAT declaration anywhere on website or checkout policy -> keep per-record price_includes_vat=None.
    source_price_includes_vat = False

    def __init__(self, *, cat_by_id: dict[int, dict[str, Any]] | None = None, fetched_at: datetime | None = None) -> None:
        self.cat_by_id = cat_by_id or {}
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw_record.get("name") or ""))).replace("\xa0", " ")).strip()
        short_txt = _strip_html(raw_record.get("short_description"))
        full_txt = short_txt + "\n" + _strip_html(raw_record.get("description"))

        cats = raw_record.get("categories") or []
        cat_names = [
            re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(c.get("name") or ""))).replace("\xa0", " ")).strip()
            for c in cats
            if c.get("name")
        ]
        raw_cat = " > ".join(cat_names) if cat_names else None

        # All products on phuocvihoian.com are fish sauce / mắm nêm / mắm cái produced by Phước Vị Hội An.
        mapped_cat: str | None = None
        if re.search(r"mắm", name, re.IGNORECASE):
            mapped_cat = "sauce_condiment"

        unit, net_val, net_unit = _extract_unit_and_net(name, short_txt, full_txt)

        origin_region: str | None = None
        origin_iso: str | None = None
        m_o = _ORIGIN_LINE_RE.search(full_txt)
        if m_o:
            origin_region = re.sub(r"\s+", " ", m_o.group(1)).strip(" .;,")[:160]
            if re.search(r"hội\s+an|quảng\s+nam|đà\s+nẵng", origin_region, re.IGNORECASE):
                origin_iso = "VN"
            else:
                origin_iso = resolve_manufacturing_origin_iso2(origin_region)
        elif re.search(r"hội\s+an|quảng\s+nam|đà\s+nẵng", name, re.IGNORECASE):
            origin_iso = "VN"
            origin_region = "Hội An"

        prices = raw_record.get("prices") or {}
        p_str = str(prices.get("price") or "").strip()
        raw_price: int | None = int(p_str) if p_str.isdigit() and int(p_str) > 0 else None

        sku = unicodedata.normalize("NFC", html.unescape(str(raw_record.get("sku") or ""))).strip() or f"PVHA-{pid}"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        return {
            "supplier": PHUOCVIHOIAN_PRODUCER,
            "distributor": PHUOCVIHOIAN_PRODUCER,
            "category_code": mapped_cat,
            "product_name": name,
            "is_packaged": True,
            "brand_status": "house_brand",
            "brand": "Phước Vị Hội An",
            "unit": unit,
            "net_content_value": net_val,
            "net_content_unit": net_unit,
            "vat_status": None,
            "vat_rate": None,
            "origin_country": origin_iso,
            "origin_region": origin_region,
            "source": {
                "platform": "phuocvihoian_dad",
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": raw_cat,
                "url": raw_record.get("permalink"),
                "api_endpoint": "https://phuocvihoian.com/wp-json/wc/store/v1/products",
                "price_includes_vat": None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
