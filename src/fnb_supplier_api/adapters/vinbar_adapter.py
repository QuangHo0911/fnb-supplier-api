from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
import html
import re
import unicodedata
from typing import Any

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import (
    BaseSourceAdapter,
    is_empty_container_or_machine,
    resolve_manufacturing_origin_iso2,
)

# Verified public contact details from https://vinbar.vn/ footer (and policy at /pages/chinh-sach-ban-hang).
VINBAR_SUPPLIER: dict[str, Any] = {
    "name": "Công ty Cổ phần Vinbar",
    "supplier_role": "wholesaler",
    "city_code": "HCM",
    "address": "Số 10 Đường số 1, Cư Xá Đô Thành, P. Bàn Cờ (P.4, Q.3 cũ), TP. Hồ Chí Minh",
    "phone": "+84907095295",
    "secondary_phones": ["+84888809339", "+84965604986", "+84988401870"],
    "website_url": "https://vinbar.vn",
    "source_platform": "vinbar",
    "source_supplier_id": "vinbar-hcm",
}

# Strict 1-to-1 category mappings (lowercased trimmed product_type). Ambiguous/equipment/course groups stay None (pending_review).
VINBAR_CATEGORY_MAP: dict[str, str] = {
    "trà": "coffee_tea",
    "trà cozy": "coffee_tea",
    "hồng trà": "coffee_tea",
    "trà xanh": "coffee_tea",
    "trà đen": "coffee_tea",
    "trà oolong": "coffee_tea",
    "cà phê": "coffee_tea",
    "siro": "syrup_puree",
    "siro torani": "syrup_puree",
    "siro teisseire": "syrup_puree",
    "siro davinci": "syrup_puree",
    "siro golden farm": "syrup_puree",
    "sinh tố": "syrup_puree",
    "bột làm kem tươi": "syrup_puree",
    "puree": "syrup_puree",
    "sauce": "sauce_condiment",
    "trái cây đóng hợp": "canned_veg_fruit",
    "trái cây đóng hộp": "canned_veg_fruit",
    "đường cát": "sugar_sweetener",
    "mật ong": "sugar_sweetener",
    "kem béo dạng nước": "milk_cream",
    "bột matcha": "coffee_tea",
    "bột sương sáo": "topping_bubble_tea",
    "trân châu": "topping_bubble_tea",
    "trân châu wonderful": "topping_bubble_tea",
    "trân châu 3q ok": "topping_bubble_tea",
    "thạch": "topping_bubble_tea",
    "topping nhà làm": "topping_bubble_tea",
    "dụng cụ làm bánh": "kitchen_equipment",
    "dụng cụ pha chế": "kitchen_equipment",
    "trang thiết bị nhà hàng": "kitchen_equipment",
    "dụng cụ hỗ trợ khác": "kitchen_consumable",
    "túi zipper viền đỏ 1kg": "kitchen_consumable",
}

# Verified brands printed verbatim in Vinbar titles.
# CONFLICT_PRIORITY brands run BEFORE Shopify vendor (HG-BRAND-07) because vendor field is wrong/stale on those SKUs!
_TITLE_VENDOR_CONFLICT_OVERRIDES: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pat, re.IGNORECASE), canonical)
    for pat, canonical in (
        (r"\bmama\s+rosa\b", "Mama Rosa"),
        (r"\bdouxian\b", "DOUXIAN"),
        (r"\bmao\s*mao\b", "Mao Mao"),
        (r"\bphát\s+gia\s+nguyên\b", "Phát Gia Nguyên"),
        (r"\blofaco\b", "LOFACO"),
    )
)

_TITLE_BRAND_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pat, re.IGNORECASE), canonical)
    for pat, canonical in (
        (r"\blipton\b", "Lipton"),
        (r"\bhoa\s+trân\b", "Hoa Trân"),
        (r"\bchatarmua\b", "CHATARMUA"),
        (r"\belephant\s+and\s+sun\b", "Elephant and Sun"),
        (r"\bwonderful\b", "Wonderful"),
        (r"\bđậu\s+đỏ\s+king\b", "King"),
        (r"\bosterberg\b", "Osterberg"),
        (r"\brich['’]s\b", "Rich's"),
        (r"\bhershey'?s\b", "Hershey's"),
        (r"\bfalu\b", "Falu"),
        (r"\bduy\s+anh\b", "Duy Anh"),
        (r"\beurodeli\b", "Eurodeli"),
        (r"\bcozy\b", "Cozy"),
        (r"\bcô\s+ba\s+biên\s+hòa\b", "Cô Ba Biên Hòa"),
        (r"\blộc\s+phát\b", "Lộc Phát"),
        (r"\bhùng\s+chương\b", "Hùng Chương"),
        (r"\bsunfarm\b", "Sunfarm"),
        (r"\btrendy\b", "Trendy"),
        (r"\bcô\s+gái\b", "Cô Gái"),
        (r"\bbibi\b", "BiBi"),
        (r"\bthuận\s+phát\b", "Thuận Phát"),
        (r"\byo\s+jelly\b", "Yo Jelly"),
        (r"\bphúc\s+long\b", "Phúc Long"),
        (r"\bgolden\s+farm\b", "Golden Farm"),
        (r"\btorani\b", "Torani"),
        (r"\bteisseire\b", "Teisseire"),
        (r"\bdavinci\b", "DaVinci"),
        (r"\bmonin\b", "Monin"),
        (r"\bmaulin\b", "Maulin"),
        (r"\byelanshan\b", "YeLanShan"),
        (r"\btrăng\s+vàng\b", "TRĂNG VÀNG"),
        # Package 1-3 verified missing brands
        (r"\bringo\b", "Ringo"),
        (r"\bsanaky\b", "Sanaky"),
        (r"\bandes\b", "Andes"),
        (r"\bipos\b", "iPOS"),
        (r"\bkievit\b", "Kievit"),
        (r"\bgia\s+thịnh\s+phát\b", "Gia Thịnh Phát"),
        (r"\bvitamix\b", "Vitamix"),
        (r"\bpaxike\b", "Paxike"),
        (r"\bmilate\b", "Milate"),
        (r"\bngôi\s+sao\s+phương\s+nam\b", "Ngôi Sao Phương Nam"),
        (r"\bcholimex\b", "Cholimex"),
        (r"\btam\s+mã\b", "Tam Mã"),
        (r"\bfrima\b", "Frima"),
        (r"\bhàng\s+huy\b", "Hàng Huy"),
        (r"\bpromix\b", "Promix"),
        (r"\bgemilai\b", "Gemilai"),
        (r"\btân\s+nam\s+bắc\b", "Tân Nam Bắc"),
        (r"\bbakers'?\s+choice\b", "Bakers' Choice"),
        (r"\bding\s*fong\b", "Ding Fong"),
        (r"\bmauripan\b", "Mauripan"),
        (r"\bmeizan\b", "Meizan"),
        (r"\bgia\s+uy\b", "Gia Uy"),
        (r"\bbiên\s+hòa\b", "Biên Hòa"),
        (r"\bliên\s+thành\b", "Liên Thành"),
        (r"\bmilo\b", "Milo"),
        (r"\baumis\b", "AUMIS"),
        (r"\bglo\*?food\b", "Glofood"),
        (r"\boreo\b", "Oreo"),
        (r"\bvico\b", "Vico"),
        (r"\bwonderfarm\b", "Wonderfarm"),
        (r"\bboduo\b", "Boduo"),
        (r"\bviệt\s+tín\b", "Việt Tín"),
        (r"\bvinamilk\b", "Vinamilk"),
        (r"\bhappy\s+barn\b", "Happy Barn"),
        (r"\boatside\b", "Oatside"),
        (r"\bl[uú]ave\b", "Lúave"),
        (r"\btấn\s+lộc\b", "Tấn Lộc"),
        (r"\blarosee\b", "LaRosee"),
        (r"\bnamilux\b", "Namilux"),
        (r"\bberrino\b", "Berrino"),
        (r"\bdilmah\b", "Dilmah"),
        (r"\bboddob\b", "Boddob"),
        (r"\bminh\s+hạnh\b", "Minh Hạnh"),
        (r"\bkun\s*han\b", "Kun Han"),
    )
)
_PROMO_UNIT_RE = re.compile(r"mua\s+\d+\s*(chai|hộp|gói|bịch|lon|can|hũ|hủ|thùng|túi|bao|lọ|cuộn)\s+giảm", re.IGNORECASE)
_ORIGIN_HTML_RE = re.compile(
    r"(?:nơi\s+sản\s+xuất|xuất\s*xứ(?:\s+từ)?|sản\s+xuất\s+tại)(?:\s*[:\-–]\s*|\s+)([^\n<|•;]+)",
    re.IGNORECASE,
)

_VENDOR_COUNTRY_TO_ISO2: dict[str, str] = {
    "việt nam": "VN",
    "đài loan": "TW",
    "trung quốc": "CN",
    "hàn quốc": "KR",
    "thái lan": "TH",
    "thái": "TH",
    "thai lan": "TH",
    "nhật bản": "JP",
    "mỹ": "US",
    "úc": "AU",
    "pháp": "FR",
    "ý": "IT",
    "đức": "DE",
    "malaysia": "MY",
    "indonesia": "ID",
    "indo": "ID",
    "ấn độ": "IN",
    "new zealand": "NZ",
    "canada": "CA",
    "tây ban nha": "ES",
    "bỉ": "BE",
}

_IGNORED_VENDORS: set[str] = {
    "khác",
    "muối",
    "n/a",
    "na",
    "oem",
    "none",
    "null",
    "vinbar",
    "vinbar academy",
    "nhận in logo ly",
    "in màng dán miệng ly cốc",
    "in logo lên ly giấy/nhựa",
    "máy pha cà phê espresso+latte",
    "máy xay cà phê mini 600n",
    "nguyên liệu pha chế",
    "bột",
    "trà",
    "trà thái",
    "siro",
    "sinh tố",
    "nhiệt kế",
    "xúc đá",
    "lọ rắc bột",
    "tạp dề coffee",
    "khô ngũ vị",
    "bút vẽ latte",
    "bếp chiên nhúng đôi",
    "bếp chiên nhúng đơn",
    "bộ khuôn rắc bột",
    "chổi chasen đánh matcha",
    "jigger nhựa",
    "jigger đong định lượng",
    "mozzarella",
    "muôi mỏ vịt",
    "muối hồng himalaya",
    "nồi ủ trân châu",
    "phin pha cafe",
    "ray lọc inox",
    "túi vải lọc trà",
    "whipper",
    "hc 600",
    "frappe",
    "golden",
    "uji",
}

_NON_BRAND_VENDOR_PAT = re.compile(
    r"(?:^|\b)(?:máy\s|khay\s|muỗng\s|ống\s*hút|màn\s*hình|vỏ\s*bánh|in\s*phiếu|bột\s*béo|bột\s*cacao|bột\s*trà\s*xanh|matcha\s*đài\s*loan|hạt\s*chia|nhãn\s*ngâm|vải\s*ngâm|xí\s*muội|đậu\s*đỏ|gia\s*thintủ|đường\s*sạch|thạch\s*kim\s*cương|thảm\s*bar|khóa\s*học|combo\s|bán\s*\d|ram\s*\d|\d+x\d+|(\d+\s*(?:kg|g|gr|ml|l|cái|ngăn|bịch|hộp|gói|lon)\b)|\(|\")",
    re.IGNORECASE,
)

_VENDOR_BRAND_ALIASES: dict[str, str] = {
    "siro ding fong": "Ding Fong",
    "trà lộc phát": "Lộc Phát",
    "trà phúc long": "Phúc Long",
    "phúc long": "Phúc Long",
    "trà cozy": "Cozy",
    "cozy": "Cozy",
    "gelatin ewald": "Ewald",
    "soda water schweppes": "Schweppes",
    "whipping cream anchor": "Anchor",
    "đào ngâm kronos": "Kronos",
    "đào ngâm rhodes": "Rhodes",
    "đường an khe": "An Khê",
    "thạch dừa coco jelly": "Coco Jelly",
    "hershev's": "Hershey's",
    "clock&clock": "Lock&Lock",
    "nimalux": "Namilux",
    "zestty": "Zesty",
    "zesty": "Zesty",
    "gemilai": "Gemilai",
    "rich’s": "Rich's",
    "golden farm": "Golden Farm",
    "torani": "Torani",
    "teisseire": "Teisseire",
    "davinci": "DaVinci",
    "monin": "Monin",
    "maulin": "Maulin",
    "ahmad": "Ahmad",
    "berrino": "Berrino",
    "dilmah": "Dilmah",
    "benuscream": "BENUSCream",
    "toppingreen": "TOPPINGREEN",
    "unibar": "UNIBAR",
    "omninblend": "Omniblend",
    "bari smate": "BARISMATE",
}

_PAREN_CARTON_RE = re.compile(r"\([^)]*(?:thùng|/t\b|gói/|chai/|hộp/|lon/|bịch/|kg/thùng|mua\s+\d+)[^)]*\)", re.IGNORECASE)
_UNPAREN_CARTON_RE = re.compile(r"\d+\s*(?:gói|chai|lon|hộp|bịch|cây|túi|hũ|hủ|cái|ly)\s*/\s*(?:thùng|lốc|cây)", re.IGNORECASE)
_CARTON_INNER_UNIT_RE = re.compile(r"\d+\s*(chai|gói|hộp|lon|bịch|hũ|hủ|túi|lọ)\s*/\s*(?:thùng|t\b)", re.IGNORECASE)
_MULTIPACK_COUNT_FIRST_RE = re.compile(r"(?<!\d)(\d+)\s*(?:túi|gói|hũ|hộp|lon|chai)\s*[*×x]\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l)(?=$|[\s).,;/|*×x+\-])", re.IGNORECASE)
_MULTIPACK_SIZE_FIRST_RE = re.compile(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l)\s*[*×x]\s*(\d+)\s*(?:túi|gói|viên|cái|hũ|hộp|lon|chai)?(?=$|[\s).,;/|*×x+\-])", re.IGNORECASE)
_RANGE_CAND_RE = re.compile(
    r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l)?\s*[-–~]\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l)(?=$|[\s).,;/|*×x+\-])",
    re.IGNORECASE,
)
# Critical: use Unicode-safe trailing delimiter (NOT [^a-zA-Z]!) so Vietnamese "25 GÓI", "6 LƯỠI", "100 LÁ" never match g/l!
_SIZE_RE = re.compile(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l)(?=$|[\s).,;/|*×x+\-])", re.IGNORECASE)
_EQUIPMENT_RE = re.compile(r"^\s*(?:máy\s|nồi\s|lò\s|tủ\s|bình\s|phin\s|cân\s)", re.IGNORECASE)


def _clean_ws(s: str | None) -> str:
    if not s:
        return ""
    return re.sub(r"\s+", " ", html.unescape(s).replace("\xa0", " ")).strip()


def _norm_net_unit(u_raw: str) -> str:
    low = u_raw.lower()
    if low in ("gr", "gam", "g"):
        return "g"
    if low == "kg":
        return "kg"
    if low == "ml":
        return "ml"
    return "l"


def _extract_vendor_brand_origin(vendor: str | None) -> tuple[str | None, str | None]:
    v = _clean_ws(vendor)
    if not v:
        return None, None
    vl = v.lower()
    if vl in _VENDOR_COUNTRY_TO_ISO2:
        return None, _VENDOR_COUNTRY_TO_ISO2[vl]
    if vl in _VENDOR_BRAND_ALIASES:
        return _VENDOR_BRAND_ALIASES[vl], None
    if vl in _IGNORED_VENDORS or len(v) < 2:
        return None, None
    # Reject pasted product descriptions / equipment specs / country-suffixed generic labels in Haravan vendor.
    if _NON_BRAND_VENDOR_PAT.search(v) or len(v.split()) > 4:
        # Check if vendor contains exactly 1 explicit country hint (e.g., "BỘT BÉO MALAYSIA").
        hits = {code for k, code in _VENDOR_COUNTRY_TO_ISO2.items() if k != "thái" and re.search(rf"(?<!\w){re.escape(k)}(?!\w)", vl)}
        if not hits and re.search(r"(?<!\w)thái(?:\s+lan)?(?!\w)", vl) and "cắt thái" not in vl:
            hits.add("TH")
        return None, (next(iter(hits)) if len(hits) == 1 else None)
    return v[:120], None


def _is_true_weight_range(text: str, m: re.Match[str]) -> bool:
    prefix = text[max(0, m.start() - 10):m.start()].lower()
    if "phi" in prefix or re.search(r"\bby\s*$", prefix):
        return False
    a_str = m.group(1).replace(",", ".")
    b_str = m.group(3).replace(",", ".")
    if a_str.startswith("0") and not a_str.startswith("0."):
        return False  # SKU code like 018-2000ML
    a, b = float(a_str), float(b_str)
    if a <= 0 or b <= a:
        return False
    # True weight ranges stay reasonably proportional (e.g., 1-1.5kg, 100g-1kg <= 10x), unlike "15 - 500G" or "98 - 550ML"!
    return (b / a) <= 4.0 or (m.group(2) is not None and (b * (1000 if m.group(4).lower() == "kg" else 1)) / (a * (1000 if m.group(2).lower() == "kg" else 1)) <= 10.0)


def _extract_unit_and_size(prod_title: str, variant_title: str | None) -> tuple[str, float | None, str | None]:
    v_label = _clean_ws(variant_title)
    has_v = bool(v_label and v_label.lower() != "default title")
    primary = v_label if has_v and _SIZE_RE.search(v_label) else prod_title

    # Explicit wholesale carton sale ("BÁN NGUYÊN THÙNG") -> carton, do NOT store single-item net weight!
    if re.search(r"bán\s+nguyên\s+thùng", primary, re.IGNORECASE):
        return "carton", None, None

    # Save inner single-item unit hint from "(12 CHAI/THÙNG)" before stripping carton specs!
    inner_unit_hint: str | None = None
    mc = _CARTON_INNER_UNIT_RE.search(primary)
    unit_map = {
        "thùng": "carton",
        "chai": "bottle",
        "lọ": "jar",
        "hũ": "jar",
        "hủ": "jar",
        "lon": "can",
        "hộp": "box",
        "gói": "pack",
        "túi": "bag",
        "bịch": "bag",
        "can": "pail",
        "cuộn": "roll",
        "khay": "tray",
        "bộ": "set",
        "set": "set",
    }
    if mc:
        inner_unit_hint = unit_map.get(mc.group(1).lower())

    cleaned = _UNPAREN_CARTON_RE.sub(" ", _PAREN_CARTON_RE.sub(" ", primary))
    # Guard substring traps: "TÀU HŨ"/"TÀU HỦ" (tofu) != "hũ"/"hủ" (jar), and "TRÀ TÚI LỌC" != "bag"!
    unit_scan = re.sub(r"tàu\s+h[ũủ]", " ", cleaned, flags=re.IGNORECASE)
    unit_scan = re.sub(r"trà\s+túi\s+lọc|\d+\s*(?:túi|gói)\s*[*×x]", " ", unit_scan, flags=re.IGNORECASE)

    unit = "pcs"
    # Promo unit ("MUA 12 CHAI GIẢM 2K/CHAI") is the strongest explicit selling-unit signal on Vinbar!
    mp = _PROMO_UNIT_RE.search(prod_title) or _PROMO_UNIT_RE.search(primary)
    if mp:
        unit = unit_map.get(mp.group(1).lower(), "pcs")
    else:
        low = unit_scan.lower()
        for vn_u, code in unit_map.items():
            if re.search(rf"(?<!\w){vn_u}(?!\w)", low):
                unit = code
                break
        if unit == "pcs" and inner_unit_hint:
            unit = inner_unit_hint

    # Equipment/machine/empty-container capacities (e.g., "MÁY LÀM ĐÁ 150KG", "LON NHỰA UNIBAR 700ML") are NOT food net weights!
    if _EQUIPMENT_RE.search(prod_title) or is_empty_container_or_machine(prod_title) or unit == "carton":
        return unit, None, None

    # Multi-sachet packs ("50 TÚI x 2G", "17GR x 18 GÓI", or "GÓI 10GR 800 GÓI")
    m1 = _MULTIPACK_COUNT_FIRST_RE.search(primary)
    if m1:
        cnt = int(m1.group(1))
        per = float(m1.group(2).replace(",", "."))
        return unit, round(cnt * per, 4), _norm_net_unit(m1.group(3))
    m_sep_cnt = re.search(
        r"(?:gói|túi)\s+(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l)\s+(\d+)\s*(?:gói|túi)\b",
        cleaned,
        re.IGNORECASE,
    )
    if m_sep_cnt:
        per = float(m_sep_cnt.group(1).replace(",", "."))
        cnt = int(m_sep_cnt.group(3))
        return unit, round(cnt * per, 4), _norm_net_unit(m_sep_cnt.group(2))
    m2 = _MULTIPACK_SIZE_FIRST_RE.search(cleaned)
    if m2 and any(w in m2.group(0).lower() for w in ("túi", "gói", "viên")):
        per = float(m2.group(1).replace(",", "."))
        cnt = int(m2.group(3))
        return unit, round(cnt * per, 4), _norm_net_unit(m2.group(2))

    # Guard true weight ranges only (do not drop "018-2000ML", "15 - 500G", "98 - 550ML").
    for rm in _RANGE_CAND_RE.finditer(cleaned):
        if _is_true_weight_range(cleaned, rm):
            return unit, None, None

    ms = _SIZE_RE.search(cleaned)
    if not ms:
        return unit, None, None
    val = float(ms.group(1).replace(",", "."))
    return unit, val, _norm_net_unit(ms.group(2))


class VinbarAdapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records (per-variant) from https://vinbar.vn/ (TP.HCM)."""

    source_platform = "vinbar"
    source_type = SourceType.PUBLIC_WEB_API
    # Verified verbatim on https://vinbar.vn/pages/chinh-sach-ban-hang: "Giá bán đã bao gồm thuế VAT." (NO % rate!).
    source_price_includes_vat = True

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payloads_for_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        prod_title = _clean_ws(raw_record.get("title"))
        raw_type = _clean_ws(raw_record.get("product_type")) or None
        mapped_cat = VINBAR_CATEGORY_MAP.get(raw_type.lower()) if raw_type else None
        # Title-level overrides for equipment/office/syrup/tea/topping single-product Haravan types
        if re.search(r"(?:vòi\s+xịt|đèn\s+khò|bình\s+làm\s+kem|bình\s+đun|máy\s+xay|máy\s+làm\s+đá|máy\s+định\s+lượng|lò\s+nướng)", prod_title, re.IGNORECASE):
            mapped_cat = "kitchen_equipment"
        elif re.search(r"(?:loa\s+thông\s+báo\s+chuyển\s+khoản|chân\s+đũa\s+inox.*menu\s+đèn\s+led|máy\s+(?:in|tin)\s+(?:nhiệt|tem\s+nhãn).*ipos|máy\s+tính\s+tiền\s+cầm\s+tay\s+pos)", prod_title, re.IGNORECASE):
            mapped_cat = "office_household"
        elif re.search(r"\bgas\s+(?:làm\s+)?(?:soda|kem|co2|n2o)\b", prod_title, re.IGNORECASE):
            mapped_cat = "kitchen_consumable"
        elif mapped_cat is None and re.search(r"^(?:siro|sinh\s+tố|puree)\b", prod_title, re.IGNORECASE):
            mapped_cat = "syrup_puree"
        elif mapped_cat is None and re.search(r"^(?:trân\s+châu|thạch)\b", prod_title, re.IGNORECASE):
            mapped_cat = "topping_bubble_tea"
        elif mapped_cat is None and re.search(r"^đào\s+ngâm\b", prod_title, re.IGNORECASE):
            mapped_cat = "canned_veg_fruit"
        elif mapped_cat is None and re.search(r"^đường\s+nâu\b", prod_title, re.IGNORECASE):
            mapped_cat = "sugar_sweetener"

        brand_name, vendor_origin_iso = _extract_vendor_brand_origin(raw_record.get("vendor"))
        # HG-BRAND-07: verified title brand overrides mismatched Shopify vendor!
        for pat, canonical in _TITLE_VENDOR_CONFLICT_OVERRIDES:
            if pat.search(prod_title):
                brand_name = canonical
                break
        if brand_name is None:
            for pat, canonical in _TITLE_BRAND_PATTERNS:
                if pat.search(prod_title):
                    brand_name = canonical
                    break
        brand_status = "branded" if brand_name else "unbranded"

        # HG-ORIGIN-01: explicit "Xuất xứ:" in body_html (manufacturing country first!) ALWAYS beats vendor country!
        body_txt = re.sub(r"<br\s*/?>|</p>|</li>", "\n", str(raw_record.get("body_html") or ""), flags=re.IGNORECASE)
        body_txt = html.unescape(re.sub(r"<[^>]+>", " ", body_txt))
        origin_iso: str | None = None
        origin_region: str | None = None
        mo = _ORIGIN_HTML_RE.search(body_txt)
        if mo:
            raw_o = re.sub(r"\s+", " ", mo.group(1).replace("\xa0", " ")).strip(" .;,")
            if raw_o:
                raw_o = re.split(r"\s+Free\s+miễn\s+phí", raw_o, maxsplit=1, flags=re.IGNORECASE)[0].strip(" .;,")
                origin_region = unicodedata.normalize("NFC", raw_o)[:160]
                origin_iso = resolve_manufacturing_origin_iso2(raw_o)
        if origin_iso is None:
            origin_iso = vendor_origin_iso or resolve_manufacturing_origin_iso2(prod_title)
        handle = str(raw_record.get("handle") or "").strip()
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        variants = raw_record.get("variants") or []
        if not variants:
            return []
        payloads: list[dict[str, Any]] = []
        for v in variants:
            vid = str(v["id"])
            v_title = _clean_ws(v.get("title"))
            display_name = prod_title if not v_title or v_title.lower() == "default title" else f"{prod_title} — {v_title}"
            unit, net_val, net_unit = _extract_unit_and_size(prod_title, v_title)
            if unit == "bag" and re.search(r"túi\s+lọc", prod_title, re.IGNORECASE) and re.search(r"túi\s+lọc\s*/\s*hộp", body_txt, re.IGNORECASE):
                unit = "box"

            raw_p_val = v.get("price")
            raw_price: int | str | None = None
            if raw_p_val is not None and str(raw_p_val).strip() != "":
                d = Decimal(str(raw_p_val))
                if d > 0:
                    raw_price = int(d) if d == d.to_integral_value() else str(d.normalize())

            price_incl_vat: bool | None = True if raw_price is not None else None
            url = f"https://vinbar.vn/products/{handle}?variant={vid}" if handle else f"https://vinbar.vn/products/{pid}"

            payloads.append(
                {
                    "supplier": VINBAR_SUPPLIER,
                    "distributor": VINBAR_SUPPLIER,
                    "category_code": mapped_cat,
                    "product_name": display_name,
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
                        "platform": "vinbar_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"VB-{pid}-{vid}",
                        "raw_category": raw_type,
                        "url": url,
                        "api_endpoint": "https://vinbar.vn/collections/all/products.json",
                        "price_includes_vat": price_incl_vat,
                        "raw_price": raw_price,
                        "fetched_at": fetched_iso,
                        "http_status": 200,
                    },
                }
            )
        return payloads

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        rows = self.to_raw_payloads_for_product(raw_record)
        if not rows:
            raise ValueError(f"Vinbar product {raw_record.get('id')} has no variants")
        return rows[0]

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
