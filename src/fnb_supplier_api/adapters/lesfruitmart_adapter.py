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

# Verified from https://lesfruitmart.vn/lien-he/
# (Công ty TNHH Morning Fruit, MST 0316077880, 40Bis Hồ Hảo Hớn, Q.1, TP.HCM, 0968228829).
# Per-item VAT check from description ("chưa bao gồm ... VAT" -> False, "đã bao gồm ... VAT" -> True, else None).
LESFRUITMART_SUPPLIER: dict[str, Any] = {
    "name": "Les Fruit Mart (Công ty TNHH Morning Fruit)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "40Bis Hồ Hảo Hớn, Quận 1, TP. Hồ Chí Minh",
    "phone": "+84968228829",
    "secondary_phones": [],
    "website_url": "https://lesfruitmart.vn",
    "source_platform": "lesfruitmart",
    "source_supplier_id": "lesfruitmart-hcm",
}

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\bviệt nam\b|\bvietnam\b|\bđà lạt\b|\blâm đồng\b|\btiền giang\b|\bbến tre\b|\bcẩm mỹ\b|\bmộc châu\b|\bhà giang\b", "VN"),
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

_PACKAGED_HAMPER_KW: tuple[str, ...] = (
    "trà sen",
    "trà ô long",
    "cà phê",
    "bánh quy",
    "chocopie",
    "ferrero",
    "socola",
    "chocolate",
    "kẹo nougat",
    "nho khô",
    "hạt dẻ",
    "táo đỏ tân cương",
)

_VAT_INC_RE = re.compile(r"(?<!chưa\s)(?:đã\s*(?:bao\s*)?gồm|bao\s*gồm)\s*(?:phí\s*|thuế\s*)?vat", re.I)
_VAT_EXC_RE = re.compile(r"chưa\s*(?:bao\s*)?gồm\s*(?:phí\s*|thuế\s*)?vat", re.I)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_lesfruitmart_non_fnb(name: str, raw_cat: str | None, raw_price: Any = None) -> bool:
    nl = name.lower().strip()
    if nl == "test":
        return True
    # Live-verified zero-price WooCommerce dummy placeholders (DDSA8 / DDSA9)
    if re.fullmatch(r"ddsa\d+", nl) and (raw_price is None or raw_price == 0):
        return True
    return False


def _detect_vat(desc_html: str | None) -> bool | None:
    txt = _clean_text(desc_html)
    if not txt:
        return None
    has_exc = bool(_VAT_EXC_RE.search(txt))
    txt_no_exc = _VAT_EXC_RE.sub(" ", txt)
    has_inc = bool(_VAT_INC_RE.search(txt_no_exc))
    if has_exc and not has_inc:
        return False
    if has_inc and not has_exc:
        return True
    return None


def _match_single_origin(text: str) -> str | None:
    frag = re.sub(
        r"giống\s+(?:nhật(?:\s+bản)?|mỹ|úc|hàn(?:\s+quốc)?|đài\s*loan|trung\s*quốc|thái(?:\s+lan)?)|dưa\s+sữa\s+nhật",
        " ",
        text.lower(),
    )
    frag = re.sub(r"ngày\s+(?:phụ\s+nữ|nhà\s+giáo|quốc\s+tế\s+phụ\s+nữ)\s*(?:việt\s+nam)?|\bhắc mỹ nhân\b", " ", frag)
    found = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, frag)))
    return found[0] if len(found) == 1 else None


def _extract_origin(name: str, desc_html: str | None, cats: list[str]) -> str | None:
    low = name.lower()
    cl = " | ".join(c.lower() for c in cats)
    if any(k in low for k in ("giỏ ", "gift set", "hamper", "mâm ", "hộp quà", "khay ", "set quà")) or any(
        k in cl for k in ("giỏ trái cây", "mâm ngũ quả", "quà tặng tết")
    ):
        return None
    txt = _clean_text(desc_html)
    # Multi-origin mix guard (e.g. LFM-612 mixes Cherry Chile + Dâu Mộc Châu in short_description)
    if "fruit mix" in low or "mix " in low:
        t_code = _match_single_origin(name)
        d_hits = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, txt.lower())))
        if t_code and any(c != t_code for c in d_hits):
            return None
        if len(d_hits) > 1:
            return None
    m = re.search(r"(?:xuất\s*xứ|nguồn\s*gốc)\s*[:\-]\s*([^\n\r.,;|]{2,35})", txt, re.I)
    if m:
        hit = _match_single_origin(m.group(1))
        if hit:
            return hit
    return _match_single_origin(name)


def _classify_category(name: str, cats: list[str], desc_html: str | None = None) -> tuple[str, bool | None]:
    low = name.lower()
    cl = " | ".join(c.lower() for c in cats)
    dlow = _clean_text(desc_html).lower()
    # Fresh fruit cultivar guards
    if any(g in low for g in ("nho kẹo", "lê sữa", "dưa sữa", "vú sữa")):
        return "fresh_fruit", False
    if "quà tặng tết 2027" in cl or (("gift set" in low or "hamper" in low) and any(k in dlow for k in _PACKAGED_HAMPER_KW + ("kèm bánh", "bánh, kẹo"))):
        if any(k in dlow for k in _PACKAGED_HAMPER_KW + ("kèm bánh", "bánh, kẹo")):
            return "other_packaged", True
    if any(k in low for k in ("chà là khô", "chà là sấy", "nho khô", "hạt ", "mứt ", "bánh ", "kẹo ", "rượu ", "socola", "chocolate")):
        return "other_packaged", True
    return "fresh_fruit", False


def _parse_unit_and_content(name: str, desc_html: str | None = None, *, is_packaged: bool = False) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    desc = _clean_text(desc_html).lower()
    # Skip scanning description on multi-fruit gift baskets / sets (which list component weights)
    allow_desc = not any(k in low for k in ("giỏ ", "gift set", "mâm ", "hộp quà", "set quà"))
    cands = [low] + ([desc] if allow_desc and desc else [])

    for cand in cands:
        # Weight ranges -> no single net_content
        if re.search(r"\d+(?:[.,]\d+)?\s*[-–~]\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\b", cand):
            return ("box" if "hộp" in low else ("pack" if "pax" in cand else "pcs")), None, None
        m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", cand)
        if m_kg:
            try:
                d = Decimal(m_kg.group(1).replace(",", "."))
                if Decimal("0.05") <= d <= Decimal("50"):
                    val = m_kg.group(1).replace(",", ".")
                    if "giỏ" in low or "mâm" in low:
                        return "pcs", val, "kg"
                    if "hộp" in low or "box" in low or "hộp" in cand:
                        return "box", val, "kg"
                    if "pax" in cand or is_packaged:
                        return "pack", val, "kg"
                    return ("kg" if d == Decimal("1") else "pack"), val, "kg"
            except Exception:
                pass
        m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", cand)
        if m_g:
            try:
                d = Decimal(m_g.group(1).replace(",", "."))
                if Decimal("1") <= d <= Decimal("50000"):
                    val = m_g.group(1).replace(",", ".")
                    return ("box" if ("hộp" in low or "box" in low or "hộp" in cand) else ("tray" if "khay" in low else "pack")), val, "g"
            except Exception:
                pass
    if "hộp" in low or "box" in low:
        return "box", None, None
    if "khay" in low:
        return "tray", None, None
    if "pax" in desc and allow_desc:
        return "pack", None, None
    return "pcs", None, None


class LesFruitMartAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://lesfruitmart.vn (HCM)."""

    source_platform = "lesfruitmart"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        cats = [_clean_text(c.get("name")) for c in (raw_record.get("categories") or []) if c.get("name")]
        raw_cat = " > ".join(cats[:5]) if cats else None
        url = str(raw_record.get("permalink") or f"https://lesfruitmart.vn/?p={pid}").strip()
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

        category_code, is_packaged = _classify_category(name, cats, desc)
        unit, nc_val, nc_unit = _parse_unit_and_content(name, desc, is_packaged=bool(is_packaged))
        origin_country = _extract_origin(name, desc, cats)
        price_includes_vat = _detect_vat(desc)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return {
            "supplier": LESFRUITMART_SUPPLIER,
            "distributor": LESFRUITMART_SUPPLIER,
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
                "platform": "lesfruitmart_hcm",
                "source_type": str(self.source_type),
                "source_sku": f"LFM-{pid}",
                "raw_category": raw_cat,
                "url": url,
                "api_endpoint": "https://lesfruitmart.vn/wp-json/wc/store/v1/products",
                "price_includes_vat": price_includes_vat,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
