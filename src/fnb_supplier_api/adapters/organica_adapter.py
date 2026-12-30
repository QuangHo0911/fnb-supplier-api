from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter, resolve_manufacturing_origin_iso2

# Verified from https://www.organica.vn/pages/lien-he (MST 0311428380 excluded per HG-CONTACT-01).
ORGANICA_SUPPLIER: dict[str, Any] = {
    "name": "CÔNG TY CỔ PHẦN ĐẦU TƯ ORGANICA",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "Tầng 12B, Tòa nhà Cienco4, 180 Nguyễn Thị Minh Khai, Phường Xuân Hòa, TP. Hồ Chí Minh",
    "phone": "+84901828689",
    "secondary_phones": ["+84838153535"],
    "website_url": "https://www.organica.vn",
    "source_platform": "organica",
    "source_supplier_id": "organica-hcm",
}

_BRAND_CANONICAL_MAP: dict[str, str] = {
    "lodovici": "Lodovici",
    "mùa": "Mùa",
    "organica": "Organica",
    "health paradise": "Health Paradise",
    "karst": "Karst",
    "okitchen": "Okitchen",
    "sonlanga": "Sonlanga",
    "osoil": "Osoil",
    "bình liêu": "Bình Liêu",
    "ozganics": "Ozganics",
    "klar": "Klar",
    "berruto": "Berruto",
    "spico": "Spico",
    "pure addition": "Pure Addition",
    "bò gia lai": "Bò Gia Lai",
    "farchioni": "Farchioni",
    "tavernello": "Tavernello",
    "zollipops": "Zollipops",
    "tân niên": "Tân Niên",
    "ntc food": "NTC Food",
    "rabenhorst": "Rabenhorst",
    "tân phát lợi": "Tân Phát Lợi",
    "drinkizz": "Drinkizz",
    "cocovie": "Cocovie",
    "finho": "Finho",
    "nông thị dung": "Nông Thị Dung",
    "hyomoro": "Hyomoro",
    "ecovinal": "Ecovinal",
    "lemon pharma": "Lemon Pharma",
}

# HG-SCOPE-01: Personal care, incense, scented candles, and sanitary pads are non-F&B.
_NON_FNB_RE = re.compile(
    r"(?:dầu\s+xả|dầu\s+gội|nhang\s+hương|s[ửữ]a\s+rửa\s+mặt|sữa\s+tắm|lăn\s+khử\s+mùi|xịt\s+tinh\s+dầu|nước\s+cất\s+hoa\s+hồng|nến\s+sáp\s+ong|\bbvs\b|băng\s+vệ\s+sinh)",
    re.I,
)
_ORIGIN_LINE_RE = re.compile(r"(?:xuất\s*xứ|sản\s*xuất\s+tại|nhập\s*khẩu\s+từ)\s*:\s*([^\n.;]+)", re.I)
_ORIGIN_STOP_RE = re.compile(r"\s+(?:đặc\s*điểm|thành\s*phần|tiêu\s*chuẩn|chứng\s*nhận|bảo\s*quản|quy\s*cách|hướng\s*dẫn|hạn\s*sử\s*dụng|khối\s*lượng|thể\s*tích)\b.*$", re.I)
_MULTIPACK_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(kg|gr|g|ml|lít|lit|l)\s*[x×*]\s*(\d+)\b", re.I)
_MEASURE_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(kg|gr|g|ml|lít|lit|l)(?=$|[\s).,;/|*×x+\-])", re.I)


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>|</tr>|</div>", "\n", raw, flags=re.I)
    text = re.sub(r"</?(?:span|strong|b|em|i|a|u|small)[^>]*>", "", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return unicodedata.normalize("NFC", html.unescape(text)).replace("\xa0", " ")


def _clean_text(raw: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")).strip()


def is_organica_non_fnb(title: str, product_type: str) -> bool:
    if _NON_FNB_RE.search(title):
        return True
    return False


def _classify_category(title: str, product_type: str, body_text: str = "") -> str:
    low = title.lower()
    pt = product_type.lower()
    # Strip optional home-storage tip ("nếu chưa dùng ngay, bảo quản đông ở -18°C") so fresh meat stays fresh!
    body_no_tip = re.sub(r"nếu\s+chưa\s+dùng\s+ngay[^.;\n]*", "", body_text.lower())
    is_frozen = bool(re.search(r"(?:cấp\s+đông|đông\s+lạnh|-18\s*°?\s*c)", f"{low} {body_no_tip}"))

    if "chăm sóc cá nhân" in pt:
        if re.search(r"(?:viên\s+rửa\s+bát|nước\s+làm\s+bóng|nước\s+giặt|nước\s+lau\s+chùi|nước\s+rửa\s+chén|nước\s+rửa\s+tay)", low):
            return "cleaning_supplies"
        if "tinh dầu dừa" in low:
            return "specialty_oil"
        return "office_household"
    # Specific beverage / bakery / oil / vinegar / spice / dairy FIRST (prevent "chanh", "mì", "gạo", "bột" collisions!).
    if re.search(r"(?:rượu\s+vang|\brượu\b|bia\s+)", low):
        return "alcohol_spirits"
    if re.search(r"(?:\btrà\s+|hoa\s+cúc.*sấy|cà\s+phê|\bcafe\b|bột\s+cacao)", low):
        return "coffee_tea"
    if re.search(r"(?:bánh\s+m[iìyỳ]|bánh\s+quy)", low):
        return "bread_bakery"
    if re.search(r"(?:bánh\s+bột\s+lọc|chả\s+nem|tôm\s+lăn\s+yến\s+mạch)", low):
        return "frozen_prepared_food"
    if re.search(r"(?:chà\s+bông\s+nấm|bánh\s+phồng\s+tôm|bánh\s+tráng)", low):
        return "other_packaged"
    if re.search(r"(?:sầu\s+riêng\s+cấp\s+đông|hạt\s+sen\s+tươi\s+cấp\s+đông)", low):
        return "frozen_produce"
    if re.search(r"(?:dầu\s+(?:mắc\s+ca|ô\s*liu|oliu|olive|dừa|mè|hạt\s+lanh|hạt\s+cải|hướng\s+dương)|tinh\s+dầu\s+dừa)", low):
        return "specialty_oil"
    if re.search(r"\bgiấm\b", low):
        return "vinegar_cooking_wine"
    if re.search(r"(?:muối\s+hồng|muối\s+biển|\bmuối\s)", low):
        return "salt"
    if re.search(r"(?:\btiêu\s+(?:xay|sọ|hạt|đen|trắng))", low):
        return "pepper"
    if re.search(r"(?:bột\s+nêm|hạt\s+nêm)", low):
        return "seasoning_powder"
    if re.search(r"(?:bột\s+hành|bột\s+tỏi|bột\s+quế|bột\s+nghệ|tinh\s+bột\s+nghệ)", low):
        return "spice_dry"
    if re.search(r"(?:bột\s+đậu\s+nành)", low):
        return "syrup_puree"
    if re.search(r"(?:mayonaise|mayonnaise|nước\s+mắm|nước\s+tương|tương\s+|xốt|sốt\s+|tương\s+ớt|tương\s+cà)", low):
        return "sauce_condiment"
    if re.search(r"(?:sữa\s+chua)", low):
        return "milk_cream"
    if re.search(r"\btrứng\s+(?:gà|vịt)\b", low):
        return "fresh_egg"
    # Processed meats & seafood BEFORE raw!
    if re.search(r"(?:xúc\s+xích|chả\s+quế|cánh\s+gà\s+nhồi|lạp\s+xưởng|jambon|bacon)", low):
        return "processed_meat"
    if re.search(r"(?:chả\s+mực|cá\s+cơm\s+biển|mực\s+một\s+nắng|ruốc\s+tôm|tôm\s+chua|tôm\s+nõn\s+khô)", low):
        return "processed_seafood"
    # Fresh mushroom BEFORE meat/poultry so "Nấm đùi gà" is fresh_mushroom, not frozen_meat!
    if re.search(r"(?:\bnấm\s+)", low) and not any(k in low for k in ("khô", "sấy", "chà bông", "bột nêm")):
        return "fresh_mushroom"
    # Raw / frozen meats, poultry, seafood (unbranded raw frozen fish/meat -> *_bulk per HG-CAT-01!).
    if re.search(r"(?:bắp\s+bò|nạc\s+dăm|sườn\s+non|thịt\s+thăn|thịt\s+xay|xương\s+ống|xương\s+thịt|thịt\s+ếch|thịt\s+heo|thịt\s+bò)", low):
        return "frozen_meat" if is_frozen else "fresh_meat"
    if re.search(r"(?:thịt\s+vịt|thịt\s+gà|cánh\s+gà|gà\s+ta|đùi\s+gà|ức\s+gà)", low):
        return "frozen_meat" if is_frozen else "fresh_poultry"
    if re.search(r"(?:cá\s+|tôm\s+|mực\s+|hàu\s+|cua\s+)", low):
        return "frozen_seafood" if is_frozen else "fresh_seafood"
    # Noodles BEFORE rice ("Bún gạo", "Mỳ Gạo")!
    if re.search(r"(?:bún\s+gạo|m[iìyỳ]\s+gạo|miến\s+|m[iìyỳ]\s+|nui\s+|phở\s+|spaghetti|pasta)", low):
        return "noodle_pasta"
    # Dried legumes/nuts/seeds/mushrooms BEFORE rice_grain & fresh_mushroom!
    if re.search(r"(?:táo\s+tàu|táo\s+đỏ|hạt\s+dẻ|hạt\s+điều|hạt\s+chia|hạt\s+bí|hạt\s+kê|hạt\s+hạnh\s+nhân|hạnh\s+nhân|hạt\s+mắc\s+ca|nhân\s+mắc\s+ca|hạt\s+sen\s+khô|kỷ\s+tử|linh\s+chi|mộc\s+nhĩ\s+sấy|đậu\s+phộng|đậu\s+gà|đậu\s+xanh|đậu\s+đỏ|đậu\s+đen|đậu\s+nành)", low):
        return "dried_legume_nut"
    if re.search(r"(?:gạo\s+|yến\s+mạch|ngũ\s+cốc)", low) or "gạo, ngũ cốc" in pt:
        return "rice_grain"
    if re.search(r"(?:nấm\s+)", low) and "khô" not in low and "sấy" not in low:
        return "fresh_mushroom"
    if re.search(r"(?:ngò\s+rí|rau\s+gia\s+vị|thì\s+là|\bsả\b|\bhẹ\b|hành\s+lá|củ\s+gừng)", low) or pt == "rau gia vị":
        return "fresh_herb"
    if re.search(r"(?:chuối|chanh|thanh\s+long|cam\s+sành|kiwi|táo\s+tươi|xoài\s+tươi|bơ\s+sáp)", low) and "khô" not in low and "sấy" not in low and "nước cốt" not in low and "nước ép" not in low:
        return "fresh_fruit"
    if "rau củ quả" in pt:
        return "fresh_vegetable"
    if re.search(r"(?:bột\s+)", low):
        return "flour_starch"
    if re.search(r"(?:nước\s+cốt|nước\s+ép|drinkizz|kombucha|sữa\s+hạt|nước\s+giải\s+khát)", low):
        return "beverage_rtd"
    if re.search(r"(?:mật\s+ong|\bđường\s|syrup|siro)", low):
        return "sugar_sweetener"
    if "gia vị, dầu" in pt:
        return "sauce_condiment"
    if "trà, cà phê" in pt:
        return "coffee_tea"
    return "other_packaged"


def _parse_unit_and_content(title: str, var_title: str, category_code: str) -> tuple[str, str | None, str | None]:
    combined = f"{var_title} {title}"
    low = combined.lower()
    if re.search(r"\b10\s*quả\b", low):
        return "box", None, None
    if re.search(r"\bhộp\b", low):
        unit = "box"
    elif re.search(r"\bchai\b", low) or category_code == "cleaning_supplies" and re.search(r"(?:ml|lít|lit|l)\b", low):
        unit = "bottle"
    elif re.search(r"\blọ\b|\bhũ\b", low):
        unit = "jar"
    elif re.search(r"\bgói\b|\btúi\b", low):
        unit = "pack"
    else:
        unit = "pcs"

    # Multi-pack total weight: e.g. "(1kg x 5 túi)" -> 5 kg!
    mp = _MULTIPACK_RE.search(title) or _MULTIPACK_RE.search(var_title)
    if mp:
        from decimal import Decimal
        total = Decimal(mp.group(1).replace(",", ".")) * Decimal(mp.group(3))
        raw_u = mp.group(2).lower()
        nc_u = "ml" if raw_u == "ml" else ("l" if raw_u in ("l", "lit", "lít") else ("kg" if raw_u == "kg" else "g"))
        return unit if unit != "pcs" else "pack", format(total.normalize(), "f"), nc_u

    mm = _MEASURE_RE.search(var_title) or _MEASURE_RE.search(title)
    if mm:
        qty = mm.group(1).replace(",", ".")
        raw_u = mm.group(2).lower()
        nc_u = "ml" if raw_u == "ml" else ("l" if raw_u in ("l", "lit", "lít") else ("kg" if raw_u == "kg" else "g"))
        if unit == "pcs" and nc_u in ("kg", "g"):
            unit = "pack"
        return unit, qty, nc_u
    return unit, None, None


class OrganicaAdapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records from https://www.organica.vn (HCM)."""

    source_platform = "organica"
    source_type = SourceType.PUBLIC_WEB_API
    # No VAT incl/excl/% policy published on storefront -> price_includes_vat=None (SP-02).
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payloads_for_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        base_title = _clean_text(raw_record.get("title"))
        handle = _clean_text(raw_record.get("handle"))
        product_type = _clean_text(raw_record.get("product_type"))
        vendor_low = _clean_text(raw_record.get("vendor")).lower()
        url = f"https://www.organica.vn/products/{handle}" if handle else "https://www.organica.vn"
        body_text = _strip_html(raw_record.get("body_html"))
        category_code = _classify_category(base_title, product_type, body_text)

        # SP-01: retailer label "ORGANICA" is ONLY a brand when explicitly printed on packaged title.
        # HG-BRAND-07: verified title spelling "Tân Nhiên" overrides vendor typo "TÂN NIÊN".
        if "tân nhiên" in base_title.lower():
            brand: str | None = "Tân Nhiên"
        elif vendor_low == "organica":
            brand = "Organica" if ("organica" in base_title.lower() and category_code != "fresh_vegetable") else None
        else:
            brand = _BRAND_CANONICAL_MAP.get(vendor_low) or (_clean_text(raw_record.get("vendor")) or None)

        # HG-CAT-01: unbranded raw frozen fish/meat cuts route via resolve_frozen_protein_category to *_bulk.
        if brand is None and category_code in ("frozen_meat", "frozen_seafood"):
            category_code = "frozen_meat_bulk" if category_code == "frozen_meat" else "frozen_seafood_bulk"

        origin_iso: str | None = None
        origin_region: str | None = None
        om = _ORIGIN_LINE_RE.search(body_text)
        if om:
            cand = _ORIGIN_STOP_RE.sub("", _clean_text(om.group(1))).strip(" .,;|")
            code = resolve_manufacturing_origin_iso2(cand)
            if code is not None:
                origin_iso = code
                origin_region = cand

        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        payloads: list[dict[str, Any]] = []
        for v in raw_record.get("variants") or []:
            vid = str(v["id"])
            var_title = _clean_text(v.get("title"))
            label = "" if var_title.lower() in ("default title", "organica", base_title.lower()) else var_title
            label = re.sub(r"^ORGANICA\s*/\s*", "", label, flags=re.I).strip()
            name = f"{base_title} ({label})" if label else base_title
            raw_sku = _clean_text(v.get("sku"))
            # Always append -V{vid} for duplicate upstream barcode 8935256493202 or missing SKU.
            sku = f"{raw_sku}-V{vid}" if raw_sku else f"ORG-{pid}-V{vid}"
            unit, nc_val, nc_unit = _parse_unit_and_content(base_title, label, category_code)
            p_raw = str(v.get("price") or "").strip().split(".")[0]
            raw_price: int | None = int(p_raw) if p_raw.isdigit() and int(p_raw) > 0 else None

            payloads.append(
                {
                    "supplier": ORGANICA_SUPPLIER,
                    "distributor": ORGANICA_SUPPLIER,
                    "category_code": category_code,
                    "product_name": name,
                    "is_packaged": True if brand is not None else False,
                    "brand_status": "branded" if brand else "unbranded",
                    "brand": brand,
                    "unit": unit,
                    "net_content_value": nc_val,
                    "net_content_unit": nc_unit,
                    "vat_status": None,
                    "vat_rate": None,
                    "origin_country": origin_iso,
                    "origin_region": origin_region,
                    "source": {
                        "platform": "organica_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": sku,
                        "raw_category": product_type or None,
                        "url": url,
                        "api_endpoint": "https://www.organica.vn/collections/all/products.json",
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
