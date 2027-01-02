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

# Verified live on https://traicayhoabien.com/ (Checker 3 Browser, host-verified):
# - CÔNG TY TNHH HOA BIỂN HCM (MST: 0318241085, GCN VSATTP: 1246/2024/SATTP-HCM)
# - HQ: 777 Trần Xuân Soạn, Phường Tân Hưng, TP. Hồ Chí Minh (10 HCM stores + 9 Da Nang stores, unified pricing)
# - Primary: +84817391188 | HCM store phones on /gioi-thieu/he-thong-cua-hang/
# - VAT inclusion/exclusion not specified per product -> None (SP-02).
TRAICAYHOABIEN_SUPPLIER: dict[str, Any] = {
    "name": "Trái Cây Hoa Biển (CÔNG TY TNHH HOA BIỂN HCM)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "777 Trần Xuân Soạn, Phường Tân Hưng, TP. Hồ Chí Minh",
    "phone": "+84817391188",
    "secondary_phones": ["+84941283377", "+84787258258", "+84798188188", "+84768177188", "+84912779188"],
    "website_url": "https://traicayhoabien.com",
    "source_platform": "traicayhoabien",
    "source_supplier_id": "traicayhoabien-hcm",
}

_NON_FNB_CAT_RE = re.compile(
    r"\b(?:chăm\s+sóc\s+cá\s+nhân|hàng\s+gia\s+dụng|dầu\s+gội|sữa\s+tắm|kem\s+đánh\s+răng|"
    r"ngăn\s+mùi\s+cơ\s+thể|s[ửữ]a\s+rửa\s+mặt|sáp\s+thơm|sữa\s+rửa\s+tay|dầu\s+xả|bàn\s+chải\s+đánh\s+răng|"
    r"tắm\s+gội\s+cho\s+bé|kem\s+chống\s+nắng|sữa\s+dưỡng\s+thể|nước\s+tẩy\s+trang|kem\s+dưỡng\s+da\s+tay|"
    r"ddvs\s+phụ\s+nữ|bình\s+giữ\s+nhiệt|tẩy\s+tế\s+bào\s+chết|dầu\s+dưỡng|kem\s+ủ\s+tóc|serum|"
    r"nước\s+rửa\s+bình\s+sữa|dung\s+dịch\s+nhỏ\s+mắt)\b",
    re.I,
)
_NON_FNB_TITLE_RE = re.compile(
    r"\b(?:nước\s+giặt|viên\s+giặt|bột\s+giặt|xả\s+vải|nước\s+xả|nước\s+rửa\s+chén|nước\s+rửa\s+tay|\bnrt\b|"
    r"tẩy\s+rửa|tẩy\s+nhà\s+tắm|duck\b|sữa\s+tắm|dầu\s+gội|dầu\s+xả|sữa\s+rửa\s+mặt|kem\s+đánh\s+răng|bàn\s+chải|"
    r"nước\s+súc\s+miệng|lăn\s+khử\s+mùi|xịt\s+khử\s+mùi|sáp\s+thơm|xịt\s+thơm|khăn\s+ướt|khăn\s+tắm|khăn\s+giấy|"
    r"băng\s+vệ\s+sinh|tã\s+|bỉm|lifebuoy|comfort|downy|sunlight|omo|(?<!c&h\s)clear\b(?!\s+mint)|dove\b|pantene|head\s*&\s*shoulders|"
    r"colgate|p/s|sensodyne|tinh\s+dầu|bình\s+giữ\s+nhiệt|tẩy\s+trang|chống\s+nắng|dưỡng\s+thể|dưỡng\s+da|"
    r"serum|mặt\s+nạ|xà\s+bông|xà\s+phòng|túi\s+rác|màng\s+bọc|găng\s+tay|gillette|dao\s+cạo|nước\s+hoa\b|"
    r"thực\s+phẩm\s+chức\s+năng|thực\s+phẩm\s+bảo\s+vệ\s+sức\s+kho[eẻ]|tpbvsk|viên\s+uống|fucoidan|hồng\s+sâm|cao\s+sâm|(?<!thầy\s)thuốc\s+)\b",
    re.I,
)

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("việt nam", "đà lạt", "lâm đồng", "hòa lộc", "cát chu", "bến tre", "tiền giang", "miền tây", "lò rèn", "ninh thuận", "bình thuận", "phú quốc", "việt farm")),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
    ("NZ", ("new zealand", "newzealand")),
    ("KR", ("hàn quốc",)),
    ("JP", ("nhật bản",)),
    ("CN", ("trung quốc", "nội địa trung", "nđt")),
    ("TW", ("đài loan",)),
    ("TH", ("thái lan",)),
    ("FR", ("pháp",)),
    ("CL", ("chile", "chi lê")),
    ("PE", ("peru",)),
    ("ZA", ("nam phi",)),
    ("DE", ("đức",)),
    ("IT", ("ý", "italy")),
)
_FALSE_ORIGIN_PHRASES = (
    "giống nhật", "giống mỹ", "giống úc", "giống đài loan", "giống thái",
    "ổ đài loan", "ổi đài loan", "bắp mỹ", "đậu hà lan", "vị thái", "vị hàn", "vị nhật",
    "kiểu nhật", "kiểu hàn", "kiểu pháp", "kiểu mỹ", "như ý", "ý nghĩa", "ý dĩ",
    "mỹ vị", "hoàng mỹ gia", "mỹ gia", "mì ý", "mỳ ý", "bánh mì hoa cúc",
)

_BRAND_LIST: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (canon, re.compile(rf"(?<!\w){re.escape(pat)}(?!\w)", re.I))
    for canon, pat in [
        ("Monde", "Monde"), ("Harrys", "Harrys"), ("Ritter Sport", "Ritter Sport"),
        ("Dalat Milk", "Dalat Milk"), ("TH True Milk", "TH True Milk"), ("Vinamilk", "Vinamilk"),
        ("Meiji", "Meiji"), ("Morinaga", "Morinaga"), ("Oatside", "Oatside"),
        ("137 Degrees", "137 Degrees"), ("Chobani", "Chobani"), ("Anchor", "Anchor"),
        ("Président", "President"), ("Président", "Président"), ("Elle & Vire", "Elle & Vire"),
        ("Zott", "Zott"), ("Arla", "Arla"), ("Paysan Breton", "Paysan Breton"),
        ("Con Bò Cười", "Con Bò Cười"), ("Kewpie", "Kewpie"), ("Heinz", "Heinz"),
        ("Maggi", "Maggi"), ("Knorr", "Knorr"), ("Lee Kum Kee", "Lee Kum Kee"),
        ("Kikkoman", "Kikkoman"), ("Cholimex", "Cholimex"), ("Dh Foods", "Dh Foods"),
        ("Barilla", "Barilla"), ("Ottogi", "Ottogi"), ("Bibigo", "Bibigo"),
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
        ("Loacker", "Loacker"), ("Haribo", "Haribo"), ("Oreo", "Oreo"),
        ("Lotte", "Lotte"), ("Orion", "Orion"), ("Glico", "Glico"), ("Pocky", "Pocky"),
        ("Bourbon", "Bourbon"), ("Lay's", "Lay's"), ("Pringles", "Pringles"),
        ("Kellogg's", "Kellogg's"), ("Quaker", "Quaker"), ("Nutella", "Nutella"),
        ("Bonne Maman", "Bonne Maman"), ("Heineken", "Heineken"), ("Tiger", "Tiger"),
        ("Sapporo", "Sapporo"), ("Carlsberg", "Carlsberg"), ("Budweiser", "Budweiser"),
        ("Corona", "Corona"), ("Choya", "Choya"), ("Strongbow", "Strongbow"),
        ("Milo", "Milo"), ("Yakult", "Yakult"), ("Betagen", "Betagen"),
        ("Nutifood", "Nutifood"), ("Vinasoy", "Vinasoy"), ("Fami", "Fami"),
        ("COCOXIM", "Cocoxim"), ("ÔNG THỌ", "Ông Thọ"), ("Beryl's", "Beryl's"),
        ("Hershey's", "Hershey's"), ("KitKat", "KitKat"), ("M&M", "M&M"),
        ("Snickers", "Snickers"), ("Kirkland Signature", "Kirkland"), ("Blue Diamond", "Blue Diamond"),
        ("Sunkist", "Sunkist"), ("Dan-D Pak", "Dan-D Pak"), ("Bakalland", "Bakalland"),
        ("Bento", "Bento"), ("Nisshin", "Nisshin"), ("Fujiya", "Fujiya"),
        ("Lurpak", "Lurpak"), ("Kerrygold", "Kerrygold"), ("Bega", "Bega"),
        ("Emborg", "Emborg"), ("Valio", "Valio"), ("Vissan", "Vissan"),
        ("Cầu Tre", "Cầu Tre"), ("CP", "CP"), ("Simply", "Simply"),
        ("Tường An", "Tường An"), ("Meizan", "Meizan"), ("Milka", "Milka"),
        ("Chacheer", "Chacheer"), ("Ceres", "Ceres"), ("Biscoff", "Biscoff"),
        ("Chinsu", "Chin-su"), ("Chinsu", "Chinsu"), ("Cosy", "Cosy"), ("Kinh Đô", "Kinh Đô"),
        ("Danisa", "Danisa"), ("Tipo", "Tipo"), ("Solite", "Solite"), ("Gouté", "Gouté"),
        ("Nabati", "Nabati"), ("Richeese", "Richeese"), ("Oishi", "Oishi"),
        ("Sting", "Sting"), ("Number 1", "Number 1"), ("Revive", "Revive"),
        ("Tea Plus", "Tea+"), ("Tea Plus", "Tea Plus"), ("TH True Juice", "TH True Juice"),
        ("TH True Tea", "TH True Tea"), ("C2", "C2"), ("Dr Thanh", "Dr Thanh"),
        ("Twister", "Twister"), ("Minute Maid", "Minute Maid"), ("Teppy", "Teppy"),
    ]
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_traicayhoabien_non_fnb(name: str, raw_cat: str) -> bool:
    if raw_cat and _NON_FNB_CAT_RE.search(raw_cat):
        return True
    if _NON_FNB_TITLE_RE.search(name):
        return True
    return False


def _parse_woo_price(prices: dict[str, Any] | None) -> int | float | None:
    if not isinstance(prices, dict):
        return None
    raw = prices.get("price")
    if raw is None or str(raw).strip() == "":
        return None
    try:
        minor = int(prices.get("currency_minor_unit") or 0)
        d = Decimal(str(raw)) / (Decimal(10) ** minor)
    except (InvalidOperation, ValueError):
        return None
    if d <= 10:
        return None
    return int(d) if d == int(d) else float(d)


def _extract_origin(name: str) -> str | None:
    raw_low = _clean_text(name).lower()
    if "nội địa trung" in raw_low or re.search(r"\bnđt\b", raw_low):
        return "CN"
    cleaned = raw_low
    for p in _FALSE_ORIGIN_PHRASES:
        cleaned = cleaned.replace(p, " ")
    hits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", cleaned) for k in kws)}
    return next(iter(hits)) if len(hits) == 1 else None


def _classify(name: str, raw_cat: str) -> tuple[str, bool]:
    nm = _clean_text(name).lower()
    rc = _clean_text(raw_cat).lower()
    if any(k in rc for k in ("rượu", "bia")):
        return "alcohol_spirits", True
    if "gia vị" in rc:
        return "sauce_condiment", True
    if any(k in rc for k in ("sữa tươi", "sữa hạt", "sữa chua", "sữa bột", "sữa đặc")):
        return "milk_cream", True
    if any(k in rc for k in ("cà phê", "trà")):
        return "coffee_tea", True
    if any(k in rc for k in ("nước ngọt", "nước ép", "đồ uống")):
        return "beverage_rtd", True
    if "gạo" in rc:
        return "rice_grain", True
    if "thực phẩm đông lạnh" in rc or "hải sản đông lạnh" in rc:
        return "frozen_prepared_food", True
    if any(k in rc for k in ("lạp xưởng", "chả - nem")):
        return "processed_meat", True
    if any(k in rc for k in ("các loại hạt", "trái cây sấy khô")):
        return "dried_legume_nut", True
    if any(k in rc for k in ("trái cây đóng hộp",)):
        return "pickled_preserved", True
    if any(k in rc for k in ("bánh", "kẹo", "ăn vặt", "socola", "ngũ cốc", "yến mạch", "kem", "pizza", "quà tặng", "giỏ trái cây", "hộp quà", "mứt", "tổ yến", "thực phẩm đóng gói", "đồ khô đóng hộp", "đi chợ", "thực phẩm chay")):
        return "other_packaged", True
    if "rau củ quả sạch" in rc:
        return "fresh_vegetable", False
    if "trái cây nhập khẩu" in rc or "trái cây việt nam" in rc:
        if re.search(r"\b(?:giỏ|hộp\s+quà|sấy|khô|nước\s+ép|mứt|đóng\s+hộp)\b", nm):
            return "other_packaged", True
        return "fresh_fruit", False
    return "other_packaged", True


def _extract_brand(name: str, *, is_packaged: bool) -> tuple[str, str | None]:
    if not is_packaged:
        return "unbranded", None
    for canon, pat in _BRAND_LIST:
        if pat.search(name):
            return "branded", canon
    return "unbranded", None


def _parse_unit_and_content(name: str) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    if re.search(r"\b(?:khay|vỉ|vĩ)\b", low):
        unit = "tray"
    elif re.search(r"\b(?:thùng|hộp|lốc|giỏ)\b", low):
        unit = "box"
    elif re.search(r"\bchai\b", low):
        unit = "bottle"
    elif re.search(r"\blon\b", low):
        unit = "can"
    elif re.search(r"\b(?:hũ|lọ)\b", low):
        unit = "jar"
    else:
        unit = "pack"
    # Strip genuine weight ranges (e.g. "400-700g", "0.8 – 1.2kg"), NOT product numbers like "CAFE SÁNG TẠO 1 – 340G" or "SỐ 2-300G"!
    sanitized = re.sub(
        r"(?<!số\s)(?<!tạo\s)(?<![a-zà-ỹ0-9])(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)\s*[-–~]\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)(?:/[a-zà-ỹ]+)?\b",
        " ",
        low,
    )
    sanitized = re.sub(
        r"(?<!số\s)(?<!tạo\s)(?<![a-zà-ỹ0-9])(\d{2,4}(?:[.,]\d+)?)\s*[-–~]\s*(\d{2,4}(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)(?:/[a-zà-ỹ]+)?\b",
        " ",
        sanitized,
    )
    m_vix = re.search(r"(?:v[ĩỉ]|lốc|thùng|bịch)\s+(\d{1,2})\s*(?:h[ũủ]|lon|chai|gói|hộp)\s+(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)(?!\w)", sanitized)
    if m_vix:
        cnt, val, ru = Decimal(m_vix.group(1)), Decimal(m_vix.group(2).replace(",", ".")), m_vix.group(3)
        nu = "g" if ru in ("gr", "gram", "g") else ("kg" if ru == "kg" else ("ml" if ru == "ml" else "l"))
        s = format((cnt * val).normalize(), "f")
        return unit, (s.rstrip("0").rstrip(".") if "." in s else s), nu
    m_case = re.search(r"(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)\s*[-–]\s*thùng\s+(\d{1,2})\s*(?:lon|chai|hộp|h[ũủ]|gói)", sanitized)
    if m_case:
        val, ru, cnt = Decimal(m_case.group(1).replace(",", ".")), m_case.group(2), Decimal(m_case.group(3))
        nu = "g" if ru in ("gr", "gram", "g") else ("kg" if ru == "kg" else ("ml" if ru == "ml" else "l"))
        s = format((cnt * val).normalize(), "f")
        return unit, (s.rstrip("0").rstrip(".") if "." in s else s), nu
    m_mul1 = re.search(r"(?<!\d)(\d{1,2})\s*[xX×*]\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)(?!\w)", sanitized)
    if m_mul1 and Decimal(m_mul1.group(1)) <= 48:
        cnt, val, ru = Decimal(m_mul1.group(1)), Decimal(m_mul1.group(2).replace(",", ".")), m_mul1.group(3)
        nu = "g" if ru in ("gr", "gram", "g") else ("kg" if ru == "kg" else ("ml" if ru == "ml" else "l"))
        s = format((cnt * val).normalize(), "f")
        return unit, (s.rstrip("0").rstrip(".") if "." in s else s), nu
    m_mul2 = re.search(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)\s*[xX×*]\s*(\d{1,2})(?!\d)", sanitized)
    if m_mul2 and Decimal(m_mul2.group(3)) <= 6:
        val, ru, cnt = Decimal(m_mul2.group(1).replace(",", ".")), m_mul2.group(2), Decimal(m_mul2.group(3))
        nu = "g" if ru in ("gr", "gram", "g") else ("kg" if ru == "kg" else ("ml" if ru == "ml" else "l"))
        s = format((val * cnt).normalize(), "f")
        return unit, (s.rstrip("0").rstrip(".") if "." in s else s), nu
    m = re.search(r"(?<!loại\s)(?<!size\s)(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)(?!\w)", sanitized)
    if m:
        val_s = m.group(1).replace(",", ".")
        ru = m.group(2)
        nu = "g" if ru in ("gr", "gram", "g") else ("kg" if ru == "kg" else ("ml" if ru == "ml" else "l"))
        return unit, val_s, nu
    return unit, None, None


class TraiCayHoaBienAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://traicayhoabien.com (HCM)."""

    source_platform = "traicayhoabien"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        cats = raw_record.get("categories") or []
        raw_cat = " | ".join(_clean_text(c.get("name")) for c in cats if c.get("name")) or ""
        url = str(raw_record.get("permalink") or f"https://traicayhoabien.com/?p={pid}").split("?")[0]
        category_code, is_packaged = _classify(name, raw_cat)
        brand_status, brand = _extract_brand(name, is_packaged=is_packaged)
        origin_country = _extract_origin(name)
        unit, nc_val, nc_unit = _parse_unit_and_content(name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": TRAICAYHOABIEN_SUPPLIER,
                "distributor": TRAICAYHOABIEN_SUPPLIER,
                "category_code": category_code,
                "product_name": name,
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
                    "platform": "traicayhoabien_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"TCHB-{pid}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": "https://traicayhoabien.com/wp-json/wc/store/v1/products",
                    "price_includes_vat": None,
                    "raw_price": _parse_woo_price(raw_record.get("prices")),
                    "fetched_at": fetched_iso,
                    "http_status": 200,
                },
            }
        ]

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        return self.expand_product(raw_record)[0]

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
