from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live on https://hungthinhfood.com/ (Checker 3 Browser, host-verified):
# - Công ty TNHH TM Hưng Thịnh Food (MST/ĐKKD not published on website)
# - Chợ đầu mối nông sản Thủ Đức, TP.HCM | Số 141, Quốc Lộ 1A, Phường Tam Bình, TP. Hồ Chí Minh
# - Hotline/Zalo: +84397497954 (no secondary phone)
# - Public VND wholesale table at /bang-gia; VAT inclusion/exclusion not published -> None (SP-02).
HUNGTHINHFOOD_SUPPLIER: dict[str, Any] = {
    "name": "Hưng Thịnh Food (Công ty TNHH TM Hưng Thịnh Food)",
    "supplier_role": "wholesaler",
    "city_code": "HCM",
    "address": "Số 141, Quốc Lộ 1A, Phường Tam Bình, TP. Hồ Chí Minh",
    "phone": "+84397497954",
    "website_url": "https://hungthinhfood.com",
    "source_platform": "hungthinhfood",
    "source_supplier_id": "hungthinhfood-hcm",
}

_UNIT_MAP: dict[str, str] = {
    "kg": "kg",
    "g": "pack",
    "gr": "pack",
    "bó": "bunch",
    "trái": "pcs",
    "quả": "pcs",
    "củ": "pcs",
    "cây": "pcs",
    "con": "pcs",
    "miếng": "pcs",
    "bịch": "pack",
    "gói": "pack",
    "túi": "pack",
    "hộp": "box",
    "khay": "tray",
    "vỉ": "tray",
    "chai": "bottle",
    "lon": "can",
    "lít": "bottle",
    "hũ": "jar",
    "ổ": "pcs",
    "lốc": "box",
    "bông": "pcs",
}

_ORIGIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("VN", ("đà lạt", "việt nam", "lâm đồng", "miền tây", "phan thiết", "ninh thuận", "bến tre", "tiền giang", "bắc giang", "hưng yên")),
    ("CN", ("trung quốc",)),
    ("TH", ("thái lan",)),
    ("US", ("mỹ", "usa")),
    ("AU", ("úc", "australia")),
    ("KR", ("hàn quốc",)),
    ("JP", ("nhật bản",)),
    ("NZ", ("new zealand",)),
    ("TW", ("đài loan",)),
    ("FR", ("pháp",)),
)
_NON_FNB_TITLE_RE = re.compile(r"\b(?:bông\s+cúng|hoa\s+cúng|vàng\s+mã|nhang\b)\b", re.I)


def is_hungthinhfood_non_fnb(name: str) -> bool:
    return bool(_NON_FNB_TITLE_RE.search(name))


_FALSE_ORIGIN_PHRASES = (
    "giống nhật", "giống mỹ", "giống đài loan", "giống thái",
    "ổi đài loan", "bắp mỹ", "đậu hà lan", "đài thơm", "bắc thảo", "bách thảo", "nam mỹ",
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    txt = re.sub(r"[\x00-\x1f\x7f]+", "", txt)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _parse_vnd(raw: str | None) -> int | None:
    s = _clean_text(raw).replace(".", "").replace(",", "").replace("₫", "").replace("đ", "").strip()
    if not s or s in ("–", "-", "—"):
        return None
    m = re.fullmatch(r"(\d+)", s)
    if not m:
        return None
    val = int(m.group(1))
    return val if val > 10 else None


def _extract_origin(name: str) -> str | None:
    cleaned = _clean_text(name).lower()
    for p in _FALSE_ORIGIN_PHRASES:
        cleaned = cleaned.replace(p, " ")
    hits = {code for code, kws in _ORIGIN_RULES if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", cleaned) for k in kws)}
    return next(iter(hits)) if len(hits) == 1 else None


def _classify(name: str, raw_cat: str) -> tuple[str, bool]:
    nm = _clean_text(name).lower()
    rc = _clean_text(raw_cat).lower()
    if re.search(r"\b(?:trứng\s+muối|trứng\s+bách\s+thảo|dưa\s+muối|củ\s+cải\s+muối|dưa\s+cải\s+chua|măng\s+chua|ngó\s+sen\s+chua|sa\s+pấu|ngâm|sấy|khô)\b", nm):
        return "pickled_preserved", True
    if re.search(r"\b(?:hành\s+phi|tỏi\s+phi|mít\s+non\s+luộc|măng\s+luộc|lột\s+vỏ)\b", nm):
        return "other_packaged", True
    if "trứng" in rc:
        return "fresh_egg", False
    if "gạo" in rc:
        return "rice_grain", True
    if "đậu hũ" in rc or "bún" in rc:
        return "other_packaged", True
    if "nấm" in rc:
        return "fresh_mushroom", False
    if "rau thơm" in rc:
        if "tiêu xanh" in nm:
            return "fresh_herb", False
        if re.search(r"\b(?:gia\s+vị|tỏi\s+khô|hành\s+khô|tiêu|ớt\s+bột|muối)\b", nm):
            return "spice_dry", True
        return "fresh_herb", False
    if "trái cây" in rc:
        return "fresh_fruit", False
    if "sơ chế" in rc:
        return "fresh_vegetable", False
    if "rau ăn lá" in rc or "củ & quả" in rc:
        return "fresh_vegetable", False
    if "nhập khẩu" in rc:
        if re.search(r"\b(?:táo|lê|nho|cam|quýt|cherry|kiwi|việt\s+quất|dâu)\b", nm):
            return "fresh_fruit", False
        return "fresh_vegetable", False
    return "other_packaged", True


def _map_unit(unit_raw: str, name: str = "") -> tuple[str, str | None, str | None]:
    u = _clean_text(unit_raw).lower()
    if u in ("lít", "lit", "l"):
        return "l", "1", "l"
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*(kg|g|gr|ml|l)", u)
    if m:
        val_s = m.group(1).replace(",", ".")
        ru = m.group(2)
        nu = "g" if ru in ("g", "gr") else ru
        unit = "kg" if (nu == "kg" and float(val_s) == 1.0) else "pack"
        return unit, val_s, nu
    mapped = _UNIT_MAP.get(u, "pack")
    if mapped == "kg":
        return "kg", "1", "kg"
    nm = _clean_text(name).lower()
    nm_no_rng = re.sub(r"(\d+(?:[.,]\d+)?)\s*(?:kg|g|gr|ml|l)?\s*[-–~]\s*(\d+(?:[.,]\d+)?)\s*(?:kg|g|gr|ml|l)\b", " ", nm)
    mn = re.search(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|ml|l)(?!\w)", nm_no_rng)
    if mn:
        val_s = mn.group(1).replace(",", ".")
        ru = mn.group(2)
        nu = "g" if ru in ("g", "gr", "gram") else ru
        return mapped, val_s, nu
    return mapped, None, None


class HungThinhFoodAdapter(BaseSourceAdapter):
    """Normalize public B2B wholesale price-table records from https://hungthinhfood.com/bang-gia (HCM)."""

    source_platform = "hungthinhfood"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        name = _clean_text(raw_record.get("name"))
        raw_cat = _clean_text(raw_record.get("category"))
        href = str(raw_record.get("href") or "").strip()
        slug = href.strip("/").split("/")[-1] if href else re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        url = f"https://hungthinhfood.com{href}" if href.startswith("/") else (href or "https://hungthinhfood.com/bang-gia")
        category_code, is_packaged = _classify(name, raw_cat)
        unit, nc_val, nc_unit = _map_unit(str(raw_record.get("unit_raw") or ""), name)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return [
            {
                "supplier": HUNGTHINHFOOD_SUPPLIER,
                "distributor": HUNGTHINHFOOD_SUPPLIER,
                "category_code": category_code,
                "product_name": name,
                "is_packaged": is_packaged,
                "brand_status": "unbranded",
                "brand": None,
                "unit": unit,
                "net_content_value": nc_val,
                "net_content_unit": nc_unit,
                "vat_status": None,
                "vat_rate": None,
                "origin_country": _extract_origin(name),
                "origin_region": None,
                "source": {
                    "platform": "hungthinhfood_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"HTF-{slug}",
                    "raw_category": raw_cat or None,
                    "url": url,
                    "api_endpoint": "https://hungthinhfood.com/bang-gia",
                    "price_includes_vat": None,
                    "raw_price": _parse_vnd(raw_record.get("price_raw")),
                    "fetched_at": fetched_iso,
                    "http_status": 200,
                },
            }
        ]

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        return self.expand_product(raw_record)[0]

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
