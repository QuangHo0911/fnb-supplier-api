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

# Verified from https://anbinhphat.com/gioi-thieu/ (GPKD 0310988887 excluded from phone per HG-CONTACT-01).
ANBINHPHAT_SUPPLIER: dict[str, Any] = {
    "name": "Công ty TNHH Thương mại Dịch vụ An Bình Phát",
    "supplier_role": "distributor",
    "city_code": "HCM",
    "address": "175 Khuông Việt, Phường Tân Phú, TP. Hồ Chí Minh",
    "phone": "+84865666706",
    "secondary_phones": ["+84908588690"],
    "website_url": "https://anbinhphat.com",
    "source_platform": "anbinhphat",
    "source_supplier_id": "anbinhphat-hcm",
}

# Title brands ordered longest/most-specific first; spellings aligned with peer DBs (HG-BRAND-06/07).
_TITLE_BRAND_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bth\s+true\s+water\b", re.I), "TH True Water"),
    (re.compile(r"\blavie\+?\b|\bla\s+vie\b", re.I), "La Vie"),
    (re.compile(r"\bvĩnh\s+hảo\b", re.I), "Vĩnh Hảo"),
    (re.compile(r"\bvivant\b", re.I), "Vivant"),
    (re.compile(r"\bvihawa\b", re.I), "Vihawa"),
    (re.compile(r"\baquafina\b", re.I), "Aquafina"),
    (re.compile(r"\bsatori\b", re.I), "SATORI"),
    (re.compile(r"\bi-?on\s+life\b", re.I), "Ion Life"),
    (re.compile(r"\bion\s+green\b", re.I), "ION GREEN"),
    (re.compile(r"\bion\s+gold\b", re.I), "ION GOLD"),
    (re.compile(r"\bfujiwa\b", re.I), "Fujiwa"),
    (re.compile(r"\bbidrico\b", re.I), "Bidrico"),
    (re.compile(r"\bsaka\b", re.I), "Saka"),
    (re.compile(r"\bhikari\b", re.I), "Hikari"),
    (re.compile(r"\bvictory\b", re.I), "Victory"),
    (re.compile(r"\bnumber\s*1\b", re.I), "Number 1"),
    (re.compile(r"\b(?:chai\s+nhỏ|ly)\s+top\b", re.I), "Top"),
    # Rice brands (keep 'Gạo Ông Thọ' distinct from Vinamilk 'ÔNG THỌ' condensed milk).
    (re.compile(r"\bông\s+cua\b", re.I), "Ông Cua"),
    (re.compile(r"\bhạt\s+ngọc\s+trời\b", re.I), "Hạt Ngọc Trời"),
    (re.compile(r"\bvibigaba\b", re.I), "Hạt Ngọc Trời"),
    (re.compile(r"\ba\s*an\b", re.I), "A An"),
    (re.compile(r"\bông\s+thọ\b", re.I), "Gạo Ông Thọ"),
    (re.compile(r"\bsimply\b", re.I), "Simply"),
    (re.compile(r"\bcỏ\s+may\b", re.I), "Cỏ May"),
    (re.compile(r"\bngọc\s+sa\b", re.I), "Cỏ May"),
    (re.compile(r"\banpha\s+rice\b", re.I), "AnPha Rice"),
    (re.compile(r"\bong\s+biển\b", re.I), "Ong Biển"),
)

_SUFFIX_RE = re.compile(r'woocommerce-price-suffix">([^<]+)<')
_VOL_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(ml|lít|lit|l)(?=$|[\s).,;/|*×x+\-])", re.I)
_PACK_COUNT_RE = re.compile(
    r"(?:thùng|hộp)\s*(\d{1,3})\s*(?:chai|bình|ly|hộp|túi|lon)\b|"
    r"(\d{1,3})\s*(?:chai|bình|ly|hộp|túi|lon)\s*(?:/\s*(?:thùng|hộp)|\)|$)|"
    r"(?:đóng\s*gói|quy\s*cách)\s*:\s*(?:thùng|hộp)\s*(\d{1,3})",
    re.I,
)
_ORIGIN_LINE_RE = re.compile(r"(?:xuất\s*xứ|sản\s*xuất\s+tại)\s*:\s*([^\n]+)", re.I)
_KG_BOX_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*kg\b", re.I)


def _clean_text(raw: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")).strip()


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    # Strip inline tags with "" so split spans like "50<span></span>0ml" stay intact.
    text = re.sub(r"<br\s*/?>|</p>|</li>|</tr>|</div>", "\n", raw, flags=re.IGNORECASE)
    text = re.sub(r"</?(?:span|strong|b|em|i|a|u|small)[^>]*>", "", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = unicodedata.normalize("NFC", html.unescape(text)).replace("\xa0", " ")
    return re.sub(r"[ \t]+", " ", text)


def _to_dec(val: str) -> Decimal:
    return Decimal(val.replace(",", "."))


def _liters_from_match(m: re.Match[str]) -> Decimal:
    qty = _to_dec(m.group(1))
    unit = m.group(2).lower()
    return qty / Decimal(1000) if unit == "ml" else qty


def _extract_brand(name: str, short_txt: str, cat_names: list[str]) -> str | None:
    # HG-BRAND-07: verified brand in product title always wins over WP category.
    for pat, canonical in _TITLE_BRAND_RULES:
        if pat.search(name):
            return canonical
    # Check explicit "Thương hiệu:" / "Nhà sản xuất:" line in short description.
    m = re.search(r"(?:thương\s*hiệu|nhà\s*sản\s*xuất)\s*:\s*([^\n]+)", short_txt, re.I)
    if m:
        line = m.group(1)
        for pat, canonical in _TITLE_BRAND_RULES:
            if pat.search(line):
                return canonical
    # Safe category fallback only for single-brand rice/water categories.
    cats_joined = " | ".join(cat_names)
    for token, canonical in (
        ("Gạo Hạt Ngọc Trời", "Hạt Ngọc Trời"),
        ("Gạo Ông Cua", "Ông Cua"),
        ("Gạo AAn", "A An"),
    ):
        if token in cats_joined:
            return canonical
    return None


def _parse_unit_and_content(
    name: str,
    price_html: str,
    short_txt: str,
    category_code: str,
) -> tuple[str, str | None, str | None]:
    sm = _SUFFIX_RE.search(price_html or "")
    suf = _clean_text(sm.group(1)).lower().replace(" ", "") if sm else ""

    if suf == "/kg":
        return "kg", "1", "kg"
    if suf == "/hộp2kg":
        return "box", "2", "kg"
    if suf == "/hộp1kg":
        return "box", "1", "kg"
    if suf == "/hộp":
        if category_code == "rice_grain":
            km = _KG_BOX_RE.search(name) or _KG_BOX_RE.search(short_txt)
            if km:
                return "box", str(_to_dec(km.group(1)).normalize()), "kg"
            return "box", None, None
        # Beverage box (e.g., Fujiwa 270ml hộp 12 túi)
        vm = _VOL_RE.search(name) or _VOL_RE.search(short_txt)
        cm = _PACK_COUNT_RE.search(name) or _PACK_COUNT_RE.search(short_txt)
        if vm and cm:
            cnt = int(next(g for g in cm.groups() if g))
            total_l = (_liters_from_match(vm) * Decimal(cnt)).normalize()
            return "box", f"{total_l:f}", "l"
        return "box", None, None
    if suf == "/bình":
        vm = _VOL_RE.search(name) or _VOL_RE.search(short_txt)
        if vm:
            total_l = _liters_from_match(vm).normalize()
            return "bottle", f"{total_l:f}", "l"
        return "bottle", None, None
    if suf == "/thùng":
        vm = _VOL_RE.search(name) or _VOL_RE.search(short_txt)
        cm = _PACK_COUNT_RE.search(name) or _PACK_COUNT_RE.search(short_txt)
        if vm:
            per_l = _liters_from_match(vm)
            if cm:
                cnt = int(next(g for g in cm.groups() if g))
                total_l = (per_l * Decimal(cnt)).normalize()
                return "carton", f"{total_l:f}", "l"
            # Single-jug carton (e.g., Fujiwa bình 6 lít có vòi sold with /thùng suffix)
            if per_l >= Decimal("5") and re.search(r"\bbình\b", name, re.I):
                return "carton", f"{per_l.normalize():f}", "l"
        return "carton", None, None

    if category_code == "rice_grain":
        return "kg", "1", "kg"
    return "pcs", None, None


class AnbinhphatAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://anbinhphat.com (HCM)."""

    source_platform = "anbinhphat"
    source_type = SourceType.PUBLIC_WEB_API
    # Homepage and all 6 visually verified product pages state: "Giá đã bao gồm thuế GTGT theo quy định."
    # No numeric VAT % rate is disclosed -> price_includes_vat=True, vat_status=None, vat_rate=None (price_vat_basis=included_vat).
    source_price_includes_vat = True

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

        is_water = any(
            kw in " ".join(cat_names).lower() or kw in name.lower()
            for kw in ("nước ", "aquafina", "lavie", "vĩnh hảo", "vivant", "vihawa", "satori", "fujiwa", "bidrico", "saka")
        )
        category_code = "beverage_rtd" if is_water else "rice_grain"

        brand = _extract_brand(name, short_txt, cat_names)
        if brand is None:
            mfg_m = re.search(
                r"(?:nhà\s+máy\s+chế\s+biến\s+lương\s+thực|sản\s+phẩm\s+của\s+công\s+ty)\s+([^\n.,;]+)",
                full_txt,
                re.I,
            )
            if mfg_m:
                for pat, canonical in _TITLE_BRAND_RULES:
                    if pat.search(mfg_m.group(1)):
                        brand = canonical
                        break

        is_packed_bag_rice = (
            category_code == "rice_grain"
            and (
                bool(re.search(r"(?:túi\s*\d+(?:[.,]\d+)?\s*kg|hút\s+chân\s+không)", name, re.I))
                or any("hút chân không" in cn.lower() for cn in cat_names)
            )
        )
        if brand is not None:
            brand_status = "branded"
            is_packaged = True
        elif category_code == "rice_grain" and not is_packed_bag_rice:
            brand_status = "unbranded"
            is_packaged = False
        else:
            brand_status = "unbranded"
            is_packaged = True if is_packed_bag_rice else None

        unit, nc_val, nc_unit = _parse_unit_and_content(
            name,
            str(raw_record.get("price_html") or ""),
            short_txt,
            category_code,
        )

        # HG-ORIGIN-01: explicit Xuất xứ / Sản xuất tại line only (zero fabrication).
        om = _ORIGIN_LINE_RE.search(short_txt) or _ORIGIN_LINE_RE.search(full_txt)
        origin_region = _clean_text(om.group(1)).strip(" .,;") if om else None
        origin_iso = resolve_manufacturing_origin_iso2(origin_region) if origin_region else None
        if origin_iso is None:
            origin_region = None

        prices = raw_record.get("prices") or {}
        p_str = str(prices.get("price") or "").strip()
        raw_price: int | None = int(p_str) if p_str.isdigit() and int(p_str) > 0 else None

        sku = _clean_text(raw_record.get("sku")) or f"ABP-{pid}"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        return {
            "supplier": ANBINHPHAT_SUPPLIER,
            "distributor": ANBINHPHAT_SUPPLIER,
            "category_code": category_code,
            "product_name": name,
            "is_packaged": is_packaged,
            "brand_status": brand_status,
            "brand": brand,
            "unit": unit,
            "net_content_value": nc_val,
            "net_content_unit": nc_unit,
            "vat_status": None,
            "vat_rate": None,
            "origin_country": origin_iso,
            "origin_region": origin_region,
            "source": {
                "platform": "anbinhphat_hcm",
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": raw_cat,
                "url": raw_record.get("permalink"),
                "api_endpoint": "https://anbinhphat.com/wp-json/wc/store/v1/products",
                "price_includes_vat": True,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
