from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter, is_empty_container_or_machine, resolve_frozen_protein_category, resolve_manufacturing_origin_iso2

# Verified from https://lsplace.com.vn/pages/lien-he (MST 0105891057 NOT stored in phone).
LSPLACE_SUPPLIER: dict[str, Any] = {
    "name": "Công ty TNHH L's Place (L's Place Foodmart)",
    "supplier_role": "retailer",
    "city_code": "HAN",
    "address": "Số 195 Nghi Tàm, phường Tây Hồ, Hà Nội",
    "phone": "+84977420777",
    "secondary_phones": [
        "+842437172144", "+842432038065", "+842437199911", "+842438220047",
        "+842437100445", "+842437582654", "+842437588425", "+842437878028",
    ],
    "website_url": "https://lsplace.com.vn",
    "source_platform": "lsplace",
    "source_supplier_id": "lsplace-hn",
}

_NON_FNB_PRODUCT_TYPES = frozenset({
    "bao cao su & gel bôi trơn", "bàn chải đánh răng", "bông & đồ tẩy trang", "băng vệ sinh",
    "chăm sóc sức khỏe khác", "chăm sóc xe hơi", "chỉ nha khoa", "dao cạo & kem cạo râu",
    "dung dịch vệ sinh", "dầu gội & dầu xả", "dụng cụ tắm", "gel vuốt tóc",
    "kem chống nắng & tắm nắng", "kem dưỡng da", "kem dưỡng tay & chân", "kem tẩy lông",
    "kem đánh răng", "khăn mặt & khăn tắm", "khăn ướt", "khăn ướt diệt khuẩn",
    "miếng ngậm thơm miệng", "muối tắm thư giãn", "mặt nạ dưỡng da", "nhuộm & dưỡng tóc",
    "nến các loại", "nước rửa tay", "nước rửa tay khô", "nước súc miệng",
    "phụ kiện cho tóc", "pin", "set quà đồ gia dụng", "son dưỡng ẩm", "sữa dưỡng thể",
    "sữa rửa mặt & tẩy da chết", "thơm phòng & tinh dầu", "thức ăn chó", "thức ăn mèo",
    "thực phẩm hỗ trợ sức khỏe", "túi lưới giặt", "túi và hộp quà l's place", "voucher",
    "xà phòng & sữa tắm", "xịt & lăn khử mùi", "xịt khoáng", "đồ dùng thú cưng",
})

# Peer-DB canonical brand spellings (avoid BRAND_SLUG_CONFLICT across 23 active DBs) + well-known spirits/Euro brands in "Khác".
_BRAND_CANONICAL: dict[str, str] = {
    "biên hoà": "Biên Hòa",
    "nestle": "Nestlé",
    "eufood": "EUFood",
    "president": "Président",
    "acecook": "ACECOOK",
    "chin-su": "Chinsu",
    "itoen": "Ito En",
    "4ps": "4P's",
    "dr. oetker": "Dr.Oetker",
}

_SKU_BRAND_OVERRIDES: dict[str, str | None] = {
    "00138506-V1081124500": "Avonmore",
    "00143507-V1081004665": "Lotte",
    "00316881-V1169421811": "Edeka",
    "00316368-V1166769635": "Glucksblatt",
    "00105602-V1163464154": "Hosen",
    "00313849-V1162610328": "Dr.Beckmann",
    "00151486-V1120876358": "Tini",
    "00149389-V1113438480": "Tini",
    "00102499-V1081006454": None,
    "00318032-V1175874885": None,  # SP-01 retailer label "L's Place"
}

_NON_FNB_TEXT_RE = re.compile(
    r"(?:dầu\s+gội|sữa\s+rửa\s+mặt|kem\s+đánh\s+răng|bàn\s+chải\s+đánh\s+răng|băng\s+vệ\s+sinh|"
    r"xịt\s+muỗi|diệt\s+muỗi|đuổi\s+muỗi|đốt\s+muỗi|côn\s+trùng|vợt\s+điện|bẫy\s+gián|băng\s+phiến|long\s+não|hộp\s+hút\s+ẩm|hút\s+ẩm|"
    r"jumbo\s+vape|\braid\b|gel\s+bôi\s+làm\s+mát|kh[óo][áa]\s+xe\s+đạp|cây\s+lăn\s+bụi|lõi\s+lăn\s+bụi|lõi\s+thay\s+thế\s+lăn\s+bụi|"
    r"túi\s+đựng\s+mỹ\s+phẩm|máy\s+sấy\s+tóc|kẹp\s+(?:phơi\s+)?quần\s+áo|móc\s+(?:treo|dán|phơi\s+giày)|"
    r"đồ\s+chơi|bóng\s+bay|tô\s+tượng|gấu\s+bông|mô\s+hình\s+(?:trưng\s+bày|gà\s+con)|bộ\s+mô\s+hình\s+trứng|"
    r"bộ\s+(?:tô\s+)?màu\s+quả\s+trứng|bộ\s+dụng\s+cụ\s+trang\s+trí\s+trứng|decorative\s+kit|"
    r"đế\s+nến|thỏ\s+sứ|trứng\s+nhựa|"
    r"khăn\s+giấy\s+thỏ|bộ\s+vẽ|happy\s+easter|easter\s+chick|decorative\s+chick|bàn\s+chải\s+nhà\s+tắm|cọ\s+nhà\s+tắm)",
    re.I,
)

_KNOWN_KHAC_TITLE_BRANDS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^macallan\b", re.I), "Macallan"),
    (re.compile(r"^evan\s+williams\b", re.I), "Evan Williams"),
    (re.compile(r"^the\s+dalmore\b", re.I), "The Dalmore"),
    (re.compile(r"^tamnavulin\b", re.I), "Tamnavulin"),
    (re.compile(r"^jura\b", re.I), "Jura"),
    (re.compile(r"^the\s+choya\b", re.I), "The Choya"),
    (re.compile(r"^hennessy\b", re.I), "Hennessy"),
    (re.compile(r"^johnnie\s+walker\b", re.I), "Johnnie Walker"),
    (re.compile(r"^chivas\b", re.I), "Chivas Regal"),
    (re.compile(r"^glenlivet\b|^the\s+glenlivet\b", re.I), "The Glenlivet"),
    (re.compile(r"^glenfiddich\b", re.I), "Glenfiddich"),
    (re.compile(r"^jack\s+daniel'?s\b", re.I), "Jack Daniel's"),
    (re.compile(r"^jim\s+beam\b", re.I), "Jim Beam"),
    (re.compile(r"^jameson\b", re.I), "Jameson"),
    (re.compile(r"^absolut\b", re.I), "Absolut"),
    (re.compile(r"^jose\s+cuervo\b", re.I), "Jose Cuervo"),
    (re.compile(r"^patron\b|^patrón\b", re.I), "Patrón"),
    (re.compile(r"^bacardi\b", re.I), "Bacardí"),
    (re.compile(r"^bombay\s+sapphire\b", re.I), "Bombay Sapphire"),
    (re.compile(r"^tanqueray\b", re.I), "Tanqueray"),
    (re.compile(r"^gordon'?s\b", re.I), "Gordon's"),
    (re.compile(r"^aztec\s+organics\b", re.I), "Aztec Organics"),
    (re.compile(r"^campagna\b", re.I), "Campagna"),
    (re.compile(r"^barilla\b", re.I), "Barilla"),
    (re.compile(r"^de\s+cecco\b", re.I), "De Cecco"),
    (re.compile(r"^tarlton\b", re.I), "Tarlton"),
    (re.compile(r"^solevita\b", re.I), "Solevita"),
    (re.compile(r"^tominaga\b", re.I), "Tominaga"),
    # Protein / seafood brands appearing under vendor="Khác" (prevents HG-CAT-01 bulk leak)
    (re.compile(r"^cp\b", re.I), "CP"),
    (re.compile(r"^carolina\b", re.I), "Carolina"),
    (re.compile(r"^cetus\s+food\b", re.I), "Cetus Food"),
    (re.compile(r"^coastal\s+lamb\b", re.I), "Coastal Lamb"),
    (re.compile(r"^flinders\s+natural\b", re.I), "Flinders Natural"),
    (re.compile(r"^fuji\b", re.I), "Fuji"),
    (re.compile(r"^rougie\b", re.I), "Rougie"),
    (re.compile(r"^sanchoku\b", re.I), "Sanchoku"),
    (re.compile(r"^signature\s+black\b", re.I), "Signature Black"),
    (re.compile(r"^signature\b", re.I), "Signature"),
    (re.compile(r"^stanbroke\b", re.I), "Stanbroke"),
    (re.compile(r"^an\s+phú\s+phát\b", re.I), "An Phú Phát"),
    (re.compile(r"^an\s+phú\b", re.I), "An Phú"),
    (re.compile(r"^australis\s+barramundi\b", re.I), "Australis Barramundi"),
    (re.compile(r"^barramundi\b", re.I), "Barramundi"),
    (re.compile(r"^dwfood\b", re.I), "DWFood"),
    (re.compile(r"^glacier\s+51\b", re.I), "Glacier 51"),
    (re.compile(r"^manuelita\b", re.I), "Manuelita"),
    (re.compile(r"^minh\s+phú\b", re.I), "Minh Phú"),
    (re.compile(r"^monster\s+crab\b", re.I), "Monster Crab"),
    (re.compile(r"^seaprodex\b", re.I), "Seaprodex"),
)

_ORIGIN_RE = re.compile(r"xuất\s*xứ\s*[:\s]*([^\n.;<]+)", re.I)
_VOLUME_LABEL_RE = re.compile(r"dung\s*tích\s*(?::|\n)\s*([^\n;<]+)", re.I)
_WEIGHT_RE = re.compile(r"(?:khối\s*lượng(?:\s+tịnh)?|trọng\s*lượng|quy\s*cách\s*/\s*đóng\s*gói)\s*(?::\s*|\n+\s*)(?:gói\s+|hộp\s+|chai\s+|lọ\s+|túi\s+)?([^\n;<]+)", re.I)
_SINGLE_VOL_RE = re.compile(r"^(\d+(?:[.,]\d+)?)\s*(ml|cl|l|lít|lit|g|gr|kg)(?!\w)", re.I)
_TEA_BAG_MULT_RE = re.compile(r"^(\d+)\s*[x×]\s*(\d+(?:[.,]\d+)?)\s*(g|gr|ml)(?!\w)", re.I)
_TITLE_VOL_RE = re.compile(r"(?<!\w)(\d+(?:[.,]\d+)?)\s*(ml|cl|l|lít|lit|g|gr|kg)(?!\w)", re.I)

_EXTRA_ORIGIN_ISO2: tuple[tuple[str, str], ...] = (
    ("sri lanka", "LK"), ("chile", "CL"), ("argentina", "AR"), ("uruguay", "UY"),
    ("portugal", "PT"), ("bồ đào nha", "PT"), ("hungary", "HU"), ("austria", "AT"),
    ("áo", "AT"), ("anh", "GB"), ("scotland", "GB"), ("thụy sĩ", "CH"), ("switzerland", "CH"),
    ("thụy điển", "SE"), ("sweden", "SE"), ("na uy", "NO"), ("phần lan", "FI"),
    ("belarus", "BY"), ("ukraine", "UA"), ("mexico", "MX"), ("nam phi", "ZA"), ("south africa", "ZA"),
    ("taiwan", "TW"), ("đài loan", "TW"), ("brazil", "BR"), ("peru", "PE"),
    ("cộng hòa séc", "CZ"), ("séc", "CZ"), ("czech", "CZ"), ("thổ nhĩ kỳ", "TR"), ("turkey", "TR"),
    ("bulgaria", "BG"), ("slovakia", "SK"), ("colombia", "CO"), ("georgia", "GE"),
    ("đảo síp", "CY"), ("cyprus", "CY"), ("hồng kông", "HK"), ("hong kong", "HK"),
    ("vương quốc anh", "GB"), ("emirates", "AE"),
)

_OPTIONAL_BRAND_CATS = frozenset({
    "fresh_vegetable", "fresh_herb", "fresh_mushroom", "fresh_fruit",
    "fresh_meat", "fresh_poultry", "fresh_seafood",
    "frozen_meat_bulk", "frozen_seafood_bulk",
})

_PT_TO_CAT: dict[str, str] = {
    # Produce & fresh
    "rau tươi": "fresh_vegetable",
    "trái cây tươi": "fresh_fruit",
    "trái cây đông lạnh": "frozen_produce",
    "rau củ và khoai tây đông lạnh": "frozen_produce",
    "nấm sấy khô": "dried_legume_nut",
    # Protein / eggs / dairy
    "thịt tươi ủ mát": "fresh_meat",
    "thịt & gia cầm đông lạnh": "frozen_meat",
    "cá và hải sản đông lạnh": "frozen_seafood",
    "xúc xích & xúc xích khô": "processed_meat",
    "xúc xích đóng hộp": "processed_meat",
    "thịt nguội": "processed_meat",
    "thịt bò khô": "processed_meat",
    "thịt hộp": "processed_meat",
    "pate các loại": "processed_meat",
    "cá hộp": "processed_seafood",
    "trứng": "fresh_egg",
    "sữa chua": "milk_cream",
    "sữa tươi thanh trùng": "milk_cream",
    "sữa tươi tiệt trùng": "milk_cream",
    "sữa thực vật": "milk_cream",
    "sữa bột & bột pha sữa": "milk_cream",
    "sữa đặc": "milk_cream",
    "kem tươi": "milk_cream",
    "kem chua": "milk_cream",
    "bơ": "butter_cheese",
    "các loại phomai khác": "butter_cheese",
    "phomai brie": "butter_cheese", "phomai camembert": "butter_cheese", "phomai cheddar": "butter_cheese",
    "phomai dê": "butter_cheese", "phomai edam": "butter_cheese", "phomai emmental": "butter_cheese",
    "phomai feta": "butter_cheese", "phomai gouda": "butter_cheese", "phomai mascarpone": "butter_cheese",
    "phomai mozzarella": "butter_cheese", "phomai parmesan": "butter_cheese", "phomai ricotta": "butter_cheese",
    "phomai kem": "butter_cheese", "phomai xanh": "butter_cheese",
    # Oils & seasonings
    "dầu ô liu": "specialty_oil",
    "các loại dầu khác": "specialty_oil",
    "dầu ăn thông dụng": "cooking_oil",
    "muối": "salt",
    "đường & chất tạo ngọt": "sugar_sweetener",
    "mật ong": "sugar_sweetener",
    "gia vị & thảo mộc": "spice_dry",
    "gia vị cà ri": "spice_dry",
    "gia vị lẩu": "seasoning_powder",
    "gia vị tẩm ướp": "seasoning_powder",
    "dấm": "vinegar_cooking_wine",
    "mù tạt": "sauce_condiment",
    "nước xốt bbq": "sauce_condiment",
    "nước xốt châu á": "sauce_condiment",
    "nước chấm & xốt khác": "sauce_condiment",
    "nước dùng": "sauce_condiment",
    "tương cà chua": "sauce_condiment",
    "tương ớt": "sauce_condiment",
    "xốt mayonnaise": "sauce_condiment",
    "xốt hoa quả": "sauce_condiment",
    "xốt mì ý": "sauce_condiment",
    "xốt salad": "sauce_condiment",
    "bơ hạt & kem phết": "sauce_condiment",
    "mứt": "sauce_condiment",
    # Canned / preserved / prepared
    "cà chua đóng hộp": "canned_tomato",
    "rau đóng hộp": "canned_veg_fruit",
    "trái cây đóng hộp": "canned_veg_fruit",
    "đậu hộp": "canned_veg_fruit",
    "cốt dừa & dừa khô": "canned_veg_fruit",
    "ô liu": "pickled_preserved",
    "đồ muối chua": "pickled_preserved",
    "pizza và bánh mì đông lạnh": "frozen_prepared_food",
    "khoai tây chiên": "other_packaged",
    "thực phẩm đông lạnh khác": "frozen_prepared_food",
    "kem hộp": "frozen_prepared_food",
    "kem khác": "frozen_prepared_food",
    "kem que": "frozen_prepared_food",
    "kem ốc quế": "frozen_prepared_food",
    "bữa ăn hoàn chỉnh": "frozen_prepared_food",
    "súp ăn liền": "frozen_prepared_food",
    # Dry goods & staples
    "gạo các loại": "rice_grain",
    "yến mạch": "rice_grain",
    "ngũ cốc ăn sáng": "rice_grain",
    "ngũ cốc & đậu khô đóng túi": "dried_legume_nut",
    "hạt khô": "dried_legume_nut",
    "hoa quả khô": "dried_legume_nut",
    "hỗn hợp hạt và quả khô": "dried_legume_nut",
    "mì & miến & bún": "noodle_pasta",
    "mì ý & nui": "noodle_pasta",
    "bột mì & bột gạo các loại": "flour_starch",
    "hỗn hợp bột bánh hoàn chỉnh": "flour_starch",
    "men nở & bột nở": "flour_starch",
    "rong biển": "dried_seaweed",
    "bánh mì tươi": "bread_bakery",
    "bánh mì khô": "bread_bakery",
    "bánh ngọt": "bread_bakery",
    "bánh đa nem & vỏ tortilla": "bread_bakery",
    "bánh crackers": "bread_bakery",
    # Beverages & spirits
    "trà túi lọc": "coffee_tea",
    "trà pha ấm & trà khác": "coffee_tea",
    "trà hòa tan": "coffee_tea",
    "bột matcha": "coffee_tea",
    "cà phê hòa tan": "coffee_tea",
    "cà phê hoà tan": "coffee_tea",
    "cà phê bột": "coffee_tea",
    "cà phê hạt": "coffee_tea",
    "cà phê viên nén": "coffee_tea",
    "cacao và thức uống mạch nha": "coffee_tea",
    "nước hoa quả": "beverage_rtd",
    "nước ngọt có ga": "beverage_rtd",
    "nước khoáng": "beverage_rtd",
    "trà đóng chai & đóng lon": "beverage_rtd",
    "cà phê lon": "beverage_rtd",
    "bia không cồn": "beverage_rtd",
    "siro": "syrup_puree",
    "bột trà sữa": "syrup_puree",
    "hương liệu": "syrup_puree",
    "màu thực phẩm & trang trí bánh": "syrup_puree",
    "thạch": "topping_bubble_tea",
    "rượu mạnh": "alcohol_spirits",
    "rượu mùi": "alcohol_spirits",
    "rượu châu á": "alcohol_spirits",
    "vang đỏ": "alcohol_spirits",
    "vang trắng": "alcohol_spirits",
    "các loại vang khác": "alcohol_spirits",
    "bia chai": "alcohol_spirits",
    "bia lon": "alcohol_spirits",
    # Non-food F&B supplies (kept per 47 starter categories!)
    "bột giặt và nước giặt": "cleaning_supplies",
    "nước lau kính": "cleaning_supplies",
    "nước lau sàn & bề mặt": "cleaning_supplies",
    "nước rửa bát": "cleaning_supplies",
    "nước tẩy vải": "cleaning_supplies",
    "nước xả & làm thơm vải": "cleaning_supplies",
    "tẩy rửa nhà bếp": "cleaning_supplies",
    "tẩy rửa toilet & nhà tắm": "cleaning_supplies",
    "tẩy rửa đa năng": "cleaning_supplies",
    "mút và khăn lau chuyên dụng": "cleaning_supplies",
    "giấy bếp": "kitchen_consumable",
    "giấy lọc cà phê": "kitchen_consumable",
    "giấy vệ sinh": "kitchen_consumable",
    "giấy ăn": "kitchen_consumable",
    "găng tay": "kitchen_consumable",
    "túi & màng bọc": "kitchen_consumable",
    "dụng cụ làm bếp": "kitchen_equipment",
    "bộ đồ ăn": "kitchen_equipment",
    "hộp bảo quản thực phẩm": "kitchen_equipment",
}


def _clean_text(raw: str | None) -> str:
    txt = unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")
    txt = "".join(ch for ch in txt if unicodedata.category(ch) != "Cf")
    return re.sub(r"\s+", " ", txt).strip()


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>|</tr>|</div>", "\n", raw, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return unicodedata.normalize("NFC", html.unescape(text)).replace("\xa0", " ")


def _fmt_dec(val: Decimal) -> str:
    s = format(val.normalize(), "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def is_lsplace_non_fnb(title: str, product_type: str) -> bool:
    pt = (product_type or "").lower().strip()
    low = (title or "").lower()
    if pt in _NON_FNB_PRODUCT_TYPES:
        return True
    if "voucher" in low and "l's place" in low:
        return True
    if _NON_FNB_TEXT_RE.search(title or ""):
        return True
    if pt in ("các loại khác", "khác") and re.search(r"(?:^jumbo\s+|^earth\s+nhà\s+bẫy|^super\s+chef\s+vợt|^flying\s+tiger\b)", low):
        return True
    return False


def _extract_brand(title: str, vendor: str) -> str | None:
    low_t = (title or "").lower()
    if low_t.startswith("de dauzac "):
        return "De Dauzac"
    if low_t.startswith("munchies snack mix"):
        return "Munchies"
    cleaned = _clean_text(vendor).replace("\u2019", "'")
    if cleaned and cleaned.lower() not in ("khác", "other", "n/a", "-", "l's place"):
        return _BRAND_CANONICAL.get(cleaned.lower(), cleaned)
    # vendor == "Khác" -> never emit "Khác" (SP-01)! Match only verified known brands at title start.
    for pat, canon in _KNOWN_KHAC_TITLE_BRANDS:
        if pat.search(title):
            return canon
    return None


def _resolve_origin(body_text: str) -> tuple[str | None, str | None]:
    om = _ORIGIN_RE.search(body_text)
    if not om:
        return None, None
    cand = _clean_text(om.group(1)).strip(" .,;|")
    if not cand:
        return None, None
    code = resolve_manufacturing_origin_iso2(cand)
    if code is None:
        low = cand.lower()
        for tok, iso in _EXTRA_ORIGIN_ISO2:
            if re.search(rf"(?<!\w){re.escape(tok)}(?!\w)", low):
                code = iso
                break
    return (code, cand) if code is not None else (None, None)


def _classify_category(title: str, product_type: str, brand: str | None) -> str:
    pt = (product_type or "").lower().strip()
    low = title.lower()
    if pt in ("rượu mạnh", "rượu mùi", "rượu châu á", "vang đỏ", "vang trắng", "các loại vang khác", "bia chai", "bia lon"):
        if re.search(r"(?:không\s+cồn|\b0(?:\.0)?%\b|non[- ]alcohol)", low):
            return "beverage_rtd"
    cat = _PT_TO_CAT.get(pt, "other_packaged")
    if cat == "frozen_meat" and re.search(r"(?:burger\s+patty|thịt\s+bò\s+xay.*burger)", low):
        return "processed_meat"
    if cat == "frozen_seafood" and re.search(r"(?:chả\s+cá|chả\s+cua|áo\s+bột|tẩm\s+ướp|tẩm\s+gia\s+vị|sốt\s+bơ\s+chanh|vị\s+bơ)", low):
        return "processed_seafood"
    if cat in ("frozen_meat", "frozen_seafood"):
        return resolve_frozen_protein_category(cat, title, brand) or f"{cat}_bulk"
    return cat


def _parse_unit_and_content(title: str, body_text: str, category_code: str) -> tuple[str, str | None, str | None]:
    low = title.lower()
    if re.search(r",\s*/kg\s*$", body_text.strip(), re.I):
        return "kg", None, None
    if category_code == "alcohol_spirits":
        unit = "can" if re.search(r"\blon\b", low) else "bottle"
    elif category_code in ("beverage_rtd", "specialty_oil", "cooking_oil", "vinegar_cooking_wine", "syrup_puree"):
        unit = "can" if re.search(r"\blon\b", low) else ("box" if "hộp" in low else "bottle")
    else:
        unit = "pack" if category_code not in _OPTIONAL_BRAND_CATS else "pcs"

    # HG-PACK-01: never extract container capacity on measuring cups / kitchen machines / empty containers!
    if is_empty_container_or_machine(title) or category_code == "kitchen_equipment":
        return unit, None, None

    # For alcohol & beverages, prefer "Dung tích:" BEFORE "Khối lượng:" (avoids 288g bottle weight on Montes Alpha 750ml!).
    if category_code in ("alcohol_spirits", "beverage_rtd", "specialty_oil", "cooking_oil", "vinegar_cooking_wine", "syrup_puree"):
        vm = _VOLUME_LABEL_RE.search(body_text)
        if vm:
            sm = _SINGLE_VOL_RE.match(_clean_text(vm.group(1)))
            if sm:
                qty = Decimal(sm.group(1).replace(",", "."))
                if qty >= Decimal("0.001"):
                    ru = sm.group(2).lower()
                    if ru == "cl":
                        return unit, _fmt_dec(qty * Decimal("10")), "ml"
                    nc_u = "ml" if ru == "ml" else ("l" if ru in ("l", "lit", "lít") else ("kg" if ru == "kg" else "g"))
                    return unit, _fmt_dec(qty), nc_u

    wm = _WEIGHT_RE.search(body_text)
    if wm:
        raw_w = _clean_text(wm.group(1))
        tm = _TEA_BAG_MULT_RE.match(raw_w)
        if tm:
            cnt = Decimal(tm.group(1))
            wt = Decimal(tm.group(2).replace(",", "."))
            u = "g" if tm.group(3).lower() in ("g", "gr") else "ml"
            # HG-PACK-02 safe: only multiply small tea-bag sachets (<= 10g/ml), never multi-pack cartons of large packs.
            if wt <= Decimal("10"):
                return ("box" if category_code == "coffee_tea" else unit), _fmt_dec(cnt * wt), u
            return unit, None, None
        sm = _SINGLE_VOL_RE.match(raw_w)
        if sm:
            qty = Decimal(sm.group(1).replace(",", "."))
            if qty >= Decimal("0.001"):
                ru = sm.group(2).lower()
                if ru == "cl":
                    return unit, _fmt_dec(qty * Decimal("10")), "ml"
                nc_u = "ml" if ru == "ml" else ("l" if ru in ("l", "lit", "lít") else ("kg" if ru == "kg" else "g"))
                return unit, _fmt_dec(qty), nc_u

    # Fallback: explicit single measurement in title (avoiding empty containers/machines via category check)
    if category_code not in ("kitchen_equipment", "kitchen_consumable"):
        tm2 = _TITLE_VOL_RE.search(title)
        if tm2:
            qty = Decimal(tm2.group(1).replace(",", "."))
            if qty >= Decimal("0.001"):
                ru = tm2.group(2).lower()
                if ru == "cl":
                    return unit, _fmt_dec(qty * Decimal("10")), "ml"
                nc_u = "ml" if ru == "ml" else ("l" if ru in ("l", "lit", "lít") else ("kg" if ru == "kg" else "g"))
                return unit, _fmt_dec(qty), nc_u
    return unit, None, None


class LsplaceAdapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records from https://lsplace.com.vn (HAN)."""

    source_platform = "lsplace"
    source_type = SourceType.PUBLIC_WEB_API
    # No VAT incl/excl/% policy disclosed on lsplace.com.vn -> price_includes_vat=None (SP-02).
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payloads_for_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        base_title = _clean_text(raw_record.get("title"))
        handle = _clean_text(raw_record.get("handle"))
        product_type = _clean_text(raw_record.get("product_type"))
        vendor = _clean_text(raw_record.get("vendor"))
        url = f"https://lsplace.com.vn/products/{handle}" if handle else "https://lsplace.com.vn"
        body_text = _strip_html(raw_record.get("body_html"))

        brand = _extract_brand(base_title, vendor)
        category_code = _classify_category(base_title, product_type, brand)
        unit, nc_val, nc_unit = _parse_unit_and_content(base_title, body_text, category_code)
        origin_iso, origin_region = _resolve_origin(body_text)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        payloads: list[dict[str, Any]] = []
        for v in raw_record.get("variants") or []:
            vid = str(v["id"])
            vt = _clean_text(v.get("title"))
            name = base_title if (not vt or vt.lower() in ("default title", base_title.lower())) else f"{base_title} ({vt})"
            raw_sku = _clean_text(v.get("sku"))
            # Always suffix -V{vid} because 4 upstream SKUs collide across distinct products!
            sku = f"{raw_sku}-V{vid}" if raw_sku else f"LSP-{pid}-V{vid}"
            eff_brand = _SKU_BRAND_OVERRIDES[sku] if sku in _SKU_BRAND_OVERRIDES else brand
            p_raw = v.get("price")
            raw_price: str | None = None
            if p_raw is not None and str(p_raw).strip() != "":
                p_dec = Decimal(str(p_raw))
                if p_dec > 0:
                    raw_price = _fmt_dec(p_dec)

            payloads.append(
                {
                    "supplier": LSPLACE_SUPPLIER,
                    "distributor": LSPLACE_SUPPLIER,
                    "category_code": category_code,
                    "product_name": name,
                    "is_packaged": False if category_code in _OPTIONAL_BRAND_CATS else True,
                    "brand_status": "branded" if eff_brand else "unbranded",
                    "brand": eff_brand,
                    "unit": unit,
                    "net_content_value": nc_val,
                    "net_content_unit": nc_unit,
                    "vat_status": None,
                    "vat_rate": None,
                    "origin_country": origin_iso,
                    "origin_region": origin_region,
                    "source": {
                        "platform": "lsplace_hn",
                        "source_type": str(self.source_type),
                        "source_sku": sku,
                        "raw_category": product_type or None,
                        "url": url,
                        "api_endpoint": "https://lsplace.com.vn/collections/all/products.json",
                        "price_includes_vat": None,
                        "raw_price": raw_price,
                        "fetched_at": fetched_iso,
                        "http_status": 200,
                    },
                }
            )
        return payloads

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        return self.to_raw_payloads_for_product(raw_record)[0]

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
