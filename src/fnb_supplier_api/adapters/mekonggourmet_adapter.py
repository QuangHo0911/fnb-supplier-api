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

# Verified directly from https://mekonggourmet.com/pages/lien-he, /pages/chinh-sach-bao-mat,
# and /pages/lien-he-b2b (Công Ty TNHH Mekong Gourmet, 71B-73 Calmette, Q.1, TP.HCM).
# 0 public VAT disclosure on checked pages, /cart, or /checkout -> price_includes_vat=None (SP-02).
MEKONGGOURMET_SUPPLIER: dict[str, Any] = {
    "name": "Mekong Gourmet Market (Công Ty TNHH Mekong Gourmet)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "71B - 73 Đường Calmette, Phường Nguyễn Thái Bình, Quận 1, TP. Hồ Chí Minh",
    "phone": "1900088892",
    "secondary_phones": ["+84906867954", "+84909224198"],
    "website_url": "https://mekonggourmet.com",
    "source_platform": "mekonggourmet",
    "source_supplier_id": "mekonggourmet-hcm",
}

_CANONICAL_VENDOR_BY_SLUG: dict[str, str] = {
    "dh-foods": "Dh Foods",
    "dongwon": "Dongwon",
    "eufood": "EUFood",
    "jacob-s-creek": "Jacob's Creek",
    "leboucher": "LeBoucher",
    "president": "Président",
    "satori": "SATORI",
    "song-quan": "Song Quân",
    "song-q": "Song Quân",
}

_INVALID_VENDOR_LOWERS: frozenset[str] = frozenset({
    "khác", "other", "mekong gourmet", "mekong gourmet market", "n/a", "đang cập nhật",
    "mỹ", "new zealand", "việt nam", "hàn quốc", "nhật bản", "úc", "trung quốc", "pháp", "thái lan",
    "vị", "penne",
})

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\bviệt nam\b|\bvietnam\b|\bđà lạt\b|\blâm đồng\b|\bđồng nai\b|\btiền giang\b|\bbến tre\b|\bcần thơ\b", "VN"),
    (r"\bnhật bản\b|\bnhật\b|\bjapan\b", "JP"),
    (r"\bhàn quốc\b|\bkorea\b", "KR"),
    (r"\bthái lan\b|\bthailand\b", "TH"),
    (r"\búc\b|\baustralia\b", "AU"),
    (r"\bnew\s*zealand\b", "NZ"),
    (r"\bpháp\b|\bfrance\b", "FR"),
    (r"\bý\b|\bitaly\b", "IT"),
    (r"\bđức\b|\bgermany\b", "DE"),
    (r"\bđan mạch\b|\bdenmark\b", "DK"),
    (r"\bscotland\b|\banh quốc\b|\buk\b", "GB"),
    (r"\btây ban nha\b|\bspain\b", "ES"),
    (r"\btrung quốc\b|\bchina\b", "CN"),
    (r"\bđài loan\b|\btaiwan\b", "TW"),
    (r"\bmalaysia\b", "MY"),
    (r"\bindonesia\b", "ID"),
    (r"\bsingapore\b", "SG"),
    (r"\bcanada\b", "CA"),
    (r"\bchile\b", "CL"),
    (r"\bnam phi\b|\bsouth africa\b", "ZA"),
    (r"\bmỹ\b|\busa\b|\bhoa kỳ\b", "US"),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_mekonggourmet_non_fnb(name: str, raw_cat: str | None) -> bool:
    rc = (raw_cat or "").lower().strip()
    low = name.lower()
    if rc == "chăm sóc cơ thể":
        return True
    if any(k in low for k in (
        "sữa tắm", "dung dịch vệ sinh", "dầu gội", "dầu xả", "kem đánh răng",
        "bàn chải đánh răng", "khăn ướt tẩy trang", "xà bông", "nước rửa tay",
        "sữa rửa tay", "băng vệ sinh", "kem tẩy lông", "băng sơ cứu", "sáp thơm",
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
    best: tuple[int, str] | None = None
    for pat, code in _ORIGIN_MAP:
        mm = re.search(pat, frag)
        if mm and (best is None or mm.start() < best[0]):
            best = (mm.start(), code)
    return best[1] if best else None


def _clean_vendor(raw_vendor: str | None, product_name: str = "") -> str | None:
    v = _clean_text(raw_vendor)
    if v and v.lower() not in _INVALID_VENDOR_LOWERS:
        slug = normalize_brand_slug(v)
        if slug in _CANONICAL_VENDOR_BY_SLUG:
            return _CANONICAL_VENDOR_BY_SLUG[slug]
        return v
    low = product_name.lower()
    if "song quân" in low or "song quan" in low:
        return "Song Quân"
    if "fragata" in low:
        return "Fragata"
    if "snackviet" in low:
        return "SnackViet"
    if "casa rinaldi" in low:
        return "Casa Rinaldi"
    return None


def _classify_category(name: str, ptype: str, vendor: str | None) -> tuple[str, bool | None]:
    low = name.lower()
    pt = ptype.lower().strip()

    # Household / kitchen supplies
    if pt == "chăm sóc gia đình" or any(k in low for k in ("nước rửa chén", "nước lau nhà", "nước giặt", "nước lau sàn", "tẩy rửa")):
        if "giấy ăn" in low or "khăn giấy" in low:
            return "kitchen_consumable", True
        return "cleaning_supplies", True
    if any(k in low for k in ("giấy ăn", "khăn giấy", "màng bọc thực phẩm")):
        return "kitchen_consumable", True

    # Flavored almond/bread snacks & instant noodles BEFORE honey/sauce/kimchi flavor keywords!
    if "hbaf" in low:
        return "bread_bakery", True
    if low.startswith("mì ") or low.startswith("mì ly "):
        return "noodle_pasta", True

    # Honey & sugars BEFORE alcohol/coffee/spice (prevents "Pure Origin" honey -> gin, "Cà phê" honey -> coffee_tea!)
    if pt in ("mứt, mật ong",) or any(k in low for k in ("mật ong", "đường mía", "đường que", "đường cát", "đường phèn", "đường nâu", "đường vàng", "đường tinh luyện", "mứt ")):
        return "sugar_sweetener", True

    # Ice cream BEFORE coffee_tea ("Kem Trà Xanh"), excluding "Kem Sữa" (dairy spray cream)!
    if (pt == "kem" or low.startswith("kem ")) and not low.startswith("kem sữa"):
        return "other_packaged", True

    # Fresh produce name overrides BEFORE bakery/chocolate ("Cà chua cherry socola"!)
    if "cà chua" in low or any(k in low for k in ("salad ", "rau muống", "cải ", "xà lách", "dưa leo", "bắp non", "bí nụ", "khoai lang", "cà rốt", "hành tây", "súp lơ", "ngưu bàng", "rau dền", "rau ngót", "rau rừng")):
        return "fresh_vegetable", vendor is not None
    if any(k in low for k in ("hành lá", "húng cây", "húng quế", "rau om", "ngò rí", "tía tô")):
        return "fresh_herb", vendor is not None
    if "chanh không hạt" in low or "tắc tươi" in low or "chanh vàng" in low:
        return "fresh_fruit", vendor is not None
    if "nấm " in low and "khô" in low:
        return "dried_legume_nut", True
    if "nấm " in low:
        return "fresh_mushroom", vendor is not None

    # Alcohol (strict word boundaries! NEVER match "gin" inside "Origin"!)
    if pt in ("rượu mạnh",) or re.search(r"\b(?:rượu|cognac|whisky|whiskey|vodka|gin|rum|soju|bia)\b", low):
        return "alcohol_spirits", True

    # Eggs (salted vs fresh)
    if "trứng vịt muối" in low or "trứng muối" in low:
        return "pickled_preserved", True
    if any(k in low for k in ("trứng gà", "trứng vịt", "trứng cút")):
        return "fresh_egg", vendor is not None

    # Milk / plant milk BEFORE bakery ("Sữa hạnh nhân Chocolate"!)
    if any(k in low for k in ("sữa đặc", "sữa tươi", "sữa chua", "sữa hạt", "sữa đậu nành", "sữa yến mạch", "sữa hạnh nhân", "sữa 9 loại hạt", "whipping cream", "cooking cream", "kem sữa")):
        return "milk_cream", True

    # Beverages
    if pt == "đồ uống" or any(k in low for k in ("nước tinh khiết", "kombucha", "nước ngọt", "nước suối", "nước khoáng", "nước ép", "nước tăng lực", "coca", "pepsi", "sprite", "trà xanh không độ", "nước yến")):
        return "beverage_rtd", True

    # Sauces & broth concentrates BEFORE noodle_pasta / butter_cheese ("Nước cốt bún", "Sốt Phô Mai", "Xì dầu", "Dầu ớt")
    if any(k in low for k in (
        "nước cốt bún", "nước cốt hủ tiếu", "nước cốt phở", "nước mắm", "nước tương", "xì dầu",
        "tương ớt", "tương cà", "tương đen", "tương trụ hầu", "dầu hào", "dầu ớt",
        "xốt", "sốt ", "nước chấm", "mắm tôm", "mắm ruốc", "mắm nêm", "sa tế", "mù tạt", "mayonnaise",
    )):
        return "sauce_condiment", True

    # Pickled / preserved
    if any(k in low for k in ("kim chi", "hành ngâm", "nụ bạch hoa ngâm", "quả oliu", "ô liu")):
        return "pickled_preserved", True

    # Noodles BEFORE rice_grain ("Bánh canh gạo", "Bánh phở") and BEFORE sauce ("Mì Sa Tế"!)
    if any(k in low for k in ("mì ", "mi indomie", "spaghetti", "pasta", "nui ", "hủ tiếu", "bún ", "miến ", "phở khô", "bánh phở", "bánh canh")):
        if not any(k in low for k in ("bánh mì", "gia vị ", "xốt ", "sốt ", "bột mì")):
            return "noodle_pasta", True

    # Canned beans / veg / coconut milk
    if any(k in low for k in ("nước cốt dừa", "đậu sốt cà", "đậu đỏ giaguaro", "chick peas", "cá hộp", "cá ngừ hộp", "pate", "bắp hộp")):
        return "canned_veg_fruit", True

    # Frozen prepared foods (before cheese/seaweed!)
    if any(k in low for k in ("gà cuộn rong biển", "corndog", "hàu phô mai", "bánh xếp mandu", "chả giò", "há cảo", "nem nướng", "cánh gà chiên", "gà nugget")):
        return "frozen_prepared_food", True

    # Tea & coffee
    if pt == "trà" or any(k in low for k in ("cà phê", "trà túi lọc", "trà lài", "trà xanh ", "trà đen", "trà ô long", "matcha")):
        return "coffee_tea", True

    # Butter & cheese (exclude peanut butter & cheese-flavored crackers)
    if "bơ đậu phộng" in low:
        return "other_packaged", True
    if "bánh " in low or "kẹo " in low or "snack" in low or "hạnh nhân" in low:
        return "bread_bakery", True
    if pt in ("bơ", "phô mai") or any(k in low for k in ("phô mai", "bơ lạt", "bơ mặn", "bơ thực vật", "bơ động vật", "cheese", "cream cheese", "butter")):
        return "butter_cheese", True

    # Oils
    if "dầu ô liu" in low or "dầu oliu" in low or "dầu olive" in low or "dầu mè" in low:
        return "specialty_oil", True
    if any(k in low for k in ("dầu ăn", "dầu đậu nành", "dầu hướng dương", "dầu cải", "dầu gạo")):
        return "cooking_oil", True

    # Vinegar
    if any(k in low for k in ("giấm", "dấm", "rượu nấu")):
        return "vinegar_cooking_wine", True

    # Flours & starches
    if any(k in low for k in ("bột mì", "bột gạo", "bột năng", "bột bắp", "bột chiên", "bột bánh", "baking")):
        return "flour_starch", True

    # Rice & grains (exclude jelly dessert "thạch cao quy linh nếp cẩm"!)
    if "thạch " in low:
        return "other_packaged", True
    if pt == "gạo" or (any(k in low for k in ("gạo ", "nếp ")) and not any(k in low for k in ("bột gạo", "bánh gạo", "bún gạo", "sữa gạo", "nước gạo", "giấm gạo"))):
        return "rice_grain", True

    # Seaweed
    if any(k in low for k in ("rong biển", "tảo bẹ")):
        return "dried_seaweed", True

    # Dry spices
    if pt == "gia vị" or any(k in low for k in ("muối ", "tiêu đen", "tiêu sọ", "hạt nêm", "bột ngọt", "ngũ vị hương", "gia vị ", "bột tỏi", "bột nghệ", "bột ớt", "bột quế")):
        return "spice_dry", True

    # Fresh fruit (including unbranded fruits stuck in Khác!)
    if pt in ("trái cây", "trái cây nhập") or any(k in low for k in (
        "táo envy", "táo pink lady", "táo rockit", "táo jazz", "táo gala", "táo koru", "táo dazzle", "táo xanh", "táo breeze", "táo túi",
        "kiwi ", "chuối ", "nho mẫu đơn", "dưa hấu", "dưa lưới", "cam vàng", "dừa xiêm", "ổi sạch", "bơ 034",
    )):
        return "fresh_fruit", False

    # Meat / seafood / bamboo shoots
    if pt == "thịt heo" or any(k in low for k in ("ba rọi heo", "thịt heo")):
        return "fresh_meat", vendor is not None
    if pt == "thịt - hải sản" or any(k in low for k in ("cá chim", "nghêu sạch", "tép moi", "thịt hàu", "sò điệp", "cá trích")):
        return "fresh_seafood", vendor is not None
    if any(k in low for k in ("măng búp tươi", "măng nứa tươi")):
        return "fresh_vegetable", vendor is not None
    if pt in ("rau củ",):
        return "fresh_vegetable", vendor is not None
    if pt == "bánh kẹo":
        return "bread_bakery", True
    if any(k in low for k in ("đậu ", "hạt ", "măng khô")) and "đậu hũ" not in low:
        return "dried_legume_nut", True
    return "other_packaged", True


def _parse_unit_and_content(name: str, variant_title: str) -> tuple[str, str | None, str | None]:
    vt = _clean_text(variant_title).lower()
    nm = _clean_text(name).lower()
    has_vt = bool(vt and vt != "default title")
    cands = ([vt] if has_vt else []) + [nm]

    for cand in cands:
        if re.search(r"^\s*kg\b", cand) and not re.search(r"\d+\s*(?:kg|g|gr|ml|l)\b", cand):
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


class MekongGourmetAdapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records from https://mekonggourmet.com (HCM)."""

    source_platform = "mekonggourmet"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("title") or raw_record.get("name"))
        ptype = _clean_text(raw_record.get("product_type"))
        vendor = _clean_vendor(raw_record.get("vendor"), parent_name)
        handle = str(raw_record.get("handle") or "").strip("/")
        url = f"https://mekonggourmet.com/products/{handle}" if handle else f"https://mekonggourmet.com/?p={pid}"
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

            category_code, is_packaged = _classify_category(vname, ptype, vendor)
            unit, nc_val, nc_unit = _parse_unit_and_content(parent_name, vt)
            brand = vendor
            brand_status = "branded" if brand else "unbranded"

            out.append(
                {
                    "supplier": MEKONGGOURMET_SUPPLIER,
                    "distributor": MEKONGGOURMET_SUPPLIER,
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
                        "platform": "mekonggourmet_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"MKG-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://mekonggourmet.com/collections/all/products.json",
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
