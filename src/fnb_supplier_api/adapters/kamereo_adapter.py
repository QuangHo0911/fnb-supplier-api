from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
import re
from typing import Any

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter, resolve_frozen_protein_category

# Verified public distributor contact details from https://kamereo.vn/lien-he-kamereo and product detailsV2.
KAMEREO_DISTRIBUTORS: dict[str, dict[str, Any]] = {
    "HCM": {
        "name": "KAMEREO",
        "supplier_role": "distributor",
        "city_code": "HCM",
        "address": "Tầng 1 - Tòa nhà The Manor Officetel, Số 89 đường Nguyễn Hữu Cảnh, Phường Thạnh Mỹ Tây, Thành phố Hồ Chí Minh",
        "phone": "+84812463727",
        "website_url": "https://kamereo.vn",
        "source_platform": "kamereo",
        "source_supplier_id": "654-HCM",
    },
    "HN": {
        "name": "KAMEREO",
        "supplier_role": "distributor",
        "city_code": "HAN",
        "address": "Tầng 13 - Tòa nhà Detech Tower II, 107 Nguyễn Phong Sắc, Phường Dịch Vọng Hậu, Quận Cầu Giấy, Hà Nội",
        "phone": "+84902163816",
        "secondary_phones": ["+84812463727"],
        "website_url": "https://kamereo.vn",
        "source_platform": "kamereo",
        "source_supplier_id": "654-HN",
    },
}

ORIGIN_TO_ISO2: dict[str, str] = {
    "Vietnam": "VN",
    "China": "CN",
    "Malaysia": "MY",
    "Thailand": "TH",
    "Italy": "IT",
    "USA": "US",
    "Australia": "AU",
    "New Zealand": "NZ",
    "Spain": "ES",
    "Japan": "JP",
    "Germany": "DE",
    "Indonesia": "ID",
    "India": "IN",
    "Cyprus": "CY",
    "Korea": "KR",
    "Belgium": "BE",
    "Poland": "PL",
    "Netherlands": "NL",
    "France": "FR",
    "Sri Lanka": "LK",
    "Singapore": "SG",
    "Philippines": "PH",
    "Russia": "RU",
    "Turkey": "TR",
    "South Africa": "ZA",
    "Norway": "NO",
    "Mexico": "MX",
    "Canada": "CA",
    "Brazil": "BR",
    "Ireland": "IE",
    "Morocco": "MA",
    "Chile": "CL",
    "Egypt": "EG",
    "Pakistan": "PK",
    "Denmark": "DK",
    "Greece": "GR",
    "Taiwan": "TW",
    "Hongkong": "HK",
    "Portugal": "PT",
}

KAMEREO_UOM_MAP: dict[str, str] = {
    "PACK": "pack",
    "PACK_LOC": "pack",
    "KILOGRAM": "kg",
    "CARTON": "carton",
    "CASE": "carton",
    "BOX": "box",
    "BOTTLE": "bottle",
    "CAN": "can",
    "TRAY": "tray",
    "JAR": "jar",
    "SACK": "bag",
    "BAG": "bag",
    "PAIL": "pail",
    "BLOCK": "block",
    "ROLL": "roll",
    "SET": "set",
    "PIECE_CAI": "pcs",
    "PIECES": "pcs",
    "PIECE_TRAI": "pcs",
}

KAMEREO_NET_UOM_MAP: dict[str, str] = {
    "NET_KILOGRAM": "kg",
    "NET_GRAM": "g",
    "NET_LITER": "l",
    "NET_MILLILITER": "ml",
}

# Approved Step 2 -> Step 3 Option A mapping.
# Ambiguous mixed categories ("Rau Củ Chế Biến", "Rau Củ Khác") remain unmapped (pending_review) fail-closed.
KAMEREO_CATEGORY_MAP: dict[str, str] = {
    "Bia Rượu > Bia Chai & Lon": "alcohol_spirits",
    "Bơ Sữa > Bơ": "butter_cheese",
    "Bơ Sữa > Phô Mai": "butter_cheese",
    "Bơ Sữa > Kem Tươi": "milk_cream",
    "Bơ Sữa > Sữa": "milk_cream",
    "Bơ Sữa > Sữa Chua": "milk_cream",
    "Gạo, Mì, Đồ Khô > Bánh Mì": "bread_bakery",
    "Gạo, Mì, Đồ Khô > Bột Các Loại": "flour_starch",
    "Gạo, Mì, Đồ Khô > Gạo": "rice_grain",
    "Gạo, Mì, Đồ Khô > Mì, Nui": "noodle_pasta",
    "Gạo, Mì, Đồ Khô > Ngũ Cốc & Hạt": "dried_legume_nut",
    "Gạo, Mì, Đồ Khô > Nông Sản Khô": "dried_legume_nut",
    "Gạo, Mì, Đồ Khô > Thực Phẩm Khô Khác": "other_packaged",
    "Gạo, Mì, Đồ Khô > Đồ Hộp": "canned_veg_fruit",
    "Household > Giặt Ủi": "cleaning_supplies",
    "Household > Sản Phẩm Khác": "office_household",
    "Hải Sản > Bạch Tuộc": "fresh_seafood",
    "Hải Sản > Cá": "fresh_seafood",
    "Hải Sản > Mực": "fresh_seafood",
    "Hải Sản > Nghêu & Ốc": "fresh_seafood",
    "Hải Sản > Tôm": "fresh_seafood",
    "Hải Sản > Hải Sản Chế Biến": "processed_seafood",
    "Sốt, Gia Vị > Bột Gia Vị": "seasoning_powder",
    "Sốt, Gia Vị > Dầu Ăn": "cooking_oil",
    "Sốt, Gia Vị > Gia Vị": "spice_dry",
    "Sốt, Gia Vị > Gia Vị Khác": "spice_dry",
    "Sốt, Gia Vị > Giấm": "vinegar_cooking_wine",
    "Sốt, Gia Vị > Mật Ong": "sugar_sweetener",
    "Sốt, Gia Vị > Sirô": "syrup_puree",
    "Sốt, Gia Vị > Xốt": "sauce_condiment",
    "Thịt, Trứng > Bò": "fresh_meat",
    "Thịt, Trứng > Heo": "fresh_meat",
    "Thịt, Trứng > Gà": "fresh_poultry",
    "Thịt, Trứng > Vịt & Ngỗng": "fresh_poultry",
    "Thịt, Trứng > Trứng": "fresh_egg",
    "Thịt, Trứng > Thịt Chế Biến Khác": "processed_meat",
    "Thịt, Trứng > Xúc Xích & Thịt Nguội": "processed_meat",
    "Tiện Ích Nhà Bếp > Giấy Cuộn & Hộp Đựng": "kitchen_consumable",
    "Tiện Ích Nhà Bếp > Sản Phẩm Mang Đi": "kitchen_consumable",
    "Tiện Ích Nhà Bếp > Sản Phẩm Tẩy Rửa": "cleaning_supplies",
    "Tiện Ích Nhà Bếp > Văn Phòng Phẩm": "office_household",
    "Tiện Ích Nhà Bếp > Đũa, Muỗng, Nĩa": "kitchen_consumable",
    "Tiện Ích Nhà Bếp > Đồ Dùng Bếp": "kitchen_consumable",
    "Trái Cây, Rau Củ > Nguyên Liệu Xay Nhuyễn": "fresh_herb",
    "Trái Cây, Rau Củ > Nấm": "fresh_mushroom",
    "Trái Cây, Rau Củ > Rau Củ Tươi": "fresh_vegetable",
    "Trái Cây, Rau Củ > Trái Cây": "fresh_fruit",
    "Đồ Uống > Cà Phê": "coffee_tea",
    "Đồ Uống > Trà": "coffee_tea",
    "Đồ Uống > Nước Ngọt": "beverage_rtd",
    "Đồ Uống > Nước Suối": "beverage_rtd",
    "Đồ Uống > Nước Trái Cây": "beverage_rtd",
    "Đồ Uống > Đồ Uống Khác": "beverage_rtd",
    "Đồ Ăn Vặt > Đồ Ăn Vặt": "other_packaged",
    "Đồ Ăn Vặt > Nguyên Liệu Làm Bánh": "other_packaged",
}


_KAMEREO_TITLE_BRAND_FALLBACKS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pat, re.IGNORECASE), canonical)
    for pat, canonical in (
        (r"\bcorona\b", "Corona"),
        (r"\bdole\b", "Dole"),
        (r"\bhảo\s+hảo\b", "Hảo Hảo"),
        (r"\bliên\s+thành\b", "Liên Thành"),
        (r"\bpocari\s+sweat\b", "Pocari Sweat"),
        (r"\bcp\b", "CP"),
        (r"\bottogi\b", "Ottogi"),
        (r"\bcường\s+tân\b", "Cường Tân"),
        (r"\bkoji\s+ra1\b", "Koji RA1"),
        (r"\bakisakari\b", "Akisakari"),
        (r"\bgreen\s+food\b", "Green Food"),
        (r"\bhappy\s+farm\b", "Happy Farm"),
        (r"\bbia\s+hà\s+nội\b", "Bia Hà Nội"),
        (r"\bhải\s+châu\b", "Hải Châu"),
        (r"\breta\s+milk\b", "Reta Milk"),
        (r"\boasis\b", "Oasis"),
        (r"\bviệt\s+san\b", "Việt San"),
        (r"\bvạn\s+thọ\b", "Vạn Thọ"),
        (r"\bunicook\b", "Unicook"),
        (r"\bami\b", "Ami"),
        (r"\bthanh\s+tùng\b", "Thanh Tùng"),
    )
)
_FRUIT_BOX_COUNT_RE = re.compile(r"\b\d+\s*(?:trái|quả)\s*/\s*hộp\b", re.IGNORECASE)
_BRACKET_UNIT_MAP: dict[str, str] = {
    "thùng": "carton",
    "lốc": "pack",
    "bao": "bag",
}


def _refine_kamereo_category(base_cat: str | None, product_name: str) -> str | None:
    """Disambiguate coarse Kamereo parent categories using unambiguous title rules (Gói 2)."""
    n = product_name or ""
    if base_cat == "alcohol_spirits" and re.search(r"0(?:\.0)?\s*%|không\s+cồn", n, re.IGNORECASE):
        return "beverage_rtd"
    if base_cat == "beverage_rtd":
        if re.search(r"\bsun\s*quick\b|cô\s+đặc", n, re.IGNORECASE):
            return "syrup_puree"
        if re.search(r"\bbột\s+nguyên\s+chất\s+milo\b", n, re.IGNORECASE):
            return "syrup_puree"
    if base_cat == "cooking_oil" and re.search(r"\bdầu\s+(?:ô\s*liu|oliu|olive|mè|truffle)\b", n, re.IGNORECASE):
        return "specialty_oil"
    if base_cat == "sauce_condiment":
        if re.search(r"\bdầu\s+mè\b", n, re.IGNORECASE):
            return "specialty_oil"
        if re.search(r"\bmirin\b", n, re.IGNORECASE):
            return "vinegar_cooking_wine"
    if base_cat == "canned_veg_fruit":
        if re.search(r"cà\s+chua\s+(?:hộp|trái\s+l[oộ]t\s+vỏ|nguyên\s+trái\s+l[oộ]t\s+vỏ|l[oộ]t\s+vỏ|bóc\s+vỏ|cắt\s+miếng|băm|xay|sệt|cô\s+đặc|nhão\s+cô\s+đặc)|tomato\s+(?:paste|peeled|diced|crushed)", n, re.IGNORECASE):
            return "canned_tomato"
        if re.search(r"\b(?:cá\s+ngừ|cá\s+mòi|cá\s+trích|cá\s+hộp|tuna|sardine)\b", n, re.IGNORECASE):
            return "processed_seafood"
        if re.search(r"\b(?:spam|tulip|thịt\s+hộp|thịt\s+heo\s+đóng\s+hộp)\b", n, re.IGNORECASE):
            return "processed_meat"
        if re.search(r"\b(?:ô\s*liu|oliu|olive|caper|nụ\s+bạch\s+hoa|dưa\s+chuột\s+ngâm|gherkin|jalapeno)\b", n, re.IGNORECASE):
            return "pickled_preserved"
        if re.search(r"\bbơ\s+đậu\s+phộng\b", n, re.IGNORECASE):
            return "other_packaged"
        if re.search(r"\bnước\s+cốt\s+dừa\b", n, re.IGNORECASE):
            return "milk_cream"
    if base_cat == "spice_dry":
        if re.search(r"s[oô]\s*[-]?\s*c[oô]\s*[-]?\s*la|\bchocolate\b", n, re.IGNORECASE):
            return "other_packaged"
        if re.search(r"(?<!không\s)\bđường\b", n, re.IGNORECASE):
            return "sugar_sweetener"
        if re.search(r"\bmuối\b", n, re.IGNORECASE):
            return "salt"
        if re.search(r"\b(?:nước\s+mắm|nước\s+chấm|nước\s+tương|tương\s+ớt|tương\s+cà|xốt|sốt|sa\s*tế)\b", n, re.IGNORECASE):
            return "sauce_condiment"
        if re.search(r"\b(?:bột\s+ngọt|hạt\s+nêm|bột\s+(?:thịt\s+)?gà|bột\s+canh)\b", n, re.IGNORECASE):
            return "seasoning_powder"
        if re.search(r"\btiêu\s+(?:hồng|đen|trắng|sọ)\b", n, re.IGNORECASE):
            return "pepper"
        if re.search(r"\bgelatin(?:e)?\b", n, re.IGNORECASE):
            return "flour_starch"
        if re.search(r"\bhạt\s+thông\b", n, re.IGNORECASE):
            return "dried_legume_nut"
    if base_cat == "dried_legume_nut":
        if re.search(r"\b(?:rong\s+biển|nori|tảo\s+bẹ)\b", n, re.IGNORECASE):
            return "dried_seaweed"
        if re.search(r"\btiêu\s+(?:đen|trắng|sọ|xay)\b", n, re.IGNORECASE):
            return "pepper"
        if re.search(r"\bnatto\b", n, re.IGNORECASE):
            return "pickled_preserved"
        if re.search(r"\byến\s+mạch\b", n, re.IGNORECASE):
            return "rice_grain"
        if re.search(r"\b(?:nho\s+khô|táo\s+đỏ\s+khô|việt\s+quất\s+khô|nam\s+việt\s+quất|mơ\s+khô)\b", n, re.IGNORECASE):
            return "other_packaged"
    if base_cat in ("fresh_meat", "fresh_poultry") and re.search(r"(?:đông\s*lạnh|cấp\s*đông|\bfrozen\b)", n, re.IGNORECASE):
        return "processed_meat" if re.search(r"chiên|xông\s*khói|hun\s*khói|nướng", n, re.IGNORECASE) else "frozen_meat"
    if base_cat == "fresh_poultry" and re.search(r"(?:xông\s*khói|hun\s*khói|nướng|chín)", n, re.IGNORECASE):
        return "processed_meat"
    if base_cat == "fresh_seafood" and re.search(r"(?:đông\s*lạnh|cấp\s*đông|\bfrozen\b)", n, re.IGNORECASE):
        return "processed_seafood" if re.search(r"xông\s*khói|hun\s*khói", n, re.IGNORECASE) else "frozen_seafood"
    if base_cat in ("fresh_egg", "fresh_poultry") and re.search(r"trứng\s+(?:(?:vịt|gà)\s+)?(?:muối|bắc\s+thảo)", n, re.IGNORECASE):
        return "pickled_preserved"
    if base_cat == "fresh_mushroom" and re.search(r"\bkhô\b|\bsấy\b", n, re.IGNORECASE):
        return "dried_legume_nut"
    if base_cat == "fresh_vegetable" and re.search(r"bạch\s+quả\s+khô", n, re.IGNORECASE):
        return "dried_legume_nut"
    if base_cat in ("fresh_fruit", "fresh_vegetable") and re.search(r"(?:đông\s*lạnh|cấp\s*đông|\bfrozen\b)", n, re.IGNORECASE):
        return "frozen_produce"
    if base_cat == "fresh_herb" and re.search(r"\btiêu\s+(?:đen|sọ|trắng)\b", n, re.IGNORECASE):
        return "pepper"
    if base_cat == "bread_bakery" and re.search(r"\b(?:men\s+nở|men\s+khô|bột\s+nở|bột\s+nổi|muối\s+nở|bột\s+trộn|baking\s+(?:powder|soda)|bột\s+làm\s+bánh|bột\s+mì|phụ\s+gia\s+bánh|cải\s+tiến\s+bánh)\b", n, re.IGNORECASE):
        return "flour_starch"
    if base_cat == "seasoning_powder":
        if re.search(r"\bbột\s+(?:cacao|socola)\b", n, re.IGNORECASE):
            return "syrup_puree"
        if re.search(r"\bđường\s+bột\b", n, re.IGNORECASE):
            return "sugar_sweetener"
    if base_cat == "kitchen_consumable":
        if re.search(r"\bdao\b", n, re.IGNORECASE):
            return "kitchen_equipment"
        if re.search(r"bàn\s+chải|chổi\s+(?:lau|quét)", n, re.IGNORECASE):
            return "cleaning_supplies"
        if re.search(r"cây\s+lăn\s+bụi|băng\s+keo", n, re.IGNORECASE):
            return "office_household"
    if base_cat == "other_packaged" and re.search(r"thạch\s+viên\s+ngọc\s+trai|trân\s+châu", n, re.IGNORECASE):
        return "topping_bubble_tea"
    if base_cat == "coffee_tea" and re.search(r"bột\s+kem\s+pha\s+cà\s+phê|coffeemate", n, re.IGNORECASE):
        return "syrup_puree"
    if base_cat == "processed_meat" and re.search(r"\b(?:gyoza|chả\s+giò|há\s+cảo)\b", n, re.IGNORECASE):
        return "frozen_prepared_food"
    if base_cat == "processed_seafood" and re.search(r"\b(?:chả\s+giò|viên\s+thả\s+lẩu|cá\s+viên|tôm\s+viên|đậu\s+hũ\s+cá|nugget)\b", n, re.IGNORECASE):
        return "frozen_prepared_food"
    if base_cat == "office_household" and re.search(r"xịt\s+(?:muỗi|côn\s+trùng)|jumbo\s+vape", n, re.IGNORECASE):
        return "cleaning_supplies"
    if base_cat == "cleaning_supplies" and re.search(r"xịt\s+phòng", n, re.IGNORECASE):
        return "office_household"
    return base_cat


class KamereoAdapter(BaseSourceAdapter):
    """Normalize raw Kamereo GraphQL product records into canonical ingest payloads."""

    source_platform = "kamereo"
    source_type = SourceType.PUBLIC_WEB_API
    # Verified across all 4,155 live rows: Kamereo priceV2.price is excl-VAT (vatIncluded == False).
    source_price_includes_vat = False

    def __init__(
        self,
        *,
        region_code: str,
        sitemap_urls: dict[str, str] | None = None,
        fetched_at: datetime | None = None,
    ) -> None:
        rc = region_code.upper()
        if rc not in KAMEREO_DISTRIBUTORS:
            raise ValueError(f"Unsupported Kamereo region '{region_code}'. Expected HCM or HN.")
        self.region_code = rc
        self.sitemap_urls = sitemap_urls or {}
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any], detail: dict[str, Any] | None = None) -> dict[str, Any]:
        """Build a raw dict suitable for `POST /v1/ingest/offers` (quarantine-safe on gate failures)."""
        d = detail or {}
        sku = str(raw_record.get("supplierInternalCode") or "").strip()
        dist = KAMEREO_DISTRIBUTORS[self.region_code]
        platform = f"kamereo_{self.region_code.lower()}"

        cat_obj = d.get("category") or raw_record.get("category") or {}
        parent_vi = (cat_obj.get("parent") or {}).get("nameLocal") or (cat_obj.get("parent") or {}).get("name") or ""
        child_vi = cat_obj.get("nameLocal") or cat_obj.get("name") or ""
        raw_cat = f"{parent_vi} > {child_vi}" if parent_vi and child_vi else (child_vi or parent_vi or None)

        product_name = re.sub(r"\s+", " ", str((d.get("nameLocal") or {}).get("vi") or raw_record.get("name") or "")).strip()

        brand_name = ((d.get("brand") or {}).get("name") or "").strip() or None
        if brand_name is None:
            for pat, canonical in _KAMEREO_TITLE_BRAND_FALLBACKS:
                if pat.search(product_name):
                    brand_name = canonical
                    break
        if brand_name is None:
            brand_status = "unbranded"
        elif brand_name.lower() == "kamereo":
            brand_status = "house_brand"
        else:
            brand_status = "branded"

        raw_uom = str(raw_record.get("uom") or "").strip()
        unit = KAMEREO_UOM_MAP.get(raw_uom, raw_uom.lower())
        # Respect explicit Vietnamese bracket pack tag (e.g., "[Thùng]", "[Lốc]", "[Bao]") when upstream UOM disagrees!
        mb = re.match(r"^\[\s*(thùng|lốc|bao)\s*\]", product_name, re.IGNORECASE)
        if mb:
            unit = _BRACKET_UNIT_MAP[mb.group(1).lower()]

        net_uom = raw_record.get("netUom")
        net_val: float | None = None
        net_unit: str | None = None
        if net_uom in KAMEREO_NET_UOM_MAP:
            bu = raw_record.get("baseUnit") or 0
            nu = raw_record.get("netUnit") or 0
            if bu > 0 and nu > 0:
                # HG-PACK-02: never multiply box net weight by fruit count ("Dâu Tây 36 Trái/ Hộp", 500g * 36 = 18kg!).
                if net_uom == "NET_GRAM" and _FRUIT_BOX_COUNT_RE.search(product_name) and (Decimal(str(bu)) * Decimal(str(nu)) >= 5000):
                    net_val = float(Decimal(str(nu)))
                else:
                    net_val = float(Decimal(str(bu)) * Decimal(str(nu)))
                net_unit = KAMEREO_NET_UOM_MAP[net_uom]
        elif net_uom == "NET_INVALID":
            # Recover unambiguous pack totals on NET_INVALID SKUs (e.g., "55g Hộp 10 Quả" -> 550g, "(16g x 50 Gói)" -> 800g)
            m_egg = re.search(r"(\d+(?:[.,]\d+)?)\s*g\s+(?:hộp|thùng)\s+(\d+)\s*quả", product_name, re.IGNORECASE)
            m_mp = re.search(r"\(\s*(\d+(?:[.,]\d+)?)\s*g\s*[x×*]\s*(\d+)\s*gói\s*\)", product_name, re.IGNORECASE)
            if m_egg:
                net_val = float(Decimal(m_egg.group(1).replace(",", ".")) * Decimal(m_egg.group(2)))
                net_unit = "g"
            elif m_mp:
                net_val = float(Decimal(m_mp.group(1).replace(",", ".")) * Decimal(m_mp.group(2)))
                net_unit = "g"

        pv2 = raw_record.get("priceV2") or {}
        vat_rate = pv2.get("vat")
        vat_incl = pv2.get("vatIncluded")
        raw_price = pv2.get("price")

        origin_raw = (d.get("origin") or raw_record.get("origin") or "").strip() or None
        origin_iso = ORIGIN_TO_ISO2.get(origin_raw) if origin_raw else None

        url = self.sitemap_urls.get(sku.upper()) or d.get("detail_url") or (
            f"https://kamereo.vn/market?q={sku}" if sku else None
        )

        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        mapped_cat = _refine_kamereo_category(KAMEREO_CATEGORY_MAP.get(raw_cat) if raw_cat else None, product_name)
        mapped_cat = resolve_frozen_protein_category(mapped_cat, product_name, brand_name)

        return {
            "supplier": dist,
            "distributor": dist,
            "category_code": mapped_cat,
            "product_name": product_name,
            "is_packaged": None,
            "brand_status": brand_status,
            "brand": brand_name,
            "unit": unit,
            "net_content_value": net_val,
            "net_content_unit": net_unit,
            "vat_status": "taxable" if vat_rate is not None else None,
            "vat_rate": vat_rate,
            "origin_country": origin_iso,
            "origin_region": origin_raw,
            "source": {
                "platform": platform,
                "source_type": str(self.source_type),
                "source_sku": sku or None,
                "raw_category": raw_cat,
                "url": url,
                "api_endpoint": "https://buyer-graphql.prod.kamereo.vn",
                "price_includes_vat": bool(vat_incl) if raw_price is not None else None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any], detail: dict[str, Any] | None = None) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record, detail=detail))
