from __future__ import annotations

from datetime import UTC, datetime
import hashlib
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://www.meronfarm.vn/ (Checker 3 Browser, host-verified):
# - CÔNG TY CỔ PHẦN THƯƠNG MẠI VÀ CÔNG NGHỆ MERON VIETNAM (ĐKKD: 0318349498)
# - HQ: 356/25 Phạm Văn Bạch, Phường Tân Sơn, TP. Hồ Chí Minh | Warehouse: 337 Tân Sơn, P.15, Q. Tân Bình, TP.HCM
# - Primary: +84384808149 | Secondary: +84372714412, +84347377250
# - Fresh produce delivery strictly within TP.HCM; VAT not published -> None (SP-02).
MERONFARM_SUPPLIER: dict[str, Any] = {
    "name": "Meron Farm (CTCP TM & CN Meron Vietnam)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "356/25 Phạm Văn Bạch, Phường Tân Sơn, TP. Hồ Chí Minh",
    "phone": "+84384808149",
    "secondary_phones": ["+84372714412", "+84347377250"],
    "website_url": "https://www.meronfarm.vn",
    "source_platform": "meronfarm",
    "source_supplier_id": "meronfarm-hcm",
}

_BRAND_LIST: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (canon, re.compile(rf"(?<!\w){re.escape(pat)}(?!\w)", re.I))
    for canon, pat in [
        ("Smile Farm", "Smile Farm"),
        ("Smile", "Smile"),
        ("Fuma", "Fuma"),
        ("Palmania", "Palmania"),
        ("Sokfarm", "Sokfarm"),
        ("Sahu", "Sahu"),
        ("Spico", "Spico"),
        ("Ann Food", "Ann Food"),
        ("DatFoods", "DatFoods"),
        ("Antofu", "Antofu"),
        ("Con Tôm Rừng", "Con Tôm Rừng"),
        ("Bamboo Food", "Bamboo Food"),
        ("Lemit", "Lemit"),
        ("Vifood", "Vifood"),
    ]
)

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("việt nam", "đà lạt", "trà vinh", "bến tre", "tiền giang", "miền tây", "tây bắc", "hòa lộc", "sóc trăng")),
    ("TW", ("đài loan",)),
    ("TH", ("thái lan",)),
    ("JP", ("nhật bản",)),
    ("KR", ("hàn quốc",)),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
)
_FALSE_ORIGIN_PHRASES = (
    "giống nhật", "giống mỹ", "giống đài loan", "dưa lưới đài loan", "ổi đài loan",
    "mít thái", "bắp mỹ", "đậu hà lan", "hắc mỹ nhân", "mỹ nhân", "sọc mỹ",
    "xà lách mỹ", "khoai lang tím úc", "tím úc",
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _extract_origin(name: str) -> str | None:
    cleaned = _clean_text(name).lower()
    for p in _FALSE_ORIGIN_PHRASES:
        cleaned = cleaned.replace(p, " ")
    hits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", cleaned) for k in kws)}
    return next(iter(hits)) if len(hits) == 1 else None


def _classify(name: str, url_cat: str) -> tuple[str, bool]:
    nm = _clean_text(name).lower()
    if url_cat == "trai-cay-tuoi":
        return "fresh_fruit", False
    if url_cat in ("rau-cu", "rau-la", "cu-qua", "rau-khac"):
        return "fresh_vegetable", False
    if url_cat == "rau-gia-vi":
        return "fresh_herb", False
    if url_cat == "nam-tuoi-kho":
        if re.search(r"\b(?:khô|sấy|đóng\s+gói)\b", nm):
            return "dried_legume_nut", True
        return "fresh_mushroom", False
    if url_cat == "gao":
        return "rice_grain", True
    if url_cat == "dau-an":
        return "cooking_oil", True
    if url_cat in ("gia-vi-kho", "gia-vi-khac"):
        if re.search(r"\bgiấm\b", nm):
            return "vinegar_cooking_wine", True
        if re.search(r"\b(?:nước\s+chấm|nước\s+tương|tương\s+ớt|tương\s+cà|sa\s+tế|nước\s+mắm)\b", nm):
            return "sauce_condiment", True
        if re.search(r"\b(?:dầu\s+mè|dầu\s+điều|dầu\s+ăn)\b", nm):
            return "cooking_oil", True
        if re.search(r"\b(?:đường|mật\s+mía|mật\s+thốt\s+nốt|mật\s+hoa\s+dừa)\b", nm):
            return "sugar_sweetener", True
        if re.search(r"\b(?:muối|hoa\s+muối)\b", nm):
            return "salt", True
        return "sauce_condiment", True
    if url_cat == "mat-ong":
        return "sugar_sweetener", True
    if url_cat in ("cac-loai-hat", "do-kho"):
        if re.search(r"\b(?:bún|phở|mì|hủ\s+tiếu|miến|nui|bánh\s+canh)\b", nm):
            return "noodle_pasta", True
        if re.search(r"\bbột\s+(?:gạo|nếp|năng|mì)\b", nm):
            return "flour_starch", True
        return "dried_legume_nut", True
    if url_cat == "do-kho-khac":
        if re.search(r"\b(?:bún|phở|mì|nui|bánh\s+canh)\b", nm):
            return "noodle_pasta", True
        return "other_packaged", True
    if url_cat == "cac-loai-tra":
        return "coffee_tea", True
    if url_cat in ("do-uong-khac", "do-uong-len-men", "do-uong-lien"):
        return "beverage_rtd", True
    if url_cat == "thit-ga":
        return "fresh_poultry", False
    if url_cat == "thit-heo":
        if re.search(r"\b(?:mỡ\s+heo|ướp\s+sẵn|xúc\s+xích|lạp\s+xưởng)\b", nm):
            return "other_packaged", True
        return "fresh_meat", False
    return "other_packaged", True


def _extract_brand(name: str, *, is_packaged: bool) -> tuple[str, str | None]:
    if not is_packaged:
        return "unbranded", None
    for canon, pat in _BRAND_LIST:
        if pat.search(name):
            return "branded", canon
    return "unbranded", None


def _parse_unit_and_content(name: str, unit_raw: str) -> tuple[str, str | None, str | None]:
    nm = _clean_text(name).lower()
    ur = _clean_text(unit_raw).lower()
    combined = f"{nm} {ur}"
    if "khay" in combined or "vỉ" in combined:
        unit = "tray"
    elif "hộp" in combined:
        unit = "box"
    elif "chai" in combined:
        unit = "bottle"
    elif re.search(r"\blon\b", nm):
        unit = "can"
    elif re.search(r"(?<!tàu\s)\bhũ\b|\blọ\b", nm) or (re.search(r"(?<!tàu\s)\bhũ\b|\blọ\b", ur) and "túi" not in nm):
        unit = "jar"
    elif re.search(r"\b(?:trái|quả|nải)\b", ur) and not re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|gr|g)\b", ur):
        unit = "pcs"
    else:
        unit = "pack"
    # Title weight takes priority over card badge (e.g. Spico "Hũ 130gr" vs badge "hũ 100 gr")
    for src in (nm, ur):
        m = re.search(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|ml|l)(?!\w)", src)
        if m:
            val_s = m.group(1).replace(",", ".")
            ru = m.group(2)
            nu = "g" if ru in ("gr", "gram", "g") else ru
            if unit == "pack" and nu == "kg" and float(val_s) == 1.0:
                unit = "kg"
            return unit, val_s, nu
    return unit, None, None


class MeronFarmAdapter(BaseSourceAdapter):
    """Normalize SSR product cards from https://www.meronfarm.vn (HCM)."""

    source_platform = "meronfarm"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        name = _clean_text(raw_record.get("name"))
        url = str(raw_record.get("url") or "https://www.meronfarm.vn").strip()
        parts = url.split("/")
        url_cat = parts[3] if len(parts) > 3 else ""
        slug = parts[-1] or re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        raw_price = raw_record.get("price")
        if raw_price is not None and int(raw_price) <= 10:
            raw_price = None
        category_code, is_packaged = _classify(name, url_cat)
        brand_status, brand = _extract_brand(name, is_packaged=is_packaged)
        unit, nc_val, nc_unit = _parse_unit_and_content(name, str(raw_record.get("unit_raw") or ""))
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        sku_hash = hashlib.sha1(url.encode("utf-8")).hexdigest()[:8]
        sku_slug = f"{slug[:48]}-{sku_hash}"
        return [
            {
                "supplier": MERONFARM_SUPPLIER,
                "distributor": MERONFARM_SUPPLIER,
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
                "origin_country": _extract_origin(name),
                "origin_region": None,
                "source": {
                    "platform": "meronfarm_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"MRF-{sku_slug}",
                    "raw_category": url_cat or None,
                    "url": url,
                    "api_endpoint": f"https://www.meronfarm.vn/{url_cat}" if url_cat else "https://www.meronfarm.vn/",
                    "price_includes_vat": None,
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
