from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://www.sibamart.vn/ (Checker 3 Browser, host-verified):
# - CÔNG TY CỔ PHẦN SIBA FOOD VIỆT NAM (MST: 0316625505)
# - HQ: Số 2 đường 8A, Khu Phố 4, Phường Bình Trưng, TP. Hồ Chí Minh
# - 9 TP.HCM stores, TP.HCM-branded storefront | VAT inclusion/exclusion not published -> None (SP-02).
SIBAMART_SUPPLIER: dict[str, Any] = {
    "name": "SIBA.MART TP.HCM (CTCP SIBA FOOD VIỆT NAM)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "Số 2 đường 8A, Khu Phố 4, Phường Bình Trưng, TP. Hồ Chí Minh",
    "phone": "18006263",
    "secondary_phones": [],
    "website_url": "https://sibamart.vn",
    "source_platform": "sibamart",
    "source_supplier_id": "sibamart-hcm",
}

NON_FNB_PRODUCT_TYPES: frozenset[str] = frozenset(
    {
        "bột giặt, nước giặt, xả vải",
        "nước lau sàn, tẩy rửa, sáp thơm",
        "kđr, bcđr, nước súc miệng",
        "khăn mặt, khăn tắm, khẩu trang, khăn lau, nhấc nồi",
        "nước rửa chén, rửa tay, xà bông",
        "giấy ăn, gvs, giấy bếp, giấy ướt, bvs",
        "dầu gội, dầu xả, sữa tắm, sữa rửa mặt, lăn, xịt khử mùi",
    }
)

_NON_FNB_VENDORS: frozenset[str] = frozenset(
    {
        "durex", "p&g", "sunlight", "comfort", "omo", "ariel", "downy", "colgate", "listerine",
        "sunsilk", "clear", "lifebuoy", "dove", "vim", "gillette", "power100",
    }
)

_NON_FNB_TITLE_RE = re.compile(
    r"\b(?:thuốc\s+lá|marlboro|craven|esse|mevius|camel|winston|basto|jet\s+gold|hero\s+đỏ|555\s+(?:gold|silver|mandarin|xanh|trắng)|"
    r"bật\s+lửa|hộp\s+quẹt|bao\s+cao\s+su|gel\s+bôi\s+trơn|durex|sagami|ok\s+hương|"
    r"viên\s+treo\s+bồn\s+cầu|bồn\s+cầu|lưỡi\s+dao\s+cạo|power100|\bnrc\b|\bngx\b|lau\s+kính|"
    r"bột\s+giặt|nước\s+giặt|viên\s+giặt|nước\s+xả|xả\s+vải|nước\s+lau\s+sàn|tẩy\s+rửa|viên\s+tẩy|thông\s+cống|sáp\s+thơm|xịt\s+phòng|xịt\s+muỗi|diệt\s+côn\s+trùng|"
    r"kem\s+đánh\s+răng|bàn\s+chải|nước\s+súc\s+miệng|chỉ\s+nha\s+khoa|"
    r"dầu\s+gội|dầu\s+xả|sữa\s+tắm|sữa\s+rửa\s+mặt|nước\s+tẩy\s+trang|bông\s+tẩy\s+trang|lăn\s+khử\s+mùi|xịt\s+khử\s+mùi|dao\s+cạo\s+râu|bọt\s+cạo|"
    r"nước\s+rửa\s+chén|nước\s+rửa\s+tay|xà\s+bông|xà\s+phòng|miếng\s+rửa\s+chén|"
    r"giấy\s+ăn|giấy\s+vệ\s+sinh|khăn\s+giấy|khăn\s+ướt|giấy\s+bếp|băng\s+vệ\s+sinh|tã\s+em\s+bé|bỉm|"
    r"khăn\s+mặt|khăn\s+tắm|khẩu\s+trang|khăn\s+lau|nhấc\s+nồi|túi\s+đựng\s+rác|pin\s+kiềm|pin\s+aa|pin\s+aaa)\b",
    re.I,
)

_VENDOR_CANON: dict[str, str] = {
    "th true": "TH True Milk",
    "th true water": "TH True Water",
    "c'lavie": "C'LaVie",
    "stahaus": "STAHAUS",
    "hưng thịnh": "Hung Thinh",
    "hung thinh": "Hung Thinh",
    "japfa": "JAPFA",
    "tuborg": "TUBORG",
    "acecook": "ACECOOK",
    "vfood": "Vfood",
    "v.food": "Vfood",
    "eufood": "EUFood",
    "cocoxim": "COCOXIM",
    "ông thọ": "ÔNG THỌ",
    "dh food": "Dh Foods",
    "dh foods": "Dh Foods",
    "heinz": "Heinz",
    "henaff": "Henaff",
    "hénaff": "Henaff",
    "tea+": "Tea Plus",
    "tea": "Tea Plus",
    "aan": "A An",
    "a an": "A An",
    "công ty tnhh international food master": "International Food Master",
    "petit": "Petit Gaurtier",
    "bvs": "BVS",
}

_BRAND_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (canon, re.compile(rf"(?<!\w){re.escape(pat)}(?![\w+])" if not pat.endswith("+") else rf"(?<!\w){re.escape(pat)}", re.I))
    for canon, pat in [
        ("Vinamilk", "Vinamilk"), ("TH True Milk", "TH True Milk"), ("TH True Milk", "TH true"),
        ("Milo", "Milo"), ("Ovaltine", "Ovaltine"), ("Dutch Lady", "Dutch Lady"), ("Yakult", "Yakult"),
        ("Meiji", "Meiji"), ("Morinaga", "Morinaga"), ("Oatside", "Oatside"), ("Dalat Milk", "Dalat Milk"),
        ("Fami", "Fami"), ("Vinasoy", "Vinasoy"), ("Nutifood", "Nutifood"), ("Chobani", "Chobani"),
        ("Kinh Đô", "Kinh Đô"), ("Orion", "Orion"), ("Cosy", "Cosy"), ("Solite", "Solite"),
        ("Oreo", "Oreo"), ("Ritz", "Ritz"), ("AFC", "AFC"), ("Danisa", "Danisa"), ("Nabati", "Nabati"),
        ("Lay's", "Lay's"), ("Oishi", "Oishi"), ("Poca", "Poca"), ("Slide", "Slide"), ("Swing", "Swing"),
        ("Cung Đình", "Cung Đình"), ("Vifon", "Vifon"), ("Omachi", "Omachi"), ("Koreno", "Koreno"),
        ("ACECOOK", "Acecook"), ("Hảo Hảo", "Hảo Hảo"), ("Miliket", "Miliket"), ("Kokomi", "Kokomi"),
        ("Đệ Nhất", "Đệ Nhất"), ("Nhịp Sống", "Nhịp Sống"), ("Modern", "Modern"), ("Samyang", "Samyang"),
        ("Nongshim", "Nongshim"), ("Indomie", "Indomie"), ("Ottogi", "Ottogi"), ("Bibigo", "Bibigo"),
        ("Safoco", "Safoco"), ("Mikiri", "Mikiri"), ("Maggi", "Maggi"), ("Knorr", "Knorr"),
        ("Cholimex", "Cholimex"), ("Chin-Su", "Chin-Su"), ("Nam Ngư", "Nam Ngư"), ("Liên Thành", "Liên Thành"),
        ("Lee Kum Kee", "Lee Kum Kee"), ("Kikkoman", "Kikkoman"), ("Heinz", "Heinz"), ("Barona", "Barona"),
        ("Ajinomoto", "Ajinomoto"), ("Aji-ngon", "Aji-ngon"), ("Kewpie", "Kewpie"), ("Dh Foods", "Dh Foods"),
        ("Siba Food", "Siba Food"), ("A An", "A An"), ("BAF", "BAF"), ("Anfarm", "Anfarm"),
        ("Vinabeef", "Vinabeef"), ("CP", "CP"), ("Vissan", "Vissan"), ("MeatDeli", "MeatDeli"),
        ("Cầu Tre", "Cầu Tre"), ("G Kitchen", "G Kitchen"), ("Ponnie", "Ponnie"), ("Unif", "Unif"),
        ("Coca-Cola", "Coca-Cola"), ("Coca-Cola", "Coca Cola"), ("Pepsi", "Pepsi"), ("Sprite", "Sprite"),
        ("7Up", "7Up"), ("Fanta", "Fanta"), ("Mirinda", "Mirinda"), ("Sting", "Sting"), ("Revive", "Revive"),
        ("C'LaVie", "C'Lavie"), ("C'LaVie", "C’Lavie"), ("C'LaVie", "C'LaVie"), ("C'LaVie", "C’LaVie"),
        ("Red Bull", "Red Bull"), ("Aquafina", "Aquafina"), ("La Vie", "La Vie"), ("La Vie", "Lavie"),
        ("Teppy", "Teppy"), ("Twinings", "Twinings"), ("Vinatea", "Vinatea"), ("Biên Hòa", "Biên Hòa"),
        ("Dasani", "Dasani"), ("Tea Plus", "Tea+"), ("COCOXIM", "Cocoxim"), ("ÔNG THỌ", "Ông Thọ"),
        ("Nescafe", "Nescafé"), ("Nescafe", "Nescafe"), ("Trung Nguyên", "Trung Nguyên"),
        ("Lipton", "Lipton"), ("Cozy", "Cozy"), ("Dilmah", "Dilmah"), ("OKF", "OKF"),
        ("Heineken", "Heineken"), ("Tiger", "Tiger"), ("Sapporo", "Sapporo"), ("Carlsberg", "Carlsberg"),
        ("Bia Sài Gòn", "Bia Sài Gòn"), ("Huda", "Huda"), ("Bia Hà Nội", "Bia Hà Nội"), ("TUBORG", "Tuborg"),
        ("Budweiser", "Budweiser"), ("Strongbow", "Strongbow"), ("Korice", "Korice"), ("Damso", "Damso"),
        ("Tường An", "Tường An"), ("Simply", "Simply"), ("Neptune", "Neptune"), ("Meizan", "Meizan"),
        ("Cái Lân", "Cái Lân"), ("Olivoilà", "Olivoilà"), ("Quaker", "Quaker"), ("Kellogg's", "Kellogg's"),
        ("Nutella", "Nutella"), ("Anchor", "Anchor"), ("President", "President"), ("Con Bò Cười", "Con Bò Cười"),
        ("Zott", "Zott"), ("Betagen", "Betagen"), ("Probi", "Probi"), ("VNQY", "VNQY"),
        ("Genkai", "Genkai"), ("Jean Floc'h", "Jean Floc'h"), ("Natural", "Natural"),
        ("Vĩnh Hảo", "Vĩnh Hảo"), ("I-on Life", "I-on Life"), ("Schweppes", "Schweppes"),
        ("Monster", "Monster"), ("Pocari Sweat", "Pocari"), ("Halls", "Halls"), ("Alpenliebe", "Alpenliebe"),
        ("Chupa Chups", "Chupa Chups"), ("Mentos", "Mentos"), ("Glico", "Glico"), ("Pocky", "Pocky"),
        ("KitKat", "KitKat"), ("M&M", "M&M"), ("Snickers", "Snickers"), ("Ferrero Rocher", "Ferrero Rocher"),
        ("Toblerone", "Toblerone"), ("Trident", "Trident"), ("Bim Bim", "Bim Bim"),
        ("Jack Daniel's", "Jack Daniel's"), ("Làng Chài Xưa", "Làng Chài Xưa"),
        ("Viet Essence", "Viet Essence"), ("Viet Essence", "VietEssence"),
        ("STAHAUS", "Stahaus"), ("EUFood", "Eufood"), ("EUFood", "EUFood"),
        ("Quốc Yến", "Quốc Yến"), ("Tasami", "Tasami"), ("Cam Nguyên", "Cam Nguyên"),
        ("Boncha", "Boncha"), ("Wonderfarm", "Wonderfarm"), ("Fristi", "Fristi"),
        ("Toonies", "Toonies"), ("O'Star", "O'Star"), ("Pororo", "Pororo"),
        ("Chương Dương", "Chương Dương"), ("Hung Thinh", "Hưng Thịnh"),
        ("Nesvita", "Nesvita"), ("Cheerios", "Cheerios"), ("Dr.Thanh", "Dr.Thanh"),
        ("Araldica", "Araldica"), ("Sistina", "Sistina"), ("Bronzeo", "Bronzeo"),
        ("Lay's", "Lays"), ("Không Độ", "Không Độ"), ("Alofish", "Alofish"),
        ("Fuji", "Fuji"),
        ("TH True Water", "TH true WATER"), ("TH True Water", "TH True Water"),
    ]
)

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("việt nam", "đà lạt", "lâm đồng", "nội địa", "miền tây", "bến tre", "tiền giang", "cần thơ")),
    ("KR", ("hàn quốc", "korea")),
    ("JP", ("nhật bản", "japan")),
    ("TH", ("thái lan", "thailand")),
    ("US", ("mỹ", "usa", "hoa kỳ")),
    ("AU", ("úc", "australia")),
    ("NZ", ("new zealand", "newzealand")),
    ("TW", ("đài loan", "taiwan")),
    ("CN", ("trung quốc", "china", "nội địa trung")),
    ("FR", ("pháp", "france")),
    ("IT", ("ý", "italy")),
    ("DE", ("đức", "germany")),
    ("NL", ("hà lan", "netherlands")),
    ("BE", ("bỉ", "belgium")),
    ("SG", ("singapore",)),
    ("MY", ("malaysia",)),
    ("ID", ("indonesia",)),
    ("IN", ("ấn độ", "india")),
    ("ZA", ("nam phi",)),
    ("CL", ("chile", "chi lê")),
    ("PE", ("peru",)),
)

_FALSE_ORIGIN_PHRASES = (
    "nội địa trung", "đậu hà lan", "hà lan", "bắp mỹ", "giống mỹ", "nước hoa pháp", "mỹ nhân", "mỳ ý", "mì ý",
    "xà lách mỹ", "kiểu hàn", "kiểu nhật", "kiểu thái", "kiểu pháp", "kiểu ý", "kiểu mỹ",
    "vị thái", "vị hàn", "vị nhật", "vị đài loan", "vị mỹ", "giống nhật", "sôcôla hà lan",
    "ổi đài loan", "đậu cove nhật", "bí đỏ nhật",
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_sibamart_non_fnb(name: str, product_type: str, vendor: str = "") -> bool:
    nm = _clean_text(name).lower()
    # Rescue obvious mis-categorized beverages/foods inside personal-care product_type (e.g. "Teppy cam 1l")
    if nm.startswith("teppy ") or re.search(r"\bteppy\s+cam\b", nm):
        return False
    pt = _clean_text(product_type).lower()
    v = _clean_text(vendor).lower()
    if pt in NON_FNB_PRODUCT_TYPES:
        return True
    if v in _NON_FNB_VENDORS:
        return True
    if _NON_FNB_TITLE_RE.search(name):
        return True
    return False


def _classify_category(name: str, product_type: str) -> tuple[str, bool]:
    pt = _clean_text(product_type).lower()
    nm = _clean_text(name).lower()
    # Title-level safety overrides for mis-categorized merchant records (e.g. Milo inside Rượu/bia/thuốc lá, TH Water in Sữa chua)
    if re.search(r"\b(?:nước\s+tk|nước\s+tinh\s+khiết|nước\s+khoáng|teppy|pocari|red\s*bull|redbull)\b", nm):
        return "beverage_rtd", True
    if re.search(r"\b(?:nước\s+tương|nước\s+mắm|hạt\s+nêm|tương\s+ớt|tương\s+cà|dầu\s+hào)\b", nm):
        return "sauce_condiment", True
    if re.search(r"\b(?:trà\s+|twinings|vinatea)\b", nm) and not re.search(r"\b(?:chai|lon|pet|trà\s+sữa)\b", nm):
        return "coffee_tea", True
    if nm.startswith("topkid ") or nm.startswith(("sữa ", "sữa chua", "sữa tươi", "sữa yến mạch", "sữa hạt", "sữa đặc")):
        return "milk_cream", True
    if re.search(r"\b(?:ngũ\s+cốc|kellogg|cheerios)\b", nm):
        return "other_packaged", True
    if re.search(r"\b(?:snack|toonies|poca|bánh\s+tráng|mỳ\s+trứng|mì\s+trứng|rong\s+nho|syrup)\b", nm):
        return "noodle_pasta" if ("mỳ trứng" in nm or "mì trứng" in nm) else ("syrup_puree" if "syrup" in nm else "other_packaged"), True
    if pt in ("túi, màng bọc thực phẩm, túi đựng rác",):
        return "kitchen_consumable", True
    if pt in ("rau củ quả", "củ quả"):
        if any(k in nm for k in ("muối", "chua ngọt", "kim chi", "dưa món", "ngâm", "sấy")):
            return "pickled_preserved", True
        if any(k in nm for k in ("tỏi xay", "ớt xay", "sả xay", "gừng xay", "hành tím xay")):
            return "spice_dry", True
        if any(k in nm for k in ("húng", "ngò", "rau răm", "thì là", "tía tô", "hành lá", "hẹ")):
            return "fresh_herb", False
        if "nấm " in nm:
            return "fresh_mushroom", False
        return "fresh_vegetable", False
    if pt == "trái cây":
        return "fresh_fruit", False
    if pt in ("rau củ cấp đông", "thịt, rau đông lạnh"):
        return "frozen_produce" if "rau" in nm or "khoai" in nm or "ngô" in nm or "đậu" in nm else "frozen_prepared_food", True
    if pt in ("thịt heo anfarm", "thịt heo baf", "thịt các loại", "gà", "thành phẩm thịt bò"):
        if any(k in nm for k in ("xúc xích", "giò", "chả", "lạp xưởng", "nem", "hun khói", "tẩm", "ướp", "sấy", "khô", "thịt viên", "hamburger", "gà hấp")):
            return "processed_meat", True
        return "fresh_meat", False
    if pt in ("thủy hải sản", "cá các loại"):
        return "fresh_seafood", False
    if pt == "hải sản cấp đông":
        return "frozen_seafood", True
    if pt in ("đồ viên cấp đông", "nem già chả cấp đông", "đông lạnh chế biến", "cá viên, bò viên"):
        return "frozen_prepared_food", True
    if pt in ("rượu, bia, thuốc lá",):
        if re.search(r"\b(?:rượu|bia|vang|soju|whisky|whiskey|vodka|sake|gin|rum|champagne|strongbow|somersby|cider|heineken|tiger|sapporo|carlsberg|tuborg|budweiser|huda)\b", nm):
            return "alcohol_spirits", True
        return "other_packaged", True
    if pt in ("nước giải khát, nước yến, cốt gà", "nước ngọt", "nước suối, nước khoáng", "nước trái cây"):
        return "beverage_rtd", True
    if pt in ("trà, cà phê", "coffee"):
        return "coffee_tea", True
    if pt in ("sữa nước", "sữa tươi các loại", "sữa thanh trùng", "sữa đậu nành,sữa hạt", "sữa đậu nành, sữa hạt", "sữa đặc các loại", "sữa chua ăn", "sữa chua uống (bảo quản lạnh)", "sữa chua uống", "sữa chua phô mai"):
        return "milk_cream", True
    if pt in ("bơ, phomai, kem tươi", "sữa chua, phô mai"):
        return "butter_cheese", True
    if pt in ("muối, mỳ chính, hạt nêm, gia vị, sốt, dầu hào", "nước mắm, nước tương, tương ớt, tương cà", "nước mắm, nước tương", "đường, muối, gia vị", "hạt nêm, bột ngọt", "dầu hào, dầu giấm, bơ"):
        return "sauce_condiment", True
    if pt in ("dầu ăn, dầu oliu", "dầu ăn các loại"):
        return "cooking_oil", True
    if pt in ("gạo aan",):
        return "rice_grain", True
    if pt in ("gạo, bột các loại",):
        return "rice_grain" if "gạo" in nm or "nếp" in nm else "flour_starch", True
    if pt in ("mỳ, bún, miến, phở, bánh đa, cháo", "mì ăn liền", "phở, hủ tiếu, miến", "cháo ăn liền", "bún khô, nui khô, mì khô"):
        return "noodle_pasta", True
    if pt in ("đồ hộp, đồ dầm đóng lọ",):
        return "canned_veg_fruit" if any(k in nm for k in ("dưa", "cà chua", "nấm", "đậu", "đào", "vải", "ngô", "bắp")) else "other_packaged", True
    if pt in ("đồ nguội, xúc xích, giò, nem chua", "lạp xưởng, ruốc, xúc xích tiệt trùng, thịt bò khô, gà sấy khô", "xúc xích, lạp xưởng, chả lụa", "xúc xích"):
        return "processed_meat", True
    if pt in ("mứt, bơ lạc, đường, sữa đặc, mật ong",):
        return "sugar_sweetener" if ("đường" in nm or "mật ong" in nm) else "other_packaged", True
    if pt in ("bánh đa nem, phồng tôm, mộc nhĩ, nấm hương, măng khô, các loại hạt, củ, quả khô", "ô mai, hạt, trái cây sấy"):
        return "dried_legume_nut", True
    if pt == "hàng sơ chế":
        return "other_packaged", True
    return "other_packaged", True


def _extract_brand(name: str, vendor: str, *, is_packaged: bool) -> tuple[str, str | None]:
    v = _clean_text(vendor)
    if v and v.lower() not in ("khác", "other", "none", "n/a", "sibamart"):
        return "branded", _VENDOR_CANON.get(v.lower(), v)
    if not is_packaged:
        for canon, pat in _BRAND_PATTERNS:
            if canon in ("A An", "BAF", "Anfarm", "Vinabeef", "Siba Food", "CP") and pat.search(name):
                return "branded", canon
        return "unbranded", None
    for canon, pat in _BRAND_PATTERNS:
        if pat.search(name):
            return "branded", canon
    return "unbranded", None


def _extract_origin(name: str) -> str | None:
    raw_low = _clean_text(name).lower()
    if "nội địa trung" in raw_low:
        return "CN"
    cleaned = raw_low
    for p in _FALSE_ORIGIN_PHRASES:
        cleaned = cleaned.replace(p, " ")
    hits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", cleaned) for k in kws)}
    return next(iter(hits)) if len(hits) == 1 else None


def _guess_unit(text: str) -> str:
    low = text.lower()
    if re.search(r"\b(?:khay|vỉ)\b", low):
        return "tray"
    if re.search(r"\b(?:thùng|hộp|lốc|ống)\b", low):
        return "box"
    if re.search(r"\bchai\b", low):
        return "bottle"
    if re.search(r"\blon\b", low):
        return "can"
    if re.search(r"\b(?:hũ|lọ)\b", low):
        return "jar"
    if re.search(r"\b(?:túi|bịch|gói|bao)\b", low):
        return "pack"
    if re.search(r"\bcuộn\b", low):
        return "roll"
    if re.search(r"\bset\b", low):
        return "set"
    if re.search(r"\b(?:trái|quả|cây|ổ|cái|bộ|chén|ly)\b", low) and not re.search(r"\bcon/kg\b", low):
        return "pcs"
    return "pack"


def _parse_unit_and_content(name: str, variant_title: str) -> tuple[str, str | None, str | None]:
    vt = _clean_text(variant_title)
    text = f"{_clean_text(name)} {vt}" if vt and vt.lower() != "default title" else _clean_text(name)
    # Strip carton logistics suffixes like (12L/T), (24H/T), (K.G) so we parse single-sellable-unit content only
    text = re.sub(r"\(\s*(?:\d+\s*[a-z]+\s*/\s*t|k\.g|kg/t)\s*\)", " ", text, flags=re.I)
    low = text.lower()
    unit = _guess_unit(low)

    # Multi-pack: ONLY multiply small retail multi-packs (cnt <= 6), NOT ERP carton suffixes (X12, X24, X48, X120, X160, *28EA, *8)
    m_mul1 = re.search(r"(?<!\d)(\d{1,3})\s*[xX×*]\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)(?!\d|[.,]\d)", low)
    m_mul2 = re.search(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)\s*[xX×*]\s*(\d{1,3})(?!\d|[.,]\d)", low)
    if m_mul1:
        cnt, val, raw_u = Decimal(m_mul1.group(1)), Decimal(m_mul1.group(2).replace(",", ".")), m_mul1.group(3)
        nc_u = "g" if raw_u in ("gr", "gram", "g") else ("kg" if raw_u == "kg" else ("ml" if raw_u == "ml" else "l"))
        total = cnt * val if cnt <= 6 else val
        s = format(total.normalize(), "f")
        return unit, (s.rstrip("0").rstrip(".") if "." in s else s), nc_u
    if m_mul2:
        val, raw_u, cnt = Decimal(m_mul2.group(1).replace(",", ".")), m_mul2.group(2), Decimal(m_mul2.group(3))
        nc_u = "g" if raw_u in ("gr", "gram", "g") else ("kg" if raw_u == "kg" else ("ml" if raw_u == "ml" else "l"))
        total = cnt * val if cnt <= 6 else val
        s = format(total.normalize(), "f")
        return unit, (s.rstrip("0").rstrip(".") if "." in s else s), nc_u

    sanitized = re.sub(
        r"(?<!\d)(?<!\d-)(\d+(?:[.,]\d+)?)\s*(?:kg|gr|gram|g|lít|l|ml)?\s*[-–~]\s*(\d+(?:[.,]\d+)?)\s*(?:kg|gr|gram|g|lít|l|ml|con/kg)(?:/[a-zà-ỹ]+)?\b",
        lambda m: " " if not re.search(r"\s+[-–~]\s+", m.group(0)) or "con/kg" in m.group(0) else m.group(0),
        low,
    )
    m_vol = re.search(r"(?<!loại\s)(?<!size\s)(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)(?!\w)", sanitized)
    if m_vol:
        val_str = m_vol.group(1).replace(",", ".")
        raw_u = m_vol.group(2)
        nc_u = "g" if raw_u in ("gr", "gram", "g") else ("kg" if raw_u == "kg" else ("ml" if raw_u == "ml" else "l"))
        if unit == "kg":
            try:
                dv = Decimal(val_str)
                if not ((nc_u == "kg" and dv == 1) or (nc_u == "g" and dv == 1000)):
                    unit = "pack"
            except InvalidOperation:
                unit = "pack"
        return unit, val_str, nc_u
    return unit, None, None


class SibaMartAdapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records from https://sibamart.vn (HCM)."""

    source_platform = "sibamart"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("title") or raw_record.get("name"))
        ptype = _clean_text(raw_record.get("product_type"))
        vendor = _clean_text(raw_record.get("vendor"))
        handle = str(raw_record.get("handle") or "").strip("/")
        url = f"https://sibamart.vn/products/{handle}" if handle else f"https://sibamart.vn/?p={pid}"

        category_code, is_packaged = _classify_category(parent_name, ptype)
        brand_status, brand = _extract_brand(parent_name, vendor, is_packaged=is_packaged)
        origin_country = _extract_origin(parent_name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        variants = raw_record.get("variants") or [{"id": pid, "title": "Default Title", "price": 0}]

        out: list[dict[str, Any]] = []
        for v in variants:
            vid = str(v["id"])
            vt = _clean_text(v.get("title"))
            vname = (
                f"{parent_name} - {vt}"
                if vt and vt.lower() != "default title" and vt.lower() not in parent_name.lower()
                else parent_name
            )
            raw_price: int | float | None = None
            ps = v.get("price")
            if ps is not None and str(ps).strip() != "":
                try:
                    d = Decimal(str(ps))
                    if d > 10:
                        raw_price = int(d) if d == int(d) else float(d)
                except (InvalidOperation, ValueError):
                    raw_price = None
            unit, nc_val, nc_unit = _parse_unit_and_content(parent_name, vt)
            out.append(
                {
                    "supplier": SIBAMART_SUPPLIER,
                    "distributor": SIBAMART_SUPPLIER,
                    "category_code": category_code,
                    "product_name": vname,
                    "is_packaged": is_packaged,
                    "brand_status": brand_status,
                    "brand": brand,
                    "unit": unit,
                    "net_content_value": nc_val,
                    "net_content_unit": nc_unit,
                    "vat_status": None,
                    "vat_rate": None,
                    "origin_country": origin_country,
                    "origin_region": None,
                    "source": {
                        "platform": "sibamart_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"SBM-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://sibamart.vn/collections/all/products.json",
                        "price_includes_vat": None,
                        "raw_price": raw_price,
                        "fetched_at": fetched_iso,
                        "http_status": 200,
                        "_vendor": vendor,
                    },
                }
            )
        return out

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        return self.expand_product(raw_record)[0]

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        p = self.to_raw_payload(raw_record)
        p["source"].pop("_vendor", None)
        return IngestOfferItem.model_validate(p)
