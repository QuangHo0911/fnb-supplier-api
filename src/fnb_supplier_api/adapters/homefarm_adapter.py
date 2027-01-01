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

# Verified live in browser on https://homefarm.vn (unified storefront serving 33 HCM stores):
# - Công ty Cổ Phần Quốc tế HOMEFARM (Số ĐKKD: 0107814139, HQ Hà Nội: 282 Hoàng Văn Thái)
# - HCM Branch #1: 66 Hoàng Hoa Thám, Phường 12, Quận Tân Bình, TP. Hồ Chí Minh
# - HCM Hotline: 02871081008 | Secondary: 02471081008 (HN/HP), 02471081009 (CSKH), +84904186061 (Đổi trả)
# - Zero VAT wording observed on homepage, policies, product pages, or /cart -> price_includes_vat=None (SP-02).
HOMEFARM_SUPPLIER: dict[str, Any] = {
    "name": "Homefarm (CTCP Quốc tế HOMEFARM)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "66 Hoàng Hoa Thám, Phường 12, Quận Tân Bình, TP. Hồ Chí Minh",
    "phone": "02871081008",
    "secondary_phones": ["02471081008", "02471081009", "+84904186061"],
    "website_url": "https://homefarm.vn",
    "source_platform": "homefarm",
    "source_supplier_id": "homefarm-hcm",
}

_VENDOR_ORIGINS: dict[str, str] = {
    "việt nam": "VN",
    "nhật bản": "JP",
    "hàn quốc": "KR",
    "úc": "AU",
    "mỹ": "US",
    "canada": "CA",
    "thái lan": "TH",
    "malaysia": "MY",
    "nga": "RU",
    "nauy": "NO",
    "na uy": "NO",
    "italia": "IT",
    "ý": "IT",
    "đức": "DE",
    "nam phi": "ZA",
    "tây ban nha": "ES",
    "new zealand": "NZ",
    "trung quốc": "CN",
    "pháp": "FR",
    "uruguary": "UY",
    "uruguay": "UY",
    "singapore": "SG",
    "anh": "GB",
    "chi lê": "CL",
    "chile": "CL",
    "bỉ": "BE",
    "ba lan": "PL",
    "indonesia": "ID",
    "latvia": "LV",
}

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\bviệt nam\b|\bvietnam\b|\bđà lạt\b|\bphú quốc\b|\bnha trang\b|\bhà nội\b|\bphố cổ\b", "VN"),
    (r"\bnew\s*ze[a]?land\b|\bnzl?\b", "NZ"),
    (r"\bnauy\b|\bna uy\b|\bnorway\b", "NO"),
    (r"\bnhật bản\b|\bnhật\b|\bjapan\b|\bwagyu nhật\b", "JP"),
    (r"\bhàn quốc\b|\bkorean?\b", "KR"),
    (r"\btrung quốc\b|\bnội địa trung\b|\bchina\b", "CN"),
    (r"\bđài loan\b|\btaiwan\b", "TW"),
    (r"\btây ban nha\b|\bspain\b|\biberico\b", "ES"),
    (r"\bnam phi\b|\bsouth africa\b", "ZA"),
    (r"\bcanada\b", "CA"),
    (r"\bthái lan\b|\bthailand\b", "TH"),
    (r"\bmalaysia\b", "MY"),
    (r"\bsingapore\b", "SG"),
    (r"\bnga\b|\brussia\b", "RU"),
    (r"\bđức\b|\bgermany\b", "DE"),
    (r"\bitalia\b|\bitaly\b", "IT"),
    (r"\bpháp\b|\bfrance\b", "FR"),
    (r"\buruguay\b|\buruguary\b", "UY"),
    (r"\bchile\b|\bchi lê\b", "CL"),
    (r"\bbỉ\b|\bbelgium\b", "BE"),
    (r"\bba lan\b|\bpoland\b", "PL"),
    (r"\bindonesia\b", "ID"),
    (r"\búc\b|\baustralia\b", "AU"),
    (r"\bmỹ\b|\busa\b|\bhoa kỳ\b", "US"),
)

# Canonical brand names aligned verbatim with master.db (0 BRAND_SLUG_CONFLICT).
_TITLE_BRAND_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bhomecook\b", "Homecook"),
    (r"\bcon\s+bò\s+cười\b|\bbelcube\b", "Con Bò Cười"),
    (r"\bcholimex\b", "Cholimex"),
    (r"\bloyd\b", "Loyd Tea"),
    (r"\bottogi\b|\botoki\b", "Ottogi"),
    (r"\bbibigo\b|\boh\s*ya!?\b|\bcj\b", "CJ"),
    (r"\bchung\s*jung\s*won\b|\bjongga\b|\bdaesang\b", "Daesang"),
    (r"\bkewpie\b", "Kewpie"),
    (r"\bbarilla\b", "Barilla"),
    (r"\bjust\s+a\s+minute\b", "Just A Minute"),
    (r"\bnaganuma\b", "Naganuma"),
    (r"\bschau\s+essen\b", "Schau Essen"),
    (r"\bgrizzly\b", "Grizzly"),
    (r"\bmá\s+bảy\b", "Má Bảy"),
    (r"\btasami\b", "Tasami"),
    (r"\bab\s+(?:musulie|granola)\b", "AB"),
    (r"\byfc\b", "YFC"),
    (r"\beb\b", "EB"),
    (r"\bexcel\b", "Excel"),
    (r"\blotte\b|\byukimi\s+daifuku\b|\bcoolish\b", "Lotte"),
    (r"\bbell\s+foods?\b|\bnước\s+tương\s+bell\b|\bbell\b", "Bell Foods"),
    (r"\bkikkoman\b", "Kikkoman"),
    (r"\bfaminuts\b", "Faminuts"),
    (r"\brich\s+mama\b", "Rich Mama"),
    (r"\bheinz\b", "Heinz"),
    (r"\boatside\b", "Oatside"),
    (r"\b137\s+degrees\b", "137 Degrees"),
    (r"\bdasani\b", "Dasani"),
    (r"\bcoca[\s-]*cola\b|\baquarius\b", "Coca-Cola"),
    (r"\bs&b\b", "S&B"),
    (r"\baji[\s-]*quick\b", "Aji-Quick"),
    (r"\baji[\s-]*xốt\b|\bajinomoto\b", "Ajinomoto"),
    (r"\bemborg\b", "Emborg"),
    (r"\bhbaf\b", "HBAF"),
    (r"\bhexa\b", "Hexa"),
    (r"\bjinro\b", "Jinro"),
    (r"\bkiwifood\b", "Kiwifood"),
    (r"\bkühne\b|\bkuehne\b|\bkuhne\b", "Kühne"),
    (r"\blatino\s+bella\b", "Latino Bella"),
    (r"\bmama\b", "Mama"),
    (r"\bmogu\s+mogu\b", "Mogu Mogu"),
    (r"\bo['’]?food\b|\bori\s+food\b", "O'Food"),
    (r"\bso\s+good\b", "So Good"),
    (r"\bbudweiser\b", "Budweiser"),
    (r"\bcalbee\b", "Calbee"),
    (r"\bgarimi\b", "Garimi"),
    (r"\bgodbawee\b", "Godbawee"),
    (r"\bkani\s+supreme\b", "KANI SUPREME"),
    (r"\bkani\s+fresh\b", "Kani Fresh"),
    (r"\bkisana\b", "Kisana"),
    (r"\bkorice\b", "Korice"),
    (r"\bla\s*vie\b", "La Vie"),
    (r"\bmarukome\b", "Marukome"),
    (r"\bmeiji\b", "Meiji"),
    (r"\bo['’]smile\b", "O'Smile"),
    (r"\bpr[eé]sident\b", "Président"),
    (r"\btavernello\b", "Tavernello"),
    (r"\byamamori\b", "Yamamori"),
    (r"\b333\b", "333"),
    (r"\b7\s*up\b", "7Up"),
    (r"\baquafina\b", "Aquafina"),
    (r"\bcorona\b", "Corona"),
    (r"\bfarm\s+best\b", "Farm Best"),
    (r"\bgin\s+dare\b", "Gin Dare"),
    (r"\bheineken\b", "Heineken"),
    (r"\bkoita\b", "Koita"),
    (r"\blavelee\b", "Lavelee"),
    (r"\bmaille\b", "Maille"),
    (r"\bmarumiya\b", "Marumiya"),
    (r"\bmccain\b", "McCain"),
    (r"\bmccormick\b", "McCormick"),
    (r"\bminh\s+phú\b", "Minh Phú"),
    (r"\bmlekovita\b", "Mlekovita"),
    (r"\bmorinaga\b", "Morinaga"),
    (r"\bokf\b", "OKF"),
    (r"\bpepsi\b", "Pepsi"),
    (r"\bplaymore\b", "Playmore"),
    (r"\bred\s*bull\b", "Red Bull"),
    (r"\bsmirnoff\b", "Smirnoff"),
    (r"\bsolse\b", "Solse"),
    (r"\btao\s+kae\s+noi\b|\btkn\b", "Tao Kae Noi"),
    (r"\bvedan\b", "Vedan"),
    (r"\bvipep\b", "Vipep"),
    (r"\byakult\b", "Yakult"),
    (r"\bqbb\b", "QBB"),
    (r"\bmilkita\b", "Milkita"),
    (r"\bfigo\b", "Figo"),
    (r"\bjoyday\b", "Joyday"),
    (r"\bcimory\b", "Cimory"),
    (r"\byopokki\b", "Yopokki"),
    (r"\barirang\b", "Arirang"),
    (r"\bdgfoods\b", "DGfoods"),
    (r"\bdeka\b", "Deka"),
    (r"\bfutaba\b", "Futaba"),
    (r"\bred\s+nest\b", "Red Nest"),
    (r"\btili\b", "TILI"),
    (r"\bardechois\b", "Ardechois"),
    (r"\bbeerfest\b", "Beerfest"),
    (r"\bbirdy\b", "Birdy"),
    (r"\bcoco\s+royal\b", "Coco Royal"),
    (r"\bfunmore\b", "Funmore"),
    (r"\bgungon\b", "GUNGON"),
    (r"\bkimibandai\b", "Kimibandai"),
    (r"\bking\s+bbq\b", "King BBQ"),
    (r"\bkiri\b", "Kiri"),
    (r"\bmabu\s+coco\b", "Mabu Coco"),
    (r"\bnova\b", "Nova"),
    (r"\broni\b", "Roni"),
    (r"\bsasa\b", "Sasa"),
    (r"\bteppy\b", "Teppy"),
    (r"\btos\s+tos\b", "Tos Tos"),
    (r"\bvegemil\b", "Vegemil"),
    (r"\bvuela\b", "Vuela"),
    (r"\b9chum\b", "9Chum"),
    (r"\bchechill\b", "Chechill"),
    (r"\bcoze\b", "Coze"),
    (r"\bcreamburg\s+viola\b", "Creamburg Viola"),
    (r"\bcremo\b", "Cremo"),
    (r"\bdr\s+chung\b", "Dr Chung"),
    (r"\bguyumi\b", "Guyumi"),
    (r"\bhah\s+seng\b", "Hah Seng"),
    (r"\bhanami\b", "Hanami"),
    (r"\bhokkan\b", "Hokkan"),
    (r"\binmin\b", "Inmin"),
    (r"\bmaheev\b", "Maheev"),
    (r"\bmampykob\b", "Mampykob"),
    (r"\bminskaya\b", "Minskaya"),
    (r"\bmss?\s+vietspice\b", "Miss Vietspice"),
    (r"\bomega\s+food\b", "Omega Food"),
    (r"\bolitalia\b", "Olitalia"),
    (r"\bpassion\b", "Passion"),
    (r"\bpulmuone\b", "Pulmuone"),
    (r"\bssa\b", "SSA"),
    (r"\btsar\b", "TSAR"),
    (r"\btea\+", "Tea+"),
    (r"\btornado\b", "Tornado"),
    (r"\bvitafish\b", "Vitafish"),
    (r"\bnakayama\b", "Nakayama"),
    (r"\bhausubi\b", "Hausubi"),
    (r"\bremit\b", "Remit"),
    (r"\bakira\b", "Akira"),
    (r"\btrường\s+thọ\b", "Trường Thọ"),
    (r"\bhomefarm\b", "Homefarm"),
)

# Extra safe brand patterns searched in body_html when title has no brand match.
_BODY_BRAND_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\beb\s*food\b", "EB"),
    (r"\bnhãn\s+hiệu\s+hà\s+nội\s+dry\s+foods\b|\bhà\s+nội\s+dry\s+foods\b", "Hà Nội Dry Foods"),
    (r"\bnamkwang\s+food\b", "Namkwang Food"),
    (r"\basuzac\s+foods\b", "Asuzac Foods"),
    (r"\bcherkizovo\b", "Cherkizovo"),
    (r"\bostankino\b", "Ostankino"),
    (r"\bpojang\b", "Pojang"),
    (r"\bsolmoi\b", "Solmoi"),
    (r"\btakara\b", "Takara"),
    (r"\bthanh\s+vân\b", "Thanh Vân"),
    (r"\btrí\s+việt\s+phát\b", "Trí Việt Phát"),
    (r"\bvalor\s+select\b", "Valor Select"),
    (r"\bông\s+du\b", "Ông Du"),
    (r"\bđông\s+đô\b", "Đông Đô"),
    (r"\bottogi\b|\botoki\b", "Ottogi"),
    (r"\brich\s+mama\b", "Rich Mama"),
    (r"\bbell\s+foods?\b", "Bell Foods"),
    (r"\bo['’]?food\b|\bori\s+food\b", "O'Food"),
    (r"\bmarukome\b", "Marukome"),
    (r"\bmarumiya\b", "Marumiya"),
    (r"\bminh\s+phú\b", "Minh Phú"),
    (r"\bvedan\b", "Vedan"),
    (r"\bvipep\b", "Vipep"),
    (r"\bmá\s+bảy\b", "Má Bảy"),
    (r"\bfigo\b", "Figo"),
    (r"\byopokki\b", "Yopokki"),
    (r"\bfaminuts\b", "Faminuts"),
    (r"\bkiwifood\b", "Kiwifood"),
    (r"\bjinro\b", "Jinro"),
    (r"\bvuela\b", "Vuela"),
    (r"\bs&b\b", "S&B"),
    (r"\bcj\s+foods\b|\bbibigo\b", "CJ"),
    (r"\bcoca[\s-]*cola\b", "Coca-Cola"),
    (r"\bcon\s+bò\s+cười\b", "Con Bò Cười"),
    (r"\bgodbawee\b", "Godbawee"),
    (r"\bpulmuone\b", "Pulmuone"),
    (r"\byukimi\s+daifuku\b|\bcoolish\b", "Lotte"),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_homefarm_non_fnb(name: str, raw_cat: str | None) -> bool:
    low = name.lower()
    if any(k in low for k in ("túi giữ nhiệt", "bình giữ nhiệt", "tạp dề", "găng tay", "voucher", "thẻ quà")):
        return True
    if re.search(r"\b(?:chảo|nồi|dao|thớt)\b", low):
        return True
    return False


def _extract_origin(name: str, vendor_raw: str, body_html: str | None) -> str | None:
    nl = name.lower()
    # Mixed CA+AU beef combo must not inherit single CA vendor origin.
    if "combo lẩu bò" in nl and "bò úc" in nl and vendor_raw.strip().lower() == "canada":
        return None
    vl = vendor_raw.strip().lower()
    if vl in _VENDOR_ORIGINS:
        return _VENDOR_ORIGINS[vl]
    low = re.sub(
        r"kiểu\s+(?:pháp|nhật|mỹ|hàn|tứ\s*xuyên|ý)|hy\s*lạp|phố\s+cổ|"
        r"gà\s+chiên\s+giòn\s+đài\s+loan|m[ìỳ]\s+ý|sinh\s+nhật|dành\s+cho\s+bé",
        " ",
        nl,
    )
    found = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, low)))
    if len(found) == 1:
        return found[0]
    if body_html:
        bc = _clean_text(body_html)
        m = re.search(r"xuất\s*xứ\s*[:\-]\s*([^.,;|\n\r]{2,35})", bc, re.I)
        if m:
            f2 = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, m.group(1).lower())))
            if len(f2) == 1:
                return f2[0]
    return None


def _classify_category(name: str, ptype: str) -> tuple[str, bool]:
    low = name.lower()
    pt = ptype.strip().lower()

    # 1. Explicit packaged/processed guards FIRST (prevents fruit/meat/seafood substring leaks!)
    if "nho kẹo" in low:
        return "fresh_fruit", False
    if any(k in low for k in ("kem ly", "kem que", "kem hộp", "kem cây", "kem ốc")):
        return "other_packaged", True
    if "giấm " in low and "tẩm giấm" not in low:
        return "vinegar_cooking_wine", True
    if "kẹo " in low:
        return "other_packaged", True
    if "rong nho" in low:
        return "dried_seaweed", True
    if any(k in low for k in ("sữa bò", "sữa chua", "sữa tươi", "sữa hạt", "sữa yến mạch", "sữa dừa", "nước sữa dừa", "nước gạo")):
        return "milk_cream", True
    if "đậu hũ cá" in low or "đậu hũ hải sản" in low:
        return "processed_seafood", True
    if any(k in low for k in ("phô mai", "bơ nhạt", "bơ lạt", "bơ mặn")):
        if not any(k in low for k in ("tôm viên", "thanh cua", "hàu sữa", "bánh xèo", "gratin")):
            return "butter_cheese", True
    if any(k in low for k in ("nước ép", "nước ngọt", "nước khoáng", "nước suối", "nước tăng lực", "bia ")):
        return "beverage_rtd", True
    if any(k in low for k in ("xốt ", "sốt ", "nước mắm", "nước tương", "mắm tôm", "sate", "sa tế", "tương ớt", "tương cà")):
        if not any(k in low for k in ("cá ngừ sốt", "đậu gà sốt", "mì ý", "mỳ ý", "viên cá hồi")):
            return "sauce_condiment", True
    if any(k in low for k in ("gia vị hoàn chỉnh", "bộ gia vị", "hạt nêm")):
        return "spice_dry", True
    if any(k in low for k in ("mì ý", "mỳ ý", "mì ", "mỳ ", "nui ", "miến ", "bún ", "phở ", "spaghetti", "pasta")):
        return "noodle_pasta", True
    if any(k in low for k in ("bánh xèo", "bánh mochi", "bánh bao", "bánh mì", "bánh quy", "bánh ")):
        if "bánh tôm" not in low:
            return "bread_bakery", True
    if any(k in low for k in ("xúc xích", "salami", "dồi sụn", "chả lụa", "jambon", "jamon", "bacon", "hun khói", "xông khói", "thịt nguội", "đùi heo xông")):
        if "cá hồi xông khói" not in low:
            return "processed_meat", True
    if any(
        k in low
        for k in (
            "pate ",
            "cá ngừ sốt cà",
            "tôm viên",
            "tôm cánh bướm",
            "tôm tẩm",
            "tôm khô",
            "mực khô",
            "chả cá",
            "chả tôm",
            "chả mực",
            "cá viên",
            "viên cá",
            "thanh cua",
            "trứng cá túi tiền",
            "tôm thẻ tempura",
            "tempura",
            "cá saba nướng",
            "cá saba tẩm",
            "cá chình",
            "tôm sushi luộc",
            "cồi sò điệp ép",
            "bánh tôm",
            "hàu sữa nướng",
            "gratin tôm",
            "cơm doria",
            "mực vòng xù",
            "cá hồi xông khói",
        )
    ):
        return "processed_seafood", True
    if any(k in low for k in ("đậu gà sốt", "gà chiên giòn")):
        return "other_packaged", True
    if any(k in low for k in ("granola", "musulie", "hạt điều", "hạnh nhân", "óc chó", "macca")):
        return "dried_legume_nut", True

    # 2. Explicit fresh/raw rescues from packaged-looking ptypes
    if any(k in low for k in ("cá ngừ đại dương cắt", "lườn cá hồi nhập khẩu", "bào ngư nhập khẩu đông lạnh")):
        return "fresh_seafood", False
    if "bắp bò ăn ngô canada" in low:
        return "fresh_meat", False
    if "nấm kim châm organic" in low or "set rau sashimi" in low or "lá vừng hàn quốc" in low:
        return "fresh_vegetable", False
    if "xuân đào mỹ" in low:
        return "fresh_fruit", False

    # 3. Category-based mapping
    if pt in ("hoa quả nhập khẩu", "hoa quả"):
        return "fresh_fruit", False
    if pt == "rau củ quả":
        return ("other_packaged", True) if "kim chi" in low else ("fresh_vegetable", False)
    if pt == "hoa quả và rau":
        return "fresh_vegetable", False
    if pt == "salad":
        return "fresh_vegetable", False
    if pt in ("thịt bò ngoại", "thịt heo nhập khẩu", "thịt gia súc gia cầm"):
        return "fresh_meat", False
    if pt == "thịt gà":
        return "fresh_poultry", False
    if pt == "cá tươi":
        return "fresh_seafood", False
    if pt in ("thủy hải sản", "hải sản"):
        return "fresh_seafood", False
    if pt in ("nước ngọt có ga", "nước ngọt", "nước suối", "nước vị dừa", "nước trà", "đóng chai"):
        return "beverage_rtd", True
    if pt == "dầu ăn":
        return "cooking_oil", True
    if pt in ("gia vị", "gia vị nhập khẩu", "xốt ướp thịt"):
        return "spice_dry", True
    if pt in ("viên thả lẩu", "thực phẩm chế biến", "chế biến nhanh", "rán chiên", "kim chi", "đồ ăn nhẹ khô", "đồ khô", "đồ đóng gói", "tp bao gói", "tp khô, đóng gói và gia vị", "dành cho bé", "đồ nhắm", "nấu món hàn", "ăn kèm sashimi", "ăn kèm lẩu", "combo - set", "set quà tặng", "túi gói", "nguyên vật liệu"):
        if "trà " in low or "cà phê" in low:
            return "coffee_tea", True
        return "other_packaged", True

    # 4. Fallback for "Khác" / "Hàng đông lạnh" / "Đồ Đông Lạnh" / "Nhập Khẩu"
    if "trà " in low:
        return "coffee_tea", True
    if "trứng gà" in low or "trứng vịt" in low:
        return "fresh_egg", False
    if any(k in low for k in ("bò ", "heo ", "lợn ", "dẻ sườn", "ba chỉ", "nạc lưng", "thăn nội", "thăn ngoại")):
        return "fresh_meat", False
    if any(k in low for k in ("cá ", "tôm ", "mực ", "bạch tuộc", "sò điệp", "hàu ", "nghêu", "cua ", "ghẹ")):
        return "fresh_seafood", False
    if "gà " in low:
        return "fresh_poultry", False
    if any(k in low for k in ("bưởi ", "táo ", "nho ", "cherry", "cam ", "quýt ", "xoài ", "dưa ", "lê ", "kiwi")):
        return "fresh_fruit", False
    return "other_packaged", True


def _extract_brand(name: str, vendor_raw: str, body_html: str | None, *, is_packaged: bool) -> tuple[str, str | None]:
    if not is_packaged:
        return "unbranded", None
    nl = name.lower()
    for pat, canonical in _TITLE_BRAND_PATTERNS:
        if re.search(pat, nl, re.I):
            return "branded", canonical
    vl = vendor_raw.strip().lower()
    if vl == "homefarm":
        return "branded", "Homefarm"
    if body_html:
        bl = _clean_text(body_html).lower()
        for pat, canonical in _BODY_BRAND_PATTERNS:
            if re.search(pat, bl, re.I):
                return "branded", canonical
    return "unbranded", None


def _fmt_num_unit(total: Decimal, u_raw: str) -> tuple[str, str]:
    if u_raw == "g" and total >= 1000 and total % 1000 == 0:
        total, u_raw = total // 1000, "kg"
    elif u_raw == "ml" and total >= 1000 and total % 1000 == 0:
        total, u_raw = total // 1000, "l"
    return (str(int(total)) if total == int(total) else str(total.normalize())), u_raw


def _parse_single_weight(text: str) -> tuple[Decimal, str] | None:
    # Skip true weight ranges (e.g. "450-500 g", "1.2-1.4 kg") while NOT blocking "loại 1 - 300g".
    if re.search(r"(?<!loại\s)(?<!size\s)(?<!số\s)\b\d+(?:[.,]\d+)?\s*(?:kg|g|gr|gram)?\s*[-–~]\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gr|gram)\b", text):
        return None
    # Prefer explicit "net 400g" / "net 450gr" over gross weight.
    m_net = re.search(r"\bnet\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g)\b", text)
    if m_net:
        return Decimal(m_net.group(1).replace(",", ".")), ("kg" if m_net.group(2) == "kg" else "g")
    # Guard against shrimp grade "2L/T50" being matched as 2 liters!
    m_l = re.search(r"\b(\d+(?:[.,]\d+)?)\s*(?:lít|l)\b(?!\s*/\s*t\d+)", text)
    if m_l and "tôm sushi" not in text:
        return Decimal(m_l.group(1).replace(",", ".")), "l"
    m_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\b", text)
    if m_ml:
        return Decimal(m_ml.group(1).replace(",", ".")), "ml"
    m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", text)
    if m_kg:
        d = Decimal(m_kg.group(1).replace(",", "."))
        if Decimal("0.05") <= d <= Decimal("50"):
            return d, "kg"
    m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", text)
    if m_g:
        d = Decimal(m_g.group(1).replace(",", "."))
        if Decimal("1") <= d <= Decimal("50000"):
            return d, "g"
    return None


def _parse_unit_and_content(name: str, variant_title: str, *, is_packaged: bool) -> tuple[str, str | None, str | None]:
    vt = _clean_text(variant_title).lower()
    nm = _clean_text(name).lower()
    has_vt = bool(vt and vt != "default title")
    src = f"{nm} {vt}" if has_vt else nm

    # 1. Multi-pack variant e.g. "3 Khay: 250g", "4 Khay" + parent "500g", "3 túi" + parent "350g"
    if has_vt:
        m_vqty_w = re.match(r"(\d+)\s*(?:gói|túi|khay|hộp|vỉ|chai|lọ|hũ)\s*[:\-]\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|ml|l)\b", vt)
        if m_vqty_w:
            qty = int(m_vqty_w.group(1))
            val = Decimal(m_vqty_w.group(2).replace(",", "."))
            u_raw = {"gr": "g", "gram": "g"}.get(m_vqty_w.group(3), m_vqty_w.group(3))
            vs, vu = _fmt_num_unit(val * qty, u_raw)
            return "pack", vs, vu
        m_vqty = re.match(r"(\d+)\s*(?:gói|túi|khay|hộp|vỉ|chai|lọ|hũ)\b", vt)
        if m_vqty and int(m_vqty.group(1)) >= 2:
            pw = _parse_single_weight(nm)
            if pw is not None:
                vs, vu = _fmt_num_unit(pw[0] * int(m_vqty.group(1)), pw[1])
                return "pack", vs, vu
        if vt.strip() == "kg":
            return "kg", "1", "kg"

    # 2. Container unit preference (explicit chai/lọ/hũ/hộp/khay beats generic pack; strip "đậu hũ")
    def _pick_unit(cand_text: str, val: Decimal, u_raw: str) -> str:
        ct = cand_text.replace("đậu hũ", "").replace("đậu hủ", "")
        if "chai" in ct:
            return "bottle"
        if re.search(r"\b(?:lọ|hũ|hủ)\b", ct):
            return "jar"
        if "hộp" in ct or "box" in ct:
            return "box"
        if "khay" in ct:
            return "tray"
        if u_raw == "kg" and val == Decimal("1") and not is_packaged and "túi" not in ct and "gói" not in ct:
            return "kg"
        return "pack"

    for cand in ([vt, nm] if has_vt else [nm]):
        pw = _parse_single_weight(cand)
        if pw is not None:
            vs, vu = _fmt_num_unit(pw[0], pw[1])
            return _pick_unit(cand if cand == vt else src, pw[0], pw[1]), vs, vu

    if re.search(r"[-–]\s*kg\s*$", nm):
        return "kg", "1", "kg"
    clean_src = src.replace("thanh lọc", "").replace("đậu hũ", "").replace("đậu hủ", "")
    if "hộp" in clean_src or "box" in clean_src:
        return "box", None, None
    if "khay" in clean_src:
        return "tray", None, None
    if "chai" in clean_src:
        return "bottle", None, None
    if re.search(r"\b(?:lọ|hũ|hủ)\b", clean_src):
        return "jar", None, None
    if any(k in clean_src for k in ("túi", "gói", "combo", "set ")):
        return "pack", None, None
    return "pcs", None, None


class HomefarmAdapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records from https://homefarm.vn (HCM)."""

    source_platform = "homefarm"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("title") or raw_record.get("name"))
        ptype = _clean_text(raw_record.get("product_type"))
        vendor_raw = _clean_text(raw_record.get("vendor"))
        body_html = raw_record.get("body_html")
        handle = str(raw_record.get("handle") or "").strip("/")
        url = f"https://homefarm.vn/products/{handle}" if handle else f"https://homefarm.vn/?p={pid}"

        category_code, is_packaged = _classify_category(parent_name, ptype)
        brand_status, brand = _extract_brand(parent_name, vendor_raw, body_html, is_packaged=is_packaged)
        origin_country = _extract_origin(parent_name, vendor_raw, body_html)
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
                except (InvalidOperation, ValueError):
                    raw_price = None
            unit, nc_val, nc_unit = _parse_unit_and_content(parent_name, vt, is_packaged=is_packaged)
            out.append(
                {
                    "supplier": HOMEFARM_SUPPLIER,
                    "distributor": HOMEFARM_SUPPLIER,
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
                        "platform": "homefarm_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"HF-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://homefarm.vn/collections/all/products.json",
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
