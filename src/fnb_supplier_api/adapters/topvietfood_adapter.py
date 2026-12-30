from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter, resolve_frozen_protein_category

# Verified public contact details from https://topvietfood.com/lien-he/
TOPVIETFOOD_SUPPLIER: dict[str, Any] = {
    "name": "Công ty TNHH Thực phẩm Top Việt (TopVietFood)",
    "supplier_role": "wholesaler",
    "city_code": "DAD",
    "address": "Lô 52-53 B4 (số 167-169) Trần Sâm, Nại Hiên Đông, Sơn Trà, TP. Đà Nẵng",
    "phone": "+84988888143",
    "secondary_phones": [
        "+84935388143",
        "+84905558143",
        "+84905588143",
        "+84935558143",
        "+84935568143",
        "+84935588143",
    ],
    "website_url": "https://topvietfood.com",
    "source_platform": "topvietfood",
    "source_supplier_id": "topvietfood-dad",
}

# Safe 1-to-1 category mappings. Ambiguous bundles (ĂN VẶT, KHO SỈ THỰC PHẨM, SẢN PHẨM BÁN CHẠY) stay None (pending_review).
TOPVIETFOOD_CATEGORY_MAP: dict[str, str] = {
    "THỊT BÒ": "frozen_meat",
    "THỊT TRÂU": "frozen_meat",
    "THỊT HEO": "frozen_meat",
    "THỊT GÀ": "frozen_meat",
    "CÁ-HẢI SẢN": "frozen_seafood",
}

# Verified single manufacturer brands appearing explicitly in TopVietFood product titles/descriptions.
_TITLE_BRAND_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pat, re.IGNORECASE), canonical)
    for pat, canonical in (
        (r"\bkilcoy\b", "Kilcoy"),
        (r"\ballana\b", "Allana"),
        (r"\bblackgold\b", "BlackGold"),
        (r"\bmiratorg\b", "Miratorg"),
        (r"\bapk\b", "APK"),
        (r"\bseara\b", "Seara"),
        (r"\bvlmk\b", "VLMK"),
        (r"\byummy\b", "Yummy"),
        (r"\brus+agro\b", "Rusagro"),
        (r"\btyson\b", "Tyson"),
        (r"\balsami\b", "Alsami"),
        (r"\btonnies\b", "Tonnies"),
        (r"\bwest\b", "West"),
        (r"\bmountaire\b", "Mountaire"),
        (r"\bpilgrim\b", "Pilgrim"),
        (r"\bsulina\b", "Sulina"),
        (r"\bhila\b", "Hila"),
        (r"\btiptop\b", "Tiptop"),
        (r"\bsimmons\b", "Simmons"),
        (r"\bfrimesa\b", "Frimesa"),
        (r"\bpalmali\b", "Palmali"),
        (r"\beac\b", "EAC"),
        (r"\bhà\s+thành\b", "Hà Thành"),
        (r"\bthiên\s+an\b", "Thiên An"),
        (r"\bsadia\b", "Sadia"),
        (r"\bamroon\b", "Amroon"),
        (r"\bhanryeo\b", "HanRyeo"),
        (r"\bolymel\b", "Olymel"),
        (r"\balegra\b", "Alegra"),
        (r"\bsanderson\b", "Sanderson"),
        (r"\blệ\s+phố\b", "Lệ Phố"),
        (r"\bla\s+cusina\b", "La Cusina"),
    )
)

_VAT_INCL_PCT_RE = re.compile(r"đã\s+(?:bao\s+)?gồm\s+vat\s*(\d+)\s*%", re.IGNORECASE)
_VAT_INCL_RE = re.compile(r"đã\s+(?:bao\s+)?gồm\s+vat", re.IGNORECASE)
_VAT_EXCL_PCT_RE = re.compile(r"chưa\s+(?:bao\s+)?gồm\s+vat\s*(\d+)\s*%", re.IGNORECASE)
_VAT_EXCL_RE = re.compile(r"chưa\s+(?:bao\s+)?gồm\s+vat", re.IGNORECASE)
_WEIGHT_RANGE_RE = re.compile(r"\d+(?:[.,]\d+)?\s*(?:[-–~]|đến)\s*\d+(?:[.,]\d+)?\s*(?:kg|gr|gam|g|ml|lít|l)\b", re.IGNORECASE)
_PACK_SIZE_RE = re.compile(r"\(\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l|lạng)\s*\)", re.IGNORECASE)
_INLINE_SIZE_RE = re.compile(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gr|gam|g|ml|lít|l|lạng)\b", re.IGNORECASE)
_ORIGIN_LINE_RE = re.compile(r"xuất\s*xứ\s*:\s*([^\n<|•]+)", re.IGNORECASE)
_GROWN_IN_VN_RE = re.compile(r"trồng\s+tại\s+việt\s+nam", re.IGNORECASE)
_PROSE_VN_RE = re.compile(r"(?:ở|tại|người\s+dân)\s+việt\s+nam|ấn\s+độ\s+dương", re.IGNORECASE)

_ORIGIN_CHECKS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:ấn\s*độ|bò\s*ấn|trâu\s*ấn|india)\b", re.IGNORECASE), "IN"),
    (re.compile(r"\b(?:na\s*uy|nauy|norway)\b", re.IGNORECASE), "NO"),
    (re.compile(r"\b(?:mỹ|usa)\b", re.IGNORECASE), "US"),
    (re.compile(r"\b(?:úc|australia)\b", re.IGNORECASE), "AU"),
    (re.compile(r"\b(?:nga|russia)\b", re.IGNORECASE), "RU"),
    (re.compile(r"\b(?:brazil|brasil)\b", re.IGNORECASE), "BR"),
    (re.compile(r"\b(?:ba\s*lan|poland)\b", re.IGNORECASE), "PL"),
    (re.compile(r"\b(?:thái\s*lan|thailand)\b", re.IGNORECASE), "TH"),
    (re.compile(r"\b(?:tây\s*ban\s*nha|spain)\b", re.IGNORECASE), "ES"),
    (re.compile(r"\b(?:malaysia)\b", re.IGNORECASE), "MY"),
    (re.compile(r"\b(?:hàn\s*quốc|hq|korea)\b", re.IGNORECASE), "KR"),
    (re.compile(r"\b(?:bỉ|belgium)\b", re.IGNORECASE), "BE"),
    (re.compile(r"\b(?:canada)\b", re.IGNORECASE), "CA"),
    (re.compile(r"\b(?:việt\s*nam|vietnam)\b", re.IGNORECASE), "VN"),
)


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>", "\n", raw, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    return html.unescape(text)


def _extract_vat(text: str) -> tuple[bool | None, str | None, int | None]:
    m = _VAT_EXCL_PCT_RE.search(text)
    if m:
        rate = int(m.group(1))
        return (False, "taxable", rate) if rate in (0, 5, 8, 10) else (False, None, None)
    if _VAT_EXCL_RE.search(text):
        return False, None, None
    m2 = _VAT_INCL_PCT_RE.search(text)
    if m2:
        rate = int(m2.group(1))
        return (True, "taxable", rate) if rate in (0, 5, 8, 10) else (True, None, None)
    if _VAT_INCL_RE.search(text):
        return True, None, None
    return None, None, None


def _extract_size(title: str) -> tuple[str, float | None, str | None]:
    # Never truncate variable weight ranges like (1-1.5kg) or (1.4~1.6kg) to their upper bound!
    if _WEIGHT_RANGE_RE.search(title):
        return "pack", None, None
    m = _PACK_SIZE_RE.search(title) or _INLINE_SIZE_RE.search(title)
    if not m:
        return "pcs", None, None
    val = float(m.group(1).replace(",", "."))
    u = m.group(2).lower()
    if u == "lạng":
        return "pack", val * 100.0, "g"
    if u == "kg" and val == 1.0:
        return "kg", 1.0, "kg"
    if u == "l" or u == "lít":
        return ("l", 1.0, "l") if val == 1.0 else ("pack", val, "l")
    if u in ("gr", "gam", "g"):
        return "pack", val, "g"
    if u == "kg":
        return "pack", val, "kg"
    return "pack", val, "ml"


def _extract_single_origin(title: str, short_txt: str, full_txt: str) -> str | None:
    # 1. Explicit "Xuất xứ:" line wins — multi-country lists return None (never override with title!).
    om = _ORIGIN_LINE_RE.search(full_txt)
    if om:
        origin_val = om.group(1).strip()
        hits_o = {code for pat, code in _ORIGIN_CHECKS if pat.search(origin_val)}
        return next(iter(hits_o)) if len(hits_o) == 1 else None

    # 2. Explicit "trồng tại Việt Nam" overrides cultivar words like "Bắp ngọt Mỹ".
    if _GROWN_IN_VN_RE.search(short_txt):
        return "VN"

    # 3. Single unambiguous country in title.
    hits = {code for pat, code in _ORIGIN_CHECKS if pat.search(title)}
    if len(hits) == 1:
        return next(iter(hits))
    if len(hits) > 1:
        return None

    # 4. Conservative prose fallback: strip market/naming phrases ("ở Việt Nam", "tại Việt Nam", "người dân Việt Nam").
    cleaned = _PROSE_VN_RE.sub(" ", short_txt[:350])
    hits_sd = {code for pat, code in _ORIGIN_CHECKS if pat.search(cleaned)}
    if len(hits_sd) == 1:
        return next(iter(hits_sd))
    return None


def _extract_brand(title: str, short_txt: str, full_txt: str) -> str | None:
    # Check title first (single unambiguous brand).
    for pat, canonical in _TITLE_BRAND_PATTERNS:
        if pat.search(title):
            return canonical
    # Do NOT extract a single brand when description has a multi-brand "Thương hiệu:" line.
    if re.search(r"thương\s*hiệu\s*:", full_txt, re.IGNORECASE):
        return None
    hits_sd = []
    for pat, canonical in _TITLE_BRAND_PATTERNS:
        if pat.search(short_txt[:300]):
            hits_sd.append(canonical)
    if len(hits_sd) == 1:
        return hits_sd[0]
    return None


class TopVietFoodAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://topvietfood.com/ (Đà Nẵng)."""

    source_platform = "topvietfood"
    source_type = SourceType.PUBLIC_WEB_API
    # Mixed: ~50 items say "(Giá đã bao gồm VAT)" without %, others omit VAT notice -> per-record None/True, never fabricated.
    source_price_includes_vat = True

    def __init__(self, *, cat_by_id: dict[int, dict[str, Any]] | None = None, fetched_at: datetime | None = None) -> None:
        self.cat_by_id = cat_by_id or {}
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = html.unescape(str(raw_record.get("name") or "")).strip()
        short_txt = _strip_html(raw_record.get("short_description"))
        full_txt = short_txt + "\n" + _strip_html(raw_record.get("description"))

        cats = raw_record.get("categories") or []
        cat_names = [html.unescape(str(c.get("name") or "")).strip() for c in cats if c.get("name")]
        raw_cat = " > ".join(cat_names) if cat_names else None
        mapped_cat: str | None = None
        for cname in cat_names:
            cu = cname.upper()
            if cu in TOPVIETFOOD_CATEGORY_MAP:
                mapped_cat = TOPVIETFOOD_CATEGORY_MAP[cu]
                break
        if mapped_cat is None:
            if re.search(r"\b(?:ba\s+chỉ|lõi\s+vai|bắp\s+(?:bò|hoa|giò|cá\s+lóc)|búp\s+giò|thăn|lưỡi|nạm|gầu|gân|xương\s+ống|tim\s+heo|cổ\s+heo|sườn|dẻ\s+sườn|nạc\s+(?:vai|mông)|đùi|đủi\s+tỏi|má\s+đùi|cánh\s+gà|chân\s+gà|gà\s+nguyên\s+con|móng\s+giò|khoanh\s+giò|đuôi(?:\s+(?:heo|trâu|\d+))?|tai\s+heo|cốt\s+lết|diềm\s+heo|sụn\s+non|vụn\s+thịt|mỡ|thịt\s+bò|thịt\s+heo|thịt\s+gà|ức\s+gà|tỏi\s+gà|bò\s+úc|heo\s+nga)\b", name, re.IGNORECASE):
                mapped_cat = "frozen_meat"
            elif re.search(r"\b(?:cá\s+(?:basa|hồi|cam|saba|ngừ)|mực|bạch\s+tuộc|tôm\s+)\b", name, re.IGNORECASE):
                mapped_cat = "frozen_seafood"
            elif re.search(r"\b(?:cá\s+viên|bò\s+viên|tôm\s+viên|khoai\s+môn\s+viên|khoai\s+lang\s+kén|viên\s+thả\s+lẩu|thanh\s+cua)\b", name, re.IGNORECASE):
                mapped_cat = "frozen_prepared_food"
            elif re.search(r"\b(?:xúc\s+xích|dồi\s+sụn|hồ\s+lô)\b", name, re.IGNORECASE):
                mapped_cat = "processed_meat"
            elif re.search(r"\b(?:khoai\s+tây|bắp\s+ngọt)\b", name, re.IGNORECASE):
                mapped_cat = "frozen_produce"
            elif re.search(r"\bphô\s+mai\b", name, re.IGNORECASE):
                mapped_cat = "butter_cheese"

        brand_name = _extract_brand(name, short_txt, full_txt)
        brand_status = "branded" if brand_name else "unbranded"
        mapped_cat = resolve_frozen_protein_category(mapped_cat, name, brand_name)

        unit, net_val, net_unit = _extract_size(name)
        permalink = str(raw_record.get("permalink") or "")
        if unit == "pack" and net_val is None and re.search(r"lẻ\s*\(\s*1\s*kg\s*\)", name, re.IGNORECASE):
            unit, net_val, net_unit = "kg", 1.0, "kg"
        elif unit == "pack" and permalink.rstrip("/").endswith("-tui"):
            unit = "bag"

        prices = raw_record.get("prices") or {}
        p_str = str(prices.get("price") or "").strip()
        raw_price: int | None = int(p_str) if p_str.isdigit() and int(p_str) > 0 else None

        price_includes_vat, vat_status, vat_rate = _extract_vat(full_txt)
        if raw_price is None:
            price_includes_vat, vat_status, vat_rate = None, None, None

        origin_iso = _extract_single_origin(name, short_txt, full_txt)
        origin_region: str | None = None
        om = _ORIGIN_LINE_RE.search(full_txt)
        if om:
            origin_region = re.sub(r"\s+", " ", om.group(1)).strip(" .;,")[:160] or None
        sku = html.unescape(str(raw_record.get("sku") or "")).strip() or f"TVF-{pid}"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        return {
            "supplier": TOPVIETFOOD_SUPPLIER,
            "distributor": TOPVIETFOOD_SUPPLIER,
            "category_code": mapped_cat,
            "product_name": name,
            "is_packaged": None,
            "brand_status": brand_status,
            "brand": brand_name,
            "unit": unit,
            "net_content_value": net_val,
            "net_content_unit": net_unit,
            "vat_status": vat_status,
            "vat_rate": vat_rate,
            "origin_country": origin_iso,
            "origin_region": origin_region,
            "source": {
                "platform": "topvietfood_dad",
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": raw_cat,
                "url": raw_record.get("permalink"),
                "api_endpoint": "https://topvietfood.com/wp-json/wc/store/v1/products",
                "price_includes_vat": price_includes_vat,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
