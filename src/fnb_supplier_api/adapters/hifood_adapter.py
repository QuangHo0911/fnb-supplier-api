from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
import html
import re
from typing import Any

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter, resolve_frozen_protein_category

# Verified public contact details from https://hifood.com.vn/lien-he
HIFOOD_SUPPLIER: dict[str, Any] = {
    "name": "Công ty TNHH Thực Phẩm Cao Cấp (HiFood)",
    "supplier_role": "retailer",
    "city_code": "HAN",
    "address": "Số 55B phố Hàng Bài, P. Hàng Bài, Q. Hoàn Kiếm, TP. Hà Nội",
    "phone": "+842439433711",
    "secondary_phones": ["+84902288015", "+842439393433", "+842438229000", "+842437886333"],
    "website_url": "https://hifood.com.vn",
    "source_platform": "hifood",
    "source_supplier_id": "hifood-han",
}

# Strict 1-to-1 category mappings; mixed/alcohol/cookware groups stay None (pending_review).
# Never downgrade REQUIRED -> OPTIONAL on protein/oil/seasoning/processed groups!
HIFOOD_CATEGORY_MAP: dict[str, str] = {
    "Rau củ": "fresh_vegetable",
    "Hoa quả": "fresh_fruit",
    "Phô mai": "butter_cheese",
    "Bơ": "butter_cheese",
    "Kem tươi": "milk_cream",
    "Sữa chua": "milk_cream",
    "Sữa tươi": "milk_cream",
    "Váng sữa": "milk_cream",
    "Dầu ô liu": "specialty_oil",
    "Muối": "salt",
    "Sốt chấm": "sauce_condiment",
    "Sốt ướp": "sauce_condiment",
    "Sốt trộn salad": "sauce_condiment",
    "Nước tương": "sauce_condiment",
    "Tương ớt": "sauce_condiment",
    "Trà": "coffee_tea",
    "Café": "coffee_tea",
    "Gạo": "rice_grain",
    "Bánh mì": "bread_bakery",
    "Quả oliu": "pickled_preserved",
    "Xúc xích": "processed_meat",
    "Trứng gà": "fresh_egg",
    "Rượu Vang": "alcohol_spirits",
    "Vodka": "alcohol_spirits",
    "Whisky": "alcohol_spirits",
    "Chảo": "kitchen_equipment",
    "Nồi": "kitchen_equipment",
    "Máy xay sinh tố": "kitchen_equipment",
    # Keep frozen vs fresh ambiguous meat/seafood on conservative REQUIRED (frozen) or pending_review:
    "Thịt bò": "frozen_meat",
    "Thịt cừu": "frozen_meat",
    "Cá các loại": "frozen_seafood",
    "Cá hồi": "frozen_seafood",
    "Cá tuyết": "frozen_seafood",
    "Tôm": "frozen_seafood",
    "Vẹm xanh": "frozen_seafood",
}

_BRAND_LINE_RE = re.compile(
    r"(?:thương\s*hiệu\s*/\s*nhà\s*sản\s*xuất|thương\s*hiệu|nhãn\s*hiệu|hãng\s*sản\s*xuất)\s*:\s*([^\n<|•,;]+)",
    re.IGNORECASE,
)
_ORIGIN_LINE_RE = re.compile(r"xuất\s*xứ\s*:\s*([^\n<|•;]+)", re.IGNORECASE)
_PRICE_PER_KG_RE = re.compile(r"giá\s*bán\s*:\s*[\d.,]+\s*(?:đ|₫|vnd)?\s*/\s*kg\b", re.IGNORECASE)
_RANGE_RE = re.compile(
    r"\d+(?:[.,]\d+)?\s*(?:kg|gr|gam|g|ml|lít|l)?\s*[-–~]\s*\d+(?:[.,]\d+)?\s*(?:kg|gr|gam|g|ml|lít|l)\b",
    re.IGNORECASE,
)
_MULTIPACK_UNIT_RE = re.compile(
    r"\b(thùng|lốc)\s*(\d+)\s*(?:hộp|gói|chai|lon|hũ|túi)?\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l)\b",
    re.IGNORECASE,
)
_MULTIPACK_NO_SIZE_RE = re.compile(r"\b(thùng|lốc)\s*(\d+)\s*(chai|hộp|gói|lon|hũ|túi)\b", re.IGNORECASE)
_SIZE_RE = re.compile(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l)\b", re.IGNORECASE)

_IGNORED_BRAND_SUBSTRINGS: tuple[str, ...] = (
    "thay đổi tùy",
    "thay đổi theo lô",
    "tùy theo lô",
    "tùy lô",
    "có thể thay đổi",
    "đang cập nhật",
    "không có",
    "hifood",
)
_IGNORED_VENDORS_EXACT: set[str] = {
    "gia vị",
    "phúc thịnh food",
    "atms",
    "global meats pty ltd",
    "salmar asa",
    "cá ocean supreme",
    "đùi cừu highford",
    "sữa chua uống yakult",
    "nước mắm khải hoàn",
    "hifood",
}
_TITLE_BRAND_FALLBACKS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pat, re.IGNORECASE), canonical)
    for pat, canonical in (
        (r"\btabasco\b", "Tabasco"),
        (r"\bhongki\b", "Hongki"),
        (r"\bmidfield\b", "Midfield"),
        (r"\briverina\b", "Riverina"),
        (r"\bobe\s+organic\b", "OBE Organic"),
        (r"\bace\s+foods\b", "ACE FOODS"),
        (r"\bluxeapers\b", "Luxeapers"),
        (r"\btsuno\b", "Tsuno"),
        (r"\bsloboda\b", "Sloboda"),
        (r"\bsanford\b", "Sanford"),
        (r"\bdace\b", "DACE"),
        (r"\bdũng\s+hà\b", "Dũng Hà"),
        (r"\bralphs\b", "Ralphs"),
        (r"\bkilcoy\b", "Kilcoy"),
        (r"\baustralian\s+meat\s+group\b", "Australian Meat Group"),
        (r"\bminh\s+phú\b", "Minh Phú"),
        (r"\byakult\b", "Yakult"),
        (r"\bobe\s*-\s*cuberoll\b", "OBE Organic"),
        (r"\bkhải\s+hoàn\b", "Khải Hoàn"),
    )
)

_ORIGIN_TO_ISO2: dict[str, str] = {
    "việt nam": "VN",
    "vietnam": "VN",
    "đà lạt": "VN",
    "hà nội": "VN",
    "phú quốc": "VN",
    "sản phẩm được sản xuất tại việt nam": "VN",
    "australia": "AU",
    "south eastern australia": "AU",
    "clare valley": "AU",
    "adelaide hills": "AU",
    "nam úc": "AU",
    "úc": "AU",
    "new zealand": "NZ",
    "hàn quốc": "KR",
    "hy lạp": "GR",
    "nhật bản": "JP",
    "scotland": "GB",
    "na uy": "NO",
    "norway": "NO",
    "liên bang nga": "RU",
    "lb nga": "RU",
    "nga": "RU",
    "hà lan": "NL",
    "tây ban nha": "ES",
    "ba lan": "PL",
    "mỹ": "US",
    "hoa kỳ": "US",
    "alaska": "US",
    "ý": "IT",
    "italia": "IT",
    "italy": "IT",
    "pháp": "FR",
    "đức": "DE",
    "bỉ": "BE",
    "đan mạch": "DK",
    "thái lan": "TH",
    "trung quốc": "CN",
    "đài loan": "TW",
    "ireland": "IE",
    "singapore": "SG",
    "hàn quốc": "KR",
    "na u": "NO",
}

_INGREDIENT_PAREN_RE = re.compile(r"\((?:socola|bột\s+trà\s+xanh|trà\s+xanh|phô\s+mai|bơ|sữa)\)", re.IGNORECASE)


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>", "\n", raw, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    return html.unescape(text)


def _clean_brand_str(val: str) -> str | None:
    s = re.sub(r"\s+", " ", val).strip(" .;:,")
    # Drop numbered list lines (e.g., "1. Ralphs: Bò Úc thả ăn cỏ") and leading bullets.
    if re.match(r"^\d+\.\s", s):
        return None
    s = re.sub(r"^[-•*]\s*", "", s)
    # Drop unmatched opening paren tail (e.g., "Cá Ngựa (Morskoi Konek Vodka Osobaya").
    if "(" in s and ")" not in s:
        s = s.split("(", 1)[0].strip()
    # Drop marketing tagline suffixes after en-dash.
    if " – " in s:
        s = s.split(" – ", 1)[0].strip()
    # Drop trailing distributor/batch parenthetical notes.
    s = re.sub(r"\s*\([^)]*(?:thị trường|tùy|lô hàng|có thể)[^)]*\)", "", s, flags=re.IGNORECASE).strip()
    s = s.replace("®", "").strip(" .;:,")
    low = s.lower()
    if not s or len(s) < 2 or any(tok in low for tok in _IGNORED_BRAND_SUBSTRINGS):
        return None
    return s[:120]


def _extract_brand(txt: str, vendor: str | None, title: str, variant_title: str | None = None) -> str | None:
    # Per-variant brand wins on multi-brand titles (e.g., "Ralphs | Australian Meat Group | Kilcoy").
    if variant_title and variant_title.lower() != "default title":
        vt_hits = [canon for pat, canon in _TITLE_BRAND_FALLBACKS if pat.search(variant_title)]
        if len(vt_hits) == 1:
            return vt_hits[0]

    m = _BRAND_LINE_RE.search(txt)
    if m:
        cleaned = _clean_brand_str(m.group(1))
        if cleaned:
            return cleaned

    if vendor:
        v = vendor.strip()
        vl = v.lower()
        if (
            v
            and vl not in _IGNORED_VENDORS_EXACT
            and not any(tok in vl for tok in ("việt năng", "nguyên hồng", "nông sản", "bơ sữa ", "gia vị ", "dầu & giấm", "rau hữu cơ", "sườn cừu", "hifood"))
            and len(v) >= 2
        ):
            return v[:120]

    # Single unambiguous fallback from product title (never guess when multiple brands appear in title!).
    t_hits = [canon for pat, canon in _TITLE_BRAND_FALLBACKS if pat.search(title)]
    if len(t_hits) == 1:
        return t_hits[0]
    return None


def _extract_origin(txt: str) -> tuple[str | None, str | None]:
    m = _ORIGIN_LINE_RE.search(txt)
    if not m:
        return None, None
    raw_o = re.sub(r"\s+", " ", m.group(1)).strip(" .;,")
    if not raw_o:
        return None, None
    low = raw_o.lower()
    # Skip multi-country ("Scotland và Ba Lan", "Úc / New Zealand") and ingredient-only origins ("Bỉ (socola)").
    if " và " in low or " / " in low or _INGREDIENT_PAREN_RE.search(raw_o):
        return None, raw_o[:120]
    if low == "fonterra limited":
        return None, raw_o[:120]
    if "đà lạt" in low and "khác" in low:
        return "VN", raw_o[:120]
    matched_codes: set[str] = set()
    for k, code in _ORIGIN_TO_ISO2.items():
        if re.search(rf"(?<!\w){re.escape(k)}(?!\w)", low):
            matched_codes.add(code)
    if len(matched_codes) == 1:
        return next(iter(matched_codes)), raw_o[:120]
    return None, raw_o[:120]


def _norm_net_unit(u_raw: str) -> str:
    low = u_raw.lower()
    if low in ("gr", "gam", "g"):
        return "g"
    if low == "kg":
        return "kg"
    if low == "ml":
        return "ml"
    return "l"


def _extract_unit_token(text: str) -> str | None:
    # Strip oak-barrel / non-packaging phrases so "(Thùng Gỗ Sồi Mỹ)" NEVER triggers carton!
    low = re.sub(r"thùng\s+gỗ\s+sồi", " ", text.lower())
    for phrase, code in (
        ("hộp giấy", "box"),
        ("hộp quà", "box"),
        ("chai trần", "bottle"),
        ("thùng", "carton"),
        ("lốc", "pack"),
        ("gói", "pack"),
        ("túi", "bag"),
        ("lọ", "jar"),
        ("hũ", "jar"),
        ("hộp", "box"),
        ("vỉ", "tray"),
        ("chai", "bottle"),
        ("lon", "can"),
        ("khay", "tray"),
        ("bó", "bunch"),
        ("mớ", "bunch"),
    ):
        if re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", low):
            return code
    return None


def _extract_unit_and_size(product_title: str, variant_title: str | None, full_txt: str = "") -> tuple[str, float | None, str | None]:
    # Explicit "Giá bán: ... / kg" in description overrides tray/pack titles (catch-weight pricing trap!).
    if _PRICE_PER_KG_RE.search(full_txt):
        return "kg", 1.0, "kg"

    v_label = (variant_title or "").strip()
    has_v = bool(v_label and v_label.lower() != "default title")
    primary_txt = v_label if has_v else product_title

    # Unit: prefer variant_title token first!
    unit = _extract_unit_token(v_label) if has_v else None
    if unit is None:
        unit = _extract_unit_token(product_title) or "pcs"

    # Multipack count * unit size (e.g., "Thùng 12 hộp 1L" -> 12.0 l, "lốc 3 gói 4g" -> 12.0 g).
    mm = _MULTIPACK_UNIT_RE.search(primary_txt) or _MULTIPACK_UNIT_RE.search(product_title)
    if mm and not (has_v and _SIZE_RE.search(v_label) and not _MULTIPACK_UNIT_RE.search(v_label)):
        pack_u = "carton" if mm.group(1).lower() == "thùng" else "pack"
        cnt = int(mm.group(2))
        per = float(mm.group(3).replace(",", "."))
        return pack_u, round(cnt * per, 4), _norm_net_unit(mm.group(4))
    mn = _MULTIPACK_NO_SIZE_RE.search(primary_txt)
    if mn:
        return ("carton" if mn.group(1).lower() == "thùng" else "pack"), None, None

    size_txt = v_label if has_v and (_SIZE_RE.search(v_label) or _RANGE_RE.search(v_label)) else product_title
    # Guard against variable-weight ranges like "100g - 1kg", "14 - 18kg", "600-800g"!
    if _RANGE_RE.search(size_txt):
        return unit, None, None
    # Guard against multi-size titles like "250ml | 500ml" when variant label lacks a single size.
    if "|" in size_txt and len(_SIZE_RE.findall(size_txt)) > 1:
        return unit, None, None

    # Strip oak-barrel phrase & check explicit "(vỉ 70g)" / "vỉ 10 viên 7g" multipack butter packs!
    cleaned_size_txt = re.sub(r"thùng\s+gỗ\s+sồi", " ", size_txt, flags=re.IGNORECASE)
    m_vi = re.search(r"\(\s*vỉ\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g)\s*\)", cleaned_size_txt, re.IGNORECASE)
    if m_vi:
        return "tray", float(m_vi.group(1).replace(",", ".")), _norm_net_unit(m_vi.group(2))
    m_vien = re.search(r"vỉ\s+(\d+)\s*viên\s+(\d+(?:[.,]\d+)?)\s*(g|gr|gam)\b", cleaned_size_txt, re.IGNORECASE)
    if m_vien:
        return "tray", round(int(m_vien.group(1)) * float(m_vien.group(2).replace(",", ".")), 4), _norm_net_unit(m_vien.group(3))

    ms = _SIZE_RE.search(cleaned_size_txt)
    if not ms:
        return unit, None, None
    val = float(ms.group(1).replace(",", "."))
    return unit, val, _norm_net_unit(ms.group(2))


class HiFoodAdapter(BaseSourceAdapter):
    """Normalize Sapo /products.json records (per-variant) from https://hifood.com.vn/ (Hà Nội)."""

    source_platform = "hifood"
    source_type = SourceType.PUBLIC_WEB_API
    # Zero VAT incl/excl disclosures found on product pages -> per-record None (never fabricated!).
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payloads_for_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        prod_name = html.unescape(str(raw_record.get("name") or "")).strip()
        raw_type = html.unescape(str(raw_record.get("product_type") or "")).strip() or None
        mapped_cat = HIFOOD_CATEGORY_MAP.get(raw_type) if raw_type else None
        if re.search(r"sấy\s+khô.*rosemary|hương\s+thảo\s+sấy\s+khô", prod_name, re.IGNORECASE):
            mapped_cat = "spice_dry"
        elif raw_type == "Rau củ" and re.search(r"\b(?:húng\s+quế|kinh\s+giới|rau\s+dăm|rau\s+mùi|tía\s+tô|lá\s+hương\s+thảo)\b", prod_name, re.IGNORECASE):
            mapped_cat = "fresh_herb"
        elif raw_type == "Hoa quả" and re.search(r"\bcà\s+chua\b", prod_name, re.IGNORECASE):
            mapped_cat = "fresh_vegetable"
        elif re.search(r"\bnước\s+mắm\b", prod_name, re.IGNORECASE):
            mapped_cat = "sauce_condiment"
        elif re.search(r"\bbột\s+tiêu\b", prod_name, re.IGNORECASE):
            mapped_cat = "pepper"
        elif re.search(r"\b(?:rượu\s+vang|vodka|whisky)\b", prod_name, re.IGNORECASE):
            mapped_cat = "alcohol_spirits"
        elif re.search(r"^(?:chảo|nồi|bộ\s+\d+\s+nồi|máy\s+xay)\b", prod_name, re.IGNORECASE):
            mapped_cat = "kitchen_equipment"
        full_txt = _strip_html(raw_record.get("summary")) + "\n" + _strip_html(raw_record.get("content"))
        origin_iso, origin_region = _extract_origin(full_txt)
        if origin_iso is None and origin_region and origin_region.lower() == "na u":
            origin_iso, origin_region = "NO", "Na Uy"
        elif origin_region and origin_region.lower() == "na u":
            origin_region = "Na Uy"
        if origin_iso is None and origin_region and origin_region.lower() == "fonterra limited" and re.search(r"\banchor\b", prod_name, re.IGNORECASE):
            origin_iso = "NZ"
        if origin_iso is None and origin_region is None and re.search(r"\bsingapore\b", prod_name, re.IGNORECASE):
            origin_iso = "SG"
        elif origin_iso is None and origin_region is None and re.search(r"\bhàn\s+quốc\b", prod_name, re.IGNORECASE):
            origin_iso = "KR"
        elif origin_iso is None and re.search(r"\bviệt\s+nam\b", prod_name, re.IGNORECASE) and (not origin_region or "đà lạt" in origin_region.lower()):
            origin_iso = "VN"
        alias = str(raw_record.get("alias") or "").strip()
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        variants = raw_record.get("variants") or []
        if not variants:
            return []
        payloads: list[dict[str, Any]] = []
        for v in variants:
            vid = str(v["id"])
            v_title = html.unescape(str(v.get("title") or "")).strip()
            brand_name = _extract_brand(full_txt, raw_record.get("vendor"), prod_name, v_title)
            brand_status = "branded" if brand_name else "unbranded"
            display_name = prod_name if not v_title or v_title.lower() == "default title" else f"{prod_name} — {v_title}"
            # Check variant-level herb names (e.g., "Rau thơm các loại — Tía tô / Rau mùi / Kinh giới / Rau dăm / Húng quế")!
            var_cat = mapped_cat
            if raw_type == "Rau củ" and re.search(r"\b(?:húng\s+quế|kinh\s+giới|rau\s+dăm|rau\s+mùi|tía\s+tô|lá\s+hương\s+thảo)\b", display_name, re.IGNORECASE):
                var_cat = "fresh_herb"
            variant_cat = resolve_frozen_protein_category(var_cat, prod_name, brand_name)
            unit, net_val, net_unit = _extract_unit_and_size(prod_name, v_title, full_txt)
            if unit == "pcs":
                if re.search(r"\b(?:bộ\s+\d+\s+nồi|bộ\s+nồi)\b", prod_name, re.IGNORECASE):
                    unit = "set"
                elif raw_type in ("Rượu Vang", "Vodka", "Whisky") or (
                    re.search(r"\b(?:rượu\s+vang|vodka|whisky|rượu)\b", prod_name, re.IGNORECASE) and net_unit in ("ml", "l")
                ):
                    unit = "bottle"

            raw_p_val = v.get("price")
            raw_price: Decimal | None = None
            if raw_p_val is not None:
                d = Decimal(str(raw_p_val))
                if d > 0:
                    raw_price = d.normalize() if d == d.to_integral_value() else d

            v_url = str(v.get("url") or "").strip()
            if v_url.startswith("/"):
                full_url = f"https://hifood.com.vn{v_url}"
            elif v_url.startswith("http"):
                full_url = v_url
            else:
                full_url = f"https://hifood.com.vn/{alias}"

            payloads.append(
                {
                    "supplier": HIFOOD_SUPPLIER,
                    "distributor": HIFOOD_SUPPLIER,
                    "category_code": variant_cat,
                    "product_name": display_name,
                    "is_packaged": None,
                    "brand_status": brand_status,
                    "brand": brand_name,
                    "unit": unit,
                    "net_content_value": net_val,
                    "net_content_unit": net_unit,
                    "vat_status": None,
                    "vat_rate": None,
                    "origin_country": origin_iso,
                    "origin_region": origin_region,
                    "source": {
                        "platform": "hifood_hn",
                        "source_type": str(self.source_type),
                        "source_sku": f"HF-{pid}-{vid}",
                        "raw_category": raw_type,
                        "url": full_url,
                        "api_endpoint": "https://hifood.com.vn/products.json",
                        "price_includes_vat": None,
                        "raw_price": int(raw_price) if raw_price is not None and raw_price == raw_price.to_integral_value() else (str(raw_price) if raw_price is not None else None),
                        "fetched_at": fetched_iso,
                        "http_status": 200,
                    },
                }
            )
        return payloads

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        rows = self.to_raw_payloads_for_product(raw_record)
        if not rows:
            raise ValueError(f"HiFood product {raw_record.get('id')} has no variants")
        return rows[0]

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
