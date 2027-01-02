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

# Verified live on https://namanmarket.com/ (Checker 3 Browser, host-verified):
# - Công Ty Cổ Phần Đầu Tư Quốc Tế Nam An (MST: 0311897914)
# - HQ: 21 Thảo Điền, Phường An Khánh, TP. Hồ Chí Minh (4 TP.HCM stores)
# - Primary: +84903166228 | Store landlines: 02835191610, 02838421275, 02854109722, 02835359224
# - VAT inclusion/exclusion not published for product prices -> None (SP-02).
NAMANMARKET_SUPPLIER: dict[str, Any] = {
    "name": "Nam An Market (CTCP Đầu Tư Quốc Tế Nam An)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "21 Thảo Điền, Phường An Khánh, TP. Hồ Chí Minh",
    "phone": "+84903166228",
    "secondary_phones": ["02835191610", "02838421275", "02854109722", "02835359224"],
    "website_url": "https://namanmarket.com",
    "source_platform": "namanmarket",
    "source_supplier_id": "namanmarket-hcm",
}

_NON_FNB_TITLE_RE = re.compile(
    r"\b(?:nước\s+giặt|viên\s+giặt|bột\s+giặt|nước\s+xả\s+vải|nước\s+rửa\s+chén|nước\s+rửa\s+bát|nước\s+rửa\s+tay|nước\s+lau\s+sàn|"
    r"viên\s+treo\s+bồn\s+cầu|tẩy\s+rửa|nước\s+tẩy|clorox|sữa\s+tắm|dầu\s+gội|dầu\s+xả|sữa\s+rửa\s+mặt|"
    r"kem\s+đánh\s+răng|bàn\s+chải|nước\s+súc\s+miệng|chỉ\s+nha\s+khoa|vệ\s+sinh\s+răng\s+miệng|curaprox|"
    r"mouthwash|toothbrush|toothpaste|dental\s+floss|"
    r"lưỡi\s+dao\s+cạo|dao\s+cạo|gillette|razor|"
    r"băng\s+vệ\s+sinh|sanitary\s+(?:napkin|pad)s?|tampon|khăn\s+giấy|khăn\s+ướt|giấy\s+vệ\s+sinh|giấy\s+ăn|"
    r"(?:baby|wet)\s+wipes?|toilet\s+(?:paper|tissue)|facial\s+tissue|kitchen\s+towels?|paper\s+towels?|"
    r"tã\s+|bỉm|diaper|bao\s+cao\s+su|durex|condom|"
    r"nến\s+thơm|tealight|candle|tinh\s+dầu|essential\s+oil|lăn\s+khử\s+mùi|xịt\s+khử\s+mùi|sáp\s+khử\s+mùi|khử\s+mùi|deodorant|"
    r"xịt\s+phòng|sáp\s+thơm|túi\s+thơm|air\s+freshener|"
    r"mặt\s+nạ\s+dưỡng\s+da|kem\s+chống\s+nắng|sáp\s+chống\s+nắng|sun\s+stick|lotion\s+uv|sunscreen|kem\s+dưỡng|dưỡng\s+môi|lip\s+balm|"
    r"hand\s+cream|sữa\s+dưỡng\s+ẩm|moisturizer|cetaphil|dung\s+dịch\s+vệ\s+sinh|feminine\s+wash|body\s+cleanser|body\s+scrub|xịt\s+khoáng|"
    r"bơ\s+dưỡng\s+thể|dưỡng\s+thể|dưỡng\s+tóc|body\s+butter|body\s+wash|body\s+lotion|hand\s+wash|shower\s+gel|shampoo|conditioner|tree\s+hut|"
    r"xà\s+bông|xà\s+phòng|soap\b|laundry|detergent|fabric\s+softener|dishwash\w*|cleaner\b|dr\.?beckmann|fuwa3e|earth\s+choice|scotch[-\s]?brite|scrub\s+daddy|scrubbing\s+pad|scrubber\s+brush|(?<!\w)sponge\b(?!\s+cakes?)|"
    r"túi\s+vải|túi\s+rác|trash\s+bag|garbage\s+bag|zipper\s+bags?|plastic\s+bags?|biodegradable\s+.*bags?|compostable\s+bags?|"
    r"aluminum\s+foil\b|túi\s+zip|túi\s+đựng\s+thực\s+phẩm|túi\s+thực\s+phẩm|bao\s+xốp|túi\s+hút\s+chân\s+không|"
    r"khẩu\s+trang|face\s+mask|màng\s+bọc|giấy\s+bạc|baking\s+paper|parchment\s+paper|giấy\s+nướng|giấy\s+thấm\s+dầu|"
    r"găng\s+tay|bao\s+tay|gloves?\b|miếng\s+rửa|rửa\s+chén|chăm\s+sóc\s+cơ\s+thể|bình\s+giữ\s+nhiệt|"
    r"thiệp\s+chúc|lan\s+hồ\s+điệp|chậu\s+hoa|bó\s+hoa\s+tươi|thuốc\s+lá|túi\s+giữ\s+nhiệt|đá\s+gel|nước\s+rửa\s+rau|"
    r"charcoal|than\s+dừa|than\s+hoa|anchor\s+band|anyband|anybrand|kẹp\s+tóc|hair\s+(?:tie|clip|claw|elastic|fixing)|dây\s+thun|dán\s+tóc|"
    r"giỏ\s+mây|rattan\s+(?:basket|tray)|nhang\b|bông\s+tẩy\s+trang|tăm\s+bông|bông\s+gòn|cotton\s+pad|"
    r"mút\s+rửa|cây\s+lau|chổi\b|hộp\s+nhựa|túi\s+tote|eco\s+bag|scent\s+pouch|"
    r"tissues?\b|wipes?\b|t-rags|energizer|pin\s+aaa?\b|ống\s+hút|dĩa\s+bã\s+mía|hộp\s+giấy\s+kraft)\b",
    re.I,
)
_PERFUME_NON_FNB_RE = re.compile(r"\bnước\s+hoa\b(?!\s+thốt\s+nốt)", re.I)

# Nam An Market stores COUNTRY OF ORIGIN in `vendor` (NOT brand!).
_COUNTRY_MAP: dict[str, str] = {
    "vietnam": "VN", "viet nam": "VN", "việt nam": "VN",
    "italy": "IT", "ý": "IT", "italia": "IT",
    "france": "FR", "pháp": "FR",
    "australia": "AU", "úc": "AU",
    "japan": "JP", "nhật bản": "JP", "nhật": "JP",
    "germany": "DE", "đức": "DE",
    "spain": "ES", "tây ban nha": "ES",
    "usa": "US", "united states": "US", "mỹ": "US", "hoa kỳ": "US",
    "thailand": "TH", "thái lan": "TH",
    "china": "CN", "trung quốc": "CN", "nội địa trung": "CN",
    "united kingdom": "GB", "uk": "GB", "anh": "GB", "scotland": "GB", "england": "GB",
    "chile": "CL", "chi lê": "CL",
    "new zealand": "NZ", "newzealand": "NZ",
    "korea": "KR", "south korea": "KR", "hàn quốc": "KR",
    "switzerland": "CH", "thụy sĩ": "CH",
    "malaysia": "MY",
    "denmark": "DK", "đan mạch": "DK",
    "belgium": "BE", "bỉ": "BE",
    "india": "IN", "ấn độ": "IN",
    "poland": "PL", "ba lan": "PL",
    "russia": "RU", "nga": "RU",
    "netherlands": "NL", "hà lan": "NL", "holland": "NL",
    "singapore": "SG",
    "indonesia": "ID",
    "taiwan": "TW", "đài loan": "TW",
    "canada": "CA",
    "peru": "PE",
    "south africa": "ZA", "nam phi": "ZA",
    "portugal": "PT", "bồ đào nha": "PT",
    "argentina": "AR",
    "austria": "AT", "áo": "AT",
    "norway": "NO", "na uy": "NO",
    "turkey": "TR", "thổ nhĩ kỳ": "TR",
    "mexico": "MX",
    "israel": "IL",
    "egypt": "EG", "ai cập": "EG",
    "philippines": "PH",
    "greece": "GR", "hy lạp": "GR",
    "ireland": "IE",
    "sweden": "SE", "thụy điển": "SE",
    "finland": "FI", "phần lan": "FI",
    "brazil": "BR",
    "ecuador": "EC",
    "hungary": "HU",
    "czech": "CZ",
    "colombia": "CO",
    "hong kong": "HK", "hồng kông": "HK",
    "morocco": "MA",
    "iran": "IR",
    "ukraine": "UA",
    "uae": "AE",
    "viet": "VN",
    "slovakia": "SK",
    "bulgaria": "BG",
    "latvia": "LV",
    "espana": "ES",
    "cyprus": "CY",
    "geogria": "GE", "georgia": "GE",
    "sri lanka": "LK",
    "czech republic": "CZ",
    "pakistan": "PK",
    "armenia": "AM",
    "lithuania": "LT",
    "netherland": "NL",
    "unites states": "US",
    "romania": "RO",
    "laos": "LA",
    "north korea": "KP",
    "slovenia": "SI",
    "saudi arabia": "SA",
    "autralia": "AU",
    "kazakhstan": "KZ",
    "jamaica": "JM",
    "italya": "IT",
    "seychelles": "SC",
    "fiji": "FJ",
    "zimbabwe": "ZW",
    "newzeland": "NZ",
    "cuba": "CU",
    "thổ nhĩ kì": "TR",
    "nam phi (south africa)": "ZA",
}

# Only unambiguous brand matches for packaged goods (canonical casing aligned with master.db).
_BRAND_LIST: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (canon, re.compile(rf"(?<!\w){re.escape(pat)}(?!\w)", re.I))
    for canon, pat in [
        ("Ritter Sport", "Ritter Sport"), ("Hasfarm", "Hasfarm"), ("Portoro", "Portoro"),
        ("Dalat Milk", "Dalat Milk"), ("TH True Milk", "TH True Milk"), ("Vinamilk", "Vinamilk"),
        ("Meiji", "Meiji"), ("Morinaga", "Morinaga"), ("Oatside", "Oatside"),
        ("137 Degrees", "137 Degrees"), ("Chobani", "Chobani"), ("Anchor", "Anchor"),
        ("Président", "President"), ("Président", "Président"), ("Elle & Vire", "Elle & Vire"), ("Zott", "Zott"),
        ("Arla", "Arla"), ("Paysan Breton", "Paysan Breton"), ("Con Bò Cười", "Con Bò Cười"),
        ("Kewpie", "Kewpie"), ("Heinz", "Heinz"), ("Maggi", "Maggi"), ("Knorr", "Knorr"),
        ("Lee Kum Kee", "Lee Kum Kee"), ("Kikkoman", "Kikkoman"), ("Cholimex", "Cholimex"),
        ("Dh Foods", "Dh Foods"), ("Barilla", "Barilla"), ("De Cecco", "De Cecco"),
        ("San Remo", "San Remo"), ("Ottogi", "Ottogi"), ("Bibigo", "Bibigo"),
        ("Samyang", "Samyang"), ("Nongshim", "Nongshim"), ("Indomie", "Indomie"),
        ("ACECOOK", "Acecook"), ("Vifon", "Vifon"), ("Omachi", "Omachi"),
        ("Coca-Cola", "Coca-Cola"), ("Pepsi", "Pepsi"), ("Sprite", "Sprite"),
        ("Fanta", "Fanta"), ("Schweppes", "Schweppes"), ("Red Bull", "Red Bull"),
        ("Evian", "Evian"), ("San Pellegrino", "San Pellegrino"), ("Perrier", "Perrier"),
        ("La Vie", "La Vie"), ("Aquafina", "Aquafina"), ("Dasani", "Dasani"),
        ("I-on Life", "I-on Life"), ("Vĩnh Hảo", "Vĩnh Hảo"), ("Pocari Sweat", "Pocari Sweat"),
        ("Trung Nguyên", "Trung Nguyên"), ("Nescafe", "Nescafé"), ("Nescafe", "Nescafe"),
        ("Twinings", "Twinings"), ("Lipton", "Lipton"), ("Dilmah", "Dilmah"),
        ("Lindt", "Lindt"), ("Ferrero Rocher", "Ferrero Rocher"), ("Toblerone", "Toblerone"),
        ("Loacker", "Loacker"), ("Bahlsen", "Bahlsen"), ("Haribo", "Haribo"),
        ("Oreo", "Oreo"), ("Lotte", "Lotte"), ("Orion", "Orion"), ("Glico", "Glico"),
        ("Pocky", "Pocky"), ("Bourbon", "Bourbon"), ("Walkers", "Walkers"),
        ("Lay's", "Lay's"), ("Pringles", "Pringles"), ("Kellogg's", "Kellogg's"),
        ("Quaker", "Quaker"), ("Nutella", "Nutella"), ("Bonne Maman", "Bonne Maman"),
        ("Olivoilà", "Olivoilà"), ("Monini", "Monini"), ("Borges", "Borges"),
        ("Simply", "Simply"), ("Tường An", "Tường An"), ("Meizan", "Meizan"),
        ("Heineken", "Heineken"), ("Tiger", "Tiger"), ("Sapporo", "Sapporo"),
        ("Carlsberg", "Carlsberg"), ("Budweiser", "Budweiser"), ("Corona", "Corona"),
        ("Paulaner", "Paulaner"), ("Choya", "Choya"), ("Strongbow", "Strongbow"),
        ("DANNYGREEN", "DannyGreen"), ("Sunny Harvest", "Sunny Harvest"), ("Ctfarm", "Ctfarm"),
        ("BAF", "BAF"), ("JAPFA", "JAPFA"), ("CP", "CP"), ("Vissan", "Vissan"),
        ("MeatDeli", "MeatDeli"), ("Vinabeef", "Vinabeef"), ("Pacow", "Pacow"),
        ("Cầu Tre", "Cầu Tre"), ("King's", "King's"), ("Ecoba", "Ecoba"),
        ("Mekostar", "Mekostar"), ("Tracybee", "Tracybee"), ("Honimore", "Honimore"),
        ("Việt San", "Việt San"), ("Tài Ký", "Tài Ký"), ("Mikiri", "Mikiri"),
        ("Safoco", "Safoco"), ("Bình Loan", "Bình Loan"), ("Ichiban", "Ichiban"),
        ("Milo", "Milo"), ("Yakult", "Yakult"), ("Betagen", "Betagen"),
        ("Nutifood", "Nutifood"), ("Vinasoy", "Vinasoy"), ("Fami", "Fami"),
        ("COCOXIM", "Cocoxim"), ("ÔNG THỌ", "Ông Thọ"), ("St Michel", "St Michel"),
        ("Beryl's", "Beryl's"), ("Hershey's", "Hershey's"), ("KitKat", "KitKat"),
        ("M&M", "M&M"), ("Snickers", "Snickers"), ("Kirkland Signature", "Kirkland"),
        ("Blue Diamond", "Blue Diamond"), ("Marini", "Marini"), ("Maille", "Maille"),
        ("Tabasco", "Tabasco"), ("S&B", "S&B"),
        ("Probios", "Probios"), ("Alpro", "Alpro"), ("Arborea", "Arborea"),
        ("Milka", "Milka"), ("Ragu", "Ragu"), ("Mutti", "Mutti"), ("Cirio", "Cirio"),
        ("Filippo Berio", "Filippo Berio"), ("Pietro Coricelli", "Pietro Coricelli"),
        ("Sunkist", "Sunkist"), ("Dan-D Pak", "Dan-D Pak"), ("Bakalland", "Bakalland"),
        ("Kim Bôi", "Kim Bôi"), ("Nokchawon", "Nokchawon"), ("Sunraysia", "Sunraysia"),
        ("Bento", "Bento"), ("Nisshin", "Nisshin"), ("Leibniz", "Leibniz"),
        ("Fujiya", "Fujiya"), ("La Suissa", "La Suissa"), ("Chacheer", "Chacheer"),
        ("Lurpak", "Lurpak"), ("Kerrygold", "Kerrygold"), ("Bega", "Bega"),
        ("Emborg", "Emborg"), ("Valio", "Valio"), ("Isigny", "Isigny"),
        ("La Mere Poulard", "La Mère Poulard"), ("Henaff", "Hénaff"),
        ("Vfood", "Vfood"), ("EUFood", "EUFood"), ("Hung Thinh", "Hưng Thịnh"),
    ]
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_namanmarket_non_fnb(name: str, product_type: str) -> bool:
    pt = _clean_text(product_type).lower()
    if pt in ("bộ dụng cụ chăm sóc cơ thể", "bàn chải đánh răng"):
        return True
    if _NON_FNB_TITLE_RE.search(name):
        return True
    if _PERFUME_NON_FNB_RE.search(name):
        return True
    return False


def _classify_category(name: str) -> tuple[str, bool]:
    nm = _clean_text(name).lower()
    # Non-fresh / processed / packaged keywords take priority over fresh words
    if re.search(r"\b(?:rượu|bia|vang|wine|whisky|whiskey|vodka|soju|sake|gin|rum|champagne|prosecco|cider|strongbow|cognac|brandy|tequila)\b", nm):
        return "alcohol_spirits", True
    if re.search(r"\b(?:dầu\s+ăn|dầu\s+ô\s*liu|dầu\s+olive|dầu\s+hướng\s+dương|dầu\s+đậu\s+nành|dầu\s+hạt\s+cải|dầu\s+mè|dầu\s+dừa|dầu\s+gạo)\b", nm):
        return "cooking_oil", True
    if re.search(r"\b(?:nước\s+mắm|nước\s+tương|tương\s+ớt|tương\s+cà|dầu\s+hào|sốt\s+|xốt\s+|mayonnaise|giấm\s+|mù\s+tạt|hạt\s+nêm|bột\s+ngọt|gia\s+vị|muối\s+|tiêu\s+xay|tomato\s+paste|tomato\s+puree|cà\s+chua\s+cô\s+đặc|cà\s+chua\s+nghiền)\b", nm):
        return "sauce_condiment", True
    if re.search(r"\b(?:sữa\s+chua|yogurt|sữa\s+tươi|sữa\s+tiệt\s+trùng|sữa\s+hạt|sữa\s+yến\s+mạch|sữa\s+hạnh\s+nhân|sữa\s+đặc|sữa\s+đậu\s+nành|yakult|kefir|whipping\s+cream)\b", nm):
        return "milk_cream", True
    if re.search(r"\b(?:phô\s+mai|cheese|mozzarella|parmesan|cheddar|brie|camembert|bơ\s+(?:lạt|nhạt|mặn|thực\s+vật|phết|ghee|đậu\s+phộng|đậu\s+phông|mè|macca|hạt)|biscoff|butter|margarine)\b", nm):
        return "butter_cheese", True
    if re.search(r"\b(?:mì\s+|mỳ\s+|phở\s+|bún\s+|miến\s+|hủ\s+tiếu|nui\s+|pasta|spaghetti|ramen|udon|soba)\b", nm):
        return "noodle_pasta", True
    if re.search(r"\b(?:gạo\s+|nếp\s+)\b", nm) and not re.search(r"\b(?:bánh\s+gạo|sữa\s+gạo|dầu\s+gạo|giấm\s+gạo|rượu\s+gạo|bột\s+gạo)\b", nm):
        return "rice_grain", True
    if re.search(r"\b(?:trà\s+|tea\b|cà\s+phê|coffee|espresso)\b", nm) and not re.search(r"\b(?:chai\s+\d|lon\s+\d|nước\s+trà|trà\s+xanh\s+vị)\b", nm):
        return "coffee_tea", True
    if re.search(r"\b(?:nước\s+suối|nước\s+khoáng|nước\s+tinh\s+khiết|nước\s+ngọt|nước\s+ép|nước\s+trái\s+cây|nước\s+hoa\s+thốt\s+nốt|soft\s+drink|dr\s+pepper|juice|sour\s+cherry|soda|coca|pepsi|sprite|fanta|schweppes|nước\s+tăng\s+lực|kombucha|trà\s+xanh\s+chai|nước\s+dừa|siro\b|syrup\b)\b", nm):
        return "beverage_rtd", True
    if re.search(r"\b(?:mật\s+ong|đường\s+ăn|đường\s+phèn|đường\s+thốt\s+nốt|đường\s+nâu|đường\s+trắng|đường\s+mía)\b", nm):
        return "sugar_sweetener", True
    if re.search(r"\b(?:kim\s+chi|dưa\s+món|củ\s+kiệu|dưa\s+chua|cải\s+dầm|ngâm\s+giấm|ngâm\s+chua|chua\s+ngọt|ô\s+liu\s+ngâm|cá\s+mòi\s+đóng\s+hộp|đóng\s+hộp|peeled\s+tomato|diced\s+tomato|cà\s+chua\s+cắt\s+hạt\s+lựu|cà\s+chua\s+cắt\s+nhỏ|cà\s+chua\s+lột\s+vỏ|đậu\s+bơ\s+hầm|peaches?\s+in\s+syrup)\b", nm):
        return "pickled_preserved", True
    if re.search(r"\b(?:xúc\s+xích|lạp\s+xưởng|chả\s+lụa|chả\s+bò|jambon|bacon|salami|prosciutto|ham\b|pate|thịt\s+nguội|khô\s+bò|khô\s+gà|hun\s+khói|xông\s+khói)\b", nm):
        return "processed_meat", True
    if re.search(r"\b(?:đông\s+lạnh|cấp\s+đông|frozen|mccain)\b", nm):
        if re.search(r"\b(?:bò|heo|gà|cừu|vịt|thăn|ba\s+rọi|sườn)\b", nm):
            return "frozen_meat", True
        if re.search(r"\b(?:cá|tôm|mực|cua|hàu|vẹm|hải\s+sản|cá\s+hồi|sò\s+điệp)\b", nm):
            return "frozen_seafood", True
        return "frozen_prepared_food", True
    if re.search(r"\b(?:bánh\s+mì|baguette|croissant|panettone|bánh\s+quy|pizza|sô-?cô-?la|socola|chocolate|kẹo\s+|candy\b|snack|popcorn|bắp\s+rang|bắp\s+nổ|mứt\s+|jam\b|ngũ\s+cốc|granola|yến\s+mạch|bột\s+mì|bột\s+năng|bột\s+bắp|bột\s+chuối|chiết\s+xuất|chè\s+|thanh\s+năng\s+lượng|hộp\s+quà|giỏ\s+quà|set\s+quà|gift\s+box|đậu\s+hũ|rong\s+biển|kem\s+|flan|thạch\s+|pudding|nha\s+đam\s+cắt\s+nhỏ|yến\s+sào|tổ\s+yến|nhân\s+sâm)\b", nm):
        return "other_packaged", True
    # Dried, fried, preserved, soup, or English-processed guards MUST run BEFORE fresh_* rules
    if re.search(r"\b(?:ngâm\s+dầu|ngâm\s+giấm|phơi\s+khô|phơi\s+nắng)\b", nm):
        return "pickled_preserved", True
    if re.search(r"\b(?:sấy\s+khô|sấy\s+dẻo|sấy\s+lạnh|sấy\s+thăng\s+hoa|khô\s+trên\s+cành|long\s+nhãn\s+khô|mận\s+khô|mận\s+dẻo|táo\s+đỏ|táo\s+đen|nấm\s+tuyết|nấm\s+linh\s+chi|hạt\s+điều|hạt\s+bí|hồ\s+đào|hạnh\s+nhân|óc\s+chó|mắc\s+ca|hạt\s+dẻ|pecan|nho\s+khô|chà\s+là\s+khô|dried|freeze[-\s]?dried|dehydrated)\b", nm):
        return "dried_legume_nut", True
    if re.search(r"\b(?:lá\s+hương\s+thảo\s+khô|hương\s+thảo\s+khô|kinh\s+giới\s+khô|cỏ\s+xạ\s+hương\s+khô|húng\s+quế\s+tây\s+khô|hạt\s+ngò\s+khô|tiêu\s+đen\s+khô|ớt\s+bột|bột\s+tỏi|bột\s+gừng|lá\s+kinh\s+giới\s+(?:atlas\s+garden|mccormick))\b", nm):
        return "spice_dry", True
    if re.search(r"\b(?:khoai\s+tây\s+chiên|khoai\s+tây\s+cắt\s+múi|pomsticks|chips|crisps|viên\s+canh|ăn\s+liền|ready\s+to\s+eat|\brte\b|\brtc\b|sơ\s+chế|vị\s+lá)\b", nm):
        return "other_packaged", True
    # Herbs and vegetables (including cherry tomatoes!) MUST run BEFORE fresh_fruit so "lá thơm", "cà chua cherry" don't land in fresh_fruit
    if re.search(r"\b(?:cà\s+chua\s+cherry|cherry\s+tomato\w*)\b", nm):
        return "fresh_vegetable", False
    if re.search(r"\b(?:rau\s+răm|húng\s+|ngò\s+|thì\s+là|tía\s+tô|kinh\s+giới|hành\s+lá|lá\s+lốt|lá\s+dứa|lá\s+xô\s+thơm|lá\s+thơm|bạc\s+hà\s+tươi|hương\s+thảo|xạ\s+hương|húng\s+quế)\b", nm) and not re.search(r"\b(?:khô|sấy|bột|hạt|chiên|vị|hương|dầu|sốt|trà|mùi\s+lá\s+dứa)\b", nm):
        return "fresh_herb", False
    if re.search(r"\b(?:cá\s+hồi.*phi\s+lê|cá\s+hồi\s+tươi|cá\s+chẽm|cá\s+bè|queen\s+fish|cá\s+tuyết\s+tươi|tôm\s+sú\s+tươi|tôm\s+thẻ\s+tươi|mực\s+tươi|hàu\s+tươi)\b", nm):
        return "fresh_seafood", False
    if re.search(r"\b(?:thăn\s+ngoại|thăn\s+nội|thịt\s+bò|bò\s+úc\s+tươi|ba\s+rọi\s+heo|thịt\s+heo\s+tươi|sườn\s+non\s+heo|ức\s+gà\s+tươi|phi\s+lê\s+ức\s+gà|đùi\s+gà\s+tươi|cánh\s+gà\s+tươi|bò\s+wagyu\s+tươi)\b", nm) and not re.search(r"\b(?:hương|vị|snack|nướng|kho|hấp|sốt|xúc\s+xích|khô)\b", nm):
        return "fresh_meat", False
    # Pure fresh fruit
    if re.search(r"\b(?:táo|nho|lê|cam|quýt|bưởi|dâu\s+tây|dâu\s+hàn|kiwi|việt\s+quất|mâm\s+xôi|cherry|lựu|dưa\s+hấu|dưa\s+lưới|xoài|ổi|thanh\s+long|chôm\s+chôm|măng\s+cụt|nhãn|vải|sầu\s+riêng|bơ\s+(?:034|booth|cuba|ông|sáp|đắk|lâm)|mận|đào|chuối|đu\s+đủ|dứa|thơm|chà\s+là\s+tươi|sung\s+mỹ)\b", nm) and not re.search(r"\b(?:vị|hương|nước|sốt|mứt|trà|sữa|bánh|kẹo|thạch|dầu|sấy|khô|đóng\s+hộp|hũ|chai|lon|cà\s+chua|bột|chiết\s+xuất)\b", nm):
        return "fresh_fruit", False
    if re.search(r"\bnấm\s+(?:tươi|đùi\s+gà|kim\s+châm|bào\s+ngư|rơm|mỡ|hương\s+tươi|mối|đông\s+cô\s+tươi)\b", nm) and not re.search(r"\b(?:khô|sấy|ngâm|viên\s+canh|súp|soup|chiên|linh\s+chi|tuyết)\b", nm):
        return "fresh_mushroom", False
    if re.search(r"\b(?:xà\s+lách|cải\s+|bắp\s+cải|súp\s+lơ|bông\s+cải|cà\s+chua|dưa\s+leo|cà\s+rốt|khoai\s+tây|khoai\s+lang|hành\s+tây|tỏi\s+tươi|gừng\s+tươi|ớt\s+chuông|bí\s+đỏ|bí\s+xanh|bí\s+đao|mướp|bầu|đậu\s+que|đậu\s+bắp|măng\s+tây|cần\s+tây|củ\s+dền|củ\s+cải|su\s+hào|su\s+su|rau\s+muống|rau\s+dền|rau\s+mồng\s+tơi|rau\s+ngót|rau\s+bồ\s+ngót|bắp\s+mỹ|bắp\s+ngọt)\b", nm) and not re.search(r"\b(?:bột|sấy|khô|ngâm|phơi|chiên|đóng\s+hộp|hộp\s+sốt|tương|nước\s+ép|bánh|kẹo|snack|vị|hương|xay|hạt)\b", nm):
        return "fresh_vegetable", False
    return "other_packaged", True


def _extract_brand(name: str, *, is_packaged: bool) -> tuple[str, str | None]:
    if not is_packaged:
        return "unbranded", None
    for canon, pat in _BRAND_LIST:
        if pat.search(name):
            return "branded", canon
    return "unbranded", None


def _guess_unit(text: str) -> str:
    low = text.lower()
    if re.search(r"\b(?:khay|vỉ)\b", low):
        return "tray"
    if re.search(r"\b(?:thùng|hộp|lốc|ống|hp)\b", low):
        return "box"
    if re.search(r"\bchai\b", low):
        return "bottle"
    if re.search(r"\blon\b", low):
        return "can"
    if re.search(r"\b(?:hũ|lọ)\b", low):
        return "jar"
    if re.search(r"\b(?:túi|bịch|gói|bao)\b", low):
        return "pack"
    if re.search(r"\bset\b", low):
        return "set"
    if re.search(r"\b(?:trái|quả|cây|ổ|cái|thanh)\b", low) and not re.search(r"\btrái/hộp\b", low):
        return "pcs"
    return "pack"


def _parse_unit_and_content(parent_name: str, variant_title: str) -> tuple[str, str | None, str | None]:
    vt = _clean_text(variant_title)
    vt_low = vt.lower()
    # IMPORTANT: variant.title overrides parent title weight (e.g. "Portoro 5.7kg" with variant "300G"!)
    if vt_low and vt_low != "default title":
        m_v = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)", vt_low)
        if m_v:
            val_s = m_v.group(1).replace(",", ".")
            ru = m_v.group(2)
            nu = "g" if ru in ("gr", "gram", "g") else ("kg" if ru == "kg" else ("ml" if ru == "ml" else "l"))
            u = "kg" if (nu == "kg" and Decimal(val_s) == 1) or (nu == "g" and Decimal(val_s) == 1000) else "pack"
            return u, val_s, nu

    low = _clean_text(parent_name).lower()
    unit = _guess_unit(f"{low} {vt_low}")
    _UNIT_MAP = {
        "hop": "box", "hộp": "box", "box": "box", "basket": "box",
        "chai": "bottle", "cha": "bottle", "bottle": "bottle",
        "goi": "pack", "gói": "pack", "bich": "pack", "bịch": "pack", "loc": "pack", "lốc": "pack", "pack": "pack", "bag": "pack", "túi": "pack",
        "lon": "can", "can": "can",
        "hu": "jar", "hũ": "jar", "lo": "jar", "lọ": "jar", "jar": "jar",
        "khay": "tray", "vi": "tray", "vỉ": "tray", "tray": "tray",
        "roll": "pack", "cuộn": "pack",
        "pcs": "pcs", "cai": "pcs", "cái": "pcs", "qua": "pcs", "quả": "pcs", "trai": "pcs", "trái": "pcs",
        "ly": "pack", "cup": "pack",
    }
    if vt_low in _UNIT_MAP:
        unit = _UNIT_MAP[vt_low]

    sanitized = re.sub(r"\bsize\s*\d+\s*[-–~]\s*\d+\b", " ", low)
    sanitized = re.sub(
        r"(?<!\d)(?<!\d-)(\d+(?:[.,]\d+)?)\s*(?:kg|gr|gram|g|lít|l|ml)?\s*[-–~]\s*(\d+(?:[.,]\d+)?)\s*(?:kg|gr|gram|g|lít|l|ml)(?:/[a-zà-ỹ]+)?\b",
        lambda m: " " if not re.search(r"\s+[-–~]\s+", m.group(0)) else m.group(0),
        sanitized,
    )
    m_mul = re.search(r"(?<!\d)(\d{1,2})\s*[xX×*]\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)(?!\d|[.,]\d)", sanitized)
    if m_mul and Decimal(m_mul.group(1)) <= 6:
        cnt, val, ru = Decimal(m_mul.group(1)), Decimal(m_mul.group(2).replace(",", ".")), m_mul.group(3)
        nu = "g" if ru in ("gr", "gram", "g") else ("kg" if ru == "kg" else ("ml" if ru == "ml" else "l"))
        s = format((cnt * val).normalize(), "f")
        return unit, (s.rstrip("0").rstrip(".") if "." in s else s), nu

    m_rmul = re.search(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)\s*[xX×*]\s*(\d{1,2})(?!\d)", sanitized)
    if m_rmul:
        val, ru, cnt = Decimal(m_rmul.group(1).replace(",", ".")), m_rmul.group(2), Decimal(m_rmul.group(3))
        nu = "g" if ru in ("gr", "gram", "g") else ("kg" if ru == "kg" else ("ml" if ru == "ml" else "l"))
        if cnt <= 6 or (cnt <= 10 and val <= 20 and nu in ("g", "ml")):
            s = format((val * cnt).normalize(), "f")
            return unit, (s.rstrip("0").rstrip(".") if "." in s else s), nu
        s = format(val.normalize(), "f")
        return unit, (s.rstrip("0").rstrip(".") if "." in s else s), nu

    m_vol = re.search(r"(?<!loại\s)(?<!size\s)(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)(?:rtc|rte)?(?!\w)", sanitized)
    if m_vol:
        val_s = m_vol.group(1).replace(",", ".")
        ru = m_vol.group(2)
        nu = "g" if ru in ("gr", "gram", "g") else ("kg" if ru == "kg" else ("ml" if ru == "ml" else "l"))
        return unit, val_s, nu
    return unit, None, None


class NamAnMarketAdapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records from https://namanmarket.com (HCM)."""

    source_platform = "namanmarket"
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
        url = f"https://namanmarket.com/products/{handle}" if handle else f"https://namanmarket.com/?p={pid}"

        category_code, is_packaged = _classify_category(parent_name)
        brand_status, brand = _extract_brand(parent_name, is_packaged=is_packaged)
        origin_country = _COUNTRY_MAP.get(vendor.lower())
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        variants = raw_record.get("variants") or [{"id": pid, "title": "Default Title", "price": 0}]

        out: list[dict[str, Any]] = []
        for v in variants:
            vid = str(v["id"])
            vt = _clean_text(v.get("title"))
            vname = (
                f"{parent_name} - {vt}"
                if vt and vt.lower() not in ("default title", "hop", "hộp", "chai", "goi", "gói", "lon", "hu", "hũ", "lo", "lọ", "khay")
                and vt.lower() not in parent_name.lower()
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
                    "supplier": NAMANMARKET_SUPPLIER,
                    "distributor": NAMANMARKET_SUPPLIER,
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
                        "platform": "namanmarket_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"NAM-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://namanmarket.com/collections/all/products.json",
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
