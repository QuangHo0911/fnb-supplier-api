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

# Verified live on https://farmersmarket.vn/ (Checker 3 Browser, host-verified):
# - Công Ty TNHH Thương Mại Laria (ĐKKD: 0312461711, cấp 17/09/2013, đổi lần 7 ngày 14/11/2025)
# - HQ: 496 - 496A - 496B Nguyễn Thị Minh Khai, Phường 2, Quận 3, TP. Hồ Chí Minh
# - 10 unique TP.HCM stores, TP.HCM-only storefront | VAT inclusion/exclusion not published -> None (SP-02).
FARMERSMARKET_SUPPLIER: dict[str, Any] = {
    "name": "Farmers Market (Công Ty TNHH Thương Mại Laria)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "496 - 496A - 496B Nguyễn Thị Minh Khai, Phường 2, Quận 3, TP. Hồ Chí Minh",
    "phone": "18006930",
    "secondary_phones": [],
    "website_url": "https://farmersmarket.vn",
    "source_platform": "farmersmarket",
    "source_supplier_id": "farmersmarket-hcm",
}

NON_FNB_PRODUCT_TYPES: frozenset[str] = frozenset(
    {
        "chăm sóc cá nhân",
        "đồ dùng gia đình",
        "chăm sóc nhà cửa & quần áo",
        "cây",
        "chăm sóc cơ thể",
        "sản phẩm dùng 1 lần",
        "cây & hoa",
        "đồ cúng",
        "hoa",
        "nến thơm, tinh dầu",
        "chăm sóc sức khỏe",
    }
)

_NON_FNB_TITLE_RE = re.compile(
    r"\b(?:nước\s+giặt|viên\s+giặt|bột\s+giặt|nước\s+xả|nước\s+rửa\s+chén|nước\s+rửa\s+tay|nước\s+lau\s+sàn|"
    r"viên\s+treo\s+bồn\s+cầu|tẩy\s+rửa|sữa\s+tắm|dầu\s+gội|dầu\s+xả|kem\s+đánh\s+răng|bàn\s+chải|"
    r"nước\s+súc\s+miệng|lưỡi\s+dao\s+cạo|băng\s+vệ\s+sinh|khăn\s+giấy|khăn\s+ướt|giấy\s+vệ\s+sinh|"
    r"nến\s+thơm|tinh\s+dầu|bao\s+cao\s+su|durex|nhang\s+trầm|chậu\s+cây|bó\s+hoa\s+tươi|hoa\s+hồng\s+tươi)\b",
    re.I,
)

_COUNTRY_MAP: dict[str, str] = {
    "việt nam": "VN", "vietnam": "VN", "viet nam": "VN",
    "nhật bản": "JP", "nhật": "JP", "japan": "JP",
    "thái lan": "TH", "thailand": "TH",
    "malaysia": "MY",
    "úc": "AU", "australia": "AU",
    "hàn quốc": "KR", "korea": "KR",
    "mỹ": "US", "hoa kỳ": "US", "usa": "US",
    "pháp": "FR", "france": "FR",
    "ý": "IT", "italy": "IT",
    "đức": "DE", "germany": "DE",
    "new zealand": "NZ", "newzealand": "NZ",
    "nội địa trung": "CN", "trung quốc": "CN", "china": "CN",
    "indonesia": "ID",
    "tây ban nha": "ES", "spain": "ES",
    "đài loan": "TW", "taiwan": "TW",
    "canada": "CA",
    "chile": "CL", "chi lê": "CL",
    "peru": "PE",
    "nam phi": "ZA",
    "ấn độ": "IN", "india": "IN",
    "hà lan": "NL", "netherlands": "NL",
    "bỉ": "BE", "belgium": "BE",
    "singapore": "SG",
    "thụy sĩ": "CH",
    "anh": "GB",
    "bồ đào nha": "PT",
    "ai cập": "EG",
    "na uy": "NO", "nauy": "NO",
    "anh quốc": "GB",
    "đan mạch": "DK",
    "ba lan": "PL",
    "scotland": "GB",
    "thổ nhĩ kỳ": "TR",
    "nga": "RU",
    "mexico": "MX",
    "phần lan": "FI",
    "israel": "IL", "galilee israel": "IL",
    "philippines": "PH", "phillippines": "PH",
    "osaka_nhật bản": "JP",
    "vn": "VN",
}

_SKIP_VENDORS: frozenset[str] = frozenset(
    {
        "khác", "other", "none", "n/a", "na", "vietgap", "organic", "globalgap",
        "farmers market", "nội địa", "nhập khẩu", "chưa phân loại",
        "ctcp", "st25", "vbre",
    }
)

_VENDOR_CANON: dict[str, str] = {
    "dh foods": "Dh Foods", "dh food": "Dh Foods",
    "137 degrees": "137 Degrees",
    "dalat milk": "Dalat Milk",
    "trung nguyên": "Trung Nguyên",
    "meiji": "Meiji", "ottogi": "Ottogi",
    "baf": "BAF", "japfa": "JAPFA",
    "acecook": "ACECOOK", "vfood": "Vfood", "eufood": "EUFood",
    "cocoxim": "COCOXIM", "ông thọ": "ÔNG THỌ",
    "th true": "TH True Milk", "th true water": "TH True Water",
    "tea+": "Tea Plus", "tea": "Tea Plus",
    "c'lavie": "C'LaVie", "heinz": "Heinz", "henaff": "Henaff",
    "hung thinh": "Hung Thinh", "hưng thịnh": "Hung Thinh",
    "stahaus": "STAHAUS", "tuborg": "TUBORG",
    "king's": "King's", "ctfarm": "Ctfarm", "dannygreen": "DANNYGREEN",
    "bakalland": "Bakalland",
    "biên hoà": "Biên Hòa", "biên hòa": "Biên Hòa",
    "dan d pak": "Dan-D Pak", "dan-d pak": "Dan-D Pak",
    "eco sweets": "ECO SWEETS",
    "gam’s": "Gam's", "gam's": "Gam's",
    "green foods": "GREEN FOODS",
    "o smile": "O'Smile", "o'smile": "O'Smile",
    "probios": "Probios",
    "kim bôi": "Kim Bôi",
    "sunny harvest": "Sunny Harvest", "vipep": "Vipep", "massimo": "Massimo",
    "braden & co": "Braden & Co", "food king": "Food King", "easy fresh": "Easy Fresh",
    "monsari": "Monsari", "bifa": "BIFA", "cremica": "CREMICA", "nestdo": "NESTDO",
    "douca": "DOUCA", "uncle ten's": "Uncle Ten's", "a oi food": "A Oi Food",
    "farmers fine foods": "Farmers Fine Foods",
    "công ty tnhh swiss yoghurt": "Swiss Yoghurt",
    "pacow": "Pacow",
    "hokkaido lotus": "Hokkaido Lotus",
    "3f": "3F",
    "người giữ rừng": "Người Giữ Rừng",
    "đồng xanh": "Đồng Xanh",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("việt nam", "đà lạt", "lâm đồng", "miền tây", "bến tre", "tiền giang", "cần thơ", "đắk lắk")),
    ("NZ", ("new zealand", "newzealand")),
    ("US", ("mỹ", "usa", "hoa kỳ")),
    ("AU", ("úc", "australia")),
    ("KR", ("hàn quốc", "korea")),
    ("JP", ("nhật bản", "japan")),
    ("TW", ("đài loan", "taiwan")),
    ("TH", ("thái lan", "thailand")),
    ("CN", ("trung quốc", "china", "nội địa trung")),
    ("FR", ("pháp", "france")),
    ("IT", ("ý", "italy")),
    ("ES", ("tây ban nha", "spain")),
    ("DE", ("đức", "germany")),
    ("NL", ("hà lan", "netherlands")),
    ("BE", ("bỉ", "belgium")),
    ("CA", ("canada",)),
    ("CL", ("chile", "chi lê")),
    ("PE", ("peru",)),
    ("ZA", ("nam phi",)),
    ("IN", ("ấn độ", "india")),
    ("EG", ("ai cập",)),
    ("MY", ("malaysia",)),
    ("ID", ("indonesia",)),
    ("SG", ("singapore",)),
    ("NO", ("na uy", "nauy", "norway")),
    ("GB", ("anh quốc",)),
    ("DK", ("đan mạch",)),
    ("PL", ("ba lan",)),
    ("TR", ("thổ nhĩ kỳ",)),
    ("RU", ("nga",)),
    ("MX", ("mexico",)),
    ("FI", ("phần lan",)),
    ("IL", ("israel",)),
    ("PH", ("philippines", "phillippines")),
)

_FALSE_ORIGIN_PHRASES = (
    "nội địa trung", "đậu hà lan", "hà lan", "bắp mỹ", "giống mỹ", "giống úc", "giống pháp",
    "giống đài loan", "giống thái lan", "mỹ nhân",
    "mỳ ý", "mì ý", "ổi đài loan", "xà lách mỹ", "đậu cove nhật", "bí đỏ nhật",
    "kiểu hàn", "kiểu nhật", "kiểu thái", "kiểu pháp", "kiểu ý", "kiểu mỹ",
    "vị thái", "vị hàn", "vị nhật", "vị đài loan", "vị mỹ", "mực giòn đài loan", "sôcôla hà lan",
    "giống nhật", "nước hoa pháp",
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_farmersmarket_non_fnb(name: str, product_type: str) -> bool:
    nm = _clean_text(name).lower()
    # Rescue genuine food items misclassified under "chăm sóc sức khỏe"
    if re.search(r"\b(?:ô\s+liu|tỏi\s+đen)\b", nm):
        return False
    pt = _clean_text(product_type).lower()
    if pt in NON_FNB_PRODUCT_TYPES:
        return True
    if _NON_FNB_TITLE_RE.search(name):
        return True
    return False


def _parse_vendor_and_origin(vendor_raw: str, name: str, *, is_packaged: bool, is_basket: bool) -> tuple[str, str | None, str | None]:
    parts = [p.strip() for p in _clean_text(vendor_raw).split(",") if p.strip()]
    v_brand: str | None = None
    v_origin: str | None = None
    for part in parts:
        pl = part.lower()
        if pl in _COUNTRY_MAP:
            if v_origin is None:
                v_origin = _COUNTRY_MAP[pl]
            continue
        if pl in _SKIP_VENDORS:
            continue
        if v_brand is None:
            v_brand = _VENDOR_CANON.get(pl, part)

    # Origin: prefer explicit unambiguous title country over vendor country (fixes vendor-vs-title mismatches)
    raw_low = _clean_text(name).lower()
    if is_basket:
        origin = None
    elif "nội địa trung" in raw_low:
        origin = "CN"
    else:
        cleaned = raw_low
        for p in _FALSE_ORIGIN_PHRASES:
            cleaned = cleaned.replace(p, " ")
        hits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", cleaned) for k in kws)}
        if len(hits) == 1:
            origin = next(iter(hits))
        else:
            origin = v_origin

    if v_brand and not is_basket:
        if not is_packaged and v_brand not in ("Sunny Harvest", "Ctfarm", "DANNYGREEN", "BAF", "JAPFA", "Vipep", "Pacow"):
            return "unbranded", None, origin
        return "branded", v_brand, origin
    return "unbranded", None, origin


def _classify_category(name: str, product_type: str) -> tuple[str, bool, bool]:
    pt = _clean_text(product_type).lower()
    nm = _clean_text(name).lower()
    is_basket = any(k in pt for k in ("giỏ", "hamper", "grand basket", "bamboo prosperity", "delightful", "golden prestige", "graceful future", "good choice", "harmony bloom", "grand bliss", "glory celebration", "majestic rise", "scarlet spring", "imperial garnet", "imperial treasury", "fortune heritage", "amber leathered", "wine fortune", "wine prosperity", "jade elegance", "royal phoenix", "festive joy", "metro spring", "bling spring", "graceful heritage", "golden lunate")) or nm.startswith(("giỏ quà", "giỏ trái cây", "hộp quà tết", "set quà"))

    if is_basket:
        if ("trái cây" in pt or "trái cây" in nm) and not any(k in pt for k in ("hoa", "rượu", "wine", "đồ khô", "trung thu")) and not any(k in nm for k in (
            "rượu", "vang", "soju", "hoa", "lan hồ điệp", "cà phê", "phin lady", "yến",
            "bánh", "kẹo", "trà", "socola", "ăn vặt", "hạt điều", "hạnh nhân", "mật ong",
            "khô bò", "khô gà", "xoài sấy", "hồng sâm", "nhân sâm",
        )):
            return "fresh_fruit", False, True
        return "other_packaged", True, True

    if pt in ("trái cây nhập", "trái cây việt", "hộp trái cây", "túi trái cây", "trái cây thùng", "mâm ngũ quả"):
        if "nhân sâm" in nm or any(k in nm for k in (
            "rượu", "vang", "soju", "tổ yến", "yến chưng", "yến sào", "yến tươi", "và yến",
            "trà ", "và trà", "kẹo sâm", "kẹo mềm", "bánh kem", "và hoa", "hoa tươi", "lan hồ điệp",
            "crimson joy", "scarlet bliss", "fruitival", "hồng sâm", "khô bò", "khô gà",
            "hạnh nhân", "hạt điều", "xoài sấy", "mật ong", "phin lady", "cà phê", "bánh ",
            "yến ", "và mật ong",
        )):
            return "other_packaged", True, ("hộp quà" in nm or "túi trái cây" in nm or "phần quà" in nm)
        return "fresh_fruit", False, False
    if pt in ("củ, quả", "rau củ quả hữu cơ", "rau ăn lá", "rau hữu cơ", "rau củ quả an toàn", "rau củ sơ chế", "rau củ quả", "rau củ"):
        if any(k in nm for k in ("kim chi", "dưa muối", "ngâm", "chua ngọt")):
            return "pickled_preserved", True, False
        if any(k in nm for k in ("tỏi xay", "ớt xay", "hành tím xay", "xay king's", "xay trường phát")):
            return "spice_dry", True, False
        if any(k in nm for k in ("cơm chiên", "đậu hũ dồn thịt", "đậu hũ nhồi thịt")):
            return "other_packaged", True, False
        if "măng sợi khô" in nm:
            return "dried_legume_nut", True, False
        if any(k in nm for k in ("húng", "ngò", "rau răm", "thì là", "tía tô", "hành lá", "hẹ")):
            return "fresh_herb", False, False
        if nm.startswith("nấm "):
            return "fresh_mushroom", False, False
        return "fresh_vegetable", False, False
    if pt == "rau gia vị":
        if re.search(r"\b(?:tỏi|ớt|hành\s+tím|sả|gừng)\b.*\bxay\b", nm):
            return "spice_dry", True, False
        return "fresh_herb", False, False
    if pt == "nấm & đậu hũ":
        return ("fresh_mushroom", False, False) if "nấm" in nm else ("other_packaged", True, False)
    if pt in ("trái cây đông lạnh", "rau củ đông lạnh"):
        return "frozen_produce", True, False
    if pt in ("thịt bò", "thịt heo", "thịt gà", "thịt chim", "thịt vịt", "thịt cá", "thịt, hải sản"):
        is_seafood = bool(re.search(r"\b(?:cá|tôm|mực|vẹm|ghẹ|ốc|hàu|hải\s+sản|ếch|bạch\s+tuộc|cua|ngao|sò|nghêu|tép|lươn|hến)\b", nm))
        if "[đông lạnh]" in nm:
            return ("frozen_seafood" if is_seafood else "frozen_meat"), True, False
        if any(k in nm for k in ("lạp xưởng", "xúc xích", "chả", "giò", "nem", "hun khói", "xông khói", "khô", "viên", "nướng sốt", "hấp ", "tẩm ", "sả ớt", "farci", "tempura")):
            return ("processed_seafood" if is_seafood else "processed_meat"), True, False
        return ("fresh_seafood" if is_seafood else "fresh_meat"), False, False
    if pt in ("hải sản",):
        if "[đông lạnh]" in nm or "đông lạnh" in nm:
            return "frozen_seafood", True, False
        if any(k in nm for k in ("hấp ", "farci", "tempura", "xông khói", "tẩm ", "nướng ")):
            return "processed_seafood", True, False
        return "fresh_seafood", False, False
    if pt in ("thịt đông lạnh",):
        return "frozen_meat", True, False
    if pt in ("rượu tết", "bia, nước có cồn", "bia rượu", "wine", "rượu vang & phô mai, thịt nguội"):
        return "alcohol_spirits", True, False
    if pt in ("nước trái cây", "nước khoáng", "nước ngọt", "nước giải khát", "nước có ga", "đồ uống"):
        return "beverage_rtd", True, False
    if pt in ("cà phê & trà",):
        return "coffee_tea", True, False
    if pt in ("sữa chua", "sữa động vật", "sữa hạt", "sữa"):
        return "milk_cream", True, False
    if pt in ("phô mai", "bơ & phô mai", "bơ sữa"):
        return "butter_cheese", True, False
    if pt in ("dầu ăn",):
        return "cooking_oil", True, False
    if pt in ("dầu ăn, nước mắm, nước tương", "gia vị lẩu &  tẩm ướp", "gia vị căn bản", "gia vị", "gia vị nêm sẵn", "tương, mayonnaise", "tương cà - tương ớt - sốt trộn salad", "dầu hào, giấm", "hạt nêm, bột ngọt", "nước chấm, mắm", "nước tương", "nước mắm", "sốt & nước chấm pha sẵn", "dầu hào", "nước lẩu", "đường, muối"):
        return ("cooking_oil" if nm.startswith("dầu ") and "dầu hào" not in nm else "sauce_condiment"), True, False
    if pt in ("gạo", "nếp"):
        return "rice_grain", True, False
    if pt in ("bột các loại",):
        return "flour_starch", True, False
    if pt in ("gạo - bún - miến- phở", "mì ăn liền", "mì", "nui", "bánh canh"):
        return "noodle_pasta", True, False
    if pt in ("hạt - trái cây sấy", "đậu, nấm, đồ khô", "trái cây sấy", "hạt", "các loại hạt"):
        return "dried_legume_nut", True, False
    if pt in ("đồ hộp",):
        return "canned_veg_fruit" if any(k in nm for k in ("dưa", "cà chua", "nấm", "đậu", "đào", "vải", "ngô", "bắp")) else "other_packaged", True, False
    if pt in ("bánh mì", "bánh ngọt"):
        return "bread_bakery", True, False
    if pt in ("mật ong",):
        return "sugar_sweetener", True, False
    if pt in ("kim chi - dưa muối - rong nho",):
        return "pickled_preserved", True, False
    if pt in ("chả lụa", "thịt nguội", "lạp xưởng - xúc xích", "chả bò - chả cá - lạp xưởng - xúc xích", "nem"):
        return "processed_meat", True, False
    if pt in ("chả giò - há cảo - mandu", "chả mực, chả cá - cá viên - bò viên", "sản phẩm đông lạnh", "viên thả lẩu"):
        return "frozen_prepared_food", True, False
    return "other_packaged", True, False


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
    if re.search(r"\b1\s*kg\b|\(\s*kg\s*\)", low):
        return "kg"
    return "pack"


def _parse_unit_and_content(parent_name: str, variant_title: str) -> tuple[str, str | None, str | None]:
    vt = _clean_text(variant_title)
    vt_low = vt.lower()

    # Extract parent single-unit weight/volume first (for multi-pack variant scaling like "2 Hộp", "3 gói", "Thùng 12 Hộp")
    p_low = _clean_text(parent_name).lower()
    p_sanitized = re.sub(r"\bsize\s*\d+\s*[-–~]\s*\d+\b", " ", p_low)
    p_sanitized = re.sub(
        r"(?<!\d)(?<!\d-)(\d+(?:[.,]\d+)?)\s*(?:kg|gr|gram|g|lít|l|ml)?\s*[-–~]\s*(\d+(?:[.,]\d+)?)\s*(?:kg|gr|gram|g|lít|l|ml|con/kg)(?:/[a-zà-ỹ]+)?\b",
        lambda m: " " if not re.search(r"\s+[-–~]\s+", m.group(0)) or "con/kg" in m.group(0) else m.group(0),
        p_sanitized,
    )
    m_pvol = re.search(r"(?<!loại\s)(?<!size\s)(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)(?!\w)", p_sanitized)
    p_val: Decimal | None = None
    p_nu: str | None = None
    m_pmul1 = re.search(r"(?<!\d)(\d{1,2})\s*[xX×*]\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)(?!\d|[.,]\d)", p_sanitized)
    m_pmul2 = re.search(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)\s*[xX×*]\s*(\d{1,2})(?!\d|[.,]\d)", p_sanitized)
    if m_pmul1 and Decimal(m_pmul1.group(1)) <= 6:
        try:
            p_val = Decimal(m_pmul1.group(1)) * Decimal(m_pmul1.group(2).replace(",", "."))
            ru = m_pmul1.group(3)
            p_nu = "g" if ru in ("gr", "gram", "g") else ("kg" if ru == "kg" else ("ml" if ru == "ml" else "l"))
        except InvalidOperation:
            p_val = p_nu = None
    elif m_pmul2 and Decimal(m_pmul2.group(3)) <= 6:
        try:
            p_val = Decimal(m_pmul2.group(1).replace(",", ".")) * Decimal(m_pmul2.group(3))
            ru = m_pmul2.group(2)
            p_nu = "g" if ru in ("gr", "gram", "g") else ("kg" if ru == "kg" else ("ml" if ru == "ml" else "l"))
        except InvalidOperation:
            p_val = p_nu = None
    elif m_pvol:
        try:
            p_val = Decimal(m_pvol.group(1).replace(",", "."))
            ru = m_pvol.group(2)
            p_nu = "g" if ru in ("gr", "gram", "g") else ("kg" if ru == "kg" else ("ml" if ru == "ml" else "l"))
            m_th = re.search(r"\[\s*thùng\s+(\d{1,2})\s+hộp\s*\]", p_low)
            if m_th and Decimal(m_th.group(1)) <= 6:
                p_val = p_val * Decimal(m_th.group(1))
        except InvalidOperation:
            p_val = p_nu = None

    if vt_low and vt_low != "default title":
        # Variant multi-pack like "Lốc 3*180ml" or "2x500g"
        vm1 = re.search(r"(?<!\d)(\d{1,2})\s*[xX×*]\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)(?!\d|[.,]\d)", vt_low)
        if vm1 and Decimal(vm1.group(1)) <= 6:
            tot = Decimal(vm1.group(1)) * Decimal(vm1.group(2).replace(",", "."))
            ru = vm1.group(3)
            nu = "g" if ru in ("gr", "gram", "g") else ("kg" if ru == "kg" else ("ml" if ru == "ml" else "l"))
            s = format(tot.normalize(), "f")
            return ("box" if "lốc" in vt_low or "hộp" in vt_low else "pack"), (s.rstrip("0").rstrip(".") if "." in s else s), nu
        # Bulk/weight variant like "2KG", "Thùng 5,6KG", "combo 5KG", "Thùng 3.5KG"
        m_v = re.search(r"(?:^|\b(?:thùng|combo|túi|gói|khay|hộp)\s+)(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)\b", vt_low)
        if m_v:
            val_s = m_v.group(1).replace(",", ".")
            ru = m_v.group(2)
            nu = "g" if ru in ("gr", "gram", "g") else ("kg" if ru == "kg" else ("ml" if ru == "ml" else "l"))
            u = "box" if "thùng" in vt_low else ("kg" if (nu == "kg" and Decimal(val_s) == 1) or (nu == "g" and Decimal(val_s) == 1000) else "pack")
            return u, val_s, nu
        # Multi-pack count variant like "1 Hộp", "2 Hộp", "3 gói", "2 Khay", "Thùng 12 Hộp"
        m_cnt = re.search(r"\b(\d{1,3})\s*(hộp|gói|khay|túi|chai|lon|vỉ|hũ)\b", vt_low)
        if m_cnt:
            cnt = Decimal(m_cnt.group(1))
            u_word = m_cnt.group(2)
            u = "box" if (u_word == "hộp" or "thùng" in vt_low) else ("tray" if u_word in ("khay", "vỉ") else ("bottle" if u_word == "chai" else ("can" if u_word == "lon" else ("jar" if u_word == "hũ" else "pack"))))
            if p_val is not None and p_nu is not None:
                total = cnt * p_val
                s = format(total.normalize(), "f")
                return u, (s.rstrip("0").rstrip(".") if "." in s else s), p_nu
            return u, None, None

    unit = _guess_unit(p_low)
    if p_val is not None and p_nu is not None:
        val_s = format(p_val.normalize(), "f")
        val_s = val_s.rstrip("0").rstrip(".") if "." in val_s else val_s
        if unit == "kg" and not ((p_nu == "kg" and p_val == 1) or (p_nu == "g" and p_val == 1000)):
            unit = "pack"
        return unit, val_s, p_nu
    return unit, None, None


class FarmersMarketAdapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records from https://farmersmarket.vn (HCM)."""

    source_platform = "farmersmarket"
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
        url = f"https://farmersmarket.vn/products/{handle}" if handle else f"https://farmersmarket.vn/?p={pid}"

        category_code, is_packaged, is_basket = _classify_category(parent_name, ptype)
        brand_status, brand, origin_country = _parse_vendor_and_origin(vendor, parent_name, is_packaged=is_packaged, is_basket=is_basket)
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
                    "supplier": FARMERSMARKET_SUPPLIER,
                    "distributor": FARMERSMARKET_SUPPLIER,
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
                        "platform": "farmersmarket_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"FMK-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://farmersmarket.vn/collections/all/products.json",
                        "price_includes_vat": None,
                        "raw_price": raw_price,
                        "fetched_at": fetched_iso,
                        "http_status": 200,
                    },
                }
            )
        return out

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        return self.expand_product(raw_record)[0]

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
