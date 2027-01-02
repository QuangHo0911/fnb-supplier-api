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

# Verified live on https://nongsandungha.com/ (Checker 3 Browser, host-verified):
# - CÔNG TY CỔ PHẦN PHÁT TRIỂN DŨNG HÀ (ĐKKD: 0108783652, HCM branch 0108783652-001)
# - HCM branch: B/Số 02 Phan Văn Hùm, KP 3, P. Trung Mỹ Tây, Q.12, TP. Hồ Chí Minh
# - HCM hotline: +84869398658 | Secondary: +84866918366 (CSKH), +84385183683, +84345902357, +84967929488
# - VAT inclusion/exclusion not published -> None (SP-02).
# - Per-product HN vs HCM price split via attribute_pa_giao-hang-tu -> STRICTLY HCM variations ingested!
NONGSANDUNGHA_SUPPLIER: dict[str, Any] = {
    "name": "Nông Sản Dũng Hà - CN TP.HCM (CTCP Phát Triển Dũng Hà)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "B/Số 02 Phan Văn Hùm, KP 3, P. Trung Mỹ Tây, Quận 12, TP. Hồ Chí Minh",
    "phone": "+84869398658",
    "secondary_phones": ["+84866918366", "+84385183683", "+84345902357", "+84967929488"],
    "website_url": "https://nongsandungha.com",
    "source_platform": "nongsandungha",
    "source_supplier_id": "nongsandungha-hcm",
}

_NON_FNB_CAT_RE = re.compile(
    r"\b(?:hạt\s+giống|thuốc\s+nam|dược\s+liệu|cây\s+giống|phân\s+bón|vật\s+tư|chậu\s+cây|túi\s+đựng|dụng\s+cụ|tinh\s+dầu\s+tự\s+nhiên)\b",
    re.I,
)
_NON_FNB_TITLE_RE = re.compile(
    r"\b(?:hạt\s+giống|thuốc\s+nam|thảo\s+dược\s+tắm|lá\s+xông|túi\s+lọc\s+gội|nước\s+rửa|giặt\s+xả|xà\s+bông|phân\s+bón|cây\s+giống|"
    r"tinh\s+dầu|hydrosol|nụ\s+hương\s+thảo|nụ\s+khuynh\s+diệp|nhang\b|trầm\s+hương|bột\s+tắm|bồ\s+kết|"
    r"xịt\s+dưỡng\s+tóc|nước\s+súc\s+miệng|diệp\s+hạ\s+châu|cà\s+gai\s+leo|giảo\s+cổ\s+lam|chuối\s+hột\s+khô|"
    r"đương\s+quy|hà\s+thủ\s+ô|sâm\s+cau|ba\s+kích|lá\s+xạ\s+đen|nấm\s+lim\s+xanh|dâm\s+dương\s+hoắc|mạch\s+môn|sâu\s+chít|"
    r"củ\s+nhàu\s+khô|nhân\s+trần\s+khô|tam\s+thất|bồ\s+công\s+anh\s+khô|chè\s+vằng\s+khô|hoa\s+đu\s+đủ\s+đực|đinh\s+lăng)\b",
    re.I,
)

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("việt nam", "đà lạt", "lâm đồng", "hưng yên", "bắc giang", "miền tây", "bến tre", "tiền giang", "lạng sơn", "hà giang", "tây bắc", "sa pa", "sapa", "sơn la", "ninh thuận", "phú quốc", "bình phước", "đắk lắk", "nghệ an", "hải dương")),
    ("KR", ("hàn quốc",)),
    ("JP", ("nhật bản",)),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
    ("NZ", ("new zealand", "newzealand")),
    ("TW", ("đài loan",)),
    ("TH", ("thái lan",)),
    ("CN", ("trung quốc", "nội địa trung", "tân cương")),
    ("FR", ("pháp",)),
    ("CL", ("chile", "chi lê")),
    ("PE", ("peru",)),
    ("ZA", ("nam phi",)),
    ("IN", ("ấn độ",)),
    ("NO", ("na uy", "nauy")),
)
_FALSE_ORIGIN_PHRASES = (
    "đậu hà lan", "hà lan", "mỹ nhân", "giống nhật", "giống mỹ",
    "giống úc", "giống pháp", "giống đài loan", "giống thái", "ổi đài loan", "kiểu hàn",
    "kiểu nhật", "kiểu thái", "vị thái", "vị hàn", "vị nhật", "mỳ ý", "mì ý",
    "chè xanh tân cương", "trà tân cương",
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_nongsandungha_non_fnb(name: str, raw_cat: str) -> bool:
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
    if "nội địa trung" in raw_low:
        return "CN"
    cleaned = raw_low
    # Only strip corn "bắp mỹ" when NOT preceded by beef "bò " (e.g. "Thịt Bò Bắp Mỹ – Úc" is dual-origin US/AU!)
    cleaned = re.sub(r"(?<!bò\s)\bbắp\s+mỹ\b", " ", cleaned)
    for p in _FALSE_ORIGIN_PHRASES:
        cleaned = cleaned.replace(p, " ")
    hits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", cleaned) for k in kws)}
    return next(iter(hits)) if len(hits) == 1 else None


def _classify(name: str, raw_cat: str) -> tuple[str, bool]:
    nm = _clean_text(name).lower()
    rc = _clean_text(raw_cat).lower()
    # Processed / preserved / canned checks FIRST (including variation-level labels!)
    if re.search(r"\b(?:đóng\s+hộp|ngâm\s+sẵn|ngâm\s+chua|ngâm\s+giấm|muối\s+dưa|dưa\s+muối|muối\s+chua|trứng\s+vịt\s+muối|hột\s+vịt\s+muối|bắc\s+thảo)\b", nm):
        return "pickled_preserved", True
    if re.search(r"\b(?:một\s+nắng|1\s+nắng|chả\s+cá)\b", nm):
        return "processed_seafood", True
    if re.search(r"\b(?:bột\s+ớt|lá\s+xạ\s+hương\s+khô)\b", nm):
        return "spice_dry", True
    if re.search(r"\bmóng\s+giò\s+(?:an\s+việt|cp)\b", nm):
        return "frozen_meat", True
    if re.search(r"\b(?:tim\s+lợn|lườn\s+gà)\b", nm) and "đóng hộp" not in nm:
        return "fresh_meat", False
    if "đông lạnh" in rc or "đông lạnh" in nm:
        return "frozen_prepared_food", True
    if re.search(r"\btrà\b", nm) or "trà các loại" in rc:
        return "coffee_tea", True
    if "bột các loại" in rc or nm.startswith("bột "):
        return "flour_starch", True
    if "gia vị" in rc:
        return "spice_dry", True
    if "trái cây sấy" in rc or "hạt dinh dưỡng" in rc or "đồ khô" in rc or "thực phẩm khô" in rc or re.search(r"\b(?:khô|sấy)\b", nm):
        return "dried_legume_nut", True
    if "bánh kẹo" in rc or "quà biếu" in rc or "đồ ướt" in rc:
        return "other_packaged", True
    if re.search(r"\btrứng\s+(?:gà|vịt|cút)\b", nm):
        return "fresh_egg", False
    # Fresh seafood / meat / herbs / veg BEFORE generic "đặc sản vùng miền"
    if "cá biển" in rc or re.search(r"\b(?:cá\s+chép\s+tươi|cá\s+tươi|tôm\s+tươi|mực\s+tươi)\b", nm):
        return "fresh_seafood", False
    if "thịt lợn" in rc or "thịt bò" in rc or "thịt gà" in rc or re.search(r"\b(?:tim\s+lợn|móng\s+giò\s+lợn|lườn\s+gà)\b", nm):
        return "fresh_meat", False
    if re.search(r"\b(?:lá\s+lồm\s+tươi|hoa\s+thiên\s+lý|rau\s+kèo\s+nèo|quả\s+sake)\b", nm):
        return "fresh_vegetable", False
    if "hoa quả" in rc:
        return "fresh_fruit", False
    if re.search(r"\bnấm\b", nm) and not re.search(r"\b(?:combo\s+rau|lẩu\s+nấm)\b", nm):
        return "fresh_mushroom", False
    if "rau củ" in rc or "rau sạch" in rc:
        if re.search(r"\b(?:húng|ngò|rau\s+răm|thì\s+là|tía\s+tô|hành\s+lá|hẹ)\b", nm):
            return "fresh_herb", False
        return "fresh_vegetable", False
    if "đặc sản vùng miền" in rc:
        return "other_packaged", True
    return "other_packaged", True


def _extract_attr_label(variation_str: str) -> str:
    # Strip "Giao hàng từ: Hồ Chí Minh" so product_name only appends the pack/size part!
    parts = [p.strip() for p in _clean_text(variation_str).split(",") if p.strip()]
    keep = [re.sub(r"^[^:]+:\s*", "", p).strip() for p in parts if "giao hàng từ" not in p.lower() and "hồ chí minh" not in p.lower()]
    return " - ".join(k for k in keep if k)


def _guess_unit(text: str) -> str:
    low = text.lower()
    if re.search(r"\b(?:khay|vỉ)\b", low):
        return "tray"
    if re.search(r"\b(?:thùng|hộp|lốc)\b", low):
        return "box"
    if re.search(r"\bchai\b", low):
        return "bottle"
    if re.search(r"\blon\b", low):
        return "can"
    if re.search(r"\b(?:hũ|lọ)\b", low):
        return "jar"
    if re.search(r"\b(?:túi|bịch|gói|bao)\b", low):
        return "pack"
    if re.search(r"\bbó\b", low):
        return "bunch"
    if re.search(r"\b(?:trái|quả|cây|cái)\b", low):
        return "pcs"
    if re.search(r"\blá\b", low) and not re.search(r"\d+\s*(?:kg|gr|gram|g)\b", low):
        return "pcs"
    return "pack"


def _parse_unit_and_content(attr_label: str, parent_name: str) -> tuple[str, str | None, str | None]:
    txt = _clean_text(attr_label) or _clean_text(parent_name)
    low = txt.lower()
    # Ignore promotional gift clauses ("+ tặng 10g...", "tặng 50g ... khi mua ...")
    low = re.sub(r"\+?\s*tặng\s+.*$", " ", low).strip()
    if not low:
        return _guess_unit(_clean_text(parent_name).lower()), None, None
    unit = _guess_unit(low)
    # Always strip range weights (both "1-2kg" and "400 – 700g" / "300g – 400g"), NOT grade labels like "B1 – 1kg"!
    sanitized = re.sub(
        r"(?<![a-zà-ỹ0-9])(\d+(?:[.,]\d+)?)\s*(?:kg|gr|gram|g|lít|l|ml)?\s*[-–~]\s*(\d+(?:[.,]\d+)?)\s*(?:kg|gr|gram|g|lít|l|ml)(?:/[a-zà-ỹ]+)?\b",
        " ",
        low,
    )
    # Handle multipacks: "5g x 9 gói", "2 lọ x 350ml"
    m_mul1 = re.search(r"(?<!\d)(\d{1,2})\s*(?:gói|lọ|hộp|chai|lon|túi|hũ)?\s*[xX×*]\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)(?!\w)", sanitized)
    if m_mul1 and Decimal(m_mul1.group(1)) <= 12:
        cnt, val, ru = Decimal(m_mul1.group(1)), Decimal(m_mul1.group(2).replace(",", ".")), m_mul1.group(3)
        nu = "g" if ru in ("gr", "gram", "g") else ("kg" if ru == "kg" else ("ml" if ru == "ml" else "l"))
        s = format((cnt * val).normalize(), "f")
        return unit, (s.rstrip("0").rstrip(".") if "." in s else s), nu
    m_mul2 = re.search(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|lít|l|ml)\s*[xX×*]\s*(\d{1,2})(?!\d)", sanitized)
    if m_mul2 and Decimal(m_mul2.group(3)) <= 12:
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


class NongSanDungHaAdapter(BaseSourceAdapter):
    """Normalize HCM-only WooCommerce variations from https://nongsandungha.com (Q.12 TP.HCM branch)."""

    source_platform = "nongsandungha"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        vid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("name"))
        cats = raw_record.get("_parent_categories") or raw_record.get("categories") or []
        raw_cat = " | ".join(_clean_text(c.get("name")) for c in cats if c.get("name")) or ""
        attr_label = _extract_attr_label(str(raw_record.get("variation") or ""))
        name = f"{parent_name} - {attr_label}" if attr_label else parent_name
        url = str(raw_record.get("permalink") or f"https://nongsandungha.com/?p={vid}").split("?")[0]

        category_code, is_packaged = _classify(name, raw_cat)
        low_nm = name.lower()
        if is_packaged and re.search(r"\bmiwon\b", low_nm):
            brand_status, brand = "branded", "Miwon"
        elif is_packaged and re.search(r"\bba\s+nhất\b", low_nm):
            brand_status, brand = "branded", "Ba Nhất"
        elif is_packaged and re.search(r"\ban\s+việt\b", low_nm):
            brand_status, brand = "branded", "An Việt"
        elif is_packaged and re.search(r"\bmóng\s+giò\s+cp\b", low_nm):
            brand_status, brand = "branded", "CP"
        elif is_packaged and "dũng hà" in low_nm:
            brand_status, brand = "branded", "Nông Sản Dũng Hà"
        else:
            brand_status, brand = "unbranded", None

        origin_country = _extract_origin(name)
        unit, nc_val, nc_unit = _parse_unit_and_content(attr_label, parent_name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        return [
            {
                "supplier": NONGSANDUNGHA_SUPPLIER,
                "distributor": NONGSANDUNGHA_SUPPLIER,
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
                    "platform": "nongsandungha_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"NSDH-{vid}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": "https://nongsandungha.com/wp-json/wc/store/v1/products?type=variation",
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
