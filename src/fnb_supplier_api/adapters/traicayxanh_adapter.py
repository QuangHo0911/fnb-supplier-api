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

# Verified live in browser on https://traicayxanh.vn/lien-he/ and /gioi-thieu/
# (CÔNG TY TNHH THƯƠNG MẠI TCX, MST 0317321852, 3 HCM branches:
#  CN Tân Phú: 787B Luỹ Bán Bích, P. Phú Thọ Hòa, TP.HCM - 096.442.8039 / 0397.009.824;
#  CN Quận 3: 272 Lý Thái Tổ, P. Bàn Cờ, TP.HCM - 0325.005.275;
#  CN Quận 11: 380 Lãnh Binh Thăng, P. Phú Thọ, TP.HCM - 037.509.4475).
# Banner "FREE SHIP + VAT" / "Xuất VAT theo yêu cầu" does not state include/exclude;
# cart /gio-hang/ adds no VAT -> price_includes_vat=None (SP-02).
TRAICAYXANH_SUPPLIER: dict[str, Any] = {
    "name": "Trái Cây Xanh (CÔNG TY TNHH THƯƠNG MẠI TCX)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "787B Luỹ Bán Bích, Phường Phú Thọ Hòa, Quận Tân Phú, TP. Hồ Chí Minh",
    "phone": "+84964428039",
    "secondary_phones": ["+84397009824", "+84325005275", "+84375094475"],
    "website_url": "https://traicayxanh.vn",
    "source_platform": "traicayxanh",
    "source_supplier_id": "traicayxanh-hcm",
}

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\bviệt nam\b|\bvietnam\b|\bđà lạt\b|\blâm đồng\b|\btiền giang\b|\bbến tre\b|\bhưng yên\b|\bphú quốc\b|\bđồng nai\b|\bcẩm mỹ\b", "VN"),
    (r"\bnew\s*zealand\b", "NZ"),
    (r"\búc\b|\baustralia\b", "AU"),
    (r"\bhàn quốc\b|\bkorea\b", "KR"),
    (r"\bnhật bản\b|\bnhật\b|\bjapan\b", "JP"),
    (r"\btrung quốc\b|\bnội địa trung\b|\bchina\b", "CN"),
    (r"\bthái lan\b|\bthailand\b", "TH"),
    (r"\bnam phi\b|\bsouth africa\b", "ZA"),
    (r"\bchile\b", "CL"),
    (r"\bpháp\b|\bfrance\b", "FR"),
    (r"\bđài loan\b|\btaiwan\b", "TW"),
    (r"\biran\b", "IR"),
    (r"\bperu\b", "PE"),
    (r"\bấn độ\b|\bindia\b", "IN"),
    (r"\bhà lan\b|\bnetherlands\b", "NL"),
    (r"\bai cập\b|\begypt\b", "EG"),
    (r"\bcanada\b", "CA"),
    (r"\bisrael\b", "IL"),
    (r"\btunisia\b", "TN"),
    (r"\bindonesia\b", "ID"),
    (r"(?<!cẩm\s)(?<!xã\s)\bmỹ\b|\busa\b|\bhoa kỳ\b", "US"),
)

_FRESH_CULTIVAR_GUARDS: tuple[str, ...] = (
    "nho kẹo",
    "lê sữa",
    "dưa sữa",
    "vú sữa",
    "hồng giòn socola",
    "hồng socola",
)

_PACKAGED_HAMPER_KW: tuple[str, ...] = (
    "bánh quy",
    "bánh mứt",
    "bánh mức",
    "bánh kẹo",
    "rượu vang",
    "chivas",
    "pepsi",
    "socola",
    "chocolate",
    "yến sào",
    "đông trùng",
    "hồng sâm",
    "cà phê",
    "nước ngọt",
)

_BRAND_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bsunview\s+raisins\b|\bsunview\b", "Sunview Raisins"),
    (r"\bkirkland\s+signature\b", "Kirkland Signature"),
    (r"\bsamsung\s+boeun\s+jujube\b", "Samsung Boeun Jujube"),
    (r"\bsamsung\s+biopharm\b", "Samsung Biopharm"),
    (r"\bdajung\s+co\b", "Dajung Co"),
    (r"\bkorean\s+red\s+ginseng\b", "KOREAN RED GINSENG"),
    (r"\bcalbee\b", "Calbee"),
    (r"\bhosna\b", "Hosna"),
    (r"\bmourad[’']s\b", "Mourad's"),
    (r"\bkogine\b", "Kogine"),
    (r"\bpatritti\b", "Patritti"),
    (r"\bcoca[\s\-]?cola\b|\bcoca\s+nhật\b", "Coca-Cola"),
    (r"\bhạt\s+óc\s+chó\s+diamond\b", "Diamond"),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _match_single_origin(text: str) -> str | None:
    frag = re.sub(r"giống\s+(?:nhật(?:\s+bản)?|mỹ|úc|hàn(?:\s+quốc)?|đài\s*loan|trung\s*quốc|thái(?:\s+lan)?)", " ", text.lower())
    found = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, frag)))
    return found[0] if len(found) == 1 else None


def _extract_origin(name: str, desc_html: str | None, cats: list[str], attributes: list[dict[str, Any]] | None = None) -> str | None:
    low = name.lower()
    cl = " | ".join(c.lower() for c in cats)
    if any(k in low for k in ("giỏ ", "hộp quà", "khay ", "set quà")) or any(
        k in cl for k in ("giỏ trái cây", "giỏ hoa quả", "quà biếu tặng", "giỏ quà tết")
    ):
        return None
    for attr in attributes or []:
        aname = _clean_text(attr.get("name")).lower()
        if "xuất xứ" in aname or "nguồn gốc" in aname:
            vals = " ".join(_clean_text(t.get("name") if isinstance(t, dict) else str(t)) for t in (attr.get("terms") or []))
            hit = _match_single_origin(vals)
            if hit:
                return hit
    txt = _clean_text(desc_html)
    for pat in (
        r"(?:xuất\s*xứ|nguồn\s*gốc|sản\s*xuất(?:\s+tại)?)\s*[:\-]\s*([^\n\r.,;|]{2,35})",
        r"nhà\s+sản\s+xuất\s*[:\-]\s*[^\n\r;|]{2,45}[–\-]\s*([^\n\r.,;|]{2,25})",
    ):
        m = re.search(pat, txt, re.I)
        if m:
            hit = _match_single_origin(m.group(1))
            if hit:
                return hit
    return _match_single_origin(name)


def _extract_brand(name: str, desc_html: str | None, is_packaged: bool | None) -> tuple[str, str | None]:
    if not is_packaged:
        return "unbranded", None
    hay = f"{name} {_clean_text(desc_html)}".lower()
    # Skip multi-SKU gift hampers (no single product brand)
    if any(k in name.lower() for k in ("giỏ quà", "hộp quà", "khay trái cây kèm socola", "khay cherry, nho, kiwi, socola")):
        return "unbranded", None
    for pat, canonical in _BRAND_PATTERNS:
        if re.search(pat, hay, re.I):
            return "branded", canonical
    return "unbranded", None


def _classify_category(name: str, desc_html: str | None, cats: list[str], short_desc: str | None = None) -> tuple[str, bool | None]:
    low = name.lower()
    cl = " | ".join(c.lower() for c in cats)
    desc_low = _clean_text(desc_html).lower()

    # 1. Explicit fresh-fruit cultivar guards (avoid "sữa", "kẹo", "socola" false positives)
    if any(g in low for g in _FRESH_CULTIVAR_GUARDS):
        return "fresh_fruit", False

    # 2. Composite / packaged hampers & chocolate+fruit trays
    if any(k in low for k in ("kèm socola", "socola cao cấp")) and "khay" in low:
        return "other_packaged", True
    if any(k in low for k in ("bánh mứt", "bánh mức")):
        return "bread_bakery", True
    sd_low = _clean_text(short_desc).lower() if short_desc is not None else desc_low
    is_gift_basket = any(k in low for k in ("giỏ ", "tráp ", "hộp quà", "giỏ quà"))
    if is_gift_basket and any(k in sd_low for k in ("rượu vang", "và rượu", "chivas", "pepsi", "và bánh", "bánh quy", "socola", "chocolate")):
        return "other_packaged", True
    is_tet_hamper = (
        bool(re.search(r"\b(?:gt|ht)\s*2[56]\d{2}\b", low))
        or "giỏ quà tết" in cl
        or "giỏ quà tân xuân" in low
    )
    if is_tet_hamper:
        explicit_tet_title = bool(re.search(r"\b(?:gt|ht)\s*2[56]\d{2}\b", low)) or "giỏ quà tết" in low or "giỏ quà tân xuân" in low
        has_fresh_cat = ("giỏ trái cây" in cl or "giỏ hoa quả" in cl) and not explicit_tet_title
        if not has_fresh_cat and any(k in desc_low for k in _PACKAGED_HAMPER_KW):
            return "other_packaged", True

    # 3. Specific packaged food categories (check dried fruit / quinoa before nuts / bakery!)
    if "diêm mạch" in low or "quinoa" in low:
        return "rice_grain", True
    if "chanh mật ong" in low:
        return "syrup_puree", True
    if "nho khô" in low or "táo đỏ sấy khô" in low or "chà là khô" in low or "hồng sấy dẻo" in low:
        return "other_packaged", True
    if "hạt dinh dưỡng & trái cây sấy" in cl or any(
        k in low for k in ("hạt óc chó", "hạnh nhân", "macca", "hạt điều", "hạt chia", "hạt mix", "ngũ cốc", "sấy khô", "sấy dẻo")
    ):
        low_no_seedless = low.replace("không hạt", "")
        if any(k in low_no_seedless for k in ("hạt ", "óc chó", "hạnh nhân", "macca", "điều", "chia", "ngũ cốc")):
            return "dried_legume_nut", True
        return "other_packaged", True
    if "đồ uống nhập khẩu" in cl or any(k in low for k in ("nước ép", "nước hồng sâm", "nước đông trùng", "nước nho", "nước sâm", "coca")):
        return "beverage_rtd", True
    if "bánh kẹo nhập khẩu" in cl or any(k in low for k in ("bánh ", "kẹo ", "socola", "chocolate")):
        return "bread_bakery", True
    return "fresh_fruit", False


def _parse_unit_and_content(name: str, short_desc: str | None = None, *, is_packaged: bool = False) -> tuple[str, str | None, str | None]:
    low = _clean_text(name).lower()
    sd = _clean_text(short_desc).lower()

    if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\s*[-–~]\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\b", low):
        return ("box" if "hộp" in low else "pcs"), None, None

    # Multi-pack liquid volume: "Set 10 Chai ... 100ml", "70ml x 30 gói", "30 gói x 70ml"
    m_mul = re.search(r"(\d+)\s*(?:gói|chai|lon|hộp)\s*[x×]\s*(\d+(?:[.,]\d+)?)\s*ml\b", f"{low} {sd}")
    if not m_mul:
        m_mul_rev = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\s*[x×]\s*(\d+)\s*(?:gói|chai|lon|hộp)\b", f"{low} {sd}")
        if m_mul_rev:
            qty = int(m_mul_rev.group(2))
            vol = Decimal(m_mul_rev.group(1).replace(",", "."))
            total_ml = vol * qty
            unit = "box" if "hộp" in low else ("pack" if "lốc" in low or "set" in low else "pcs")
            return unit, str(int(total_ml) if total_ml == int(total_ml) else total_ml), "ml"
    else:
        qty = int(m_mul.group(1))
        vol = Decimal(m_mul.group(2).replace(",", "."))
        total_ml = vol * qty
        unit = "box" if "hộp" in low else ("pack" if "lốc" in low or "set" in low else "pcs")
        return unit, str(int(total_ml) if total_ml == int(total_ml) else total_ml), "ml"

    m_set_ml = re.search(r"(?:set|lốc)\s*(\d+)\s*(?:chai|lon|gói).*?(\d+(?:[.,]\d+)?)\s*ml\b", low)
    if m_set_ml:
        total_ml = Decimal(m_set_ml.group(2).replace(",", ".")) * int(m_set_ml.group(1))
        return "pack", str(int(total_ml) if total_ml == int(total_ml) else total_ml), "ml"

    # Pattern in short_description: "120ml/ chai, hộp 10 chai"
    m_sd_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\s*/\s*(?:chai|lon|gói)[^.]{0,20}(?:hộp|lốc|set)\s*(\d+)\s*(?:chai|lon|gói)", sd)
    if m_sd_ml:
        total_ml = Decimal(m_sd_ml.group(1).replace(",", ".")) * int(m_sd_ml.group(2))
        return ("pack" if "lốc" in low else "box"), str(int(total_ml) if total_ml == int(total_ml) else total_ml), "ml"

    m_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\b", low)
    if m_ml:
        vol = m_ml.group(1).replace(",", ".")
        unit = "bottle" if "chai" in low else ("can" if ("lon" in low or "coca" in low) else "pack")
        return unit, vol, "ml"

    for text in (low, sd):
        m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", text)
        if m_kg:
            try:
                d = Decimal(m_kg.group(1).replace(",", "."))
                if Decimal("0.05") <= d <= Decimal("50"):
                    val = m_kg.group(1).replace(",", ".")
                    if "giỏ" in low:
                        return "pcs", val, "kg"
                    if "hủ" in low or "hũ" in low:
                        return "jar", val, "kg"
                    if "hộp" in low:
                        return "box", val, "kg"
                    if is_packaged:
                        return "pack", val, "kg"
                    return ("kg" if d == Decimal("1") else "pack"), val, "kg"
            except Exception:
                pass
        m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b(?:\s*/\s*(hộp|khay|túi|gói|bịch))?", text)
        if m_g:
            try:
                d = Decimal(m_g.group(1).replace(",", "."))
                if Decimal("1") <= d <= Decimal("50000"):
                    val = m_g.group(1).replace(",", ".")
                    container = m_g.group(2) or ""
                    if "hộp" in low or container == "hộp":
                        return "box", val, "g"
                    if "khay" in low or container == "khay":
                        return "tray", val, "g"
                    return "pack", val, "g"
            except Exception:
                pass
        if text is low:
            # Don't fall through to prose if title already names a basket/container with no weight
            if "giỏ" in low or "lẵng" in low:
                return "pcs", None, None

    if "lốc" in low or "set " in low:
        return "pack", None, None
    if "hộp" in low or "box" in low:
        return "box", None, None
    if "khay" in low:
        return "tray", None, None
    return "pcs", None, None


class TraiCayXanhAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://traicayxanh.vn (HCM)."""

    source_platform = "traicayxanh"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        cats = [_clean_text(c.get("name")) for c in (raw_record.get("categories") or []) if c.get("name")]
        raw_cat = " > ".join(cats[:5]) if cats else None
        url = str(raw_record.get("permalink") or f"https://traicayxanh.vn/?p={pid}").strip()
        short_desc = str(raw_record.get("short_description") or "")
        desc = f"{short_desc} {raw_record.get('description') or ''}"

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

        category_code, is_packaged = _classify_category(name, desc, cats, short_desc)
        brand_status, brand = _extract_brand(name, desc, is_packaged)
        unit, nc_val, nc_unit = _parse_unit_and_content(name, short_desc, is_packaged=bool(is_packaged))
        origin_country = _extract_origin(name, desc, cats, raw_record.get("attributes"))
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return {
            "supplier": TRAICAYXANH_SUPPLIER,
            "distributor": TRAICAYXANH_SUPPLIER,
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
                "platform": "traicayxanh_hcm",
                "source_type": str(self.source_type),
                "source_sku": f"TCX-{pid}",
                "raw_category": raw_cat,
                "url": url,
                "api_endpoint": "https://traicayxanh.vn/wp-json/wc/store/v1/products",
                "price_includes_vat": None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
