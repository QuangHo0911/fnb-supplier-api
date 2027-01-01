from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..normalize import normalize_brand_slug
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified directly from https://organicfood.vn/pages/lien-he and footer
# (Công ty CP Vạn Sơn Thịnh Phát, GPDKKD/MST 0313701476, 93 Trần Não, TP Thủ Đức / Q.2, TP.HCM).
# 0 public VAT disclosure on checked pages, /cart, or /checkout -> price_includes_vat=None (SP-02).
ORGANICFOOD_SUPPLIER: dict[str, Any] = {
    "name": "Organicfood.vn (Công ty CP Vạn Sơn Thịnh Phát)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "93 Trần Não, Phường Bình An, Quận 2, TP. Hồ Chí Minh",
    "phone": "+842873071088",
    "secondary_phones": ["+84931771088", "+84969421088"],
    "website_url": "https://organicfood.vn",
    "source_platform": "organicfood",
    "source_supplier_id": "organicfood-hcm",
}

_HOUSE_VENDOR_LOWERS: frozenset[str] = frozenset({
    "organicfood.vn", "orgnaicfood.vn", "organicfood", "organic food",
})
_INVALID_VENDOR_LOWERS: frozenset[str] = frozenset({
    "khác", "other", "n/a", "đang cập nhật", "việt nam", "mỹ", "úc", "nhật bản", "hàn quốc", "pháp", "đức", "ý",
})

_CANONICAL_VENDOR_BY_SLUG: dict[str, str] = {
    "bob-s-red-mill": "Bob's Red Mill",
    "dace": "DACE",
    "english-tea-shop": "English Tea Shop",
    "il-nutrimento": "Il Nutrimento",
    "naturgreen": "NaturGreen",
    "seaprodex": "Seaprodex",
    "sunny-fram": "Sunny Fram",
}

_TITLE_BRAND_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\btranzalpine\b", "TranzAlpine"),
    (r"\bbếp\s+o\b", "Bếp O"),
    (r"\bnaturgreen\b", "NaturGreen"),
    (r"\baltavie\b", "Altavie"),
    (r"\baustralia['’]s\s+own\b", "Australia's Own"),
    (r"\bmantova\b", "Mantova"),
    (r"\bvinasamex\b", "Vinasamex"),
    (r"\bhoa\s+nắng\b", "Hoa Nắng"),
    (r"\bnobi\s+nobi\b", "Nobi Nobi"),
    (r"\bfuwa3e\b", "Fuwa3e"),
    (r"\bsahu\b", "Sahu"),
    (r"\bsottolestelle\b|\b-\s*sotto\b|\bsotto\b", "Sottolestelle"),
    (r"\bpure\s+origins?\b", "Pure Origin"),
    (r"\bmennosato\b", "MenNoSato"),
    (r"\bbích\s+chi\b", "Bích Chi"),
    (r"\bliguori\b", "Liguori"),
    (r"\briso\s+scotti\b", "Riso Scotti"),
    (r"\byo['’]v\b", "Yo'v"),
    (r"\btwilight\s+juice\b", "Twilight Juice"),
)

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\bviệt nam\b|\bvietnam\b|\bđà lạt\b|\blâm đồng\b|\bđồng nai\b|\btiền giang\b|\bbến tre\b|\btây ninh\b|\bcần thơ\b|\bhưng yên\b|\bđắk lắk\b|\ban giang\b|\bhà nam\b|\bcần giờ\b", "VN"),
    (r"\bnhật bản\b|\bnhật\b|\bjapan\b", "JP"),
    (r"\bhàn quốc\b|\bkorea\b", "KR"),
    (r"\bthái lan\b|\bthailand\b", "TH"),
    (r"\búc\b|\baustralia[n]?\b", "AU"),
    (r"\bnew\s*zealand\b", "NZ"),
    (r"\bpháp\b|\bfrance\b", "FR"),
    (r"\bý\b|\bitaly\b", "IT"),
    (r"\bđức\b|\bgermany\b", "DE"),
    (r"\bđan mạch\b|\bdenmark\b", "DK"),
    (r"\bba lan\b|\bpoland\b", "PL"),
    (r"\bhà lan\b|\bnetherlands\b", "NL"),
    (r"\bhy lạp\b|\bgreece\b", "GR"),
    (r"\btây ban nha\b|\bspain\b", "ES"),
    (r"\btrung quốc\b|\bchina\b", "CN"),
    (r"\bđài loan\b|\btaiwan\b", "TW"),
    (r"\bmalaysia\b", "MY"),
    (r"\bindonesia\b", "ID"),
    (r"\bcanada\b", "CA"),
    (r"\bchile\b", "CL"),
    (r"\bnam phi\b|\bsouth africa\b", "ZA"),
    (r"\bperu\b", "PE"),
    (r"\bấn độ\b|\bindia\b", "IN"),
    (r"\banh\b|\buk\b|\bscotland\b", "GB"),
    (r"(?<!cẩm\s)(?<!xã\s)\bmỹ\b|\busa\b|\bhoa kỳ\b", "US"),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_organicfood_non_fnb(name: str, raw_cat: str | None) -> bool:
    rc = (raw_cat or "").lower().strip()
    low = name.lower()
    if rc in ("chăm sóc cơ thể", "sách", "gói thành viên"):
        return True
    if any(k in low for k in (
        "tinh dầu", "dầu gội", "dầu xả", "gel tắm", "sữa tắm", "súc miệng", "kem đánh răng",
        "bàn chải", "tinh chất hữu cơ", "trẻ hóa da đầu", "rụng tóc", "dung dịch vệ sinh",
        "xịt thơm", "sáp thơm", "nước hoa", "mỹ phẩm", "kem dưỡng", "serum ",
        "dầu massage", "dầu thoa giữ ấm", "gel vệ sinh răng miệng", "nước rửa tay",
        "nhang ", "gói thành viên", "thùng carton organicfood", "túi giấy organicfood",
        "toàn cảnh dinh dưỡng", "hành trình bánh xe y học", "chăm sóc sức khoẻ không dùng thuốc",
        "bí mật dinh dưỡng cho sức khoẻ toàn diện",
    )):
        return True
    return False


def _extract_origin(body_html: str | None) -> str | None:
    if not body_html:
        return None
    txt = _clean_text(body_html)
    m = re.search(r"xuất\s*xứ\s*[:\-]\s*([^\n\r.,;|]{2,40})", txt, re.I)
    if not m:
        return None
    frag = m.group(1).lower()
    if re.search(_ORIGIN_MAP[0][0], frag):
        return "VN"
    best: tuple[int, str] | None = None
    for pat, code in _ORIGIN_MAP[1:]:
        mm = re.search(pat, frag)
        if mm and (best is None or mm.start() < best[0]):
            best = (mm.start(), code)
    return best[1] if best else None


def _resolve_brand(raw_vendor: str | None, product_name: str, is_packaged: bool | None) -> tuple[str | None, str]:
    v = _clean_text(raw_vendor)
    vl = v.lower()
    if v and vl not in _INVALID_VENDOR_LOWERS:
        if vl in _HOUSE_VENDOR_LOWERS:
            if is_packaged is True:
                return "Organicfood.vn", "house_brand"
            return None, "unbranded"
        slug = normalize_brand_slug(v)
        if slug in _CANONICAL_VENDOR_BY_SLUG:
            return _CANONICAL_VENDOR_BY_SLUG[slug], "branded"
        return v, "branded"

    if is_packaged is True:
        low = product_name.lower()
        for pat, label in _TITLE_BRAND_PATTERNS:
            if re.search(pat, low):
                return label, "branded"
    return None, "unbranded"


def _classify_category(name: str, ptype: str) -> tuple[str, bool | None]:
    low = name.lower()
    pt = ptype.lower().strip()

    # Household / cleaning (Fuwa3e etc.)
    if pt == "chăm sóc nhà cửa" or "fuwa3e" in low or any(k in low for k in ("nước xả vải", "túi giặt", "nước giặt", "nước rửa chén", "muối rửa chén", "vệ sinh bồn cầu", "ngâm rửa thực phẩm", "hỗ trợ xả & làm bóng", "nước lau sàn", "tẩy rửa")):
        return "cleaning_supplies", True

    # Frozen produce BEFORE fresh veg/fruit
    if pt == "trái cây đông lạnh" or ("đông lạnh" in low and any(k in low for k in ("táo", "kiwi", "cải xoăn", "việt quất", "dâu", "xoài", "hỗn hợp"))):
        return "frozen_produce", True

    # Specific dish/snack overrides BEFORE fresh_vegetable / fresh_meat substring checks!
    if "đậu gà" in low:
        return "dried_legume_nut", True
    if any(k in low for k in ("mì ý", "mì rau củ", "mỳ sợi", "spaghetti", "pasta")):
        return "noodle_pasta", True
    if "bánh bao" in low or "pizza " in low:
        return "frozen_prepared_food", True
    if "bánh gạo" in low or "bánh trung thu" in pt or pt == "kẹo organic":
        return "bread_bakery", True
    if "bột cải kale" in low:
        return "other_packaged", True
    if "rong biển" in low or "nori" in low:
        return "dried_seaweed", True
    # Teas & sauces BEFORE substring traps ("Trà Đỏ Vị Rượu Vang", "Trà hoa bụp giấm", "Nước chấm mật thốt nốt")
    if any(k in low for k in ("trà xanh ceylon", "trà đỏ vị rượu vang", "trà hoa bụp giấm")):
        return "coffee_tea", True
    if "nước chấm" in low:
        return "sauce_condiment", True
    if "rượu vang" in low:
        return "alcohol_spirits", True
    if "trứng cút" in low or "trứng gà" in low:
        return "fresh_egg", False
    if "vịt xiêm" in low:
        return "fresh_poultry", False
    if "tỏi cô đơn" in low:
        return "fresh_vegetable", False

    # Oils, vinegars, sauces, sweeteners, pickled, tea
    if any(k in low for k in ("dầu oliu", "dầu ô liu", "dầu olive", "extra virgin olive", "dầu trái bơ", "dầu mè", "dầu hạt lanh")):
        return "specialty_oil", True
    if any(k in low for k in ("dầu đậu phộng", "dầu hướng dương", "dầu ăn", "dầu dừa")):
        return "cooking_oil", True
    if "giấm táo" in low or ("giấm hữu cơ" in low and "bụp giấm" not in low):
        return "vinegar_cooking_wine", True
    if any(k in low for k in ("tương miso", "hoisin sauce", "tương đen ngọt")):
        return "sauce_condiment", True
    if any(k in low for k in ("mạch nha", "mật thốt nốt", "đường dừa", "đường viên")):
        return "sugar_sweetener", True
    if any(k in low for k in ("củ kiệu muối", "dưa cải muối", "hành tím muối", "kim chi", "trái olive")):
        return "pickled_preserved", True

    if pt == "rau lá hữu cơ" or pt == "củ quả hữu cơ":
        return "fresh_vegetable", False
    if pt == "nấm":
        if "khô" in low or "mộc nhĩ" in low:
            return "dried_legume_nut", True
        return "fresh_mushroom", False
    if pt in ("trái cây nhập khẩu", "trái cây việt", "trái cây"):
        return "fresh_fruit", False
    if pt == "thịt gia cầm":
        if "đông lạnh" in low:
            return "frozen_meat", True
        return "fresh_poultry", False
    if pt in ("thịt heo hữu cơ", "thịt bò tơ tây ninh"):
        return "fresh_meat", False
    if pt in ("thuỷ sản", "hải sản"):
        if "khô" in low:
            return "processed_seafood", True
        return "fresh_seafood", False
    if pt in ("sữa tươi", "sữa hạt", "sữa chua"):
        return "milk_cream", True
    if pt == "phô mai":
        return "butter_cheese", True
    if pt in ("cà phê", "trà"):
        return "coffee_tea", True
    if pt in ("nước ép hữu cơ", "đồ uống hữu cơ"):
        return "beverage_rtd", True
    if pt in ("mật ong", "mật & syrup"):
        if "syrup" in low or "siro" in low:
            return "syrup_puree", True
        return "sugar_sweetener", True
    if pt in ("mì bún miến", "mì & nui cho bé"):
        return "noodle_pasta", True
    if pt in ("gạo hữu cơ", "ngũ cốc"):
        return "rice_grain", True
    if pt in ("các loại hạt hữu cơ", "các loại hạt sỉ"):
        return "dried_legume_nut", True
    if pt == "nguyên liệu làm bánh":
        return "flour_starch", True
    if pt == "gia vị":
        if any(k in low for k in ("nước mắm", "nước tương", "tương ớt", "tương cà", "xốt", "sốt ", "mắm ", "dầu hào")):
            return "sauce_condiment", True
        if any(k in low for k in ("dầu ô liu", "dầu oliu", "dầu olive", "dầu mè")):
            return "specialty_oil", True
        if any(k in low for k in ("dầu ăn", "dầu dừa")):
            return "cooking_oil", True
        if any(k in low for k in ("giấm", "dấm")):
            return "vinegar_cooking_wine", True
        if any(k in low for k in ("hạt nêm", "bột nêm")):
            return "seasoning_powder", True
        if any(k in low for k in ("đường ", "mật ")):
            return "sugar_sweetener", True
        if "muối" in low:
            return "salt", True
        if "tiêu" in low:
            return "pepper", True
        return "spice_dry", True
    if pt in ("trái cây sấy khô", "superfood", "chế biến sẵn", "bếp org - ready to eat", "thực phẩm chay", "hộp quà tết", "hộp quà", "nguyên, phụ liệu", "ăn dặm cho bé", "thực phẩm chức năng"):
        return "other_packaged", True

    # Fresh fruit & produce keywords for Khác
    if any(k in low for k in ("bươi da xanh", "bưởi da xanh", "mít đỏ indo", "nhãn xuồng", "xoài hữu cơ", "kiwi xanh organic", "đu đủ mini", "giỏ quà trái cây")):
        return "fresh_fruit", False
    if any(k in low for k in ("cá ", "tôm ", "mực ")):
        return "fresh_seafood", False
    if any(k in low for k in ("bò ", "heo ")) and "mì ý" not in low:
        return "fresh_meat", False
    if any(k in low for k in ("rau ", "cải ", "xà lách", "cà chua", "khoai ")) and "bánh " not in low and "bột " not in low and "rau câu" not in low:
        return "fresh_vegetable", False
    return "other_packaged", True


def _parse_unit_and_content(name: str, variant_title: str) -> tuple[str, str | None, str | None]:
    vt = _clean_text(variant_title).lower()
    nm = _clean_text(name).lower()
    has_vt = bool(vt and vt != "default title")
    cands = ([vt] if has_vt else []) + [nm]

    for cand in cands:
        if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\s*[-–~]\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\b", cand):
            continue
        if re.search(r"(?:^\s*|\(\s*)kg\s*(?:\)|$)", cand) and not re.search(r"\d+\s*(?:kg|g|gr|ml|l)\b", cand):
            return "kg", "1", "kg"
        m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", cand)
        if m_kg:
            try:
                d = Decimal(m_kg.group(1).replace(",", "."))
                if Decimal("0.05") <= d <= Decimal("50"):
                    return ("kg" if d == Decimal("1") else "pack"), m_kg.group(1).replace(",", "."), "kg"
            except Exception:
                pass
        m_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\b", cand)
        if m_ml:
            return "bottle", m_ml.group(1).replace(",", "."), "ml"
        m_l = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:lít|lit|l)\b", cand)
        if m_l:
            try:
                d = Decimal(m_l.group(1).replace(",", "."))
                if Decimal("0.05") <= d <= Decimal("30"):
                    return "bottle", m_l.group(1).replace(",", "."), "l"
            except Exception:
                pass
        m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", cand)
        if m_g:
            try:
                d = Decimal(m_g.group(1).replace(",", "."))
                if Decimal("1") <= d <= Decimal("50000"):
                    return "pack", m_g.group(1).replace(",", "."), "g"
            except Exception:
                pass
    return "pcs", None, None


class OrganicFoodAdapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records from https://organicfood.vn (HCM)."""

    source_platform = "organicfood"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("title") or raw_record.get("name"))
        ptype = _clean_text(raw_record.get("product_type"))
        vendor_raw = raw_record.get("vendor")
        handle = str(raw_record.get("handle") or "").strip("/")
        url = f"https://organicfood.vn/products/{handle}" if handle else f"https://organicfood.vn/?p={pid}"
        origin_country = _extract_origin(raw_record.get("body_html"))
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        variants = raw_record.get("variants") or [{"id": pid, "title": "Default Title", "price": "0"}]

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

            category_code, is_packaged = _classify_category(vname, ptype)
            unit, nc_val, nc_unit = _parse_unit_and_content(parent_name, vt)
            brand, brand_status = _resolve_brand(vendor_raw, vname, is_packaged)
            out.append(
                {
                    "supplier": ORGANICFOOD_SUPPLIER,
                    "distributor": ORGANICFOOD_SUPPLIER,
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
                        "platform": "organicfood_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"OF-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://organicfood.vn/collections/all/products.json",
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
