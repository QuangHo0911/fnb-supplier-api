from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://roots.vn/ (Checker 3 Browser, host-verified):
# - CÔNG TY TNHH HỮU CƠ AN NHIÊN (MST: 0316826963)
# - Address: 237 - 239 - 241 Nguyễn Công Trứ, Phường Bến Thành, TP. Hồ Chí Minh
# - Hotline: 082 333 6868 -> +84823336868
# - /terms Section II.1 explicitly states prices include VAT -> price_includes_vat=True.
ROOTS_SUPPLIER: dict[str, Any] = {
    "name": "ROOTS Organic Store (Công ty TNHH Hữu Cơ An Nhiên)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "237 - 239 - 241 Nguyễn Công Trứ, Phường Bến Thành, TP. Hồ Chí Minh",
    "phone": "+84823336868",
    "website_url": "https://roots.vn",
    "source_platform": "roots",
    "source_supplier_id": "roots-hcm",
}

_UNIT_MAP: dict[str, str] = {
    "kg": "kg", "g": "pack", "gr": "pack", "gói": "pack", "túi": "pack", "bịch": "pack",
    "bó": "bunch", "hộp": "box", "thùng": "box", "giỏ": "box", "lốc": "box",
    "khay": "tray", "vỉ": "tray", "trái": "pcs", "quả": "pcs", "củ": "pcs", "cây": "pcs",
    "chai": "bottle", "hũ": "jar", "lọ": "jar", "lon": "can",
}

_ORIGIN_MAP: dict[str, str] = {
    "việt nam": "VN", "viet nam": "VN", "vietnam": "VN", "đà lạt": "VN",
    "mỹ": "US", "usa": "US", "hoa kỳ": "US", "united states": "US",
    "úc": "AU", "australia": "AU",
    "new zealand": "NZ", "hàn quốc": "KR", "korea": "KR",
    "nhật bản": "JP", "japan": "JP", "trung quốc": "CN", "china": "CN",
    "đài loan": "TW", "taiwan": "TW", "thái lan": "TH", "thailand": "TH",
    "nam phi": "ZA", "south africa": "ZA", "chile": "CL", "peru": "PE",
    "pháp": "FR", "france": "FR", "ý": "IT", "italy": "IT",
    "tây ban nha": "ES", "spain": "ES", "hà lan": "NL", "netherlands": "NL",
    "ấn độ": "IN", "india": "IN", "canada": "CA", "đức": "DE", "germany": "DE",
    "bỉ": "BE", "belgium": "BE", "ba lan": "PL", "poland": "PL",
    "indonesia": "ID", "malaysia": "MY", "philippines": "PH", "mexico": "MX",
    "brazil": "BR", "ecuador": "EC", "campuchia": "KH", "lào": "LA",
    "anh": "GB", "uk": "GB", "thổ nhĩ kỳ": "TR", "turkey": "TR", "hy lạp": "GR",
    "ai cập": "EG", "israel": "IL", "nga": "RU", "russia": "RU",
}

_BRAND_CANON: dict[str, str] = {
    "amavie foods": "AmaVie Foods", "anbio": "Anbio", "atlas garden": "Atlas Garden",
    "aztec organics": "Aztec Organics", "bibigo": "Bibigo", "bio planet": "Bio Planet",
    "bioitalia": "Bioitalia", "bob's red mill": "Bob's Red Mill", "c'lavie": "C'LaVie",
    "dragon superfoods": "Dragon Superfoods", "heritage": "Heritage", "just organik": "Just Organik",
    "kirkland": "Kirkland", "lotus": "Lotus", "markal": "Markal", "mckenzie's": "McKenzie's",
    "naturgreen": "NaturGreen", "pam's": "Pam's", "primeal": "Primeal", "probios": "Probios",
    "sabarot": "Sabarot", "sottolestelle": "Sottolestelle", "sunny harvest": "Sunny Harvest",
    "the farm house": "The Farm House", "tojy": "Tojy", "vi nguyen": "Vị Nguyên", "yamada": "Yamada",
}

_BAD_BRANDS = {"", "generic", "no brand", "nobrand", "khác", "không có", "đang cập nhật", "n/a", "none"}


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _map_origin(raw_origin: str | None) -> str | None:
    low = _clean_text(raw_origin).lower()
    if not low or low in ("n/a", "khác", "đang cập nhật", "nhiều nước"):
        return None
    if low in _ORIGIN_MAP:
        return _ORIGIN_MAP[low]
    for k, code in _ORIGIN_MAP.items():
        if re.search(rf"(?<!\w){re.escape(k)}(?!\w)", low):
            return code
    return None


def _classify(name: str, sub_group: str, code: str = "") -> tuple[str, bool]:
    nm = _clean_text(name).lower()
    sg = _clean_text(sub_group).lower()
    cu = code.upper()
    # Explicit rescues for fresh produce with deceptive substrings (e.g. lemon basil, bí đao chanh, nho kẹo, bí bánh xe, lựu hạt mềm)
    if re.search(r"\b(?:lá\s+é|lemon\s+basil|ngải\s+giấm|tarragon)\b", nm):
        return "fresh_herb", False
    if re.search(r"\b(?:bí\s+đao\s+chanh|bí\s+đỏ\s+bánh\s+xe|bí\s+hạt\s+đậu|bí\s+hạt\s+dẻ|rau\s+nấu\s+canh\s+chua|combo\s+khoai\s+lang)\b", nm):
        return "fresh_vegetable", False
    if "combo lẩu nấm" in nm:
        return "fresh_mushroom", False
    if re.search(r"\b(?:hương\s+mật\s+ong|táo\s+kẹo|nho\s+.*\bkẹo\b|lựu\s+.*hạt\s+(?:mềm|đen))\b", nm):
        return "fresh_fruit", False
    # Explicit tofu / seaweed / boiled / tea / dry pulses / dried fungus leaks caught by C1
    if cu.startswith("TOF") or "đậu hủ" in sg or "kim chi" in sg or "kim chi" in nm or "măng chua" in nm or "ngâm chua" in nm or "muối chua" in nm or "đậu hủ" in nm or "đậu hũ" in nm or "tàu hũ" in nm or "surfing tofu" in nm:
        if "kim chi" in nm or "chua" in nm or "muối" in nm:
            return "pickled_preserved", True
        return "other_packaged", True
    if "rong nho tách nước" in nm or "dehydrated grape seaweed" in nm or "rong nho xốt" in nm:
        return "dried_seaweed", True
    if "cà rốt luộc" in nm or "pre-cut boiled" in nm:
        return "other_packaged", True
    if "chè xanh" in nm or "green tea leaves" in nm:
        return "coffee_tea", True
    if "nấm mèo" in nm and ("cắt sợi" in nm or "nguyên tai" in nm or "black fungus" in nm):
        return "dried_legume_nut", True
    if cu.startswith("BEA") or "hạt, đậu" in sg or re.search(r"\b(?:hạt\s+|đậu\s+khô|sấy|khô|treo\s+gió)\b", nm):
        if not re.search(r"\b(?:có\s+hạt|không\s+hạt|nhiều\s+hạt|đậu\s+bắp|đậu\s+đũa|đậu\s+cô\s+ve|đậu\s+hà\s+lan\s+tươi|đậu\s+hà\s+lan\s+hạt|đậu\s+nành\s+nhật\s+tươi|hạt\s+sen\s+tươi)\b", nm):
            return "dried_legume_nut", True
    if re.search(r"\b(?:đông\s+lạnh|cấp\s+đông|mứt|kẹo|bánh|trà\s+|nước\s+ép|siro|mật\s+ong|dầu\s+|giấm|bột\s+|tương\s+|sốt\s+|giỏ\s+quà|hộp\s+quà|combo|hoa\s+tươi|bó\s+hoa)\b", nm):
        if "nước ép" in nm or "siro" in nm:
            return "beverage_rtd", True
        if "trà " in nm:
            return "coffee_tea", True
        if "bột " in nm:
            return "flour_starch", True
        if "mật ong" in nm or "tương " in nm or "sốt " in nm:
            return "sauce_condiment", True
        return "other_packaged", True
    if re.search(r"\bnấm\b", nm) or "nấm" in sg:
        if re.search(r"\bhoa\b", nm) and "nấm" not in nm:
            return "other_packaged", True
        return "fresh_mushroom", False
    # Explicit fruit prefix / citrus swaps
    if cu.startswith("FRU") or "trái cây" in sg or "fruit" in sg or re.search(r"\b(?:chanh\s+|tắc\s+|lime|lemon|dứa\s+mật|xoài\s+cát|quýt\s+mini)\b", nm):
        if "lá chanh" in nm or "kaffir lime leaf" in nm or "kaffir lime leaves" in nm:
            return "fresh_herb", False
        return "fresh_fruit", False
    # Celery / celeriac / dọc mùng belong in fresh_vegetable (NOT fresh_herb!)
    if re.search(r"\b(?:bạc\s+hà\s*\(dọc\s+mùng\)|bạc\s+hà\s*/\s*dọc\s+mùng|dọc\s+mùng|củ\s+cần\s+tây|celeriac|cần\s+tây)\b", nm):
        return "fresh_vegetable", False
    if re.search(r"\b(?:lá\s+gia\s+vị|gia\s+vị\s+âu|cần\s+nước|cần\s+tàu|cần\s+gia\s+vị|lá\s+mè|húng|ngò|thì\s+là|tía\s+tô|kinh\s+giới|hành\s+lá|lá\s+lốt|lá\s+chanh|lá\s+giang|hẹ|diếp\s+cá|sả|rau\s+răm|rau\s+thơm|hương\s+thảo|xạ\s+hương|bạc\s+hà|basil|thyme|rosemary|mint|dill|parsley|cilantro|sage|oregano)\b", nm):
        if re.search(r"\b(?:cải|bắp|dưa|khoai|cà\s+rốt|đậu|bí|bầu|nấm|tỏi|giá|ớt)\b", nm):
            return "fresh_vegetable", False
        return "fresh_herb", False
    return "fresh_vegetable", False


def _parse_unit_and_content(dvt: str | None, spec: str | None, name: str = "") -> tuple[str, str | None, str | None]:
    ulow = _clean_text(dvt).lower()
    unit = _UNIT_MAP.get(ulow, "pack")
    slow = _clean_text(spec).lower()
    nlow = _clean_text(name).lower()
    # Guard merchant scale typos like QuyCachKL='200 Kg' when title explicitly says '(200g)'!
    mt = re.search(r"\((\d+(?:[.,]\d+)?)\s*(kg|gram|gr|g|ml|l)\)", nlow)
    m = re.search(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gram|gr|g|ml|l)(?!\w)", slow)
    if m and not (m.start() > 0 and slow[m.start() - 1] in "-–"):
        val_s = m.group(1).replace(",", ".")
        ru = m.group(2)
        nu = "g" if ru in ("gram", "gr", "g") else ru
        if mt and nu == "kg" and float(val_s) >= 50 and mt.group(2) in ("g", "gr", "gram"):
            return unit, mt.group(1).replace(",", "."), "g"
        return unit, val_s, nu
    if mt:
        ru = mt.group(2)
        nu = "g" if ru in ("gram", "gr", "g") else ru
        vs = mt.group(1).replace(",", ".")
        if unit == "kg" and not ((nu == "kg" and float(vs) == 1.0) or (nu == "g" and float(vs) == 1000.0)):
            unit = "pack"
        return unit, vs, nu
    return unit, None, None


class RootsAdapter(BaseSourceAdapter):
    """Normalize embedded JSON product records from https://roots.vn (An Nhiên Organic HCM)."""

    source_platform = "roots"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = True

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record.get("id") or "").strip()
        code = _clean_text(raw_record.get("MaNoiBo")) or pid
        name = _clean_text(raw_record.get("TenSanPham"))
        slug = _clean_text(raw_record.get("Slug") or raw_record.get("slug") or "")
        url = f"https://roots.vn/san-pham/{slug}" if slug else f"https://roots.vn/danh-muc/trai-cay-rau-cu"
        sub_group = _clean_text(raw_record.get("PhanNhom"))
        after_p = raw_record.get("GiaSauKm")
        before_p = raw_record.get("GiaTruocKm")
        raw_price: int | float | None = None
        for cand in (after_p, before_p):
            if cand is not None:
                try:
                    fv = float(cand)
                    if fv > 10:
                        raw_price = int(fv) if fv == int(fv) else fv
                        break
                except ValueError:
                    continue
        category_code, is_packaged = _classify(name, sub_group, code)
        raw_brand = _clean_text(raw_record.get("Brand"))
        canon_brand = _BRAND_CANON.get(raw_brand.lower(), raw_brand)
        if raw_brand.lower() not in _BAD_BRANDS and is_packaged:
            brand_status, brand = "branded", canon_brand
        else:
            brand_status, brand = "unbranded", None
        unit, nc_val, nc_unit = _parse_unit_and_content(raw_record.get("Dvt"), raw_record.get("QuyCachKL"), name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": ROOTS_SUPPLIER,
                "distributor": ROOTS_SUPPLIER,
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
                "origin_country": _map_origin(raw_record.get("XuatXu")),
                "origin_region": None,
                "source": {
                    "platform": "roots_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"ROOTS-{code}",
                    "raw_category": sub_group or None,
                    "url": url,
                    "api_endpoint": "https://roots.vn/danh-muc/trai-cay-rau-cu",
                    "price_includes_vat": True,
                    "raw_price": raw_price,
                    "fetched_at": fetched_iso,
                    "http_status": 200,
                },
            }
        ]

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        return self.expand_product(raw_record)[0]

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
