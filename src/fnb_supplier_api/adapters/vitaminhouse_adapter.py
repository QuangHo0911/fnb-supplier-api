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

# Verified live on https://www.vitaminhouse.vn/ (Checker 3 Browser, host-verified):
# - CÔNG TY TNHH THƯƠNG MẠI-DỊCH VỤ VTMH (address: 561-563 Cách Mạng Tháng 8, Phường 15, Quận 10, TP. Hồ Chí Minh)
# - Primary hotline: +84961356668 | Secondary: +84933081589, +84961864789, +84978813568, +84931247666
# - VAT: "- Giá trên website và phần mềm đã bao gồm VAT." (/pages/chinh-sach-thanh-toan) & "Đã bao gồm thuế" -> True.
VITAMINHOUSE_SUPPLIER: dict[str, Any] = {
    "name": "Vitamin House (CÔNG TY TNHH TM-DV VTMH)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "561-563 Cách Mạng Tháng 8, Phường 15, Quận 10, TP. Hồ Chí Minh",
    "phone": "+84961356668",
    "secondary_phones": ["+84933081589", "+84961864789", "+84978813568", "+84931247666"],
    "website_url": "https://vitaminhouse.vn",
    "source_platform": "vitaminhouse",
    "source_supplier_id": "vitaminhouse-hcm",
}

_NON_FNB_PT_RE = re.compile(
    r"\b(?:phụ\s+kiện\s+gói\s+quà|lan\s+hồ\s+điệp|sữa\s+tắm|tẩy\s+rửa|răng\s+miệng|tpcn|"
    r"dầu\s+gội|dầu\s+xả|nước\s+hoa|mỹ\s+phẩm|chăm\s+sóc\s+da|chăm\s+sóc\s+tóc|chăm\s+sóc\s+cơ\s+thể|"
    r"dưỡng\s+da|dưỡng\s+tóc|dưỡng\s+thể|kem\s+chống\s+nắng|son\s+môi|sữa\s+rửa\s+mặt|nước\s+tẩy\s+trang|"
    r"lăn\s+khử\s+mùi|xịt\s+khử\s+mùi|nước\s+giặt|nước\s+xả|nước\s+rửa\s+chén|lau\s+sàn|băng\s+vệ\s+sinh|"
    r"khăn\s+giấy|khăn\s+ướt|giấy\s+vệ\s+sinh|tã\s+|bỉm|bình\s+sữa|bàn\s+chải|kem\s+đánh\s+răng|"
    r"viên\s+uống|thực\s+phẩm\s+chức\s+năng|serum|toner|mặt\s+nạ\s+giấy|dung\s+dịch\s+vệ\s+sinh|"
    r"thai\s+kỳ|collagen|trí\s+não|xương\s+khớp|vitamin|"
    r"dầu\s+trị\s+rạn|dưỡng\s+môi|kem\s+đa\s+năng|rửa\s+tay|nước\s+tẩy|giấy\s+lau\s+kính|gia\s+dụng|"
    r"nội\s+tiết\s+tố|đề\s+kháng|giảm\s+cân|^tóc$|^giấy$|"
    r"đồ\s+dùng\s+mẹ|bình\s+giữ\s+nhiệt|chậu\s+hoa|hoa\s+tươi|hoa\s+sáp|rửa\s+chén|ddvs|bvs|giấy\s+giặt|nước\s+thơm|túi\s+thơm|giặt\s+đồ|giặt\s+xả|viên\s+giặt)\b",
    re.I,
)

_NON_FNB_TITLE_RE = re.compile(
    r"\b(?:bàn\s+chải|kem\s+đánh\s+răng|nước\s+súc\s+miệng|dầu\s+gội|dầu\s+xả|sữa\s+tắm|sữa\s+rửa\s+mặt|"
    r"nước\s+tẩy\s+trang|bông\s+tẩy\s+trang|khăn\s+tẩy\s+trang|kem\s+chống\s+nắng|kem\s+dưỡng\s+da|lăn\s+khử\s+mùi|xịt\s+khử\s+mùi|"
    r"nước\s+giặt|viên\s+giặt|bột\s+giặt|nước\s+xả\s+vải|nước\s+rửa\s+chén|nước\s+rửa\s+tay|lau\s+sàn|"
    r"viên\s+treo\s+bồn\s+cầu|lưỡi\s+dao\s+cạo|dao\s+cạo|bọt\s+cạo|gillette|bao\s+cao\s+su|durex|lan\s+hồ\s+điệp|túi\s+giấy\s+trống|hộp\s+quà\s+rỗng|"
    r"thiệp\s+chúc|ruy\s+băng|giấy\s+gói\s+quà|nến\s+thơm|mặt\s+nạ\s+dưỡng\s+da|nước\s+rửa\s+bát|ddvs|băng\s+vệ\s+sinh|laurier|"
    r"túi\s+thơm|nước\s+thơm\s+phòng|thơm\s+xe|febreze|giấy\s+tẩy\s+trắng|tuýp\s+giặt|viên\s+vệ\s+sinh\s+lồng\s+giặt|viên\s+xả|xà\s+phòng|denkmit|"
    r"ziploc|túi\s+trữ|túi\s+bạc\s+giữ\s+nhiệt|túi\s+thiếu\s+nhi\s+1|đồ\s+chơi\s+xe|cocomelon|"
    r"eccomorning|irish\s+spring|tsubaki|pantene|aveeno|penaten|hatomugi|balea|for\s+back|ultra\s+downy|downy|"
    r"chỉ\s+nha\s+khoa|plackers|khăn\s+lau\s+răng|pigeon|arau|khẩu\s+trang|rửa\s+bình|neilmed|rửa\s+mũi|"
    r"thuốc\s+nhỏ\s+mắt|rohto|sante\s+pc|salonpas|tiger\s+balm|antiphlamine|dầu\s+gió|eagle\s+brand|xịt\s+họng|lens\s+wipes|"
    r"dầu\s+cá|fish\s+oil|omega[\s-]*3|glucosamine|melatonin|ginkgo\s+biloba|spirulina|chlorella|viên\s+tảo|optibac|gh\s+creation|vitafusion|multivites|natrol|doppelherz\s+collagen|shiseido\s+collagen|viên\s+uống|dhc|"
    r"bio\s+oil|vaseline|mọc\s+tóc|papaw|simple\s+pleasures|hand\s+sanitizer|purell|clorox|giấy\s+lau\s+kính|nepia|giấy\s+bạc|màng\s+bọc|đá\s+gel|hộp\s+trụ\s+có\s+nắp|"
    r"daily\s+multi|healthy\s+care\s+vitamin|a-z\s+depot|a-z\s+fizz|goli\s+|multivitamin|vitaflor|vapo\s*cool|lotion\s+bbw|tre\s+cuộn\s+kimbap)\b",
    re.I,
)

_SKIP_VENDORS: frozenset[str] = frozenset(
    {
        "vitamin house", "khác", "other", "none", "n/a", "na", "no brand",
        "việt nam", "hàn quốc", "nhật bản", "nhật", "mỹ", "úc", "đức", "pháp", "ý",
        "nội địa trung", "thái lan", "thailand", "đài loan", "malaysia", "singapore",
        "trung quốc", "indonesia", "tây ban nha", "new zealand", "nhập khẩu",
        "denkmit", "sc johnson mỹ", "hạt dẻ nhật on 365 được", "macadamias australia",
        "valde france", "eccomorning", "peru", "kẹo cứng",
    }
)

_VENDOR_CANON: dict[str, str] = {
    "meiji": "Meiji", "lotte": "Lotte", "bourbon": "Bourbon", "choya": "Choya",
    "kirkland": "Kirkland Signature", "haribo": "Haribo", "hershey": "Hershey's",
    "beryl's": "Beryl's", "glico": "Glico", "walkers": "Walkers", "pororo": "Pororo",
    "loacker": "Loacker", "m&m": "M&M", "nestle": "Nestlé", "nestlé": "Nestlé",
    "play more": "Playmore", "playmore": "Playmore",
    "doppelherz": "Doppelherz", "cavendish & harvey": "Cavendish & Harvey",
    "kidsmania": "Kidsmania", "a-taste": "A-Taste", "pamiriter": "Pamiriter",
    "meixin hongkong": "Meixin", "dj&a": "DJ&A", "uha": "UHA",
    "acecook": "ACECOOK", "vfood": "Vfood", "eufood": "EUFood", "dh foods": "Dh Foods",
    "heinz": "Heinz", "henaff": "Henaff", "cocoxim": "COCOXIM", "ông thọ": "ÔNG THỌ",
    "dannygreen": "DANNYGREEN", "bakalland": "Bakalland", "biên hòa": "Biên Hòa",
    "eco sweets": "ECO SWEETS", "gam's": "Gam's", "green foods": "GREEN FOODS",
    "o'smile": "O'Smile", "probios": "Probios", "kim bôi": "Kim Bôi",
    "stahaus": "STAHAUS", "tuborg": "TUBORG", "japfa": "JAPFA",
    "th true": "TH True Milk", "th true water": "TH True Water", "tea+": "Tea Plus",
    "hung thinh": "Hung Thinh", "c'lavie": "C'LaVie",
    "bento": "Bento",
    "nisshin": "Nisshin",
    "nokchawon": "Nokchawon",
    "pate royal": "Pate Royal",
    "royal family": "Royal Family",
    "sunraysia": "Sunraysia",
    "la mère poulard": "La Mere Poulard",
    "la mere poulard": "La Mere Poulard",
    '123 farm': '123 Farm',
    '137 degrees': '137 Degrees',
    '7up': '7Up',
    'aik cheong': 'Aik Cheong',
    'ajinomoto': 'Ajinomoto',
    'alnatura': 'Alnatura',
    'alpenliebe': 'Alpenliebe',
    'anchor': 'Anchor',
    'andes': 'Andes',
    'anthon berg': 'Anthon Berg',
    'arm & hammer': 'Arm & Hammer',
    'asahi': 'Asahi',
    'bahlsen': 'Bahlsen',
    'baileys': 'Baileys',
    'barilla': 'Barilla',
    'bebedang': 'Bebedang',
    'bertolli': 'Bertolli',
    "beryl's": "Beryl's",
    'beryl’s': "Beryl's",
    'binggrae': 'Binggrae',
    'bio': 'Bio',
    'black forest': 'Black Forest',
    'blue diamond': 'Blue Diamond',
    'botter': 'Botter',
    'bounce': 'Bounce',
    'bragg': 'Bragg',
    'bristol': 'Bristol',
    'bundaberg': 'Bundaberg',
    'calbee': 'Calbee',
    'casa rinaldi': 'Casa Rinaldi',
    'chacheer': 'Chacheer',
    'cheetos': 'Cheetos',
    'cholocwon': 'Cholocwon',
    'chupa chups': 'Chupa Chups',
    'clorox': 'Clorox',
    'coca - cola': 'Coca-Cola',
    'coca cola': 'Coca-Cola',
    'coren': 'Coren',
    'cremo': 'Cremo',
    'crown': 'Crown',
    'daesang': 'Daesang',
    'damtuh': 'Damtuh',
    'davidoff': 'Davidoff',
    'devondale': 'Devondale',
    'dole': 'Dole',
    'downy': 'Downy',
    'ecomil': 'Ecomil',
    'emborg': 'Emborg',
    'ener bio': 'Ener Bio',
    'english tea shop': 'English Tea Shop',
    'equal': 'Equal',
    'fanta': 'Fanta',
    'farmers union': 'Farmers Union',
    'febreze': 'Febreze',
    'ferrero': 'Ferrero',
    'fujiya': 'Fujiya',
    'funmore': 'Funmore',
    'furuta': 'Furuta',
    'futaba': 'Futaba',
    'g-kitchen': 'G Kitchen',
    'galilee': 'Galilee',
    'general mills': 'General Mills',
    'gerber': 'Gerber',
    'godbawee': 'Godbawee',
    'golden health': 'Golden Health',
    "grand'or": "Grand'Or",
    'haagen-dazs': 'Haagen-Dazs',
    'haidilao': 'Haidilao',
    'halls': 'Halls',
    'hanami': 'Hanami',
    'harrys': 'Harrys',
    'harvest box': 'Harvest Box',
    'hikari': 'Hikari',
    'horizon': 'Horizon',
    'hubba bubba': 'Hubba Bubba',
    'impact mints': 'Impact Mints',
    "jacob's creek": "Jacob's Creek",
    'jif': 'Jif',
    'jornguan': 'Jornguan',
    'kalfany': 'Kalfany',
    'kanro': 'Kanro',
    'kikkoman': 'Kikkoman',
    'kinder': 'Kinder',
    'kinh đô': 'Kinh Đô',
    'kirin': 'Kirin',
    'knorr': 'Knorr',
    'kraft': 'Kraft',
    'kyoho': 'Kyoho',
    'la suissa': 'La Suissa',
    'la vache qui rit': 'La Vache Qui Rit',
    'lacasa': 'Lacasa',
    'lakewood': 'LAKEWOOD',
    'lambertz': 'Lambertz',
    'latino bella': 'Latino Bella',
    'lavelee': 'Lavelee',
    "lay's": "Lay's",
    'leibniz': 'Leibniz',
    'lindt': 'Lindt',
    'lipton': 'Lipton',
    'lotus': 'Lotus',
    'made good': 'Made Good',
    'maggi': 'Maggi',
    'maille': 'Maille',
    'mancura': 'Mancura',
    'mars': 'Mars',
    'massel': 'Massel',
    'mccormick': 'McCormick',
    "member's mark": "Member's Mark",
    'mentos': 'Mentos',
    'menz & gasser': 'Menz&Gasser',
    'merci': 'Merci',
    'misura': 'Misura',
    'miwon': 'Miwon',
    'mizkan': 'Mizkan',
    'moegino': 'Moegino',
    'moet & chandon': 'Moët & Chandon',
    'mogu mogu': 'Mogu Mogu',
    'morinaga': 'Morinaga',
    'murviedro': 'Murviedro',
    'mydibel': 'Mydibel',
    'nescafe': 'Nescafe',
    'new zealand': 'New Zealand',
    'nongshim': 'Nongshim',
    'nongwoo': 'Nongwoo',
    'nut walker': 'Nut Walker',
    'nutella': 'Nutella',
    'nuts talk': 'Nuts Talk',
    'o my pop': 'O My Pop',
    'ocean spray': 'Ocean Spray',
    'oreo': 'Oreo',
    'orihiro': 'Orihiro',
    'orion': 'Orion',
    'pepperidge farm': 'Pepperidge Farm',
    'perrier': 'Perrier',
    'phúc long': 'Phúc Long',
    'pigeon': 'Pigeon',
    'pocky': 'Pocky',
    'pringles': 'Pringles',
    'quaker': 'Quaker',
    'raffaello': 'Raffaello',
    "reese's": "Reese's",
    'relkon': 'Relkon',
    'ricola': 'Ricola',
    'riesen': 'Riesen',
    'riso scotti': 'Riso Scotti',
    'ritter sport': 'Ritter Sport',
    'rougie': 'Rougie',
    'royal': 'Royal',
    'samsung': 'Samsung',
    'samyang': 'Samyang',
    'san remo': 'San Remo',
    'sanritsu': 'Sanritsu',
    'sanwan': 'Sanwan',
    'serena': 'Serena',
    'skittles': 'Skittles',
    'snak yard': 'Snak Yard',
    'snickers': 'Snickers',
    'spam': 'Spam',
    'sperlari': 'Sperlari',
    'st michel': 'St Michel',
    'st.michel': 'St Michel',
    'storck': 'Storck',
    'striking': 'Striking',
    'sun maid': 'Sun-Maid',
    'sunity': 'Sunity',
    'sunkist': 'Sunkist',
    'tabasco': 'Tabasco',
    'tang': 'Tang',
    'tarami': 'Tarami',
    'taste-t': 'Taste-T',
    'tchibo': 'Tchibo',
    'trident': 'Trident',
    'trolli': 'Trolli',
    'tulip': 'Tulip',
    'twix': 'Twix',
    'valde france': 'Valde France',
    'vobro': 'Vobro',
    'want want': 'Want Want',
    'wellheim': 'Wellheim',
    "werther's": "Werther's",
    'woolworths': 'Woolworths',
    'woongjin': 'Woongjin',
    'yamamori': 'Yamamori',
    'yeou bin': 'Yeou Bin',
    'youki': 'Youki',
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("việt nam", "vietnam", "viet nam", "đà lạt", "lâm đồng", "bến tre", "miền tây")),
    ("JP", ("nhật bản", "nhật", "japan")),
    ("KR", ("hàn quốc", "hq", "korea")),
    ("CN", ("nội địa trung", "trung quốc", "china")),
    ("TW", ("đài loan", "taiwan")),
    ("HK", ("hồng kông", "hong kong", "hongkong")),
    ("US", ("mỹ", "hoa kỳ", "usa")),
    ("AU", ("úc", "australia")),
    ("NZ", ("new zealand", "newzealand")),
    ("TH", ("thái lan", "thailand")),
    ("MY", ("malaysia",)),
    ("SG", ("singapore",)),
    ("ID", ("indonesia",)),
    ("FR", ("pháp", "france")),
    ("IT", ("ý", "italy")),
    ("DE", ("đức", "germany")),
    ("ES", ("tây ban nha", "spain")),
    ("NL", ("hà lan", "netherlands")),
    ("BE", ("bỉ", "belgium")),
    ("CH", ("thụy sĩ", "switzerland")),
    ("GB", ("anh", "uk", "scotland")),
    ("CA", ("canada",)),
    ("CL", ("chile", "chi lê")),
    ("PE", ("peru",)),
    ("ZA", ("nam phi",)),
    ("IN", ("ấn độ", "india")),
    ("PT", ("bồ đào nha",)),
    ("TR", ("thổ nhĩ kỳ", "turkey")),
)

_FALSE_ORIGIN_PHRASES = (
    "nội địa trung", "đậu hà lan", "hà lan", "bắp mỹ", "giống mỹ", "giống úc", "giống pháp",
    "giống đài loan", "giống thái lan", "giống nhật", "mỹ nhân", "mỳ ý", "mì ý",
    "ổi đài loan", "xà lách mỹ", "kiểu hàn", "kiểu nhật", "kiểu thái", "kiểu pháp", "kiểu ý",
    "vị thái", "vị hàn", "vị nhật", "vị đài loan", "sôcôla hà lan", "nước hoa pháp",
    "meixin hongkong",
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_vitaminhouse_non_fnb(name: str, product_type: str) -> bool:
    pt = _clean_text(product_type)
    if pt and _NON_FNB_PT_RE.search(pt):
        return True
    if _NON_FNB_TITLE_RE.search(name):
        return True
    return False


def _extract_brand_and_origin(name: str, vendor: str, body_html: str | None, *, is_packaged: bool, is_basket: bool) -> tuple[str, str | None, str | None]:
    # Extract origin: prefer explicit unambiguous title country over body_html (fixes 7 Blue Diamond Thailand SKUs)
    origin: str | None = None
    if not is_basket:
        raw_low = _clean_text(name).lower()
        if "nội địa trung" in raw_low:
            origin = "CN"
        else:
            cleaned = raw_low
            for p in _FALSE_ORIGIN_PHRASES:
                cleaned = cleaned.replace(p, " ")
            hits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", cleaned) for k in kws if k != "hq")}
            if re.search(r"(?<!\w)hq(?!\w)", cleaned):
                hits.add("KR")
            if len(hits) == 1:
                origin = next(iter(hits))
        if origin is None and body_html:
            body = _clean_text(body_html)
            m = re.search(r"xuất\s*xứ\s*[:：]\s*([^|;\n,.]{2,40})", body, re.I)
            if m:
                val = m.group(1).lower()
                if "nội địa trung" in val:
                    origin = "CN"
                else:
                    bhits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", val) for k in kws)}
                    if len(bhits) == 1:
                        origin = next(iter(bhits))

    if is_basket or not is_packaged:
        return "unbranded", None, origin

    v = _clean_text(vendor)
    if v and v.lower() not in _SKIP_VENDORS:
        return "branded", _VENDOR_CANON.get(v.lower(), v), origin

    if body_html:
        body = _clean_text(body_html)
        m = re.search(r"thương\s*hiệu\s*[:：]\s*([^|;\n,]{2,45})", body, re.I)
        if m:
            cand = re.sub(r"\([^)]*\)", " ", m.group(1))
            cand = re.split(r"\s+(?:xuất\s*xứ|sản\s+xuất|nơi\s+sản|địa\s+điểm|loại\s+rượu|nguồn\s+gốc|khối\s+lượng|trọng\s+lượng|thành\s+phần|hạn\s+sử\s+dụng|bảo\s+quản|quy\s+cách)\b", cand, flags=re.I)[0]
            cand = re.sub(r"[:：.\s]+$", "", re.sub(r"\s+", " ", cand)).strip()
            cl = cand.lower()
            if len(cand) >= 2 and len(cand) <= 30 and cl not in _SKIP_VENDORS and not cl.startswith(("vitamin house", "nguồn gốc", "ncc ", "sản phẩm được")):
                return "branded", _VENDOR_CANON.get(cl, cand), origin
    return "unbranded", None, origin


def _classify_category(name: str, product_type: str) -> tuple[str, bool, bool]:
    pt = _clean_text(product_type).lower()
    nm = _clean_text(name).lower()
    is_basket = any(k in pt for k in ("quà tết", "quà trái cây", "hộp rượu", "quà cho cô ấy")) or nm.startswith(("hộp quà", "giỏ quà", "set quà", "set rượu"))

    if is_basket:
        if ("quà trái cây" in pt or "trái cây" in nm) and not any(k in nm for k in (
            "rượu", "vang", "sake", "yến", "sâm", "hoa ", "bánh", "kẹo", "trà", "socola",
            "mật ong", "sữa", "nước trái cây", "táo đỏ",
        )):
            return "fresh_fruit", False, True
        return "other_packaged", True, True

    if pt in ("táo", "lê", "nho", "cam", "quýt", "cherry", "kiwi", "dâu", "việt quất", "trái cây tươi"):
        return "fresh_fruit", False, False
    if any(k in pt for k in ("rượu", "vang", "bia", "sake")):
        return "alcohol_spirits", True, False
    if pt in ("nước trái cây", "soda", "nước ngọt", "nước giải khát", "nước khoáng"):
        return "beverage_rtd", True, False
    if pt in ("cafe hòa tan", "trà lá & túi lọc", "trà", "cà phê"):
        return "coffee_tea", True, False
    if pt in ("sữa nước", "sữa hạt", "sữa chua", "sữa tươi"):
        return "milk_cream", True, False
    if pt in ("dầu ăn",):
        return "cooking_oil", True, False
    if pt in ("gia vị nêm", "gia vị", "sốt & mứt"):
        return "sauce_condiment", True, False
    if pt in ("mì & nui",):
        return "noodle_pasta", True, False
    if pt in ("trái cây sấy", "hạt sấy", "hạt tẩm vị"):
        return "dried_legume_nut", True, False
    if pt in ("mật ong",):
        return "sugar_sweetener", True, False
    if pt in ("đùi heo muối",):
        return "processed_meat", True, False
    if pt in ("bánh mì",):
        return "bread_bakery", True, False
    if pt in ("đồ hộp",):
        return "canned_veg_fruit" if any(k in nm for k in ("dưa", "cà chua", "nấm", "đậu", "đào", "vải", "ngô", "bắp")) else "other_packaged", True, False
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
    if re.search(r"\bset\b", low):
        return "set"
    if re.search(r"\b(?:trái|quả|cây|ổ|cái|bộ|thanh)\b", low):
        return "pcs"
    return "pack"


def _parse_unit_and_content(parent_name: str, variant_title: str) -> tuple[str, str | None, str | None]:
    vt = _clean_text(variant_title)
    text = f"{_clean_text(parent_name)} {vt}" if vt and vt.lower() != "default title" else _clean_text(parent_name)
    low = text.lower()
    unit = _guess_unit(low)

    # Multiply case/multipacks on vitaminhouse.vn (verified case-priced: 10x43g=279k, 24x500ml=1656k, 15.5g*48=325k, 200ml*24=372k)
    m_mul1 = re.search(r"(?<!\d)(\d{1,3})\s*[xX×*]\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)(?!\d|[.,]\d)", low)
    m_mul2 = re.search(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)\s*[xX×*]\s*(\d{1,3})(?!\d|[.,]\d)", low)
    if m_mul1:
        cnt, val, ru = Decimal(m_mul1.group(1)), Decimal(m_mul1.group(2).replace(",", ".")), m_mul1.group(3)
        nu = "g" if ru in ("gr", "gram", "g") else ("kg" if ru == "kg" else ("ml" if ru == "ml" else "l"))
        total = cnt * val
        s = format(total.normalize(), "f")
        return ("box" if "thùng" in low or "hộp" in low else unit), (s.rstrip("0").rstrip(".") if "." in s else s), nu
    if m_mul2:
        val, ru, cnt = Decimal(m_mul2.group(1).replace(",", ".")), m_mul2.group(2), Decimal(m_mul2.group(3))
        nu = "g" if ru in ("gr", "gram", "g") else ("kg" if ru == "kg" else ("ml" if ru == "ml" else "l"))
        total = cnt * val
        s = format(total.normalize(), "f")
        return ("box" if "thùng" in low or "hộp" in low else unit), (s.rstrip("0").rstrip(".") if "." in s else s), nu

    m_case = re.search(r"\bthùng\s+(\d{1,3})\s+(?:lon|chai|hộp|gói)\b", low)
    sanitized = re.sub(
        r"(?<!\d)(?<!\d-)(\d+(?:[.,]\d+)?)\s*(?:kg|gr|gram|g|lít|l|ml)?\s*[-–~]\s*(\d+(?:[.,]\d+)?)\s*(?:kg|gr|gram|g|lít|l|ml)(?:/[a-zà-ỹ]+)?\b",
        lambda m: " " if not re.search(r"\s+[-–~]\s+", m.group(0)) else m.group(0),
        low,
    )
    m_vol = re.search(r"(?<!loại\s)(?<!size\s)(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)(?!\w)", sanitized)
    if m_vol:
        val_d = Decimal(m_vol.group(1).replace(",", "."))
        ru = m_vol.group(2)
        nu = "g" if ru in ("gr", "gram", "g") else ("kg" if ru == "kg" else ("ml" if ru == "ml" else "l"))
        if m_case:
            total = Decimal(m_case.group(1)) * val_d
            s = format(total.normalize(), "f")
            return "box", (s.rstrip("0").rstrip(".") if "." in s else s), nu
        return unit, m_vol.group(1).replace(",", "."), nu
    return unit, None, None


class VitaminHouseAdapter(BaseSourceAdapter):
    """Normalize Shopify/Haravan JSON records from https://vitaminhouse.vn (HCM, VAT included=True)."""

    source_platform = "vitaminhouse"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = True

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("title") or raw_record.get("name"))
        ptype = _clean_text(raw_record.get("product_type"))
        vendor = _clean_text(raw_record.get("vendor"))
        body_html = raw_record.get("body_html")
        handle = str(raw_record.get("handle") or "").strip("/")
        url = f"https://vitaminhouse.vn/products/{handle}" if handle else f"https://vitaminhouse.vn/?p={pid}"

        category_code, is_packaged, is_basket = _classify_category(parent_name, ptype)
        brand_status, brand, origin_country = _extract_brand_and_origin(
            parent_name, vendor, body_html, is_packaged=is_packaged, is_basket=is_basket
        )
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
                    "supplier": VITAMINHOUSE_SUPPLIER,
                    "distributor": VITAMINHOUSE_SUPPLIER,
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
                        "platform": "vitaminhouse_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"VMH-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://vitaminhouse.vn/collections/all/products.json",
                        "price_includes_vat": True,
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
