from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import (
    BaseSourceAdapter,
    is_empty_container_or_machine,
    resolve_manufacturing_origin_iso2,
)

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
    "Gas Các Loại": "kitchen_consumable",
    "Dụng Cụ Các Loại": "kitchen_equipment",
    "Nước cốt dừa": "milk_cream",
    "Xí Muội/Chanh Muối Các Loại": "pickled_preserved",
    "Bánh/Kẹo/ Ngũ Cốc Các Loại": "other_packaged",
    "Hóa mỹ phẩm các loại": "cleaning_supplies",
}

# Strict title-based fallback ONLY when upstream product lacks category (Group B) or sits in "Gia vị các loại" with salt.
_CLOUDMART_TITLE_CATEGORY_RULES: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pat, re.IGNORECASE), cat_code)
    for pat, cat_code in (
        (r"\b(?:trân\s+châu|bột\s+thạch|bột\s+pudding)\b", "topping_bubble_tea"),
        (r"\b(?:syrup|puree|fruitmix|sinh\s+tố|mứt|bột\s+sữa|bột\s+làm\s+kem)\b", "syrup_puree"),
        (r"\b(?:hồng\s+trà|lục\s+trà|trà\s+đen|trà\s+thái|trà\s+túi\s+lọc|trà\s+cozy|trà\s+tam\s+mã|trà\s+hoa\s+đậu\s+biếc|matcha|bột\s+ca[o]?cao)\b", "coffee_tea"),
        (r"\bbơ\s+lạt\b", "butter_cheese"),
        (r"\b(?:kem\s+làm\s+bánh|kem\s+yogurt|kem\s+trang\s+trí|kem\s+sữa\s+whipping|whipping\s+cream|sữa\s+chua|sữa\s+đặc)\b", "milk_cream"),
        (r"\b(?:nước\s+ép|nước\s+suối|nước\s+uống\s+tăng\s+lực)\b", "beverage_rtd"),
        (r"\bchanh\s+muối\b", "pickled_preserved"),
        (r"\bcam\s+ngâm\s+đóng\s+hộp\b", "canned_veg_fruit"),
        (r"\b(?:bột\s+m[ìỳ]|bột\s+làm\s+bánh)\b", "flour_starch"),
        (r"\b(?:vụn\s+dừa|kỷ\s+tử|táo\s+đỏ\s+khô)\b", "dried_legume_nut"),
        (r"\b(?:đường\s+ngọc\s+trai|đường\s+kiêng|đường\s+nâu)\b", "sugar_sweetener"),
        (r"\bnước\s+rửa\s+tay\b", "cleaning_supplies"),
        (r"\bthạch\s+cá\s+rau\s+câu\b", "topping_bubble_tea"),
        (r"\bnem\s+chua\s+rán\b", "frozen_prepared_food"),
        (r"\b(?:rây\s+lọc|bình\s+nhựa|bộ\s+cọ\s+quét|ramenkin|dụng\s+cụ\s+khui|máy\s+tạo\s+bọt|vợt\s+lược)\b", "kitchen_equipment"),
        (r"\b(?:chocolate|socola\s+chip|bơ\s+đậu\s+phộng|hạt\s+phỉ\s+phết\s+cacao|kẹo\s+trang\s+trí|kẹo\s+mini|màu\s+đỏ\s+giáng\s+sinh|bột\s+hoa\s+đậu\s+biếc|dừa\s+giòn)\b", "other_packaged"),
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
        # Package 1-3 verified brands from Cloud Mart quarantine & gas/bakery lines
        (r"\bvipep\b", "Vipep"),
        (r"\bmao\s*mao\b", "Mao Mao"),
        (r"\bbibi\b", "BiBi"),
        (r"\bminh\s+hạnh\b", "Minh Hạnh"),
        (r"\bth\s+true\s+yogurt\b", "TH True Yogurt"),
        (r"\bknorr\b", "Knorr"),
        (r"\bewald\b", "Ewald"),
        (r"\boreo\b", "Oreo"),
        (r"\bdole\b", "Dole"),
        (r"\bdairymont\b", "Dairymont"),
        (r"\bmillac\b", "Millac"),
        (r"\bnutella\b", "Nutella"),
        (r"\bvivo\b", "Vivo"),
        (r"\bwhip-?it!?\b", "Whip-it"),
        (r"\bisi\b", "iSi"),
        (r"\bhiệp\s+long\b", "Hiệp Long"),
        (r"\bgia\s+thịnh\s+phát\b", "Gia Thịnh Phát"),
        (r"\btấn\s+lộc\b", "Tấn Lộc"),
        (r"\bthuận\s+phát\b", "Thuận Phát"),
        (r"\bmom\s+cooks\b", "Mom Cooks"),
        (r"\byelanshan\b", "YeLanShan"),
        (r"\bhàng\s+huy\b", "Hàng Huy"),
        (r"\bbaker'?s?\s+choice\b", "Baker's Choice"),
        (r"\bmaika\b", "Maika"),
        (r"\bđà\s+lạt\s+milk\b", "Đà Lạt Milk"),
        (r"\bcrown\b", "Crown"),
        (r"\btopkid\b", "Topkid"),
        (r"\basiamlik\b", "Asiamlik"),
        (r"\bcocochips\b", "Cocochips"),
        (r"\bpremierwin\b", "PremierWin"),
        (r"\bamoza\b", "Amoza"),
        (r"\bwilton\b", "Wilton"),
        (r"\bglo\*?food\b", "Glofood"),
        (r"\baquala\b", "Aquala"),
        (r"\bniagara\s+farms?\b", "Niagara Farms"),
        (r"\bxiaka\b", "XIAKA"),
        # Batch 1 tail verified verbatim brands from Cloud Mart powder/snack pending rows
        (r"\bmintana\b", "MINTANA"),
        (r"\btobee\b", "TOBEE"),
        (r"\bverozyme\b", "Verozyme"),
        (r"\brồng\s+vàng\s+hoàng\s+gia\b", "Rồng Vàng Hoàng Gia"),
        (r"\bciel\b", "CIEL"),
        (r"\bnam\s+phát\b", "Nam Phát"),
        (r"\bneicha\b", "Neicha"),
        (r"\btân\s+thanh\s+ngọc\b", "Tân Thanh Ngọc"),
        (r"\bsóc\s+vàng\b", "Sóc Vàng"),
        (r"\bthới\s+vương\b", "Thới Vương"),
        (r"\bchung\s+phát\b", "Chung Phát"),
        (r"\bking\s+sun\b", "King Sun"),
        (r"\bdenfood\b", "Denfood"),
    )
)
_CASE_SENSITIVE_BRAND_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bTIM\b"), "TIM"),
)

_TRAILING_UNIT_RE = re.compile(
    r"(?:[–\-]\s*|\(\s*)(chai|gói|goi|hộp|hop|lon|bịch|cuộn|can|hũ|hủ|túi|khay|cái|thùng|bao|khối|lọ|bộ|vỉ|lốc|cây|xô|kg|lít|l)\s*\)?\s*$",
    re.IGNORECASE,
)
_SLUG_UNIT_RE = re.compile(r"-(goi|chai|hop|lon|tui|xo|vi|hu|bich|cuon|thung|bao)$", re.IGNORECASE)
_PAREN_CARTON_RE = re.compile(r"\([^)]*(?:thùng|/t\b|h/t\b|c/t\b|g/t\b)[^)]*\)", re.IGNORECASE)
_CARTON_INNER_UNIT_RE = re.compile(r"\(\s*\d+\s*(chai|gói|hộp|h|lon|bịch|hũ|hủ|túi|lọ)\s*/\s*(?:thùng|t)\s*\)", re.IGNORECASE)
_CARTON_DRINK_RE = re.compile(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(ml|lít|l)\s*[*×x]\s*(\d+)\s*(?:lon|chai)\b|\(\s*1\s*thùng\s*[x×*]\s*(\d+)\s*(?:lon|chai)\s*\)|\(\s*(\d+)\s*(?:chai|lon)\s*\)", re.IGNORECASE)
_MULTIPACK_COUNT_FIRST_RE = re.compile(r"(?<!\d)(\d+)\s*(?:túi|gói|hũ|hộp|lon|chai)\s*[*×x]\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l)(?=$|[\s).,;/|*×x+\-])", re.IGNORECASE)
_MULTIPACK_SIZE_FIRST_RE = re.compile(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l)\s*[*×x]\s*(\d+)\s*(túi|gói|viên|cái|hũ|hộp|lon|chai|g)?(?=$|[\s).,;/|*×x+\-])", re.IGNORECASE)
_MULTIPACK_BARE_SACHET_RE = re.compile(r"\(\s*(\d+)\s*[*×x]\s*(\d+(?:[.,]\d+)?)\s*(g|gr|gam)\s*\)", re.IGNORECASE)
# Unicode-safe trailing boundary so Vietnamese "25 gói", "20 gói" NEVER match "g"!
_SIZE_RE = re.compile(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l)(?=$|[\s).,;/|*×x+\-])", re.IGNORECASE)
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
    "vỉ": "tray",
    "xô": "pail",
    "xo": "pail",
    "hu": "jar",
    "bich": "bag",
    "cuon": "roll",
    "tui": "bag",
    "thung": "carton",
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


def _extract_unit_and_size(title: str, permalink: str = "") -> tuple[str, float | None, str | None]:
    unit = "pcs"
    mu = _TRAILING_UNIT_RE.search(title)
    if mu:
        unit = _UNIT_BY_VN.get(mu.group(1).lower(), "pcs")
    elif re.search(r"\(\s*\d+\s*(?:kg|g|gr|l|ml)\s*/\s*xô\s*\)", title, re.IGNORECASE):
        unit = "pail"
    else:
        mc = _CARTON_INNER_UNIT_RE.search(title)
        if mc:
            unit = _UNIT_BY_VN.get(mc.group(1).lower(), "pcs")

    # Detect carton drink multipacks (e.g., "250ml*24lon", "330ml (1thùng x 24lon)", "Aquafina ( 24 chai)").
    # Skip if title explicitly says "– Hộp/Lon/Chai" (unit is single item priced per bottle/can).
    if unit == "pcs" or unit == "carton":
        md = _CARTON_DRINK_RE.search(title)
        if md:
            if md.group(1) and md.group(2) and md.group(3):
                per_val = float(md.group(1).replace(",", "."))
                cnt = int(md.group(3))
                return "carton", round(per_val * cnt, 4), _norm_unit_code(md.group(2))
            if md.group(4):
                ms0 = _SIZE_RE.search(title)
                if ms0:
                    return "carton", round(float(ms0.group(1).replace(",", ".")) * int(md.group(4)), 4), _norm_unit_code(ms0.group(2))
                return "carton", None, None
            if md.group(5) and int(md.group(5)) >= 6:
                return "carton", None, None

    # URL slug fallback when title omits unit (never override explicit title unit!).
    if unit == "pcs" and permalink:
        slug_tail = permalink.rstrip("/").rsplit("/", 1)[-1]
        msl = _SLUG_UNIT_RE.search(slug_tail)
        if msl:
            unit = _UNIT_BY_VN.get(msl.group(1).lower(), "pcs")

    # Strip carton spec parentheticals like "(24h/t)" or "(12 chai/thùng)" before parsing single-item weight/volume.
    cleaned = _PAREN_CARTON_RE.sub(" ", title)
    # HG-PACK-01: empty plastic/stainless containers have capacities, NOT food net weights.
    if is_empty_container_or_machine(title):
        return unit, None, None
    if unit == "carton":
        # Check "(12 chai/thùng)" + "700ml" or "(1thùng x 24lon)" + "330ml"
        mc_cnt = re.search(r"\(\s*(\d+)\s*(?:chai|lon|hộp)\s*/\s*thùng\s*\)", title, re.IGNORECASE)
        ms_c = _SIZE_RE.search(cleaned)
        if mc_cnt and ms_c and int(mc_cnt.group(1)) >= 2:
            return "carton", round(float(ms_c.group(1).replace(",", ".")) * int(mc_cnt.group(1)), 4), _norm_unit_code(ms_c.group(2))
        return unit, None, None

    # Count-first multi-sachet packs: "(25 gói x 2g)", "(25 túi x 2g)" -> 50.0 g
    m_cf = _MULTIPACK_COUNT_FIRST_RE.search(cleaned)
    if m_cf:
        cnt = int(m_cf.group(1))
        per_val = float(m_cf.group(2).replace(",", "."))
        return ("box" if unit == "pcs" else unit), round(cnt * per_val, 4), _norm_unit_code(m_cf.group(3))

    # Bare "(25*2g)" -> 50.0 g
    m_bs = _MULTIPACK_BARE_SACHET_RE.search(cleaned)
    if m_bs:
        cnt = int(m_bs.group(1))
        per_val = float(m_bs.group(2).replace(",", "."))
        return ("box" if unit == "pcs" else unit), round(cnt * per_val, 4), _norm_unit_code(m_bs.group(3))

    # Size-first multi-sachet packs: "2.5gx50 gói", "2g*25 túi", "30g*20 túi", "10gx12g" (typo for 12 gói!)
    m_sf = _MULTIPACK_SIZE_FIRST_RE.search(cleaned)
    if m_sf:
        per_val = float(m_sf.group(1).replace(",", "."))
        unit_tok = _norm_unit_code(m_sf.group(2))
        cnt = int(m_sf.group(3))
        tail_tok = (m_sf.group(4) or "").lower()
        is_tea = bool(re.search(r"\btrà\b|\btea\b", title, re.IGNORECASE)) and not bool(
            re.search(r"trà\s+sữa|3\s*in\s*1|hòa\s+tan", title, re.IGNORECASE)
        )
        # HG-PACK-01 tea-box total-weight guard: "30g*20 túi" / "40g*20 túi" ALREADY prints total box weight!
        if is_tea and tail_tok in ("túi", "gói") and unit_tok == "g" and per_val >= 15 and cnt >= 10:
            return ("box" if unit == "pcs" else unit), per_val, "g"
        if tail_tok in ("túi", "gói", "viên", "cái") or (tail_tok == "g" and cnt >= 6 and per_val >= 5 and is_tea):
            return ("box" if unit == "pcs" else unit), round(per_val * cnt, 4), unit_tok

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
        elif mapped_cat is None and any(c in ("Bột Các Loại", "Nguyên liệu pha chế", "Ăn vặt CloudMart") for c in cat_names):
            if re.search(r"\b(?:trà\s+(?:xanh|sâm|túi\s+lọc|sữa|houjicha)|matcha)\b", name, re.IGNORECASE):
                mapped_cat = "coffee_tea"
            elif re.search(r"\bbột\s+phô\s+mai\b", name, re.IGNORECASE):
                mapped_cat = "seasoning_powder"
            elif re.search(r"\b(?:puree|bột\s+(?:cacao|chocolate|sữa|kem|milk\s*foam|frappe|whipping|cốt\s+dừa|chanh|lúa\s+mạch|tạo\s+màng|latte|hương\s+khoai|vị\s+))\b", name, re.IGNORECASE):
                mapped_cat = "syrup_puree"
            elif re.search(r"\bbột\s+(?:gelatine|rau\s+câu|pudding|thạch\s+jelly|đậu\s+xanh|làm\s+kem|làm\s+khúc\s+bạch|tàu\s+hũ|hạt\s+dẻ\s+cười)\b", name, re.IGNORECASE):
                mapped_cat = "flour_starch"
            elif re.search(r"\bthạch\s+agar\s+pha\s+lê\b", name, re.IGNORECASE):
                mapped_cat = "topping_bubble_tea"
            elif re.search(r"\bcơm\s+dừa\s+sấy\s+mịn\b", name, re.IGNORECASE):
                mapped_cat = "other_packaged"
            elif re.search(r"\bmuối\s+xí\s+muội\b", name, re.IGNORECASE):
                mapped_cat = "salt"
        # Title-level overrides fixing upstream Cloud Mart mis-categorizations (concentrates/jams, hibiscus, paper, consumables)
        if re.search(r"\b(?:gas\s+soda|gas\s+kem|ống\s+hút|màng\s+ép\s+ly|ghim\s+kẹo|khăn\s+lau\s+quầy)\b", name, re.IGNORECASE):
            mapped_cat = "kitchen_consumable"
        elif re.search(r"\bgiấy\s+in\s+nhiệt\b", name, re.IGNORECASE):
            mapped_cat = "office_household"
        elif re.search(r"\b(?:mứt\s+lafresh|nước\s+cốt\s+(?!dừa)|sun\s*up)\b", name, re.IGNORECASE):
            mapped_cat = "syrup_puree"
        elif re.search(r"\bđài\s+quả\s+ngâm\s+hibiscus\b", name, re.IGNORECASE):
            mapped_cat = "canned_veg_fruit"
        elif re.search(r"\bchanh\s+muối\b", name, re.IGNORECASE):
            mapped_cat = "pickled_preserved"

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

        unit, net_val, net_unit = _extract_unit_and_size(name, str(raw_record.get("permalink") or ""))

        prices = raw_record.get("prices") or {}
        p_str = str(prices.get("price") or "").strip()
        raw_price: int | None = int(p_str) if p_str.isdigit() and int(p_str) > 0 else None

        origin_iso, origin_region = _extract_origin(full_txt)
        if origin_iso is None and not re.search(r"trà\s+thái|đường\s+đen\s+đài\s+loan", name, re.IGNORECASE):
            origin_iso = resolve_manufacturing_origin_iso2(name)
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
