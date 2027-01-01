from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live in browser on https://organicmart.com.vn/ and /lien-he:
# - CÔNG TY TNHH ORIGIN GREEN VIỆT NAM
# - Header/Footer: 163/24/60 Tô Hiến Thành, P.13, Q.10, TP.HCM (note /lien-he says P.12)
# - Phone: 079 668 0669 | MST not displayed on site
# - Zero VAT disclosure anywhere on site, policies, products, or /cart -> price_includes_vat=None (SP-02).
ORGANICMART_SUPPLIER: dict[str, Any] = {
    "name": "Organic Mart (CÔNG TY TNHH ORIGIN GREEN VIỆT NAM)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "163/24/60 Tô Hiến Thành, Phường 13, Quận 10, TP. Hồ Chí Minh",
    "phone": "+84796680669",
    "secondary_phones": [],
    "website_url": "https://organicmart.com.vn",
    "source_platform": "organicmart",
    "source_supplier_id": "organicmart-hcm",
}

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\bviệt nam\b|\bvietnam\b|\bđà lạt\b|\blâm đồng\b|\btiền giang\b|\bbến tre\b|\bmộc châu\b", "VN"),
    (r"\bnew\s*ze[a]?land\b|\bnzl?\b", "NZ"),
    (r"\búc\b|\baustralia\b", "AU"),
    (r"\bhàn quốc\b|\bkorean?\b", "KR"),
    (r"\bnhật bản\b|\bnhật\b|\bjapan\b", "JP"),
    (r"\btrung quốc\b|\bchina\b", "CN"),
    (r"\bthái lan\b|\bthailand\b", "TH"),
    (r"\bnam phi\b|\bsouth africa\b", "ZA"),
    (r"\bchile\b", "CL"),
    (r"\bpháp\b|\bfrance\b", "FR"),
    (r"\bý\b|\bitaly\b", "IT"),
    (r"\bđức\b|\bgermany\b", "DE"),
    (r"\bđài loan\b|\btaiwan\b", "TW"),
    (r"\bperu\b", "PE"),
    (r"\bấn độ\b|\bindia\b", "IN"),
    (r"\btây ban nha\b|\bspain\b", "ES"),
    (r"\bphần lan\b|\bfinland\b", "FI"),
    (r"\bukraina\b|\bukraine\b", "UA"),
    (r"\bmalaysia\b", "MY"),
    (r"\bnga\b|\brussia\b", "RU"),
    (r"(?<!cẩm\s)(?<!xã\s)\bmỹ\b|\busa\b|\bhoa kỳ\b", "US"),
)

# Canonical names aligned verbatim with master.db / peer DBs (0 BRAND_SLUG_CONFLICT).
_VENDOR_ALIASES: dict[str, str] = {
    "ecomil": "Ecomil",
    "sahu": "Sahu",
    "sennontor": "Sonnentor",
    "sonnentor": "Sonnentor",
    "tâm minh": "TAM MINH FOOD",
    "tam minh": "TAM MINH FOOD",
    "tmf": "TAM MINH FOOD",
    "pb farm": "PB Farm Brand",
    "pbfarm": "PB Farm Brand",
    "bett'r": "Bett'r Organic",
    "bett’r": "Bett'r Organic",
    "4care balance organic": "4Care Balance",
    "c'lavie": "C'LaVie",
    "c' lavie": "C'LaVie",
    "lumlum": "lumlum",
    "alce nero": "ALCE NERO",
    "babybio": "BABYBIO",
    "vietnipa": "VIETNIPA",
    "menno": "MenNoSato",
    "meno": "MenNoSato",
    "barnes": "Barnes Naturals",
}

# Countries mistakenly entered into Sapo vendor field (NOT brands!)
_COUNTRY_VENDORS: frozenset[str] = frozenset({"hàn quốc", "việt nam", "nhật bản", "mỹ", "úc", "pháp", "ý", "đức", "thái lan"})

_BRAND_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bherbaria\b", "Herbaria"),
    (r"\bsonn?entor\b", "Sonnentor"),
    (r"\bolinalli\b", "Olinalli"),
    (r"\bnobi\s+nobi\b", "Nobi Nobi"),
    (r"\bc['’]\s*la\s*vie\b|\bc['’]lavie\b", "C'LaVie"),
    (r"\bsottolestelle\b", "Sottolestelle"),
    (r"\bdragon\s+superfoods\b", "Dragon Superfoods"),
    (r"\balvins\b", "Alvins"),
    (r"\ban\s+mộc\b", "An Mộc"),
    (r"\bngười\s+giữ\s+rừng\b", "Người Giữ Rừng"),
    (r"\blumlum\b", "lumlum"),
    (r"\bbett['’]r(?:\s+organic)?\b", "Bett'r Organic"),
    (r"\bhoa\s+sữa\b", "Hoa Sữa"),
    (r"\btâm\s+minh\s+foo[df]s?\b|\btmf\b", "TAM MINH FOOD"),
    (r"\bsokfarm\b", "Sokfarm"),
    (r"\byumearth\b", "Yumearth"),
    (r"\bprimeal\b", "Primeal"),
    (r"\bbabybio\b", "BABYBIO"),
    (r"\banbio\b", "Anbio"),
    (r"\bsahu\b", "Sahu"),
    (r"\bdace\b", "DACE"),
    (r"\bpb\s*farm\b", "PB Farm Brand"),
    (r"\bsamui\b", "Samui"),
    (r"\bhoa\s+nắng\b", "Hoa Nắng"),
    (r"\bmantova\b", "Mantova"),
    (r"\bprobios\b", "Probios"),
    (r"\bdalla\s+costa\b", "Dalla Costa"),
    (r"\bbiovegan\b", "Biovegan"),
    (r"\bluce\b", "Luce"),
    (r"\bdiet\s+food\b", "Diet Food"),
    (r"\bmenno(?:sato)?\b|\bmeno\b", "MenNoSato"),
    (r"\bmarkal\b", "Markal"),
    (r"\btami\b", "Tami"),
    (r"\bthanh\s+hà\b", "Thanh Hà"),
    (r"\bbio\s+planet\b", "Bio Planet"),
    (r"\bmục\s+đồng\b", "Mục Đồng"),
    (r"\bdalahouse\b", "Dalahouse"),
    (r"\bvita\s+fresh\b", "Vita Fresh"),
    (r"\ble\s+centenarie\b", "Le Centenarie"),
    (r"\bphú\s+gia\b", "Phú Gia"),
    (r"\bfarchioni\b", "Farchioni"),
    (r"\baztec\s+organics\b", "Aztec Organics"),
    (r"\bmani\b", "Mani"),
    (r"\bozganics\b", "Ozganics"),
    (r"\b4care\s+balance\b", "4Care Balance"),
    (r"\bhuế\s+việt\b", "Huế Việt"),
    (r"\bvinasamex\b", "Vinasamex"),
    (r"\byo['’]v\b", "Yo'v"),
    (r"\bkarst\b", "Karst"),
    (r"\bbragg\b", "Bragg"),
    (r"\bvietnipa\b", "VIETNIPA"),
    (r"\bnaturgreen\b", "NaturGreen"),
    (r"\balce\s+nero\b", "ALCE NERO"),
    (r"\bbioitalia\b", "Bioitalia"),
    (r"\bcocool\b", "Cocool"),
    (r"\bsunny\s+fruit\b", "Sunny Fruit"),
    (r"\bbarnes(?:\s+naturals)?\b", "Barnes Naturals"),
    (r"\becomil\b", "Ecomil"),
    (r"\bông\s+thắng\b", "Ông Thắng"),
    (r"\bbiobees\b", "BioBees"),
    (r"\borganiclife\b", "Organiclife"),
    (r"\bstephanie\b", "Stephanie"),
    (r"\bvifood\b", "VIFOOD"),
    (r"\banvies\b", "Anvies"),
    (r"\bcon\s+tôm\s+rừng\b", "Con Tôm Rừng"),
    (r"\byoga\s+baked\b", "Yoga Baked"),
    (r"\bo['’]smile\b", "O'Smile"),
    (r"\bfreshie\b", "Freshie"),
    (r"\bqna\s+farm\b", "QNA Farm"),
    (r"\bami\s+farm\b", "Ami Farm"),
    (r"\bamavie\s+foods\b", "AmaVie Foods"),
    (r"\bkamala\b", "KaMaLa"),
    (r"\bbyodo\b", "Byodo"),
    (r"\bkoita\b", "Koita"),
    (r"\bdaioni\b", "Daioni Organic"),
    (r"\bmăng['’]s\s+maria\b", "Măng's Maria"),
    (r"\bgreen\s+kingdom\b", "Green Kingdom"),
    (r"\bot\s*s\b", "OTS"),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_organicmart_non_fnb(name: str, raw_cat: str | None) -> bool:
    low = name.lower()
    if any(
        k in low
        for k in (
            "nước rửa chén",
            "nước rửa bình sữa",
            "nước ngâm rửa",
            "dung dịch ngâm rửa",
            "ngâm rửa",
            "fuwa3e",
            "nước giặt",
            "nước lau sàn",
            "tẩy rửa",
            "vệ sinh bồn cầu",
            "vệ sinh phụ nữ",
            "dầu gội",
            "sữa tắm",
            "gel tắm",
            "gel bôi",
            "kem đánh răng",
            "bàn chải",
            "khăn giấy",
            "túi rác",
            "xà phòng",
            "nước hoa",
            "rửa tay",
            "băng vệ sinh",
            "bông tăm",
            "bông tẩy trang",
            "mỹ phẩm",
            "chăm sóc da",
            "kem dưỡng",
            "son dưỡng",
            "khẩu trang",
            "lăn khử mùi",
            "nhang ",
            "xịt thơm",
            "xông mặt",
            "tinh dầu",
            "sách ",
            "voucher",
            "silvercare",
        )
    ):
        return True
    return False


def _extract_origin(name: str, content: str | None) -> str | None:
    low = re.sub(
        r"xuất\s+khẩu\s+nhật\s+bản|khoai\s+lang\s+nhật|sinh\s+nhật|giống\s+(?:nhật|mỹ|úc|hàn|đài\s*loan|trung\s*quốc|thái)",
        " ",
        name.lower(),
    )
    found = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, low)))
    if len(found) == 1:
        return found[0]
    m = re.search(r"(?:xuất\s*xứ|sản\s*xuất\s+tại)\s*[:\-]\s*([^\n\r.,;|]{2,35})", _clean_text(content), re.I)
    if m:
        f2 = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, m.group(1).lower())))
        return f2[0] if len(f2) == 1 else None
    return None


def _classify_category(name: str, ptype: str, vendor: str | None) -> tuple[str, bool | None]:
    low = name.lower()
    pt = ptype.strip().lower()
    v_clean = vendor.strip().lower() if vendor else ""
    has_brand = bool(v_clean and v_clean not in _COUNTRY_VENDORS)

    # 1. Explicit packaged/processed guards BEFORE fresh produce substrings!
    if any(k in low for k in ("quýt đường",)):
        return "fresh_fruit", False
    if any(k in low for k in ("bắp nếp",)):
        return "fresh_vegetable", False
    if any(
        k in low
        for k in (
            "bánh bao",
            "hoành thánh",
            "bánh mì",
            "bông lan",
            "croissant",
            "snack ",
            "kẹp mút",
            "kẹo ",
            "bánh ",
        )
    ):
        return "bread_bakery", True
    if "thanh hạt" in low:
        return "dried_legume_nut", True
    if "viên uống" in low:
        return "other_packaged", True
    if "bơ ghee" in low:
        return "butter_cheese", True
    if pt == "sữa" or any(
        k in low
        for k in (
            "sữa chua",
            "sữa đặc",
            "sữa tươi",
            "sữa yến mạch",
            "sữa hạnh nhân",
            "sữa hạt",
            "sữa dừa",
            "nước uống từ lúa mì",
            "nước hạnh nhân",
        )
    ):
        return "milk_cream", True
    if "xúc xích" in low or "chả lụa" in low or "chả chiên" in low or "lạp xưởng" in low or "chà bông" in low or "khô gà" in low:
        return "processed_meat", True
    if "đậu hũ" in low or "đậu hủ" in low:
        return "other_packaged", True
    if any(
        k in low
        for k in (
            "dầu ăn",
            "dầu xịt",
            "dầu oliu",
            "dầu olive",
            "dầu extra virgin",
            "dầu dừa",
            "dầu hướng dương",
            "dầu mè",
            "dầu đậu phộng",
            "dầu hạt",
        )
    ):
        return "cooking_oil", True
    if any(k in low for k in ("giấm ", "rượu nấu")):
        return "vinegar_cooking_wine", True
    if any(k in low for k in ("bột ", "tinh bột")):
        return "flour_starch", True
    if any(k in low for k in ("bún ", "miến ", "phở ", "nui ", "mì ", "spaghetti", "pasta")):
        return "noodle_pasta", True
    if any(k in low for k in ("tôm khô", "mực khô", "tôm sấy", "chạo cá", "riêu tôm", "mắm tôm")):
        return "processed_seafood", True
    if any(k in low for k in ("cá chẽm phi lê",)):
        return "frozen_seafood_bulk", False
    if any(
        k in low
        for k in (
            "nấm hương khô",
            "nấm đông cô khô",
            "mộc nhĩ khô",
            "nấm tuyết ",
            "nấm sấy",
            "sấy giòn",
            "sấy lạnh",
            "tươi sấy",
            "bí thơm sấy",
            "hành tím cắt lát khô",
            "hành phi",
            "hành sấy",
            "tỏi sấy",
            "táo đỏ khô",
            "táo đỏ hữu cơ",
            "táo đen hữu cơ",
            "sấy dẻo",
            "chuối dẻo",
            "trái cây sấy",
            "sấy thăng hoa",
        )
    ):
        return "other_packaged", True
    if pt == "trà" or any(k in low for k in ("trà ", "cà phê")):
        if "thanh trà" not in low:
            return "coffee_tea", True
    if pt == "gạo" or any(k in low for k in ("gạo ", "nếp ", "yến mạch", "diêm mạch", "quinoa")):
        return "rice_grain", True
    if any(k in low for k in ("nước mắm", "nước tương", "tương ớt", "tương cà", "tương tamari", "sốt ", "miso", "mayonnaise")):
        return "sauce_condiment", True
    low_no_sugar_flag = low.replace("không đường", "")
    if any(k in low_no_sugar_flag for k in ("mật ong", "mật hoa dừa", "mật mía", "đường ", "syrup")):
        return "sugar_sweetener", True
    low_no_salt_flag = low.replace("tách muối", "")
    if "rong biển" in low:
        return "dried_seaweed", True
    if "muối " in low_no_salt_flag:
        return "salt", True
    if "tiêu " in low:
        return "pepper", True
    if any(k in low for k in ("đậu ", "hạt điều", "hạnh nhân", "óc chó", "macca", "hạt chia", "hạt bí", "hạt lanh", "hạt sen")) and not any(
        k in low for k in ("nước ", "sữa ", "dầu ", "đậu hũ", "đậu bắp", "đậu cove", "đậu đũa", "đậu rồng")
    ):
        return "dried_legume_nut", True
    if any(k in low for k in ("socola", "chocolate")):
        return "bread_bakery", True
    if any(k in low for k in ("nước ép", "kombucha", "nước giải khát", "nước khoáng", "nước ngọt")):
        return "beverage_rtd", True

    # 2. Fresh produce / meat / poultry / seafood / mushrooms / herbs
    if "nấm " in low:
        return "fresh_mushroom", False
    if "sả cây" in low or pt == "rau gia vị":
        return "fresh_herb", False
    if pt == "thịt heo" or any(k in low for k in ("thịt heo", "thịt bò", "ba rọi", "sườn non", "nạc dăm", "cốt lết", "thăn heo", "nạm bò", "gầu bò", "gan heo")):
        return "fresh_meat", False
    if any(k in low for k in ("thịt gà", "ức gà", "đùi gà", "cánh gà", "gà ta", "xương gà", "gà tre", "ếch đồng")):
        return "fresh_poultry", False
    if any(k in low for k in ("tôm sú", "tôm thiên nhiên", "tôm xay", "tôm bóc nõn", "tôm đất", "tôm thẻ", "bạch tuộc", "cá bống cát", "cá dứa")):
        return "fresh_seafood", False
    if any(k in low for k in ("trứng gà", "trứng vịt", "trứng cút")):
        return "fresh_egg", False
    if any(k in low for k in ("combo rau", "hộp quà trái cây", "giỏ trái cây")):
        return "fresh_fruit" if "trái cây" in low else "fresh_vegetable", False
    if any(k in low for k in ("chanh ", "tắc ", "lê hàn quốc", "nho kẹo", "lê sữa", "dưa sữa", "vú sữa", "thanh trà")):
        return "fresh_fruit", False
    if "bắp chuối" in low or "măng tây" in low:
        return "fresh_vegetable", False
    if pt == "trái cây":
        return "fresh_fruit", False
    if pt == "rau quả":
        return "fresh_vegetable", False
    if pt == "gia vị":
        return "spice_dry", True
    if pt in ("đồ khô", "combo"):
        if "combo " in low and any(k in low for k in ("rau", "củ", "quả", "trái cây")):
            return "fresh_vegetable", False
        return "other_packaged", True
    if has_brand:
        return "other_packaged", True
    if any(k in low for k in ("cải ", "xà lách", "rau ", "bí ", "cà rốt", "cà chua", "dưa leo", "khoai ", "hành ", "tỏi ", "gừng ", "ớt ", "su su", "su hào", "đậu bắp", "mồng tơi", "mướp", "bầu ", "củ ", "bắp cải", "bông cải")):
        return "fresh_vegetable", False
    if any(k in low for k in ("táo ", "cam ", "quýt ", "bưởi ", "chuối ", "xoài ", "nho ", "dâu ", "lê ", "ổi ", "dưa hấu", "dưa lưới", "thanh long", "măng cụt", "sầu riêng", "bơ ", "đu đủ", "chôm chôm", "nhãn ", "vải ", "kiwi", "cherry", "việt quất")):
        return "fresh_fruit", False
    return "other_packaged", True


def _extract_brand(name: str, vendor_raw: str, content: str | None, is_packaged: bool | None) -> tuple[str, str | None]:
    if not is_packaged:
        return "unbranded", None
    nl = name.lower()
    # Explicit override for known upstream vendor typos/conflicts
    if "herbaria" in nl:
        return "branded", "Herbaria"
    if "olinalli" in nl:
        return "branded", "Olinalli"
    v_clean = vendor_raw.strip()
    if v_clean and v_clean.lower() not in _COUNTRY_VENDORS:
        mapped = _VENDOR_ALIASES.get(v_clean.lower())
        if mapped:
            return "branded", mapped
        # Check if title/content matches canonical pattern first (avoid duplicate/typo vendor!)
        for pat, canonical in _BRAND_PATTERNS:
            if re.search(pat, nl, re.I):
                return "branded", canonical
        return "branded", v_clean
    # Do not extract a single brand from multi-item gift-basket descriptions.
    is_gift_basket = any(k in nl for k in ("giỏ quà", "hộp quà"))
    hay = name.lower() if is_gift_basket else f"{name} {_clean_text(content)}".lower()
    for pat, canonical in _BRAND_PATTERNS:
        if re.search(pat, hay, re.I):
            return "branded", canonical
    return "unbranded", None


def _parse_unit_and_content(name: str, variant: dict[str, Any], *, is_packaged: bool) -> tuple[str, str | None, str | None]:
    vt = _clean_text(variant.get("title")).lower()
    vunit = _clean_text(variant.get("unit")).lower()
    nm = _clean_text(name).lower()
    has_vt = bool(vt and vt != "default title")
    cands = [x for x in (vt if has_vt else "", vunit, nm) if x]
    is_liquid = any(k in nm for k in ("dầu ", "giấm ", "nước tương", "nước mắm", "sữa ", "nước uống", "nước hạnh nhân", "nước ép", "kombucha"))
    for cand in cands:
        if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|g|gr)?\s*[-–~]\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\b", cand):
            continue
        if re.search(r"(?:^|[\s\-–(])kg\s*(?:\)|$)", cand) and not re.search(r"\d+\s*(?:kg|g|gr|ml|l|lít)\b", cand):
            return ("pack" if is_packaged else "kg"), "1", "kg"
        m_l = re.search(r"\b(\d+(?:[.,]\d+)?)\s*(?:lít|l)\b", cand)
        if m_l:
            u = "box" if "hộp" in cand else ("bottle" if ("chai" in cand or is_liquid) else "pack")
            return u, m_l.group(1).replace(",", "."), "l"
        m_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\b", cand)
        if m_ml:
            u = "box" if "hộp" in cand else ("bottle" if ("chai" in cand or is_liquid) else "pack")
            return u, m_ml.group(1).replace(",", "."), "ml"
        m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", cand)
        if m_kg:
            try:
                d = Decimal(m_kg.group(1).replace(",", "."))
                if Decimal("0.05") <= d <= Decimal("50"):
                    val = m_kg.group(1).replace(",", ".")
                    if "hộp" in cand:
                        return "box", val, "kg"
                    if is_packaged or "túi" in cand or "gói" in cand:
                        return "pack", val, "kg"
                    return ("kg" if d == Decimal("1") else "pack"), val, "kg"
            except Exception:
                pass
        m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", cand)
        if m_g:
            try:
                d = Decimal(m_g.group(1).replace(",", "."))
                if Decimal("1") <= d <= Decimal("50000"):
                    c_no_tofu = cand.replace("đậu hũ", "").replace("đậu hủ", "")
                    u = "jar" if ("hũ" in c_no_tofu or "hủ" in c_no_tofu) else ("box" if "hộp" in cand else "pack")
                    return u, m_g.group(1).replace(",", "."), "g"
            except Exception:
                pass
    src = " | ".join(cands).replace("đậu hũ", "").replace("đậu hủ", "")
    if "hũ" in src or "hủ" in src:
        return "jar", None, None
    if "chai" in src:
        return "bottle", None, None
    if "hộp" in src:
        return "box", None, None
    if "vỉ" in src or "khay" in src:
        return "tray", None, None
    if "túi" in src or "gói" in src:
        return "pack", None, None
    return "pcs", None, None


class OrganicMartAdapter(BaseSourceAdapter):
    """Normalize Sapo /collections/all/products.json records from https://organicmart.com.vn (HCM)."""

    source_platform = "organicmart"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("name") or raw_record.get("title"))
        ptype = _clean_text(raw_record.get("product_type"))
        vendor_raw = _clean_text(raw_record.get("vendor"))
        content = raw_record.get("content") or raw_record.get("body_html")
        alias = str(raw_record.get("alias") or "").strip("/")
        url = f"https://organicmart.com.vn/{alias}" if alias else f"https://organicmart.com.vn/?p={pid}"

        category_code, is_packaged = _classify_category(parent_name, ptype, vendor_raw)
        brand_status, brand = _extract_brand(parent_name, vendor_raw, content, is_packaged)
        origin_country = _extract_origin(parent_name, content)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        variants = raw_record.get("variants") or [{"id": pid, "title": "Default Title", "price": 0}]

        out: list[dict[str, Any]] = []
        for v in variants:
            vid = str(v["id"])
            vt = _clean_text(v.get("title"))
            vname = f"{parent_name} - {vt}" if vt and vt.lower() != "default title" and vt.lower() not in parent_name.lower() else parent_name
            raw_price: int | float | None = None
            ps = v.get("price")
            if ps is not None and str(ps).strip() != "":
                try:
                    d = Decimal(str(ps))
                    if d > 10:
                        raw_price = int(d) if d == int(d) else float(d)
                except Exception:
                    raw_price = None
            unit, nc_val, nc_unit = _parse_unit_and_content(parent_name, v, is_packaged=bool(is_packaged))
            out.append(
                {
                    "supplier": ORGANICMART_SUPPLIER,
                    "distributor": ORGANICMART_SUPPLIER,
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
                        "platform": "organicmart_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"OGM-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://organicmart.com.vn/collections/all/products.json",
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
