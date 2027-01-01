from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter

# Verified live in browser on https://gofresh.vn sub-footer, /contact/, and 5 product pages:
# - CÔNG TY TNHH TM DV GO FRESH, MST 3703284897
# - Số 28, đường số 23, KDC Hiệp Thành 3, KP Hiệp Thành 7, Phường Phú Lợi, TP.HCM
# - Phone: 0706060606
# - Every product page displays "Giá đã gồm VAT / Minh bạch, không phụ phí ẩn" -> price_includes_vat=True.
#   (VAT rate not specified -> vat_rate=None, SP-02.)
GOFRESH_SUPPLIER: dict[str, Any] = {
    "name": "Go Fresh (CÔNG TY TNHH TM DV GO FRESH)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "Số 28, đường số 23, KDC Hiệp Thành 3, KP Hiệp Thành 7, Phường Phú Lợi, TP. Hồ Chí Minh",
    "phone": "+84706060606",
    "secondary_phones": [],
    "website_url": "https://gofresh.vn",
    "source_platform": "gofresh",
    "source_supplier_id": "gofresh-hcm",
}

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\bviệt nam\b|\bvietnam\b|\bđà lạt\b|\blâm đồng\b|\btiền giang\b|\bbến tre\b|\bmộc châu\b|\bcẩm mỹ\b", "VN"),
    (r"\bnew\s*zealand\b|\bnewzealand\b", "NZ"),
    (r"\búc\b|\baustralia\b", "AU"),
    (r"\bhàn quốc\b|\bkorean?\b", "KR"),
    (r"\bnhật bản\b|\bnhật\b|\bjapan\b", "JP"),
    (r"\btrung quốc\b|\bnội\s*đ[iị]a\s*trung\b|\bchina\b", "CN"),
    (r"\bthái lan\b|\bthailand\b|\bthái\b", "TH"),
    (r"\bnam phi\b|\bsouth africa\b", "ZA"),
    (r"\bchile\b", "CL"),
    (r"\bpháp\b|\bfrance\b", "FR"),
    (r"\bý\b|\bitaly\b", "IT"),
    (r"\bđài loan\b|\btaiwan\b", "TW"),
    (r"\bperu\b", "PE"),
    (r"\bấn độ\b|\bindia\b", "IN"),
    (r"\bhà lan\b|\bnetherlands\b", "NL"),
    (r"\bai cập\b|\begypt\b", "EG"),
    (r"\bcanada\b", "CA"),
    (r"\bisrael\b", "IL"),
    (r"\btunn?isia\b", "TN"),
    (r"\biran\b", "IR"),
    (r"\btây ban nha\b|\bspain\b", "ES"),
    (r"(?<!cẩm\s)(?<!xã\s)\bmỹ\b|\busa\b|\bhoa kỳ\b", "US"),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_gofresh_non_fnb(name: str, raw_cat: str | None) -> bool:
    segs = {s.strip().lower() for s in (raw_cat or "").split(">") if s.strip()}
    low = name.lower()
    # Guard: do NOT include bare "cam" (matches flower colors "cam đào", "đỏ cam", "hồng cam", "vàng cam"!)
    has_fruit = any(
        k in low
        for k in ("trái cây", "hoa quả", "tháp trái cây", "hộp trái cây", "giỏ trái cây", "cherry", "nho ", "dâu ", "táo ", "lê ", "cam vàng", "cam cara", "quýt", "kiwi")
    )
    if segs == {"hoa tươi"}:
        return True
    if "hoa tươi" in segs and "giỏ trái cây và hoa" not in segs and not has_fruit:
        return True
    if any(k in low for k in ("bó hoa", "kệ hoa", "lẵng hoa", "chậu lan", "giỏ hoa tươi", "vòng hoa")) and not has_fruit:
        return True
    return False


def _match_single_origin(text: str) -> str | None:
    frag = re.sub(r"giống\s+(?:nhật(?:\s+bản)?|mỹ|úc|hàn(?:\s+quốc)?|đài\s*loan|trung\s*quốc|thái(?:\s+lan)?)", " ", text.lower())
    found = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, frag)))
    return found[0] if len(found) == 1 else None


def _extract_origin(name: str, desc_html: str | None, cats: list[str]) -> str | None:
    low = name.lower()
    cl = " | ".join(c.lower() for c in cats)
    # Multi-fruit gift baskets / towers -> None; allow single-fruit boxes/Tết cartons!
    if any(k in low for k in ("giỏ ", "hộp quà", "hộp trái cây", "tháp ", "set quà")) or any(
        k in cl for k in ("giỏ trái cây", "hộp quà tặng")
    ):
        # Exception: explicit single-fruit box (e.g. "Táo Rockit Hộp Quà Tết" with "New Zealand" in desc)
        if "táo rockit" in low and "new zealand" in _clean_text(desc_html).lower():
            return "NZ"
        return None
    hit = _match_single_origin(name)
    if hit:
        return hit
    txt = _clean_text(desc_html)
    m = re.search(r"(?:xuất\s*xứ|nhập\s*khẩu\s*từ)\s*[:\-]?\s*([^\n\r.,;|]{2,30})", txt, re.I)
    if m:
        hit = _match_single_origin(m.group(1))
        if hit:
            return hit
    if "sản phẩm tết" in cl or "trái cây nhập khẩu" in cl:
        return _match_single_origin(txt[:160])
    return None


def _classify_category(name: str, desc_html: str | None) -> tuple[str, bool | None]:
    low = name.lower()
    dlow = _clean_text(desc_html).lower()
    if any(k in low for k in ("táo đỏ khô", "bánh ", "kẹo ", "socola", "chocolate", "rượu ", "mứt ", "chà là khô", "nho khô")):
        return "other_packaged", True
    if any(k in low for k in ("giỏ quà", "hộp quà")) and any(k in dlow for k in ("rượu vang", "bánh quy", "ferrero", "chivas", "yến sào")):
        return "other_packaged", True
    return "fresh_fruit", False


def _parse_unit_and_content(name: str, short_desc: str | None = None, desc_html: str | None = None, *, cats: list[str] | None = None) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    sd = _clean_text(short_desc).lower()
    full_d = _clean_text(desc_html).lower()
    cl = " | ".join(c.lower() for c in (cats or []))
    is_basket = any(k in low for k in ("giỏ ", "tháp ", "sét ", "set ")) and not any(k in cl for k in ("trái cây nhập khẩu", "sản phẩm tết"))

    cands = [low] if is_basket else [low, sd, full_d]
    for cand in cands:
        if not cand:
            continue
        if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\s*[-–~]\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\b", cand):
            continue
        # Explicit price per kg ("115.000đ/kg", "Giá 120.000đ/kg")
        if re.search(r"\d[\d.,]*\s*(?:đ|vnd|k)\s*/\s*kg\b", cand):
            return "kg", "1", "kg"
        m_box_kg = re.search(r"(?:hộp|thùng)\s*(\d+(?:[.,]\d+)?)\s*kg\b", cand)
        if m_box_kg:
            val = m_box_kg.group(1).replace(",", ".")
            return ("box" if "hộp" in m_box_kg.group(0) else "pack"), val, "kg"
        m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", cand)
        if m_kg and cand is low:
            try:
                d = Decimal(m_kg.group(1).replace(",", "."))
                if Decimal("0.05") <= d <= Decimal("50"):
                    val = m_kg.group(1).replace(",", ".")
                    if "giỏ" in low or "tháp" in low:
                        return "pcs", val, "kg"
                    if "hộp" in low:
                        return "box", val, "kg"
                    return ("kg" if d == Decimal("1") else "pack"), val, "kg"
            except Exception:
                pass
        m_g = re.search(r"(hộp|chùm|gói|túi|khay)?\s*(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", cand)
        if m_g and (cand is low or m_g.group(1)):
            try:
                d = Decimal(m_g.group(2).replace(",", "."))
                if Decimal("1") <= d <= Decimal("50000"):
                    val = m_g.group(2).replace(",", ".")
                    container = m_g.group(1) or ""
                    return ("box" if ("hộp" in low or container == "hộp") else "pack"), val, "g"
            except Exception:
                pass

    if "hộp" in low or "box" in low or "hộp trái cây" in cl or "sét trái cây" in low:
        return "box", None, None
    if "khay" in low:
        return "tray", None, None
    return "pcs", None, None


class GoFreshAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://gofresh.vn (HCM)."""

    source_platform = "gofresh"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = True

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        cats = [_clean_text(c.get("name")) for c in (raw_record.get("categories") or []) if c.get("name")]
        raw_cat = " > ".join(cats[:5]) if cats else None
        url = str(raw_record.get("permalink") or f"https://gofresh.vn/?p={pid}").strip()
        short_desc = str(raw_record.get("short_description") or "")
        desc_only = str(raw_record.get("description") or "")
        desc = f"{short_desc} {desc_only}"

        prices = raw_record.get("prices") or {}
        minor = int(prices.get("currency_minor_unit") or 0)
        raw_price: int | float | None = None
        ps = prices.get("price")
        if ps is not None and str(ps).strip() != "":
            try:
                d = Decimal(str(ps)) / (Decimal(10) ** minor)
                if d > 10:
                    raw_price = int(d) if d == int(d) else float(d)
            except Exception:
                raw_price = None

        category_code, is_packaged = _classify_category(name, desc)
        unit, nc_val, nc_unit = _parse_unit_and_content(name, short_desc, desc_only, cats=cats)
        origin_country = _extract_origin(name, desc, cats)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return {
            "supplier": GOFRESH_SUPPLIER,
            "distributor": GOFRESH_SUPPLIER,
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
            "origin_country": origin_country,
            "origin_region": None,
            "source": {
                "platform": "gofresh_hcm",
                "source_type": str(self.source_type),
                "source_sku": f"GFR-{pid}",
                "raw_category": raw_cat,
                "url": url,
                "api_endpoint": "https://gofresh.vn/wp-json/wc/store/v1/products",
                "price_includes_vat": True,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
