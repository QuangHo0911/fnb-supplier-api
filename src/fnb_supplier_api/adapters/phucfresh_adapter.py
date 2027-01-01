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

# Verified from https://phucfresh.vn/lien-he (CN2: 74 Nguyễn Quang Bích, Tân Bình, 0909298386)
# and https://phucfresh.vn/chinh-sach (Hộ kinh doanh Phuc Fresh, CN1: 25 Lam Sơn, Thủ Đức, MST 8299134516, 0949119338).
# 0 public VAT disclosure on checked pages or /cart -> price_includes_vat=None (SP-02).
# 44 Default Title variants have upstream kVND typos (e.g. 160₫ rendered live) — kept verbatim, never multiplied by 1000 (C2).
PHUCFRESH_SUPPLIER: dict[str, Any] = {
    "name": "Phúc Fresh (phucfresh.vn)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "74 Nguyễn Quang Bích, Phường 13, Quận Tân Bình, TP. Hồ Chí Minh",
    "phone": "+84909298386",
    "secondary_phones": ["+84949119338"],
    "website_url": "https://phucfresh.vn",
    "source_platform": "phucfresh",
    "source_supplier_id": "phucfresh-hcm",
}

_BRAND_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bcalbee\b", "Calbee"),
    (r"\borihiro\b", "Orihiro"),
    (r"\bokf\b", "OKF"),
    (r"\bbelifoods\b", "Belifoods"),
    (r"\bminh nguyên\b", "Minh Nguyên"),
    (r"\bcoca\b", "Coca-Cola"),
    (r"\bdamtuh\b", "Damtuh"),
    (r"\bferrero\b", "Ferrero"),
    (r"\bmr\.?\s*cheff\b", "Mr Cheff"),
    (r"\bgalilee\b", "Galilee"),
)

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\búc\b|\baustralia\b", "AU"),
    (r"\bmỹ\b|\busa\b|\bhoa kỳ\b", "US"),
    (r"\bhàn quốc\b|\bkorea\b", "KR"),
    (r"\bnhật bản\b|\bnhật\b|\bjapan\b", "JP"),
    (r"\bnew\s*zealand\b", "NZ"),
    (r"\bthái lan\b|\bthailand\b", "TH"),
    (r"\bnam phi\b|\bsouth africa\b", "ZA"),
    (r"\bchile\b", "CL"),
    (r"\bpháp\b|\bfrance\b", "FR"),
    (r"\btrung quốc\b|\bchina\b", "CN"),
    (r"\bđài loan\b|\btaiwan\b", "TW"),
    (r"\bviệt nam\b|\bvietnam\b", "VN"),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_phucfresh_non_fnb(name: str) -> bool:
    low = name.lower()
    return low.startswith("nhang ") or "nhang 25cm" in low


def _first_country(frag: str) -> str | None:
    best: tuple[int, str] | None = None
    low = frag.lower()
    for pat, code in _ORIGIN_MAP:
        mm = re.search(pat, low)
        if mm and (best is None or mm.start() < best[0]):
            best = (mm.start(), code)
    return best[1] if best else None


def _extract_origin(content_html: str | None) -> str | None:
    if not content_html:
        return None
    txt = _clean_text(content_html)
    # Prefer actual growing/farming location over cultivar origin ("xuất xứ từ Nhật Bản và được trồng tại Hàn Quốc" -> KR!)
    m_grown = re.search(r"được\s+trồng\s+(?:tại|ở)\s+([^\n\r.,;|]{2,30})", txt, re.I)
    if m_grown:
        c = _first_country(m_grown.group(1))
        if c:
            return c
    m = re.search(r"xuất\s*xứ\s*(?:từ|[:\-])\s*([^\n\r.,;|]{2,30})", txt, re.I)
    if not m:
        return None
    return _first_country(m.group(1))


def _classify_category(name: str, ptype: str) -> tuple[str, bool | None]:
    low = name.lower()
    pt = ptype.lower().strip()

    if "rượu" in low:
        return "alcohol_spirits", True
    if pt == "đồ uống" or any(k in low for k in ("coca", "nước gạo rang", "nước ép", "nước ngọt")):
        return "beverage_rtd", True
    if "rong biển" in low:
        return "dried_seaweed", True
    if "ngũ cốc" in low:
        return "rice_grain", True
    if "bún " in low:
        return "noodle_pasta", True
    if "muối " in low:
        return "salt", True
    if "chả ram" in low:
        return "frozen_prepared_food", True
    if "cheese cake" in low or "cheesecake" in low:
        return "bread_bakery", True
    if "đào ngâm" in low or "nho khô" in low:
        return "canned_veg_fruit", True
    if "chà là sấy" in low:
        return "dried_legume_nut", True
    if "socola" in low or "ferrero" in low or "thạch" in low or pt == "thạch rau câu":
        return "other_packaged", True
    return "fresh_fruit", False


def _parse_single_weight(text: str) -> tuple[Decimal | None, str | None]:
    t = _clean_text(text).lower()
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


def _parse_unit_and_content(name: str, variant_title: str) -> tuple[str, str | None, str | None]:
    vt = _clean_text(variant_title).lower()
    nm = _clean_text(name).lower()
    has_vt = bool(vt and vt != "default title")

    # Handle bulk cartons/thùng explicitly first so they never become pack/pcs with single-unit weight
    if has_vt and "thùng" in vt:
        # e.g. "Thùng 8kg2 8200 Mặc định" -> 8.2 kg
        m_kgn = re.search(r"thùng\s+(\d+)kg(\d+)\b", vt)
        if m_kgn:
            return "carton", f"{m_kgn.group(1)}.{m_kgn.group(2)}", "kg"
        # e.g. "Thùng 12kg 12000" or "Thùng 8.5 8500"
        m_kg = re.search(r"thùng\s+(\d+(?:[.,]\d+)?)\s*kg\b", vt)
        if m_kg:
            return "carton", _fmt_dec(Decimal(m_kg.group(1).replace(",", "."))), "kg"
        m_dec_g = re.search(r"thùng\s+(\d+(?:[.,]\d+)?)\s+(\d{4,5})\b", vt)
        if m_dec_g:
            return "carton", _fmt_dec(Decimal(m_dec_g.group(1).replace(",", "."))), "kg"
        # Multi-pack carton wrapping single-unit net weight in product name: "Calbee 600g" + "Thùng 6 bịch"
        m_cnt = re.search(r"thùng\s+(\d+)\b", vt)
        sw, su = _parse_single_weight(nm)
        if m_cnt and sw is not None and su is not None:
            cnt = int(m_cnt.group(1))
            if 2 <= cnt <= 200:
                return "carton", _fmt_dec(sw * cnt), su
        return "carton", None, None

    if has_vt and "lốc" in vt:
        return "pack", None, None

    for cand in ([vt] if has_vt else []) + [nm]:
        if re.search(r"^\s*kg\b", cand) and not re.search(r"\d+\s*(?:kg|g|gr|ml|l)\b", cand):
            return "kg", "1", "kg"
        w, u = _parse_single_weight(cand)
        if w is not None and u is not None:
            if u == "kg":
                return ("kg" if w == Decimal("1") else "pack"), _fmt_dec(w), "kg"
            if u in ("ml", "l"):
                return "bottle", _fmt_dec(w), u
            return "pack", _fmt_dec(w), "g"

    src = f"{vt} | {nm}" if has_vt else nm
    if any(k in src for k in ("hộp quà", "hộp ", "hop quà")):
        return "box", None, None
    if "túi " in src:
        return "bag", None, None
    return "pcs", None, None


class PhucFreshAdapter(BaseSourceAdapter):
    """Normalize Sapo /collections/all/products.json records from https://phucfresh.vn (HCM)."""

    source_platform = "phucfresh"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("name") or raw_record.get("title"))
        ptype = _clean_text(raw_record.get("product_type"))
        alias = str(raw_record.get("alias") or "").strip("/")
        url = str(raw_record.get("url") or (f"https://phucfresh.vn/{alias}" if alias else f"https://phucfresh.vn/?p={pid}")).strip()
        if url.startswith("/"):
            url = f"https://phucfresh.vn{url}"
        content_raw = raw_record.get("content")
        content_clean = _clean_text(content_raw)
        origin_country = _extract_origin(content_raw)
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

            category_code, is_packaged = _classify_category(vname, ptype)
            unit, nc_val, nc_unit = _parse_unit_and_content(parent_name, vt)
            brand: str | None = None
            brand_status = "unbranded"
            if is_packaged is True:
                haystack = f"{vname} {content_clean}".lower()
                for pat, label in _BRAND_PATTERNS:
                    if re.search(pat, haystack):
                        brand, brand_status = label, "branded"
                        break
            out.append(
                {
                    "supplier": PHUCFRESH_SUPPLIER,
                    "distributor": PHUCFRESH_SUPPLIER,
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
                        "platform": "phucfresh_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"PF-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://phucfresh.vn/collections/all/products.json",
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
