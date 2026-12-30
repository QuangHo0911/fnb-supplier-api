from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified public branch contact details from https://cloudmart.vn/lien-he/
CLOUDMART_BRANCHES: dict[str, dict[str, Any]] = {
    "DAD": {
        "name": "Công ty TNHH MTV CloudMart (Đà Nẵng)",
        "supplier_role": "distributor",
        "city_code": "DAD",
        "address": "65 Mai Xuân Thưởng, P. Hòa Khê, Q. Thanh Khê, TP. Đà Nẵng",
        "phone": "+84867117024",
        "secondary_phones": ["+84888183246", "+84917383131"],
        "website_url": "https://cloudmart.vn",
        "source_platform": "cloudmart",
        "source_supplier_id": "cloudmart-dad",
    },
    "HCM": {
        "name": "Công ty TNHH MTV CloudMart (TP.HCM)",
        "supplier_role": "distributor",
        "city_code": "HCM",
        "address": "144 Nguyễn Hữu Dật, P. Tây Thạnh, TP. Hồ Chí Minh",
        "phone": "+84869009024",
        "secondary_phones": ["+84917383131"],
        "website_url": "https://cloudmart.vn",
        "source_platform": "cloudmart",
        "source_supplier_id": "cloudmart-hcm",
    },
}

# Strict 1-to-1 category mappings; ambiguous/non-core groups stay None (pending_review).
CLOUDMART_CATEGORY_MAP: dict[str, str] = {
    "Bơ Các Loại": "butter_cheese",
    "Phô Mai Các Loại": "butter_cheese",
    "Kem sữa béo Các Loại": "milk_cream",
    "Sữa Chua Các Loại": "milk_cream",
    "Sữa Đặc Các Loại": "milk_cream",
    "Sữa Tươi Các Loại": "milk_cream",
    "Cà Phê Bột Các Loại": "coffee_tea",
    "Trà Các Loại": "coffee_tea",
    "Đường Các Loại": "sugar_sweetener",
    "Sauce Các Loại": "sauce_condiment",
    "Syrup": "syrup_puree",
    "Syrup Các Loại": "syrup_puree",
    "Puree/ Fruitmix Các Loại": "syrup_puree",
    "Sinh Tố – Mứt – Purre": "syrup_puree",
    "Sinh Tố - Mứt - Purre": "syrup_puree",
    "Bột làm trà sữa": "syrup_puree",
    "Nước Ép Trái Cây Các Loại": "beverage_rtd",
    "Nước Suối/Nước Ngọt Các Loại": "beverage_rtd",
    "Trái Cây Ngâm Các Loại": "canned_veg_fruit",
    "Trái cây khô các loại": "dried_legume_nut",
    "Hạt các loại": "dried_legume_nut",
    "Trái cây tươi đông lạnh": "frozen_produce",
    "Trân Châu Các Loại": "topping_bubble_tea",
    "Popping các loại": "topping_bubble_tea",
    "Thạch Nha Đam Các Loại": "topping_bubble_tea",
    "Thạch Rau Câu Các Loại": "topping_bubble_tea",
    "Rượu các loại": "alcohol_spirits",
    "Giấy Các Loại": "kitchen_consumable",
    "Ly, cốc các loại": "kitchen_consumable",
    "Vật tư tiêu hao (ống hút, túi …)": "kitchen_consumable",
    "Vật tư tiêu hao (ống hút, túi ...)": "kitchen_consumable",
    "Dụng Cụ Các Loại": "kitchen_equipment",
    "Hóa mỹ phẩm các loại": "cleaning_supplies",
}

# Strict title-based fallback ONLY when upstream product lacks category (Group B) or sits in "Gia vị các loại" with salt.
_CLOUDMART_TITLE_CATEGORY_RULES: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pat, re.IGNORECASE), cat_code)
    for pat, cat_code in (
        (r"\btrân\s+châu\b", "topping_bubble_tea"),
        (r"\b(?:syrup|puree|fruitmix|sinh\s+tố|mứt|bột\s+sữa)\b", "syrup_puree"),
        (r"\b(?:hồng\s+trà|lục\s+trà|trà\s+đen|trà\s+thái|trà\s+túi\s+lọc|trà\s+cozy|trà\s+tam\s+mã|matcha|bột\s+ca[o]?cao)\b", "coffee_tea"),
        (r"\b(?:kem\s+làm\s+bánh|sữa\s+chua)\b", "milk_cream"),
        (r"\b(?:nước\s+ép|nước\s+suối|nước\s+uống\s+tăng\s+lực)\b", "beverage_rtd"),
        (r"\bchanh\s+muối\b", "pickled_preserved"),
        (r"\b(?:chocolate|bơ\s+đậu\s+phộng)\b", "other_packaged"),
    )
)

# Verified brands appearing explicitly in Cloud Mart product titles.
_TITLE_BRAND_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pat, re.IGNORECASE), canonical)
    for pat, canonical in (
        (r"\bnhất\s+hương\b", "Nhất Hương"),
        (r"\bgolden\s+farm\b", "Golden Farm"),
        (r"\bmama\s+rosa\b", "Mama Rosa"),
        (r"\bth\s+true\s+milk\b", "TH True Milk"),
        (r"\bclassy\s+food\b", "Classy Food"),
        (r"\bcacao\s+talk\b", "Cacao Talk"),
        (r"\bdp\s*food\b", "DP Food"),
        (r"\bđại\s+long\b", "Đại Long"),
        (r"\blộc\s+phát\b", "Lộc Phát"),
        (r"\bphúc\s+long\b", "Phúc Long"),
        (r"\bbiên\s+hòa\b", "Biên Hòa"),
        (r"\bxuân\s+thịnh\b", "Xuân Thịnh"),
        (r"\bviệt\s+anh\s+tea\b", "Việt Anh Tea"),
        (r"\bbb\s+tea\b", "BB Tea"),
        (r"\bgood\s+heart\b", "Good Heart"),
        (r"\bbốn\s+mùa\b", "Bốn Mùa"),
        (r"\bwonderfull?\b", "Wonderful"),
        (r"\bthanh\s+bình\b", "Thanh Bình"),
        (r"\btrung\s+nguyên\b", "Trung Nguyên"),
        (r"\bhùng\s+phát\b", "Hùng Phát"),
        (r"\bkun\s+han\b", "Kun Han"),
        (r"\bhi\s+tea\b", "Hi Tea"),
        (r"\bding\s*fong\b", "Ding Fong"),
        (r"\blong\s*beach\b", "LongBeach"),
        (r"\bmonin\b", "Monin"),
        (r"\btorani\b", "Torani"),
        (r"\bboduo\b", "Boduo"),
        (r"\bbkb\b", "BKB"),
        (r"\bandros\b", "Andros"),
        (r"\bdavinci\b", "DaVinci"),
        (r"\bcozy\b", "Cozy"),
        (r"\bvico\b", "Vico"),
        # Avoid false positive on "Vico Pure Rich Coconut Milk" ("Rich" as adjective).
        (r"(?<!pure\s)\brich'?s?\b(?!\s+coconut)", "Rich's"),
        (r"\bosterberg\b", "Osterberg"),
        (r"\bgiffard\b", "Giffard"),
        (r"\bteisseire\b", "Teisseire"),
        (r"\bl[uú]ave\b", "Lúave"),
        (r"\bberrino\b", "Berrino"),
        (r"\bhosen\b", "Hosen"),
        (r"\bvinamilk\b", "Vinamilk"),
        (r"\baumi?s\b", "AUMIS"),
        (r"\bpomona\b", "Pomona"),
        (r"\bahmad\b", "Ahmad"),
        (r"\banchor\b", "Anchor"),
        (r"\bhershey'?s?\b", "Hershey's"),
        (r"\bdilmah\b", "Dilmah"),
        (r"\blipton\b", "Lipton"),
        (r"\bavonmore\b", "Avonmore"),
        (r"\btoschi\b", "Toschi"),
        (r"\bsunquick\b", "Sunquick"),
        (r"\bonemix\b", "Onemix"),
        (r"\bler\s*mao\b", "Lermao"),
        (r"\bdedu\b", "Dedu"),
        (r"\bqoa\b", "QOA"),
        (r"\bvinsaf\b", "Vinsaf"),
        (r"\bvinatissue\b", "Vinatissue"),
        (r"\bfreshy\b", "Freshy"),
        (r"\bohla\b", "Ohla"),
        (r"\bhunufa\b", "Hunufa"),
        (r"\bsavo\b", "Savo"),
        (r"\bfruitmix\b", "Fruitmix"),
        (r"\btop\s+up\b", "Top Up"),
        (r"\bdans\b", "Dans"),
        (r"\bwao\b", "WAO"),
        (r"\beurodeli\b", "Eurodeli"),
        (r"\bonefood\b", "Onefood"),
        (r"\bsunup\b", "SunUp"),
        (r"\bfibi\b", "FiBi"),
        (r"\btrendy\b", "Trendy"),
        (r"\bhestia\b", "Hestia"),
        (r"\bnif\b", "NIF"),
        (r"\bchatarmua\b", "CHATARMUA"),
        (r"\btiko\b", "TIKO"),
        (r"\byoucoco\b", "Youcoco"),
        (r"\bvilla\b", "Villa"),
        (r"\bzeta\b", "Zeta"),
        (r"\bhantae\b", "Hantae"),
        (r"\btakafood\b|\btaka\b", "TakaFood"),
        # Group D additions (verified verbatim in Cloud Mart product titles)
        (r"\blavie\b", "Lavie"),
        (r"\bred\s*bull\b", "Red Bull"),
        (r"\boldenburger\b", "Oldenburger"),
        (r"\bthe\s+alternative\b", "The Alternative"),
        (r"\bprima\b", "Prima"),
        (r"\bmimosa\b", "Mimosa"),
        (r"\bfresko\b", "Fresko"),
        (r"\bsenorita\b", "Senorita"),
        (r"\bmaulin\b", "Maulin"),
        (r"\beasylife\b", "Easylife"),
        (r"\ban\s+khê\b", "An Khê"),
        (r"\bseoul\b", "Seoul"),
        (r"\btropycanada\b", "Tropycanada"),
        (r"\byishengda\b", "Yishengda"),
        (r"\btrường\s+đạt\b", "Trường Đạt"),
        (r"\byo\s+jelly\b", "Yo Jelly"),
        (r"\bgia\s+uy\b", "Gia Uy"),
        (r"\bcreamywhip\b", "Creamywhip"),
        (r"\boatside\b", "Oatside"),
        (r"\bnestl[eé]\b|\bnesle\b", "Nestlé"),
        (r"\bhappy\s+barn\b", "Happy Barn"),
        (r"\bcarnation\b", "Carnation"),
        (r"\bschweppes\b", "Schweppes"),
        (r"\baquafina\b", "Aquafina"),
        (r"\bwonderfarm\b", "Wonderfarm"),
        (r"\bevervess\b", "Evervess"),
        (r"\bcoca\s+lon\b|\bcoca-cola\b", "Coca-Cola"),
        (r"\bboddob\b", "Boddob"),
        (r"\brhodes\b", "Rhodes"),
        (r"\btatua\b", "Tatua"),
        (r"\bicehot\b", "Icehot"),
        (r"\blarosee\b", "LaRosee"),
        (r"\bmlekovita\b", "Mlekovita"),
        (r"\blafresh\b", "Lafresh"),
        (r"\blong\s+thành\b", "Long Thành"),
        (r"\bthanh\s+hà\b", "Thanh Hà"),
        (r"\bfalu\b", "Falu"),
        (r"\bkievit\b", "Kievit"),
        (r"\bfrima\b", "Frima"),
        (r"\bsunny\b", "Sunny"),
        (r"\b1-tea\b", "1-Tea"),
        (r"\bhoa\s+trân\b", "Hoa Trân"),
        (r"\bbảo\s+ngân\b", "Bảo Ngân"),
        (r"\bsing\s+việt\b", "SING VIỆT"),
        (r"\bcầu\s+tre\b", "Cầu Tre"),
        (r"\bmạnh\s+dũng\b", "Mạnh Dũng"),
        (r"\btam\s+mã\b", "Tam Mã"),
        (r"\bth\s+sugar\b", "TH Sugar"),
        (r"\bptaste\b", "Ptaste"),
        (r"\bolam\b", "Olam"),
        (r"\bánh\s+ngọc\b", "Ánh Ngọc"),
        (r"\bcaptain\s+morgan\b", "Captain Morgan"),
        (r"\bvodka\s+hà\s+nội\b", "Vodka Hà Nội"),
        (r"\bduy\s+tân\b", "Duy Tân"),
        (r"\bwondeful\b", "Wonderful"),
        (r"\b(?:hiệu|đậu\s+đỏ|hồng\s+trà)\s+king\b", "King"),
    )
)
_CASE_SENSITIVE_BRAND_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bTIM\b"), "TIM"),
)

_TRAILING_UNIT_RE = re.compile(
    r"[–\-]\s*(chai|gói|goi|hộp|hop|lon|bịch|cuộn|can|hũ|hủ|túi|khay|cái|thùng|bao|khối|lọ|bộ|vỉ|lốc|cây|kg|lít|l)\s*$",
    re.IGNORECASE,
)
_PAREN_CARTON_RE = re.compile(r"\([^)]*(?:thùng|/t\b|h/t\b)[^)]*\)", re.IGNORECASE)
_CARTON_INNER_UNIT_RE = re.compile(r"\(\s*\d+\s*(chai|gói|hộp|h|lon|bịch|hũ|hủ|túi|lọ)\s*/\s*(?:thùng|t)\s*\)", re.IGNORECASE)
_MULTIPACK_RE = re.compile(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l)\s*[*×x]\s*(\d+)\s*(?:túi|gói|viên|cái|hũ|hộp|lon|chai)?\b", re.IGNORECASE)
_SIZE_RE = re.compile(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l)(?=\s|$|[^a-zA-Z]|x\d|\*\d)", re.IGNORECASE)
_ORIGIN_LINE_RE = re.compile(r"xuất\s*xứ\s*:\s*([^\n<|•;\-]+)", re.IGNORECASE)

_UNIT_BY_VN: dict[str, str] = {
    "chai": "bottle",
    "gói": "pack",
    "goi": "pack",
    "hộp": "box",
    "hop": "box",
    "h": "box",
    "lon": "can",
    "bịch": "bag",
    "túi": "bag",
    "cuộn": "roll",
    "can": "pail",
    "hũ": "jar",
    "hủ": "jar",
    "lọ": "jar",
    "khay": "tray",
    "cái": "pcs",
    "thùng": "carton",
    "bao": "bag",
    "khối": "block",
    "bộ": "set",
    "vỉ": "pack",
    "lốc": "pack",
    "cây": "pack",
    "kg": "kg",
    "lít": "l",
    "l": "l",
}

_ORIGIN_ISO2: dict[str, str] = {
    "việt nam": "VN",
    "viet nam": "VN",
    "vietnam": "VN",
    "gia lai": "VN",
    "úc": "AU",
    "australia": "AU",
    "mỹ": "US",
    "usa": "US",
    "thái lan": "TH",
    "thailand": "TH",
    "malaysia": "MY",
    "đài loan": "TW",
    "taiwan": "TW",
    "pháp": "FR",
    "france": "FR",
    "hàn quốc": "KR",
    "nhật bản": "JP",
    "trung quốc": "CN",
    "ý": "IT",
}


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>", "\n", raw, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    return html.unescape(text)


def _norm_unit_code(u_raw: str) -> str:
    low = u_raw.lower()
    if low in ("gr", "gam", "g"):
        return "g"
    if low == "kg":
        return "kg"
    if low == "ml":
        return "ml"
    return "l"


def _extract_unit_and_size(title: str) -> tuple[str, float | None, str | None]:
    unit = "pcs"
    mu = _TRAILING_UNIT_RE.search(title)
    if mu:
        unit = _UNIT_BY_VN.get(mu.group(1).lower(), "pcs")
    else:
        mc = _CARTON_INNER_UNIT_RE.search(title)
        if mc:
            unit = _UNIT_BY_VN.get(mc.group(1).lower(), "pcs")

    # Strip carton spec parentheticals like "(24h/t)" or "(12 chai/thùng)" before parsing single-item weight/volume.
    cleaned = _PAREN_CARTON_RE.sub(" ", title)
    if unit == "carton":
        return unit, None, None

    # Handle multi-sachet packs like "2g*20 túi" -> 40.0 g (only when unit is box/pack/bag, NOT bottle "750ml x12"!).
    if unit in ("box", "pack", "bag"):
        mm = _MULTIPACK_RE.search(cleaned)
        if mm:
            # Skip bottle/can carton multipliers like "750ml x 12" where trailing text lacks sachet keyword.
            frag = mm.group(0).lower()
            if any(w in frag for w in ("túi", "gói", "viên", "cái")):
                per_val = float(mm.group(1).replace(",", "."))
                count = int(mm.group(3))
                return unit, round(per_val * count, 4), _norm_unit_code(mm.group(2))

    ms = _SIZE_RE.search(cleaned)
    if not ms:
        if unit in ("kg", "l"):
            return unit, 1.0, unit
        return unit, None, None
    val = float(ms.group(1).replace(",", "."))
    return unit, val, _norm_unit_code(ms.group(2))


def _extract_origin(text: str) -> tuple[str | None, str | None]:
    m = _ORIGIN_LINE_RE.search(text)
    if not m:
        return None, None
    raw_o = re.sub(r"\s+", " ", m.group(1)).strip(" .;:,")
    if not raw_o:
        return None, None
    low = raw_o.lower()
    matched = {code for k, code in _ORIGIN_ISO2.items() if re.search(rf"(?<!\w){re.escape(k)}(?!\w)", low)}
    if len(matched) == 1:
        return next(iter(matched)), raw_o[:120]
    return None, raw_o[:120]


class CloudMartAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://cloudmart.vn/ (Đà Nẵng & TP.HCM)."""

    source_platform = "cloudmart"
    source_type = SourceType.PUBLIC_WEB_API
    # Zero VAT disclosures published on cloudmart.vn -> per-record None (never fabricated!).
    source_price_includes_vat = False

    def __init__(
        self,
        *,
        region_code: str = "DAD",
        cat_by_id: dict[int, dict[str, Any]] | None = None,
        fetched_at: datetime | None = None,
    ) -> None:
        rc = region_code.strip().upper()
        if rc not in CLOUDMART_BRANCHES:
            raise ValueError(f"Unsupported Cloud Mart region_code: {region_code!r}")
        self.region_code = rc
        self.cat_by_id = cat_by_id or {}
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = html.unescape(str(raw_record.get("name") or "")).strip()
        short_txt = _strip_html(raw_record.get("short_description"))
        full_txt = short_txt + "\n" + _strip_html(raw_record.get("description"))

        cats = raw_record.get("categories") or []
        cat_names = [html.unescape(str(c.get("name") or "")).strip() for c in cats if c.get("name")]
        raw_cat = " > ".join(cat_names) if cat_names else None
        mapped_cat: str | None = None
        for cname in cat_names:
            if cname in CLOUDMART_CATEGORY_MAP:
                mapped_cat = CLOUDMART_CATEGORY_MAP[cname]
                break
        if mapped_cat is None and not cat_names:
            for pat, cat_code in _CLOUDMART_TITLE_CATEGORY_RULES:
                if pat.search(name):
                    mapped_cat = cat_code
                    break
        elif mapped_cat is None and "Gia vị các loại" in cat_names and re.search(r"\bmuối\b", name, re.IGNORECASE):
            mapped_cat = "salt"

        brand_name: str | None = None
        for pat, canonical in _TITLE_BRAND_PATTERNS:
            if pat.search(name):
                brand_name = canonical
                break
        if brand_name is None:
            for pat, canonical in _CASE_SENSITIVE_BRAND_PATTERNS:
                if pat.search(name):
                    brand_name = canonical
                    break
        brand_status = "branded" if brand_name else "unbranded"

        unit, net_val, net_unit = _extract_unit_and_size(name)

        prices = raw_record.get("prices") or {}
        p_str = str(prices.get("price") or "").strip()
        raw_price: int | None = int(p_str) if p_str.isdigit() and int(p_str) > 0 else None

        origin_iso, origin_region = _extract_origin(full_txt)
        # Always use CM-{pid} because 12 upstream Cloud Mart SKUs are duplicated across distinct product IDs!
        sku = f"CM-{pid}"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        branch = CLOUDMART_BRANCHES[self.region_code]

        return {
            "supplier": branch,
            "distributor": branch,
            "category_code": mapped_cat,
            "product_name": name,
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
                "platform": f"cloudmart_{self.region_code.lower()}",
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": raw_cat,
                "url": raw_record.get("permalink"),
                "api_endpoint": "https://cloudmart.vn/wp-json/wc/store/v1/products",
                "price_includes_vat": None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
