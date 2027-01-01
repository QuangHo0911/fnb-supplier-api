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

# Verified from https://traicaynhapkhausg.com/contact/
# (Hộ kinh doanh Trái Cây Nhập Khẩu Và Hoa Tươi Cô Ba, Nguyễn Thị Hồng Phượng,
#  MST 077192009643, 23 Đường 6A, Phường Phước Long, TP. Hồ Chí Minh, 0348686628).
# VAT policy kept None until live browser verification (SP-02).
TRAICAYNHAPKHAUSG_SUPPLIER: dict[str, Any] = {
    "name": "Trái Cây Nhập Khẩu Cô Ba (traicaynhapkhausg.com)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "23 Đường 6A, Phường Phước Long, TP. Hồ Chí Minh",
    "phone": "+84348686628",
    "secondary_phones": [],
    "website_url": "https://traicaynhapkhausg.com",
    "source_platform": "traicaynhapkhausg",
    "source_supplier_id": "traicaynhapkhausg-hcm",
}

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\bviệt nam\b|\bvietnam\b|\bđà lạt\b|\blâm đồng\b|\btiền giang\b|\bbến tre\b|\bmộc châu\b|\bcẩm mỹ\b", "VN"),
    (r"\bnew\s*ze[a]?land\b", "NZ"),
    (r"\búc\b|\baustralia\b", "AU"),
    (r"\bhàn quốc\b|\bkorean?\b", "KR"),
    (r"\bnhật bản\b|\bnhật\b|\bjapan\b", "JP"),
    (r"\btrung quốc\b|\bnội\s*đ[iị]a\s*trung\b|\bchina\b|\bbắc kinh\b", "CN"),
    (r"\bthái lan\b|\bthailand\b|\bthái\b", "TH"),
    (r"\bnam phi\b|\bsouth africa\b", "ZA"),
    (r"\bchile\b", "CL"),
    (r"\bpháp\b|\bfrance\b", "FR"),
    (r"\bý\b|\bitaly\b", "IT"),
    (r"\bđài loan\b|\btaiwan\b|\bdưa lưới đài\b", "TW"),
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


def is_traicaynhapkhausg_non_fnb(name: str, raw_cat: str | None) -> bool:
    segs = {s.strip().lower() for s in (raw_cat or "").split(">") if s.strip()}
    low = name.lower()
    if segs == {"giỏ hoa chúc mừng"}:
        return True
    has_fruit = any(k in low for k in ("trái cây", "hoa quả", "nho ", "táo ", "lê ", "cherry", "kiwi", "dâu ", "cam vàng", "quýt")) or (
        "giỏ trái cây" in segs or "giỏ quà tặng trái cây" in segs
    )
    if any(k in low for k in ("bó hoa", "kệ hoa", "lẵng hoa", "chậu lan", "vòng hoa", "hoa tươi", "giỏ hoa")) and not has_fruit:
        return True
    return False


def _extract_origin(name: str, cats: list[str], desc_html: str | None = None) -> str | None:
    low = name.lower()
    cl = " | ".join(c.lower() for c in cats)
    if any(k in low for k in ("giỏ ", "khay ", "hộp quà", "mâm ", "set quà")) or "giỏ trái cây" in cl or "giỏ quà tặng" in cl:
        return None
    frag = re.sub(r"giống\s+(?:nhật|mỹ|úc|hàn|đài\s*loan|trung\s*quốc|thái)", " ", low)
    found = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, frag)))
    if len(found) == 1:
        return found[0]
    if desc_html:
        txt = _clean_text(desc_html)
        m = re.search(r"xuất\s*xứ\s*[:\-]\s*([^\n\r.,;|]{2,35})", txt, re.I)
        if m:
            f2 = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, m.group(1).lower())))
            return f2[0] if len(f2) == 1 else None
    return None


def _classify_category(name: str, desc_html: str | None) -> tuple[str, bool | None]:
    low = name.lower()
    dlow = _clean_text(desc_html).lower()
    if any(g in low for g in ("nho kẹo", "lê sữa", "dưa sữa", "vú sữa", "thanh trà")):
        return "fresh_fruit", False
    if any(k in low for k in ("bánh ", "kẹo ", "socola", "chocolate", "rượu ", "mứt ", "chà là khô", "nho khô", "yến sào")):
        return "other_packaged", True
    if any(k in low for k in ("giỏ quà", "hộp quà")) and any(k in dlow for k in ("rượu vang", "bánh quy", "ferrero", "chivas")):
        return "other_packaged", True
    return "fresh_fruit", False


def _parse_unit_and_content(name: str, desc_html: str | None = None) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    desc = _clean_text(desc_html).lower()
    if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|g|gr)?\s*[-–~]\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\b", low):
        return ("box" if "hộp" in low else "pcs"), None, None
    if re.search(r"\((?:giá|\d+\s*quả)\s*/\s*kg\)", low):
        return "kg", "1", "kg"
    allow_desc = not any(k in low for k in ("giỏ ", "khay ", "hộp quà", "mâm ", "set quà"))
    cands = [low] + ([desc] if allow_desc and desc else [])
    for cand in cands:
        m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", cand)
        if m_kg:
            try:
                d = Decimal(m_kg.group(1).replace(",", "."))
                if Decimal("0.05") <= d <= Decimal("50"):
                    val = m_kg.group(1).replace(",", ".")
                    if "giỏ" in low or "mâm" in low:
                        return "pcs", val, "kg"
                    if "hộp" in low or "hộp" in cand:
                        return "box", val, "kg"
                    return ("kg" if d == Decimal("1") else "pack"), val, "kg"
            except Exception:
                pass
        m_g = re.search(r"(hộp|khay|gói|túi)?\s*(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", cand)
        if m_g and (cand is low or m_g.group(1)):
            try:
                d = Decimal(m_g.group(2).replace(",", "."))
                if Decimal("1") <= d <= Decimal("50000"):
                    container = m_g.group(1) or ""
                    return ("box" if ("hộp" in low or container == "hộp") else ("tray" if ("khay" in low or container == "khay") else "pack")), m_g.group(2).replace(",", "."), "g"
            except Exception:
                pass
    if "hộp" in low or "box" in low:
        return "box", None, None
    if "khay" in low:
        return "tray", None, None
    return "pcs", None, None


class TraiCayNhapKhauSGAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://traicaynhapkhausg.com (HCM)."""

    source_platform = "traicaynhapkhausg"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        cats = [_clean_text(c.get("name")) for c in (raw_record.get("categories") or []) if c.get("name")]
        raw_cat = " > ".join(cats[:5]) if cats else None
        url = str(raw_record.get("permalink") or f"https://traicaynhapkhausg.com/?p={pid}").strip()
        desc = f"{raw_record.get('short_description') or ''} {raw_record.get('description') or ''}"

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
        unit, nc_val, nc_unit = _parse_unit_and_content(name, desc)
        origin_country = _extract_origin(name, cats, desc)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return {
            "supplier": TRAICAYNHAPKHAUSG_SUPPLIER,
            "distributor": TRAICAYNHAPKHAUSG_SUPPLIER,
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
                "platform": "traicaynhapkhausg_hcm",
                "source_type": str(self.source_type),
                "source_sku": f"TCSG-{pid}",
                "raw_category": raw_cat,
                "url": url,
                "api_endpoint": "https://traicaynhapkhausg.com/wp-json/wc/store/v1/products",
                "price_includes_vat": None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
