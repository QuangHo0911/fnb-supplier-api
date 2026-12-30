from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter, is_empty_container_or_machine, resolve_manufacturing_origin_iso2

# Verified from https://qkawine.com/lien-he/ & footer (MST 0110385539 NOT stored in phone; HCM "Đang trong quá trình xây dựng").
QKAWINE_SUPPLIER: dict[str, Any] = {
    "name": "Công ty cổ phần QKAWine",
    "supplier_role": "distributor",
    "city_code": "HAN",
    "address": "Tầng 1, số 12A, lô TT02, KĐT HDMon (Hải Đăng City), Phường Mỹ Đình 2, Quận Nam Từ Liêm, Thành phố Hà Nội",
    "phone": "+84363909636",
    "secondary_phones": [],
    "website_url": "https://qkawine.com",
    "source_platform": "qkawine",
    "source_supplier_id": "qkawine-hn",
}

# Canonical brand spellings aligned with all 24 active peer DBs + internal E. Guigal fix.
_BRAND_CANONICAL: dict[str, str] = {
    "e.guigal": "E. Guigal",
    "gin gordon's": "Gordon's",
    "moet & chandon": "Moët & Chandon",
    "ballantine's": "Ballantine's",
    "vina maipo": "Vina Maipo",
    "quinta da lixa": "Quinta Da Lixa",
    "chateau musar": "Château Musar",
    "rhum clément": "Rhum Clement",
    "françois de nicolay": "Francois de Nicolay",
    "château puech-haut": "Château Puech Haut",
    "d'arenberg": "d'Arenberg",
    "chateau dauzac": "Château Dauzac",
    "chateau montrose": "Château Montrose",
    "chateau du breuil": "Château du Breuil",
    "chateau mouton rothschild": "Château Mouton Rothschild",
    "gérard bertrand": "Gerard Bertrand",
    "château de meursault": "Chateau de Meursault",
    "château franc mayne": "Chateau Franc Mayne",
    "château lafon-rochet": "Château Lafon Rochet",
    "château calon-ségur": "Château Calon Ségur",
    "château lynch-moussas": "Château Lynch Moussas",
    "château grand-puy ducasse": "Château Grand Puy Ducasse",
}

_ORIGIN_EXTRA_ISO2: dict[str, str] = {
    "scotland": "GB", "anh": "GB", "wales": "GB", "england": "GB", "united kingdom": "GB",
    "mexico": "MX", "bồ đào nha": "PT", "portugal": "PT", "thụy điển": "SE", "sweden": "SE",
    "nam phi": "ZA", "south africa": "ZA", "áo": "AT", "austria": "AT", "đài loan": "TW",
    "taiwan": "TW", "barbados": "BB", "jamaica": "JM", "cuba": "CU", "dominica": "DM",
    "dominican republic": "DO", "martinique": "FR", "colombia": "CO", "chile": "CL",
    "argentina": "AR", "guatemala": "GT", "puerto rico": "PR", "venezuela": "VE",
    "trinidad": "TT", "panama": "PA", "guyana": "GY", "hungary": "HU", "israel": "IL",
    "lebanon": "LB", "armenia": "AM", "georgia": "GE", "séc": "CZ", "czech": "CZ",
    "thụy sĩ": "CH", "switzerland": "CH", "iceland": "IS", "phần lan": "FI", "finland": "FI",
    "peru": "PE", "brazil": "BR", "uruguay": "UY", "slovenia": "SI", "croatia": "HR",
    "moldova": "MD", "romania": "RO", "bulgaria": "BG", "slovakia": "SK", "cyprus": "CY",
    "new zealand": "NZ", "ba lan": "PL", "nga": "RU", "bỉ": "BE", "hà lan": "NL",
    "đan mạch": "DK", "hy lạp": "GR", "đức": "DE", "mỹ": "US", "úc": "AU",
    "pháp": "FR", "ý": "IT", "tây ban nha": "ES", "nhật bản": "JP", "hàn quốc": "KR",
    "trung quốc": "CN", "việt nam": "VN", "ấn độ": "IN", "thái lan": "TH", "ireland": "IE",
    "canada": "CA", "nicaragua": "NI", "costa rica": "CR", "haiti": "HT", "philippines": "PH",
}

_GLASSWARE_CATS = {"ly vang đỏ", "ly uống rượu vang", "ly whisky", "ly vang trắng", "ly cocktail", "phụ kiện khác"}
_VOL_RE = re.compile(r"^(\d+(?:[.,]\d+)?)\s*(ml|cl|l|lít|lit|g|kg)(?!\w)", re.I)
_CARTON_RE = re.compile(r"thùng\s+(\d+)\s*(?:lon|chai)\s*(?:(\d+(?:[.,]\d+)?)\s*(ml|cl|l|lít))?", re.I)


def _clean_text(raw: str | None) -> str:
    txt = unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")
    txt = "".join(ch for ch in txt if unicodedata.category(ch) != "Cf")
    return re.sub(r"\s+", " ", txt).strip()


def _fmt_dec(val: Decimal) -> str:
    s = format(val.normalize(), "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def _get_attr(raw_record: dict[str, Any], taxonomy: str) -> str | None:
    for attr in raw_record.get("attributes") or []:
        if attr.get("taxonomy") == taxonomy:
            vals = [_clean_text(t.get("name")) for t in (attr.get("terms") or []) if t.get("name")]
            return ", ".join(vals) if vals else None
    return None


def _normalize_brand(raw_brand: str | None) -> str | None:
    if not raw_brand:
        return None
    s = _clean_text(raw_brand).replace("\u2019", "'")
    if not s:
        return None
    return _BRAND_CANONICAL.get(s.lower(), s)


def _resolve_origin(raw_origin: str | None, name: str = "") -> tuple[str | None, str | None]:
    if not raw_origin:
        return None, None
    cand = _clean_text(raw_origin).strip(" .,;|")
    if not cand:
        return None, None
    low = cand.lower()
    # Verified DB Audit fix: Brugal & Matusalem are Dominican Republic (DO), not Commonwealth of Dominica (DM).
    if low == "dominica" and re.search(r"\b(?:brugal|matusalem)\b", name, re.I):
        return "DO", "Dominican Republic"
    if low == "south africa":
        return "ZA", "Nam Phi"
    if low in _ORIGIN_EXTRA_ISO2:
        return _ORIGIN_EXTRA_ISO2[low], cand
    code = resolve_manufacturing_origin_iso2(cand)
    return (code, cand) if code is not None else (None, None)


def _classify_category(name: str, cats: list[str]) -> str:
    low = name.lower()
    cat_low = {c.lower() for c in cats}
    if cat_low & _GLASSWARE_CATS or re.search(r"^(?:set\s+)?mở\s+rượu\s+vang\b", low):
        return "kitchen_equipment"
    if any("tonic" in c or "soda" in c for c in cat_low):
        return "beverage_rtd"
    if re.search(r"(?:không\s+cồn|\b0(?:\.0)?%\b|non[- ]alcohol|de[- ]alcoholized|pierre\s+zero)", low):
        return "beverage_rtd"
    return "alcohol_spirits"


def _parse_unit_and_content(name: str, raw_vol: str | None, category_code: str) -> tuple[str, str | None, str | None]:
    low = name.lower()
    if category_code == "kitchen_equipment":
        return ("set" if low.startswith("set ") else "pcs"), None, None
    if is_empty_container_or_machine(name):
        return "pcs", None, None
    # Carton beer guard: "thùng 24 lon 330ml" -> unit='carton', 7920 ml (avoids 24x price_per_base_unit error!).
    if "thùng" in low:
        cm = _CARTON_RE.search(name)
        if cm:
            cnt = Decimal(cm.group(1))
            if cm.group(2) and cm.group(3):
                qty = Decimal(cm.group(2).replace(",", "."))
                ru = cm.group(3).lower()
                if ru == "cl":
                    return "carton", _fmt_dec(cnt * qty * Decimal("10")), "ml"
                nc_u = "ml" if ru == "ml" else "l"
                return "carton", _fmt_dec(cnt * qty), nc_u
        return "carton", None, None
    unit = "can" if re.search(r"\blon\b", low) else ("pack" if "bịch" in low else "bottle")
    # Multi-size attribute ("200 ml, 500 ml" on Fever-Tree with single price) -> leave net_content=None (C1)!
    if raw_vol and "," not in raw_vol:
        m = _VOL_RE.match(_clean_text(raw_vol))
        if m:
            qty = Decimal(m.group(1).replace(",", "."))
            if qty >= Decimal("0.001"):
                ru = m.group(2).lower()
                if ru == "cl":
                    return unit, _fmt_dec(qty * Decimal("10")), "ml"
                nc_u = "ml" if ru == "ml" else ("l" if ru in ("l", "lit", "lít") else ("kg" if ru == "kg" else "g"))
                return unit, _fmt_dec(qty), nc_u
    return unit, None, None


class QkawineAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://qkawine.com (HAN)."""

    source_platform = "qkawine"
    source_type = SourceType.PUBLIC_WEB_API
    # Verified on https://qkawine.com/dieu-khoan-dieu-kien/: "Giá trên website chưa bao gồm thuế GTGT (VAT)" (no % disclosed).
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        cats = [_clean_text(c.get("name")) for c in (raw_record.get("categories") or []) if c.get("name")]
        brand = _normalize_brand(_get_attr(raw_record, "pa_thuong-hieu"))
        origin_iso, origin_region = _resolve_origin(_get_attr(raw_record, "pa_xuat-xu"), name=name)
        raw_vol = _get_attr(raw_record, "pa_dung-tich")
        category_code = _classify_category(name, cats)
        unit, nc_val, nc_unit = _parse_unit_and_content(name, raw_vol, category_code)

        prices = raw_record.get("prices") or {}
        p_str = str(prices.get("price") or "").strip()
        minor = int(prices.get("currency_minor_unit") or 0)
        raw_price: str | None = None
        if p_str:
            p_dec = Decimal(p_str) / (Decimal(10) ** minor)
            if p_dec > 0:
                raw_price = _fmt_dec(p_dec)

        raw_sku = _clean_text(raw_record.get("sku"))
        sku = raw_sku if raw_sku else f"QKA-{pid}"
        url = _clean_text(raw_record.get("permalink")) or "https://qkawine.com"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        return {
            "supplier": QKAWINE_SUPPLIER,
            "distributor": QKAWINE_SUPPLIER,
            "category_code": category_code,
            "product_name": name,
            "is_packaged": True,
            "brand_status": "branded" if brand else "unbranded",
            "brand": brand,
            "unit": unit,
            "net_content_value": nc_val,
            "net_content_unit": nc_unit,
            "vat_status": None,
            "vat_rate": None,
            "origin_country": origin_iso,
            "origin_region": origin_region,
            "source": {
                "platform": "qkawine_hn",
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": " > ".join(cats[:2]) if cats else None,
                "url": url,
                "api_endpoint": "https://qkawine.com/wp-json/wc/store/v1/products",
                "price_includes_vat": False,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
