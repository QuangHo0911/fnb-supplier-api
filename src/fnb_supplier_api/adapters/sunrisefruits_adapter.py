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

# Verified directly from https://sunrisefruits.vn/lien-he (755 Kha Vạn Cân, P. Linh Xuân, TP.HCM).
# 0 public VAT include/exclude disclosure on policy pages or /cart -> price_includes_vat=None (SP-02).
SUNRISEFRUITS_SUPPLIER: dict[str, Any] = {
    "name": "Sunrise Fruit (sunrisefruits.vn)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "755 Kha Vạn Cân, Phường Linh Xuân, TP. Hồ Chí Minh",
    "phone": "+84977730016",
    "secondary_phones": [],
    "website_url": "https://sunrisefruits.vn",
    "source_platform": "sunrisefruits",
    "source_supplier_id": "sunrisefruits-hcm",
}

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\bviệt nam\b|\bvietnam\b|\bmộc châu\b|\bđà lạt\b|\blâm đồng\b|\btiền giang\b|\bbến tre\b|\bđồng nai\b", "VN"),
    (r"\bnew\s*zealand\b", "NZ"),
    (r"\búc\b|\baustralia\b", "AU"),
    (r"\bhàn quốc\b|\bkorea\b", "KR"),
    (r"\bnhật bản\b|\bnhật\b|\bjapan\b", "JP"),
    (r"\btrung quốc\b|\bchina\b", "CN"),
    (r"\bthái lan\b|\bthailand\b", "TH"),
    (r"\bnam phi\b|\bsouth africa\b", "ZA"),
    (r"\bchile\b", "CL"),
    (r"\bpháp\b|\bfrance\b", "FR"),
    (r"\bperu\b", "PE"),
    (r"\bđài loan\b|\btaiwan\b", "TW"),
    (r"\bcanada\b", "CA"),
    (r"\bấn độ\b|\bindia\b", "IN"),
    (r"(?<!cẩm\s)(?<!xã\s)\bmỹ\b(?!\s+(?:lợi|ho[àa]))|\busa\b|\bhoa kỳ\b", "US"),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_sunrisefruits_excluded(name: str) -> bool:
    low = name.lower()
    if low.startswith("túi giấy sunrise fruit"):
        return True
    if any(k in low for k in ("không dùng", "không bán mã này", "k dùng")):
        return True
    return False


def _extract_origin(content_html: str | None) -> str | None:
    if not content_html:
        return None
    txt = _clean_text(content_html)
    m = re.search(r"xuất\s*xứ\s*[:\-]\s*([^\n\r;|]{2,55})", txt, re.I)
    if not m:
        return None
    frag = re.split(
        r"\b(?:thương\s*hiệu|nhà\s*vườn|tiêu\s*chuẩn|đặc\s*điểm|giống|quy\s*cách|bảo\s*quản)\b|\(",
        m.group(1),
        flags=re.I,
    )[0].strip(" .,-:&")
    if not frag:
        return None
    low = frag.lower()
    if re.search(_ORIGIN_MAP[0][0], low):
        return "VN"
    best: tuple[int, str] | None = None
    for pat, code in _ORIGIN_MAP[1:]:
        mm = re.search(pat, low)
        if mm and (best is None or mm.start() < best[0]):
            best = (mm.start(), code)
    return best[1] if best else None


def _classify_category(name: str, ptype: str, vendor: str | None) -> tuple[str, bool | None, str | None]:
    low = name.lower()
    pt = ptype.lower().strip()

    if "coca" in low:
        return "beverage_rtd", True, "Coca-Cola"
    if pt == "sữa" or any(k in low for k in ("sữa yến mạch", "sữa chua", "yauort", "yaourt", "oatside")):
        if "oatside" in low:
            return "milk_cream", True, "Oatside"
        if "long thành" in low:
            return "milk_cream", True, "Long Thành"
        return "milk_cream", True, (vendor or None)
    if "cơm cháy" in low or "bánh quy" in low or "bánh shougong" in low or pt in ("bánh kẹo", "bánh kẹo quà tết"):
        return "bread_bakery", True, (vendor or None)
    if "quả khô" in low or "sấy khô" in low or "sấy dẻo" in low or pt == "hạt - đồ khô":
        return "other_packaged", True, (vendor or None)
    if "khoai lang" in low:
        return "fresh_vegetable", False, None
    return "fresh_fruit", False, None


def _parse_single_weight(text: str) -> tuple[Decimal | None, str | None]:
    t = _clean_text(text).lower()
    if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\s*[-–~]\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\b", t):
        return None, None
    m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", t)
    if m_kg:
        try:
            d = Decimal(m_kg.group(1).replace(",", "."))
            if Decimal("0.05") <= d <= Decimal("50"):
                return d, "kg"
        except Exception:
            pass
    m_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\b", t)
    if m_ml:
        return Decimal(m_ml.group(1).replace(",", ".")), "ml"
    m_l = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:lít|lit|l)\b", t)
    if m_l:
        try:
            d = Decimal(m_l.group(1).replace(",", "."))
            if Decimal("0.05") <= d <= Decimal("30"):
                return d, "l"
        except Exception:
            pass
    m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", t)
    if m_g:
        try:
            d = Decimal(m_g.group(1).replace(",", "."))
            if Decimal("1") <= d <= Decimal("50000"):
                return d, "g"
        except Exception:
            pass
    return None, None


def _fmt_dec(d: Decimal) -> str:
    s = format(d.normalize(), "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def _parse_unit_and_content(name: str, variant_title: str, raw_unit: str | None) -> tuple[str, str | None, str | None]:
    vt = _clean_text(variant_title).lower()
    nm = _clean_text(name).lower()
    ru = _clean_text(raw_unit).lower()
    has_vt = bool(vt and vt != "default title")

    # 1. Trust structured Sapo variant.unit first (prevents carton weights in title corrupting per-kg prices!)
    if ru == "kg":
        return "kg", "1", "kg"
    if ru == "lốc 3 hộp":
        m_ml = re.search(r"(\d+)\s*ml\b", nm)
        if m_ml:
            return "pack", str(int(m_ml.group(1)) * 3), "ml"
        return "pack", None, None
    if ru == "bó":
        return "bunch", None, None
    if ru == "set":
        return "set", None, None
    if ru == "hộp":
        # Avoid pulling carton weight "(1.5kg/thùng)" onto a single box!
        scrub = re.sub(r"\([^)]*thùng[^)]*\)", " ", nm)
        if "6 x 1l" in nm:
            return "box", "1", "l"
        w, u = _parse_single_weight(scrub)
        if w is not None and u is not None and not (u == "kg" and w >= Decimal("1.5")):
            return "box", _fmt_dec(w), u
        return "box", None, None

    # 2. Multi-box notation in title: "12 hộp x 125g"
    m_mult = re.search(r"(\d+)\s*hộp\s*[x×]\s*(\d+(?:[.,]\d+)?)\s*(g|gr|ml)\b", nm)
    if m_mult:
        cnt = int(m_mult.group(1))
        val = Decimal(m_mult.group(2).replace(",", "."))
        u = "ml" if m_mult.group(3) == "ml" else "g"
        return "carton", _fmt_dec(val * cnt), u

    # 3. Variant/title weight fallback (for missing raw_unit)
    for cand in ([vt] if has_vt else []) + [nm]:
        if re.search(r"(?:^\s*|\(\s*)kg\s*(?:\)|$)", cand) and not re.search(r"\d+\s*(?:kg|g|gr|ml|l)\b", cand):
            return "kg", "1", "kg"
        w, u = _parse_single_weight(cand)
        if w is not None and u is not None:
            if u == "kg":
                return ("kg" if w == Decimal("1") else "pack"), _fmt_dec(w), "kg"
            if u in ("ml", "l"):
                return "bottle", _fmt_dec(w), u
            return "pack", _fmt_dec(w), "g"

    src = f"{vt} | {nm}" if has_vt else nm
    if "thùng" in src:
        return "carton", None, None
    if "hộp" in src:
        return "box", None, None
    return "pcs", None, None


class SunriseFruitsAdapter(BaseSourceAdapter):
    """Normalize Sapo /collections/all/products.json records from https://sunrisefruits.vn (HCM)."""

    source_platform = "sunrisefruits"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("name") or raw_record.get("title"))
        ptype = _clean_text(raw_record.get("product_type"))
        vendor_raw = _clean_text(raw_record.get("vendor")) or None
        alias = str(raw_record.get("alias") or "").strip("/")
        url = str(raw_record.get("url") or (f"https://sunrisefruits.vn/{alias}" if alias else f"https://sunrisefruits.vn/?p={pid}")).strip()
        if url.startswith("/"):
            url = f"https://sunrisefruits.vn{url}"
        origin_country = _extract_origin(raw_record.get("content"))
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        variants = raw_record.get("variants") or [{"id": pid, "title": "Default Title", "price": raw_record.get("price")}]

        out: list[dict[str, Any]] = []
        for v in variants:
            vid = str(v["id"])
            vt = _clean_text(v.get("title"))
            vname = f"{parent_name} - {vt}" if vt and vt.lower() != "default title" and vt.lower() not in parent_name.lower() else parent_name
            raw_price: int | float | None = None
            ps = v.get("price")
            if ps is not None and str(ps).strip() != "":
                try:
                    d = Decimal(str(ps))
                    if d > 10:
                        raw_price = int(d) if d == int(d) else float(d)
                except Exception:
                    raw_price = None

            category_code, is_packaged, brand = _classify_category(vname, ptype, vendor_raw)
            unit, nc_val, nc_unit = _parse_unit_and_content(parent_name, vt, v.get("unit"))
            brand_status = "branded" if brand else "unbranded"
            out.append(
                {
                    "supplier": SUNRISEFRUITS_SUPPLIER,
                    "distributor": SUNRISEFRUITS_SUPPLIER,
                    "category_code": category_code,
                    "product_name": vname,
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
                        "platform": "sunrisefruits_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"SRF-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://sunrisefruits.vn/collections/all/products.json",
                        "price_includes_vat": None,
                        "raw_price": raw_price,
                        "fetched_at": fetched_iso,
                        "http_status": 200,
                    },
                }
            )
        return out

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        return self.expand_product(raw_record)[0]

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
