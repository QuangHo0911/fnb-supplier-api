from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
import html
import re
from typing import Any

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import (
    BaseSourceAdapter,
    resolve_frozen_protein_category,
    resolve_manufacturing_origin_iso2,
)

# Verified public distributor contact details from https://foodlife.com.vn/lien-he/
FOODLIFE_DISTRIBUTOR: dict[str, Any] = {
    "name": "Bách Phúc Phương (Food Life)",
    "supplier_role": "distributor",
    "city_code": "DAD",
    "address": "95-97-99 Phan Triêm, P. Hòa Xuân, Q. Cẩm Lệ, TP. Đà Nẵng",
    "phone": "+84931999235",
    "secondary_phones": ["+84905391480", "+84905547257"],
    "website_url": "https://foodlife.com.vn",
    "source_platform": "foodlife",
    "source_supplier_id": "foodlife-dad",
}

# Explicit brand categories on Food Life (ignore distributor name "BÁCH PHÚC PHƯƠNG" in WP brands field!).
_BRAND_FROM_CATEGORY: dict[str, str] = {
    "ANCHOR": "Anchor",
    "NISSI – NH. NHẬT": "Nissi",
    "NISSI - NH. NHẬT": "Nissi",
}

# Safe 1-to-1 category mappings (ambiguous categories stay None / pending_review).
FOODLIFE_CATEGORY_MAP: dict[str, str] = {
    "BƠ": "butter_cheese",
    "PHÔ MAI": "butter_cheese",
    "PHÔ MAI – BƠ SỮA": "butter_cheese",
    "ANCHOR": "butter_cheese",
    "CÁ": "frozen_seafood",
    "CUA – GHẸ": "frozen_seafood",
    "HÀU": "frozen_seafood",
    "MỰC – BẠCH TUỘC": "frozen_seafood",
    "SÒ ĐIỆP": "frozen_seafood",
    "TÔM HÙM": "frozen_seafood",
    "TÔM SÚ": "frozen_seafood",
    "TÔM THẺ": "frozen_seafood",
    "VẸM": "frozen_seafood",
    "ỐC": "frozen_seafood",
    "BÀO NGƯ": "frozen_seafood",
    "TÔM TẨM BỘT": "processed_seafood",
    "NISSI – NH. NHẬT": "processed_seafood",
    "HẢI SẢN": "frozen_seafood",
    "THỊT BÒ BRASIL": "frozen_meat",
    "THỊT BÒ CANADA": "frozen_meat",
    "THỊT BÒ MỸ": "frozen_meat",
    "THỊT BÒ NEW ZEALAND": "frozen_meat",
    "THỊT BÒ NGA": "frozen_meat",
    "THỊT BÒ NHẬT – WAGYU": "frozen_meat",
    "THỊT BÒ ÚC": "frozen_meat",
    "THỊT BÒ VIỆT NAM": "frozen_meat",
    "THỊT CỪU": "frozen_meat",
    "THỊT CỪU – ÚC": "frozen_meat",
    "THỊT CỪU NEW ZEALAND": "frozen_meat",
    "THỊT GÀ": "frozen_meat",
    "THỊT ĐÙI GÀ RÚT XƯƠNG": "frozen_meat",
    "THỊT HEO": "frozen_meat",
    "THỊT TRÂU ẤN ĐỘ": "frozen_meat",
    "THỊT NHẬP KHẨU": "frozen_meat",
    "THỊT NGUỘI": "processed_meat",
    "XÔNG KHÓI": "processed_meat",
    "XÚC XÍCH – LẠP XƯỞNG": "processed_meat",
    "BÁNH – VỎ BÁNH": "bread_bakery",
    "CHẢ GIÒ – VIÊN": "frozen_prepared_food",
    "HÀNG CHẾ BIẾN ĐÔNG LẠNH": "frozen_prepared_food",
    "HÀNG CHẾ BIẾN SẴN": "frozen_prepared_food",
    "KHOAI TÂY ĐÔNG LẠNH": "frozen_produce",
    "RAU CỦ ĐÔNG LẠNH": "frozen_produce",
    "BỘT": "flour_starch",
    "MỲ Ý": "noodle_pasta",
    "MỲ NHẬP KHẨU": "noodle_pasta",
    "SỐT": "sauce_condiment",
    "GIA VỊ HÀN QUỐC": "sauce_condiment",
    "GIA VỊ NHẬT BẢN": "sauce_condiment",
    "OLIU": "pickled_preserved",
    "RONG BIỂN": "dried_seaweed",
}

# Unambiguous title-level category overrides fixing upstream WordPress misclassifications & ABC precedence traps.
_FOODLIFE_TITLE_CATEGORY_OVERRIDES: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pat, re.IGNORECASE), cat_code)
    for pat, cat_code in (
        # Check dairy/cream & cheese BEFORE meat/ANCHOR defaults
        (r"(?:whipping\s+cream|cooking\s+cream|whipped\s+cream|cream\s+alternative|fresh\s+milk|lite\s+milk|kem\s+sữa\s+nấu\s+ăn)", "milk_cream"),
        (r"\bmozzarella\b", "butter_cheese"),
        # Processed seafood / fish in oil BEFORE raw "CÁ"
        (r"(?:cá\s+cơm\s+ngâm\s+dầu|tôm\s+tẩm\s+bột|cá\s+hồi\s+xông\s+khói|smoked\s+pastrami\s+salmon|thanh\s+cua|surimi|ghẹ\s+farci|sò\s+điệp\s+áp\s+chảo)", "processed_seafood"),
        # Sausages & deli BEFORE "HÀNG CHẾ BIẾN SẴN"
        (r"(?:xúc\s+xích|dồi\s+sụn|chả\s+lụa)", "processed_meat"),
        # Oils, vinegar, sugar/syrup, tomato paste, spices, seasoning powders
        (r"\bdầu\s+(?:ô\s*liu|oliu)\b", "specialty_oil"),
        (r"\b(?:rong\s+biển|lá\s+nori|tảo\s+bẹ)\b", "dried_seaweed"),
        (r"\b(?:gia\s+vị\s+rắc|gia\s+vị\s+lẩu|bột\s+gia\s+vị|bột\s+xốt|white\s+sauce\s+mix)\b", "seasoning_powder"),
        (r"\b(?:ớt\s+bột|mù\s+tạc\s+bột)\b", "spice_dry"),
        (r"\bbánh\s+g[aạ]o\b", "frozen_prepared_food"),
        (r"\b(?:cà\s+chua\s+l[oọ]t\s+vỏ|cà\s+dạng\s+sệt|tomato\s+paste)\b", "canned_tomato"),
        (r"\b(?:giấm|mirin|ryourishu|rượu\s+nấu\s+ăn)\b", "vinegar_cooking_wine"),
        (r"\bmạch\s+nha\b", "sugar_sweetener"),
        (r"\b(?:gừng\s+hồng|kim\s+chi|củ\s+cải\s+vàng)\b", "pickled_preserved"),
        (r"\bđậu\s+nành\s+lông\b", "frozen_produce"),
        (r"\bsun\s*quick\b", "syrup_puree"),
        # Pasta sauces BEFORE "MỲ Ý"
        (r"\bsốt\s+(?:kem|thịt|cà\s+chua|bolognese|carbonara|napoletana)\b", "sauce_condiment"),
        (r"\bmiến\b", "noodle_pasta"),
        (r"\bđậu\s+(?:bơ|thận\s+đỏ|gà|lăng|trắng\s+sốt\s+cà)\b", "canned_veg_fruit"),
    )
)

_ORIGIN_LINE_RE = re.compile(r"xuất\s*xứ\s*:\s*([^\n<|•]+)", re.IGNORECASE)
_BRAND_LINE_RE = re.compile(r"(?:thương\s*hiệu|nhãn\s*hiệu)\s*:\s*([^\n<|•]+)", re.IGNORECASE)
_VAT_EXCL_PCT_RE = re.compile(r"chưa\s+(?:bao\s+)?gồm\s+vat\s*(\d+)\s*%", re.IGNORECASE)
_VAT_EXCL_RE = re.compile(r"chưa\s+(?:bao\s+)?gồm\s+vat", re.IGNORECASE)
_VAT_INCL_PCT_RE = re.compile(r"đã\s+(?:bao\s+)?gồm\s+vat\s*(\d+)\s*%", re.IGNORECASE)
_VAT_INCL_RE = re.compile(r"đã\s+(?:bao\s+)?gồm\s+vat", re.IGNORECASE)
_UNIT_TOKENS = r"gói|hũ|can|thùng|hộp|kg|lít|l|chai|bịch|túi|khay|cái|con|bộ|tấm|lọ|lon|tuýp|pack|block|jar|box|bag|tray"
_PRICE_UNIT_RE = re.compile(
    rf"giá(?:\s*lẻ|\s*nguyên\s*khối)?\s*:\s*[\d.,]+\s*(?:đ|vnd)?\s*/\s*({_UNIT_TOKENS})(?:\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l)\b)?",
    re.IGNORECASE,
)
_UNIT_LINE_RE = re.compile(rf"(?:đvt|đơn\s*vị\s*tính)\s*:\s*({_UNIT_TOKENS})\b", re.IGNORECASE)
_WEIGHT_LINE_RE = re.compile(r"(?:khối\s*lượng|đóng\s*gói)\s*:\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l)\b", re.IGNORECASE)
_PACK_SLASH_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l)\s*/\s*(pack|gói|hộp|hũ|túi|bịch|khay|chai|can|box|bag|tray)\b",
    re.IGNORECASE,
)
_PACK_CONTENT_RE = re.compile(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l)\b", re.IGNORECASE)
_TITLE_PAREN_COUNTRY_RE = re.compile(r"\(([^()]{1,30})\)\s*$")

_IGNORED_BRAND_SUBSTRINGS: tuple[str, ...] = (
    "bách phúc phương",
    "bach phuc phuong",
    "food life",
    "cập nhật",
    "không áp dụng",
    "rau củ",
    "bắp hạt",
    "salmar",
    "leroy",
)

# Verified manufacturer brands appearing in Food Life product titles (excludes cattle breeds like Black Angus/Wagyu).
_TITLE_BRAND_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pat, re.IGNORECASE), canonical)
    for pat, canonical in (
        (r"\bcasa\s+rinaldi\b", "Casa Rinaldi"),
        (r"\bvinabeef\b", "Vinabeef"),
        (r"\bth\s+truebutter\b", "TH TrueButter"),
        (r"\bhae\s+cham\s+mat\b", "Hae Cham Mat"),
        (r"\bhae\s+cham\b", "Hae Cham"),
        (r"\bcpre\b", "Cpre"),
        (r"\bpanzani\b", "Panzani"),
        (r"\bfaribake\b", "FariBake"),
        (r"\bheinz\b", "Heinz"),
        (r"\bkikkoman\b", "Kikkoman"),
        (r"\bmizkan\b", "Mizkan"),
        (r"\bknorr\b", "Knorr"),
        (r"\bteys\b", "Teys"),
        (r"\bjbs\b", "JBS"),
        (r"\bexcel\b", "Excel"),
        (r"\bseara\b", "Seara"),
        (r"\bmiratorg\b", "Miratorg"),
        (r"\baviko\b", "Aviko"),
        (r"\bminh\s+phú\b", "Minh Phú"),
        (r"\bcầu\s+tre\b", "Cầu Tre"),
        (r"\bavonmore\b", "Avonmore"),
        (r"\bdairymont\b", "Dairymont"),
        (r"\bmillac\b", "Millac"),
        (r"\bunilac\b", "Unilac"),
        (r"\bhoàng\s+lâm\b", "Hoàng Lâm"),
        (r"\banchor\b", "Anchor"),
        (r"\bnissi\b", "Nissi"),
        (r"\bpgf\b", "PGF"),
        # Group D additions (verified verbatim in Food Life product titles)
        (r"\bromio\b", "Romio"),
        (r"\bkaida\b", "Kaida"),
        (r"\bdante\b", "Dante"),
        (r"\bla\s+masia\b", "La Masia"),
        (r"\bryushobo\b", "Ryushobo"),
        (r"\bhifood\b", "HIFOOD"),
        (r"\bkisana\b", "Kisana"),
        (r"\blạc\s+hải\b", "Lạc Hải"),
        (r"\bquốc\s+ngư\b", "Quốc Ngư"),
        (r"\blodovici\b", "Lodovici"),
        (r"\bbella\s+napoli\b", "Bella Napoli"),
        (r"\bsolarec\b", "Solarec"),
        (r"\bacm\b", "ACM"),
        (r"\bfarm\s+best\b", "Farm Best"),
        (r"\btiti['’]s\b", "TITI'S"),
        (r"\btasany\b", "TASANY"),
        (r"\bshinshu\b", "Shinshu"),
        (r"\bsun\s*quick\b", "Sunquick"),
        (r"\bchesdale\b", "Chesdale"),
        (r"\bnissi\b", "Nissi"),
        (r"\bnissin\b|\bnisin\b", "Nissin"),
        (r"\bmino\b", "MINO"),
        (r"\bpalo\b", "Palo"),
        (r"\bgreen\s+stock\b", "Green Stock"),
        (r"\bmidf(?:ie|ei|il)e?d\b", "Midfield"),
        (r"\bfuji\b", "Fuji"),
        (r"\baukobe\b", "Aukobe"),
        (r"\bhukobe\b", "Hukobe"),
        (r"\bamg\b", "AMG"),
        (r"\bdanifoods\b", "DaniFoods"),
        (r"\bbách\s+phước\s+sang\b", "Bách Phước Sang"),
        (r"\brantoul\b", "Rantoul Food"),
    )
)
_SUSHI_GRADE_RE = re.compile(r"(?:tôm|sushi|size).*\b[1-6]l\b", re.IGNORECASE)
_WEIGHT_RANGE_RE = re.compile(
    r"\d+(?:[.,]\d+)?\s*(?:kg|gr|gam|g|ml|lít|l)?\s*[-–~]\s*\d+(?:[.,]\d+)?\s*(?:kg|gr|gam|g|ml|lít|l)\b",
    re.IGNORECASE,
)
_ORIGIN_PROSE_RE = re.compile(r"(?:nhập\s+khẩu\s+từ|sản\s+xuất\s+tại)\s+([^\n<|•,;.)]+)", re.IGNORECASE)

_CATEGORY_ORIGIN_ISO2: dict[str, str] = {
    "THỊT BÒ BRASIL": "BR",
    "THỊT BÒ CANADA": "CA",
    "THỊT BÒ MỸ": "US",
    "THỊT BÒ NEW ZEALAND": "NZ",
    "THỊT BÒ NGA": "RU",
    "THỊT BÒ NHẬT – WAGYU": "JP",
    "THỊT BÒ ÚC": "AU",
    "THỊT BÒ VIỆT NAM": "VN",
    "THỊT CỪU – ÚC": "AU",
    "THỊT CỪU NEW ZEALAND": "NZ",
    "THỊT TRÂU ẤN ĐỘ": "IN",
}

_ORIGIN_TO_ISO2: dict[str, str] = {
    "việt nam": "VN",
    "viet nam": "VN",
    "vietnam": "VN",
    "hàn quốc": "KR",
    "korea": "KR",
    "nhật bản": "JP",
    "nhật": "JP",
    "japan": "JP",
    "mỹ": "US",
    "usa": "US",
    "úc": "AU",
    "australia": "AU",
    "new zealand": "NZ",
    "newzeland": "NZ",
    "canada": "CA",
    "brazil": "BR",
    "brasil": "BR",
    "nga": "RU",
    "russia": "RU",
    "ý": "IT",
    "italy": "IT",
    "pháp": "FR",
    "france": "FR",
    "tây ban nha": "ES",
    "spain": "ES",
    "đức": "DE",
    "germany": "DE",
    "trung quốc": "CN",
    "china": "CN",
    "thái lan": "TH",
    "thailand": "TH",
    "malaysia": "MY",
    "ấn độ": "IN",
    "india": "IN",
    "na uy": "NO",
    "nauy": "NO",
    "norway": "NO",
    "bỉ": "BE",
    "hà lan": "NL",
    "đan mạch": "DK",
    "đài loan": "TW",
    "indonesia": "ID",
    "chile": "CL",
    "ba lan": "PL",
    "ireland": "IE",
    "myanmar": "MM",
}

_UNIT_BY_VN: dict[str, str] = {
    "gói": "pack",
    "pack": "pack",
    "hũ": "jar",
    "jar": "jar",
    "lọ": "jar",
    "can": "pail",
    "thùng": "carton",
    "hộp": "box",
    "box": "box",
    "kg": "kg",
    "lít": "l",
    "l": "l",
    "chai": "bottle",
    "bịch": "bag",
    "túi": "bag",
    "bag": "bag",
    "khay": "tray",
    "tray": "tray",
    "cái": "pcs",
    "con": "pcs",
    "bộ": "set",
    "tấm": "block",
    "block": "block",
    "lon": "can",
    "tuýp": "pcs",
}


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>", "\n", raw, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    return html.unescape(text)


def _match_single_country_iso2(raw_text: str) -> str | None:
    low = re.sub(r"\s+", " ", raw_text).strip(" .;,()").lower()
    if not low:
        return None
    # Split on dual-origin separators and check if multiple distinct countries are named.
    parts = [p.strip() for p in re.split(r"[–\-/,]", low) if p.strip()]
    matched_codes: set[str] = set()
    for part in parts:
        for k, code in _ORIGIN_TO_ISO2.items():
            if part == k or re.search(rf"(?<!\w){re.escape(k)}(?!\w)", part):
                matched_codes.add(code)
                break
    if len(matched_codes) == 1:
        return next(iter(matched_codes))
    if len(matched_codes) > 1:
        # Ambiguous multi-country origin (e.g., "MỸ – BRAZIL") -> return None rather than guessing.
        return None
    return None


def _extract_origin(text: str, *, title: str = "", cat_names: list[str] | None = None) -> tuple[str | None, str | None]:
    # HG-ORIGIN-01: explicit text origin in title/description ALWAYS beats category taxonomy!
    origin_region_fallback: str | None = None
    m = _ORIGIN_LINE_RE.search(text)
    if m:
        origin_raw = re.sub(r"\s+", " ", m.group(1)).strip(" .;,")
        if origin_raw:
            origin_region_fallback = origin_raw[:160]
            iso2 = resolve_manufacturing_origin_iso2(origin_raw) or _match_single_country_iso2(origin_raw)
            if iso2 is not None:
                return iso2, origin_raw[:160]
    mp = _ORIGIN_PROSE_RE.search(text)
    if mp:
        prose_raw = re.sub(r"\s+", " ", mp.group(1)).strip(" .;,")
        iso2 = resolve_manufacturing_origin_iso2(prose_raw) or _match_single_country_iso2(prose_raw)
        if iso2:
            return iso2, origin_region_fallback or prose_raw[:160]
    pm = _TITLE_PAREN_COUNTRY_RE.search(title)
    if pm:
        inner = pm.group(1).strip()
        iso2 = _match_single_country_iso2(inner)
        if iso2:
            return iso2, origin_region_fallback
    # Scan title tokens unambiguously (e.g., "Mozzarella Ý", "Solarec Bỉ", "Cá hồi Na Uy")
    title_low = re.sub(r"\s+", " ", title).strip()
    if title_low and not re.search(r"cắt\s+kiểu|kiểu\s+pháp|hàn\s+quốc\s*\(", title_low, re.IGNORECASE):
        t_iso = resolve_manufacturing_origin_iso2(title_low)
        if t_iso:
            return t_iso, origin_region_fallback
    if origin_region_fallback is not None:
        return None, origin_region_fallback
    if cat_names:
        cat_isos = {_CATEGORY_ORIGIN_ISO2[c.upper()] for c in cat_names if c.upper() in _CATEGORY_ORIGIN_ISO2}
        if len(cat_isos) == 1:
            return next(iter(cat_isos)), None
    return None, None


def _extract_brand_from_text_or_title(text: str, title: str) -> str | None:
    m = _BRAND_LINE_RE.search(text)
    if m:
        raw_b = re.sub(r"\s+", " ", m.group(1)).strip(" .;:,")
        # Strip trailing legal entity suffixes or marketing parentheticals.
        raw_b = re.split(r"\s*[–-]\s*(?:công\s*ty|tnhh|cty|cổ\s*phần)", raw_b, maxsplit=1, flags=re.IGNORECASE)[0]
        raw_b = re.sub(r"\s*\([^)]*authentic[^)]*\)", "", raw_b, flags=re.IGNORECASE).strip(" .;:,")
        low = raw_b.lower()
        if (
            raw_b
            and low != "mout"
            and len(raw_b) >= 2
            and not raw_b.startswith("(")
            and not any(tok in low for tok in _IGNORED_BRAND_SUBSTRINGS)
        ):
            return raw_b[:120]
    for pat, canonical in _TITLE_BRAND_PATTERNS:
        if pat.search(title):
            return canonical
    return None


def _norm_net_unit(u_raw: str) -> str:
    low = u_raw.lower()
    if low in ("gr", "gam", "g"):
        return "g"
    if low == "kg":
        return "kg"
    if low == "ml":
        return "ml"
    return "l"


def _extract_vat(text: str) -> tuple[bool | None, str | None, int | None]:
    m = _VAT_EXCL_PCT_RE.search(text)
    if m:
        rate = int(m.group(1))
        if rate in (0, 5, 8, 10):
            return False, "taxable", rate
        return False, None, None
    if _VAT_EXCL_RE.search(text):
        return False, None, None
    m2 = _VAT_INCL_PCT_RE.search(text)
    if m2:
        rate = int(m2.group(1))
        if rate in (0, 5, 8, 10):
            return True, "taxable", rate
        return True, None, None
    if _VAT_INCL_RE.search(text):
        return True, None, None
    # Strictly undisclosed on site -> return None (NEVER fabricate VAT flag or % rate!).
    return None, None, None


class FoodLifeAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://foodlife.com.vn/ (Đà Nẵng)."""

    source_platform = "foodlife"
    source_type = SourceType.PUBLIC_WEB_API
    # Mixed / mostly undisclosed per-SKU; per-record parser sets exact True/False/None (never guesses!).
    source_price_includes_vat = False

    def __init__(self, *, cat_by_id: dict[int, dict[str, Any]] | None = None, fetched_at: datetime | None = None) -> None:
        self.cat_by_id = cat_by_id or {}
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = re.sub(r"\s+", " ", html.unescape(str(raw_record.get("name") or "")).replace("\xa0", " ")).strip()
        short_txt = _strip_html(raw_record.get("short_description"))
        full_txt = short_txt + "\n" + _strip_html(raw_record.get("description"))

        cats = raw_record.get("categories") or []
        cat_names = [html.unescape(str(c.get("name") or "")).strip() for c in cats if c.get("name")]
        raw_cat = " > ".join(cat_names) if cat_names else None
        mapped_cat: str | None = None
        brand_name: str | None = None
        for cname in cat_names:
            cu = cname.upper()
            if brand_name is None and cu in _BRAND_FROM_CATEGORY:
                # Never overwrite unrelated brand (e.g., Chesdale / unlabeled Parmesan inside WP 'ANCHOR' category!)
                if cu == "ANCHOR" and not re.search(r"\banchor\b", name, re.IGNORECASE):
                    continue
                brand_name = _BRAND_FROM_CATEGORY[cu]
            if mapped_cat is None and cu in FOODLIFE_CATEGORY_MAP:
                mapped_cat = FOODLIFE_CATEGORY_MAP[cu]
        for pat, cat_override in _FOODLIFE_TITLE_CATEGORY_OVERRIDES:
            if pat.search(name):
                mapped_cat = cat_override
                break

        # Do NOT copy distributor "BÁCH PHÚC PHƯƠNG" as manufacturer brand!
        if brand_name is None:
            brand_name = _extract_brand_from_text_or_title(full_txt, name)
        brand_status = "branded" if brand_name else "unbranded"
        mapped_cat = resolve_frozen_protein_category(mapped_cat, name, brand_name)

        # Parse unit & net content from explicit "Giá .../<unit> [size]", "ĐVT:", "500gr/pack", or product-name cues.
        unit = "pcs"
        net_val: float | None = None
        net_unit: str | None = None
        m_u = _PRICE_UNIT_RE.search(short_txt)
        if m_u:
            unit = _UNIT_BY_VN.get(m_u.group(1).lower(), "pcs")
            if m_u.group(2) and m_u.group(3):
                net_val = float(m_u.group(2).replace(",", "."))
                net_unit = _norm_net_unit(m_u.group(3))
        else:
            m_ul = _UNIT_LINE_RE.search(short_txt)
            if m_ul:
                unit = _UNIT_BY_VN.get(m_ul.group(1).lower(), "pcs")
            else:
                m_ps = _PACK_SLASH_RE.search(name)
                if m_ps:
                    net_val = float(m_ps.group(1).replace(",", "."))
                    net_unit = _norm_net_unit(m_ps.group(2))
                    unit = _UNIT_BY_VN.get(m_ps.group(3).lower(), "pack")
                else:
                    name_low = name.lower()
                    for vn_u, code in (
                        ("can ", "pail"), ("thùng ", "carton"), ("hộp ", "box"), ("/ hộp", "box"), ("/hộp", "box"),
                        ("gói ", "pack"), ("pack ", "pack"), ("hũ ", "jar"), ("chai ", "bottle"),
                        ("khối ", "block"), ("túi ", "bag"), ("bịch ", "bag"),
                        ("khay ", "tray"), ("lon ", "can"), ("/kg", "kg"),
                    ):
                        if vn_u in name_low:
                            unit = code
                            break
        # Anchor/Chesdale multi-pack & bulk formats (never leave bare unit="pcs" when title clearly gives pack format)
        if unit == "pcs" and re.search(r"(?:\banchor\b|\bchesdale\b|parmesan)", name, re.IGNORECASE):
            if re.search(r"\(\s*\d+\s*x\s*\d+(?:[.,]\d+)?\s*(?:kg|g|l|ml)\s*\)", name, re.IGNORECASE):
                unit = "carton"
            elif re.search(r"cream|milk", name, re.IGNORECASE):
                unit = "box"
            elif re.search(r"butter|phô\s*mai|mozzarella", name, re.IGNORECASE):
                unit = "block"

        if unit in ("kg", "l") and net_val is None:
            net_val = 1.0
            net_unit = unit
        elif net_val is None and unit == "carton":
            mc_carton = re.search(r"\(\s*(\d+)\s*x\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l)\s*\)", name, re.IGNORECASE)
            if mc_carton:
                net_val = round(float(mc_carton.group(1)) * float(mc_carton.group(2).replace(",", ".")), 4)
                net_unit = _norm_net_unit(mc_carton.group(3))
        elif net_val is None and unit != "carton":
            # Guard sushi shrimp size grades ("4L", "3L") and variable weight ranges ("700gr-1.5kg", "200-400gr")!
            m_wl = _WEIGHT_LINE_RE.search(short_txt)
            m_cf = re.search(
                r"\(\s*(\d+)\s*(?:gói|túi|hộp)\s*[x×*]\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l)\s*\)(?:\s*[x×*]\s*(\d+)\s*(?:th|thùng|hộp|gói)?)?",
                name,
                re.IGNORECASE,
            )
            if m_cf:
                outer_cnt = int(m_cf.group(4)) if m_cf.group(4) else 1
                if outer_cnt > 1:
                    unit = "carton"
                net_val = round(outer_cnt * int(m_cf.group(1)) * float(m_cf.group(2).replace(",", ".")), 4)
                net_unit = _norm_net_unit(m_cf.group(3))
            elif m_wl:
                net_val = float(m_wl.group(1).replace(",", "."))
                net_unit = _norm_net_unit(m_wl.group(2))
            elif not _WEIGHT_RANGE_RE.search(name):
                m_nc = _PACK_CONTENT_RE.search(name)
                if m_nc and not (m_nc.group(2).lower() == "l" and _SUSHI_GRADE_RE.search(name)):
                    net_val = float(m_nc.group(1).replace(",", "."))
                    net_unit = _norm_net_unit(m_nc.group(2))

        prices = raw_record.get("prices") or {}
        p_str = str(prices.get("price") or "").strip()
        raw_price: int | None = int(p_str) if p_str.isdigit() and int(p_str) > 0 else None

        price_includes_vat, vat_status, vat_rate = _extract_vat(full_txt)
        if raw_price is None:
            price_includes_vat, vat_status, vat_rate = None, None, None

        origin_iso, origin_region = _extract_origin(full_txt, title=name, cat_names=cat_names)
        sku = html.unescape(str(raw_record.get("sku") or "")).strip() or f"FL-{pid}"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        return {
            "supplier": FOODLIFE_DISTRIBUTOR,
            "distributor": FOODLIFE_DISTRIBUTOR,
            "category_code": mapped_cat,
            "product_name": name,
            "is_packaged": None,
            "brand_status": brand_status,
            "brand": brand_name,
            "unit": unit,
            "net_content_value": net_val,
            "net_content_unit": net_unit,
            "vat_status": vat_status,
            "vat_rate": vat_rate,
            "origin_country": origin_iso,
            "origin_region": origin_region,
            "source": {
                "platform": "foodlife_dad",
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": raw_cat,
                "url": raw_record.get("permalink"),
                "api_endpoint": "https://foodlife.com.vn/wp-json/wc/store/v1/products",
                "price_includes_vat": price_includes_vat,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
