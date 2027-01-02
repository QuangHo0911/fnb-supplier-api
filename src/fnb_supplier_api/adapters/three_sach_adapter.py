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

# Verified live on https://3sach.vn/ and /pages/lien-he (Checker 3 Browser, host-verified):
# - Công Ty TNHH Đầu tư và Phát triển Bầu Trời Xanh (ĐKKD: 0313999862, cấp 07/09/2016 bởi Sở KH&ĐT TP.HCM, đổi lần 12 ngày 23/09/2026)
# - Registered address: HA-S02B, Tầng Trệt Khu Thương mại Tòa nhà HAWAII, KDC New City, 17 Mai Chí Thọ, P. An Khánh, TP. Hồ Chí Minh
# - 10 stores in TP.HCM, single HCM storefront | VAT inclusion/exclusion not published -> None (SP-02).
THREE_SACH_SUPPLIER: dict[str, Any] = {
    "name": "3Sạch (Công Ty TNHH Đầu tư và Phát triển Bầu Trời Xanh)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "HA-S02B, Tầng Trệt Khu Thương mại Tòa nhà HAWAII, KDC New City, 17 Mai Chí Thọ, P. An Khánh, TP. Hồ Chí Minh",
    "phone": "18006034",
    "secondary_phones": [
        "02873003111",
        "+84934049592",
        "+84907509708",
        "+84903679708",
        "+84906897017",
        "+84906313308",
        "+84909602748",
        "+84909919708",
        "+84909865834",
        "+84903909708",
        "+84909658152",
    ],
    "website_url": "https://3sach.vn",
    "source_platform": "3sach",
    "source_supplier_id": "3sach-hcm",
}

NON_FNB_PRODUCT_TYPES: frozenset[str] = frozenset(
    {
        "khăn giấy và giấy ướt",
        "chăm sóc cá nhân",
        "vệ sinh nhà cửa",
        "túi 3sach",
    }
)

_NON_FNB_TITLE_RE = re.compile(
    r"\b(?:nước\s+giặt|nước\s+xả|nước\s+rửa\s+chén|nước\s+lau\s+sàn|tẩy\s+rửa|"
    r"sữa\s+tắm|dầu\s+gội|kem\s+đánh\s+răng|bàn\s+chải|nước\s+súc\s+miệng|xịt\s+thơm\s+miệng|"
    r"khăn\s+ướt|khăn\s+giấy|giấy\s+vệ\s+sinh|túi\s+vải|túi\s+cói|băng\s+vệ\s+sinh|"
    r"hạt\s+giống|bó\s+hoa\s+tươi|cúc\s+calimero|cúc\s+chùm|hoa\s+cát\s+tường|"
    r"hoa\s+cúc\s+lưới|hoa\s+cúc\s+ping\s+pong|hoa\s+cẩm\s+chướng|hoa\s+layon|"
    r"hoa\s+lily|hoa\s+đồng\s+tiền)\b",
    re.I,
)

# Canonical brand casing aligned with master.db where existing.
_VENDOR_CANON: dict[str, str] = {
    "japfa": "JAPFA",
    "tuborg": "TUBORG",
    "bếp 3s": "3Sach",
    "vĩnh tân": "Vĩnh Tân",
    "urc": "URC",
    "carlsberg": "Carlsberg",
    "hương xưa": "Mikko Hương Xưa",
    "lay's": "Lay's",
    "tea+": "Tea Plus",
    "tea": "Tea Plus",
    "lavie": "La Vie",
    "nescafé": "Nescafe",
    "nescafe": "Nescafe",
    "vfood": "Vfood",
    "v.food": "Vfood",
    "tamarin": "Tamarind",
    "tamarind": "Tamarind",
    "eufood": "EUFood",
    "acecook": "ACECOOK",
    "dh food": "Dh Foods",
    "dh foods": "Dh Foods",
    "heinz": "Heinz",
    "hénaff": "Henaff",
    "henaff": "Henaff",
    "tracybee": "Tracybee",
    "s & b": "S&B",
    "vina acecook": "ACECOOK",
    "ferrero rocher": "Ferrero Rocher",
    "knorr": "Knorr",
    "cocoxim": "COCOXIM",
    "ông thọ": "ÔNG THỌ",
}

_BRAND_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (canon, re.compile(rf"(?<!\w){re.escape(pat)}(?![\w+])" if not pat.endswith("+") else rf"(?<!\w){re.escape(pat)}", re.I))
    for canon, pat in [
        ("3Sach Kitchen", "3Sach Kitchen"),
        ("3Sach Kitchen", "3SK"),
        ("3Sach", "Bếp 3S"),
        ("3Sach", "3S"),
        ("3Sach", "3Sach"),
        ("An Lạc", "An Lạc"),
        ("King's", "King's"),
        ("SGF", "SGF"),
        ("Vissan", "Vissan"),
        ("JAPFA", "Japfa"),
        ("Vĩnh Tân", "Vĩnh Tân"),
        ("Dalat Milk", "Dalat Milk"),
        ("TH True Milk", "TH True Milk"),
        ("TH", "TH"),
        ("Vinamilk", "Vinamilk"),
        ("Meiji", "Meiji"),
        ("Meiji", "Meji"),
        ("Morinaga", "Morinaga"),
        ("Oatside", "Oatside"),
        ("Rokeby Farms", "Rokeby Farms"),
        ("Chobani", "Chobani"),
        ("Kewpie", "Kewpie"),
        ("Ottogi", "Ottogi"),
        ("Bibigo", "Bibigo"),
        ("Lutosa", "Lutosa"),
        ("Dujardin", "Dujardin"),
        ("Stanbroke", "Stanbroke"),
        ("Wilmot", "Wilmot"),
        ("AMG", "AMG"),
        ("GEF", "GEF"),
        ("CP", "CP"),
        ("Vfood", "VFood"),
        ("Vfood", "Vfood"),
        ("OKF", "OKF"),
        ("Dasani", "Dasani"),
        ("La Vie", "Lavie"),
        ("La Vie", "La Vie"),
        ("Tea Plus", "Tea+"),
        ("URC", "C2"),
        ("Honimore", "Honimore"),
        ("Tracybee", "Tracybee"),
        ("Quaker", "Quaker"),
        ("Nutty", "Nutty"),
        ("Mekostar", "Mekostar"),
        ("Lenger", "Lenger"),
        ("Cầu Tre", "Cầu Tre"),
        ("VinaCua", "VinaCua"),
        ("Kubee", "Kubee"),
        ("Harrys", "Harrys"),
        ("Kellogg's", "Kellogg'S"),
        ("Poca", "Poca"),
        ("Trident", "Trident"),
        ("Oreo", "Oreo"),
        ("Tường An", "Tường An"),
        ("Simply", "Simply"),
        ("Mikiri", "Mikiri"),
        ("Senta", "Senta"),
        ("Mamasia", "Mamasia"),
        ("ChenLin", "ChenLin"),
        ("Freshfoco", "Freshfoco"),
        ("Kanli", "Kanli"),
        ("GFU", "GFU"),
        ("Ba Khánh", "Ba Khánh"),
        ("Hapi", "Hapi"),
        ("Carlsberg", "Carlberg"),
        ("Carlsberg", "Carlsberg"),
        ("Huda", "Huda"),
        ("Bia Hà Nội", "Bia Hà Nội"),
        ("TUBORG", "Tuborg"),
        ("Maggi", "Maggi"),
        ("Chin-Su", "Chin-Su"),
        ("Nam Ngư", "Nam Ngư"),
        ("Aji-ngon", "Aji-ngon"),
        ("Knorr", "Knorr"),
        ("Hảo Hảo", "Hảo Hảo"),
        ("Omachi", "Omachi"),
        ("Kokomi", "Kokomi"),
        ("Đệ Nhất", "Đệ Nhất"),
        ("Nhịp Sống", "Nhịp Sống"),
        ("Modern", "Modern"),
        ("Lay's", "Lay's"),
        ("Slide", "Slide"),
        ("Nabati", "Nabati"),
        ("Cosy", "Cosy"),
        ("Solite", "Solite"),
        ("Ritz", "Ritz"),
        ("AFC", "AFC"),
        ("Danisa", "Danisa"),
        ("Dynamite", "Dynamite"),
        ("Cream-O", "Cream-O"),
        ("QBB", "QBB"),
        ("An Tofu", "An Tofu"),
        ("Vị Nguyên", "Vị Nguyên"),
        ("Hồng Kông", "Hồng Kông"),
        ("Samyang", "Samyang"),
        ("Nongshim", "Nongshim"),
        ("Barilla", "Barilla"),
        ("Indomie", "Indomie"),
        ("Kikkoman", "Kikkoman"),
        ("Lee Kum Kee", "Lee Kum Kee"),
        ("Cholimex", "Cholimex"),
        ("Ajinomoto", "Ajinomoto"),
        ("Heineken", "Heineken"),
        ("Tiger", "Tiger"),
        ("Sapporo", "Sapporo"),
        ("Budweiser", "Budweiser"),
        ("Strongbow", "Strongbow"),
        ("Somersby", "Somersby"),
        ("Bia Sài Gòn", "Bia Sài Gòn"),
        ("Coca-Cola", "Coca-Cola"),
        ("Coca-Cola", "Coca Cola"),
        ("Pepsi", "Pepsi"),
        ("Sprite", "Sprite"),
        ("7Up", "7Up"),
        ("Fanta", "Fanta"),
        ("Red Bull", "Red Bull"),
        ("Red Bull", "Redbull"),
        ("Aquafina", "Aquafina"),
        ("Pocari Sweat", "Pocari"),
        ("Revive", "Revive"),
        ("Sting", "Sting"),
        ("Yakult", "Yakult"),
        ("Dutch Lady", "Dutch Lady"),
        ("Milo", "Milo"),
        ("Ovaltine", "Ovaltine"),
        ("Nutriboost", "Nutriboost"),
        ("Fami", "Fami"),
        ("Vinasoy", "Vinasoy"),
        ("Anchor", "Anchor"),
        ("President", "President"),
        ("Elle & Vire", "Elle & Vire"),
        ("Zott", "Zott"),
        ("Arla", "Arla"),
        ("Betagen", "Betagen"),
        ("Probi", "Probi"),
        ("Lothamilk", "Lothamilk"),
        ("Nutifood", "Nutifood"),
        ("Nescafe", "Nescafe"),
        ("Nescafe", "Nescafé"),
        ("Trung Nguyên", "Trung Nguyên"),
        ("Lipton", "Lipton"),
        ("Dilmah", "Dilmah"),
        ("Cozy", "Cozy"),
        ("Phúc Long", "Phúc Long"),
        ("Kinh Đô", "Kinh Đô"),
        ("Orion", "Orion"),
        ("Choco-Pie", "Chocopie"),
        ("Glico", "Glico"),
        ("Pocky", "Pocky"),
        ("Meizan", "Meizan"),
        ("Cái Lân", "Cái Lân"),
        ("Neptune", "Neptune"),
        ("Olivoilà", "Olivoila"),
        ("Olivoilà", "Olivoilà"),
        ("Monini", "Monini"),
        ("Borges", "Borges"),
        ("Oishi", "Oishi"),
        ("Swing", "Swing"),
        ("ACECOOK", "Acecook"),
        ("Vifon", "Vifon"),
        ("Masan", "Masan"),
        ("Ba Huân", "Ba Huân"),
        ("Tafa", "Tafa"),
        ("MeatDeli", "MeatDeli"),
        ("G Kitchen", "G Kitchen"),
        ("Ponnie", "Ponnie"),
        ("Cầu Đất", "Cầu Đất"),
        ("EUFood", "Eufood"),
        ("EUFood", "EUFood"),
        ("Dh Foods", "Dh Foods"),
        ("Dh Foods", "DH Food"),
        ("Ánh Hồng", "Ánh Hồng"),
        ("Toblerone", "Toblerone"),
        ("Cadbury Dairy", "Cadbury Dairy"),
        ("Ferrero Rocher", "Ferrero Rocher"),
        ("Halls", "Halls"),
        ("Sperlari", "Sperlari"),
        ("Misura", "Misura"),
        ("Cam Nguyên", "Cam Nguyên"),
        ("Chacheer", "Chacheer"),
        ("Gullon", "Gullon"),
        ("Thọ Phát", "Thọ Phát"),
        ("Tài Ký", "Tài Ký"),
        ("Việt San", "Việt San"),
        ("Bình Loan", "Bình Loan"),
        ("Ichiban", "Ichiban"),
        ("Fujisan", "Fujisan"),
        ("Ecoba", "Ecoba"),
        ("Nutella", "Nutella"),
        ("Paysan Breton", "Paysan Breton"),
        ("Con Bò Cười", "Con Bò Cười"),
        ("Schweppes", "Schweppes"),
        ("RockStar", "RockStart"),
        ("Vĩnh Hảo", "Vĩnh Hảo"),
        ("Monster", "Monster"),
        ("Thạch An", "Thạch An"),
        ("137 Degrees", "137"),
        ("Tarami", "Tarami"),
        ("Yummione", "Yummione"),
        ("Vĩ Lâm", "Vĩ Lâm"),
        ("Tasami", "Tasami"),
        ("Dole", "Dole"),
        ("Hamasaen", "Hamasaen"),
        ("GK", "GK"),
        ("VPT", "VPT"),
        ("NTC", "NTC"),
        ("CTR", "CTR"),
    ]
    if pat != "NONEX"
)

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("việt nam", "đà lạt", "lâm đồng", "miền tây", "bến tre", "tiền giang", "cần thơ", "đồng tháp", "nội địa", "đắk lắk", "đăk lăk")),
    ("NZ", ("new zealand", "newzealand", "nzl")),
    ("US", ("mỹ", "usa", "hoa kỳ")),
    ("AU", ("úc", "australia")),
    ("CA", ("canada",)),
    ("KR", ("hàn quốc", "korea")),
    ("JP", ("nhật bản", "japan")),
    ("TW", ("đài loan", "taiwan")),
    ("TH", ("thái lan", "thailand")),
    ("FR", ("pháp", "france")),
    ("IT", ("ý", "italy")),
    ("ES", ("tây ban nha", "spain")),
    ("DE", ("đức", "germany")),
    ("NL", ("hà lan", "netherlands")),
    ("BE", ("bỉ", "belgium")),
    ("SG", ("singapore",)),
    ("MY", ("malaysia",)),
    ("ID", ("indonesia",)),
    ("PH", ("philippines",)),
    ("IN", ("ấn độ", "india")),
    ("CN", ("trung quốc", "china", "nội địa trung")),
    ("ZA", ("nam phi",)),
    ("CL", ("chile", "chi lê")),
    ("PE", ("peru",)),
    ("EG", ("ai cập",)),
)

_FALSE_ORIGIN_PHRASES = (
    "nội địa trung",
    "đậu hà lan",
    "hà lan",
    "bắp mỹ",
    "ổi đài loan",
    "mỹ nhân",
    "mỳ ý",
    "mì ý",
    "xà lách mỹ",
    "đậu cove nhật",
    "bí đỏ nhật",
    "hành nhật",
    "dưa leo nhật",
    "cải nhật",
    "bắp cải nhật",
    "cà chua nhật",
    "kiểu hàn",
    "kiểu nhật",
    "kiểu thái",
    "kiểu đài loan",
    "kiểu pháp",
    "kiểu ý",
    "kiểu mỹ",
    "vị thái",
    "vị hàn",
    "vị nhật",
    "vị đài loan",
    "vị mỹ",
    "sôcôla hà lan",
    "cá hồi na uy",
    "phô mai ý",
    "bột nhật",
    "gạo nhật",
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_three_sach_non_fnb(name: str, product_type: str) -> bool:
    pt = _clean_text(product_type).lower()
    if pt in NON_FNB_PRODUCT_TYPES:
        return True
    if pt == "khác" and _NON_FNB_TITLE_RE.search(name):
        return True
    return False


def _classify_category(name: str, product_type: str) -> tuple[str, bool]:
    pt = _clean_text(product_type).lower()
    nm = _clean_text(name).lower()

    if pt in ("củ quả", "rau củ sơ chế", "rau củ quả sơ chế"):
        if any(k in nm for k in ("dưa món", "củ kiệu", "kim chi", "ngâm", "chua ngọt", "dưa cải", "muối", "tôm chua", "cà pháo", "măng chua", "cải sậy chua")):
            return "pickled_preserved", True
        if any(k in nm for k in ("ớt xay", "sả xay", "tỏi xay", "gừng xay", "hành tím xay")):
            return "spice_dry", True
        if "[rte]" in nm:
            return "other_packaged", True
        return "fresh_vegetable", False
    if pt in ("rau ăn lá", "rau", "rau gia vị"):
        if any(k in nm for k in ("ớt xay", "sả xay", "tỏi xay", "gừng xay", "tỏi băm", "sả băm", "hành tím xay")):
            return "spice_dry", True
        if any(k in nm for k in ("húng", "ngò", "rau răm", "thì là", "tía tô", "lá lốt", "kinh giới", "bạc hà", "ngải cứu", "sả ", "hành lá", "hẹ")):
            return "fresh_herb", False
        return "fresh_vegetable", False
    if pt == "nấm tươi":
        return "fresh_mushroom", False
    if pt in ("trái cây nội địa", "trái cây nhập khẩu", "trái cây cắt sẵn", "hộp quà trái cây 3sach"):
        if "ngâm" in nm or "chua ngọt" in nm:
            return "pickled_preserved", True
        return "fresh_fruit", False
    if pt == "rau củ quả trái cây đông lạnh":
        return "frozen_produce", True
    if pt == "thịt heo tươi sống" or pt == "thịt bò tươi sống" or pt == "thịt gia cầm tươi sống":
        return "fresh_meat", False
    if pt == "thịt đông lạnh":
        return "frozen_meat", True
    if pt == "thủy hải sản tươi sống":
        return "fresh_seafood", False
    if pt in ("thuỷ hải sản đông lạnh", "thủy hải sản đông lạnh"):
        return "frozen_seafood", True
    if pt in ("thịt chế biến mát", "thuỷ hải sản chế biến mát", "thủy hải sản chế biến mát"):
        return ("processed_seafood" if "hải sản" in pt or "cá" in nm or "tôm" in nm else "processed_meat"), True
    if pt in ("thực phẩm sơ chế (ready to cook)", "thực phẩm chế biến đông lạnh"):
        return ("frozen_prepared_food" if "đông lạnh" in pt else "other_packaged"), True
    if pt == "đồ uống có cồn":
        return "alcohol_spirits", True
    if pt in ("nước suối, tăng lực, nước ngọt", "nước trái cây hộp, nước trái cây tươi, lên men", "đồ uống các loại", "đồ uống"):
        return "beverage_rtd", True
    if pt == "cà phê, trà & yến sào":
        return ("beverage_rtd" if any(k in nm for k in ("lon ", "chai ", "nước trà", "yến sào")) else "coffee_tea"), True
    if pt in ("sữa", "sữa, sữa chua"):
        return "milk_cream", True
    if pt == "bơ, trứng, sữa":
        if "bơ" in nm or "phô mai" in nm:
            return "butter_cheese", True
        if "bánh" in nm:
            return "bread_bakery", True
        return "other_packaged", True
    if pt == "gia vị":
        return "sauce_condiment", True
    if pt == "dầu ăn, dầu oliu":
        return "cooking_oil", True
    if pt in ("gạo, nếp, tấm",):
        return "rice_grain", True
    if pt in ("bột, men",):
        return "flour_starch", True
    if pt in ("mì, cháo, phở, bún, miến", "mì, bún, miến, bánh chưng, bánh bao", "bún, mì, miến, hoành thánh tươi"):
        return "noodle_pasta", True
    if pt in ("đậu, mè, nấm, đồ khô",):
        return "dried_legume_nut", True
    if pt == "thực phẩm đóng hộp":
        return "canned_veg_fruit" if any(k in nm for k in ("dưa", "cà chua", "nấm", "đậu", "trái cây", "đào", "vải", "ngô", "bắp")) else "other_packaged", True
    if pt in ("bánh mì, bánh ăn sáng", "bánh"):
        return "bread_bakery", True
    if pt == "bơ, nghệ, mật ong, tỏi đen":
        return "sugar_sweetener" if "mật ong" in nm else "other_packaged", True
    if pt == "đồ dùng nhà bếp":
        return "kitchen_consumable", True
    if pt == "khác":
        if any(k in nm for k in ("[rte]", "[rtc]", "phở ", "mì ly", "hủ tiếu", "bánh mì", "bánh giò", "xôi ", "cơm ", "chả bò", "chả lụa")):
            if any(k in nm for k in ("phở ", "mì ly", "hủ tiếu")):
                return "noodle_pasta", True
            if "khoai tây vàng cắt sẵn" in nm:
                return "fresh_vegetable", False
            if "chả bò" in nm or "chả lụa" in nm:
                return "processed_meat", True
            return "other_packaged", True
        if "ngâm" in nm or "chua ngọt" in nm:
            return "pickled_preserved", True
        if any(k in nm for k in ("bông súng", "khoai sọ", "khoai lang mật", "bắp nếp hạt")):
            return "fresh_vegetable", False
        if any(k in nm for k in ("na thái", "mít đỏ tách múi", "lựu punica", "chuối dole", "mâm hoa quả")):
            return "fresh_fruit", False
        if any(k in nm for k in ("heo ", "bò ", "gà ", "vịt ", "sườn ", "xương ống", "xương giá", "xương đuôi", "xương cổ", "thăn ", "nạc ", "bắp hoa")) and not any(k in nm for k in ("xúc xích", "chà bông", "chua ngọt", "1 nắng", "nướng", "kho ", "ướp ")):
            return "fresh_meat", False
        if nm.startswith(("táo ", "nho ", "lê ", "cam ", "quýt ", "bưởi ", "dâu ", "kiwi ", "việt quất", "cherry ", "mận ", "đào ", "dưa ", "xoài ", "ổi ", "bơ ")):
            return "fresh_fruit", False
        if any(k in nm for k in ("trà ", "cà phê")) and ("chai " in nm or "lon " in nm):
            return "beverage_rtd", True
        if "nước khoáng" in nm or "nước tinh khiết" in nm or "smoothie" in nm:
            return "beverage_rtd", True
        if "sữa " in nm:
            return "milk_cream", True
        if "viên canh" in nm or "nước mắm" in nm or "nước tương" in nm or "sốt " in nm:
            return "sauce_condiment", True
        if "ngâm" in nm or "chua ngọt" in nm:
            return "pickled_preserved", True
    return "other_packaged", True


def _extract_brand(name: str, vendor: str, body_html: str | None, *, is_packaged: bool) -> tuple[str, str | None]:
    v = _clean_text(vendor)
    if v and v.lower() not in ("khác", "other", "none", "n/a", "3sach"):
        canon = _VENDOR_CANON.get(v.lower(), v)
        return "branded", canon
    if body_html:
        body = _clean_text(body_html)
        m = re.search(r"thương\s*hiệu\s*[:：]\s*([^|;\n,]{2,60})", body, re.I)
        if m:
            cand = re.sub(r"\([^)]*\)", " ", m.group(1))
            cand = re.split(
                r"\s+(?:nơi\s+sản|sản\s+xuất|xuất\s+xứ|khối\s+lượng|trọng\s+lượng|dung\s+tích|"
                r"thành\s+phần|hạn\s+sử\s+dụng|bảo\s+quản|quy\s+cách|loại\s+sản|loại\s+trái|"
                r"các\s+món\s+ăn|hướng\s+dẫn|xúc\s+xích|mì\s+|nui\s+|sốt\s+|sữa\s+)\b",
                cand,
                flags=re.I,
            )[0]
            cand = re.sub(r"[:：.\s]+$", "", re.sub(r"\s+", " ", cand)).strip()
            clow = cand.lower()
            if len(cand) >= 2 and clow not in ("khác", "nội địa", "việt nam", "đà lạt", "không có", "unbranded", "na", "n/a", "mua"):
                canon = _VENDOR_CANON.get(clow)
                if canon:
                    return "branded", canon
                if clow.startswith("dh food"):
                    return "branded", "Dh Foods"
                if len(cand) <= 30:
                    return "branded", cand
    if not is_packaged:
        # Keep raw fresh produce unbranded unless explicit farm/supplier brand like Mekostar/Lenger/An Lạc
        for canon, pat in _BRAND_PATTERNS:
            if canon in ("An Lạc", "Mekostar", "Lenger", "JAPFA", "Vĩnh Tân", "CP", "Stanbroke", "Wilmot", "AMG", "Freshfoco") and pat.search(name):
                return "branded", canon
        return "unbranded", None
    for canon, pat in _BRAND_PATTERNS:
        if pat.search(name):
            return "branded", canon
    return "unbranded", None


def _extract_origin(name: str, body_html: str | None) -> str | None:
    raw_low = _clean_text(name).lower()
    if "nội địa trung" in raw_low:
        return "CN"
    cleaned = raw_low
    for p in _FALSE_ORIGIN_PHRASES:
        cleaned = cleaned.replace(p, " ")
    hits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", cleaned) for k in kws)}
    if len(hits) == 1:
        return next(iter(hits))
    if len(hits) > 1:
        return None
    if body_html:
        body = _clean_text(body_html)
        m = re.search(r"xuất\s*xứ\s*[:：]\s*([^|;\n]{2,50})", body, re.I)
        if m:
            val = m.group(1).lower()
            bhits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", val) for k in kws)}
            if len(bhits) == 1:
                return next(iter(bhits))
    return None


def _guess_unit(text: str, *, is_packaged: bool) -> str:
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
    if re.search(r"\(\s*kg\s*\)", low):
        return "kg"
    if re.search(r"\b(?:trái|quả|cây|ổ|cái|bộ|chén|ly)\b", low) and not re.search(r"\bcon/kg\b", low):
        return "pcs"
    return "pack"


def _parse_unit_and_content(name: str, variant_title: str, *, is_packaged: bool) -> tuple[str, str | None, str | None]:
    vt = _clean_text(variant_title)
    text = f"{_clean_text(name)} {vt}" if vt and vt.lower() != "default title" else _clean_text(name)
    low = text.lower()
    unit = _guess_unit(low, is_packaged=is_packaged)

    # Check multi-pack patterns like "Lốc 3x180ml", "3x4g", "25x35cm*100 Cái"
    m_mul = re.search(r"(?<!\d)(\d{1,3})\s*[xX×*]\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)(?!\d|[.,]\d)", low)
    if m_mul:
        cnt = Decimal(m_mul.group(1))
        val = Decimal(m_mul.group(2).replace(",", "."))
        raw_u = m_mul.group(3)
        total = cnt * val
        nc_u = "g" if raw_u in ("gr", "gram", "g") else ("kg" if raw_u == "kg" else ("ml" if raw_u == "ml" else "l"))
        s = format(total.normalize(), "f")
        val_s = s.rstrip("0").rstrip(".") if "." in s else s
        if unit == "kg" and not ((nc_u == "kg" and total == 1) or (nc_u == "g" and total == 1000)):
            unit = "pack"
        return unit, val_s, nc_u

    # Skip compact ranges like "1-1.2kg", "375g-475g/trái", "15-20 Con/Kg" without eating "s18-20 - 500gr"
    sanitized = re.sub(
        r"(?<!\d)(?<!\d-)(\d+(?:[.,]\d+)?)\s*(?:kg|gr|gram|g|lít|l|ml)?\s*[-–~]\s*(\d+(?:[.,]\d+)?)\s*(?:kg|gr|gram|g|lít|l|ml|con/kg)(?:/[a-zà-ỹ]+)?\b",
        lambda m: " " if not re.search(r"\s+[-–~]\s+", m.group(0)) or "con/kg" in m.group(0) else m.group(0),
        low,
    )
    sanitized = re.sub(r"\bs\d+\s*[-–~]\s*\d+\b", " ", sanitized)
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

    if re.search(r"\(\s*kg\s*\)", low):
        return "kg", "1", "kg"
    return unit, None, None


class ThreeSachAdapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records from https://3sach.vn (HCM)."""

    source_platform = "3sach"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("title") or raw_record.get("name"))
        ptype = _clean_text(raw_record.get("product_type"))
        vendor = _clean_text(raw_record.get("vendor"))
        body_html = raw_record.get("body_html")
        handle = str(raw_record.get("handle") or "").strip("/")
        url = f"https://3sach.vn/products/{handle}" if handle else f"https://3sach.vn/?p={pid}"

        category_code, is_packaged = _classify_category(parent_name, ptype)
        brand_status, brand = _extract_brand(parent_name, vendor, body_html, is_packaged=is_packaged)
        origin_country = _extract_origin(parent_name, body_html)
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
            unit, nc_val, nc_unit = _parse_unit_and_content(parent_name, vt, is_packaged=is_packaged)
            out.append(
                {
                    "supplier": THREE_SACH_SUPPLIER,
                    "distributor": THREE_SACH_SUPPLIER,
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
                        "platform": "3sach_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"3SA-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://3sach.vn/collections/all/products.json",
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
