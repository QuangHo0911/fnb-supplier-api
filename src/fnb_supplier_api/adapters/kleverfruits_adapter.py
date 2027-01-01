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

# Verified live in browser on https://hcm.kleverfruits.com.vn (REAL HCM storefront — prices differ from HN!):
# - CHI NHÁNH TẠI THÀNH PHỐ HỒ CHÍ MINH - CÔNG TY CỔ PHẦN THƯƠNG MẠI VÀ ĐẦU TƯ K.L.E.V.E (MST: 0101628217-005)
# - Registered HCM Address: Số 207B Lê Văn Sỹ, Phường Nhiêu Lộc, TP. Hồ Chí Minh
# - Primary HCM Hotline: +84986991907 | Secondary: 1900633883, +84972747899
# - Policy states "Có xuất VAT" without stating if listed prices include/exclude VAT -> None (SP-02).
KLEVERFRUITS_SUPPLIER: dict[str, Any] = {
    "name": "Klever Fruit (CHI NHÁNH TẠI TP.HCM - CTCP THƯƠNG MẠI VÀ ĐẦU TƯ K.L.E.V.E)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "Số 207B Lê Văn Sỹ, Phường Nhiêu Lộc, TP. Hồ Chí Minh",
    "phone": "+84986991907",
    "secondary_phones": ["1900633883", "+84972747899"],
    "website_url": "https://hcm.kleverfruits.com.vn",
    "source_platform": "kleverfruits",
    "source_supplier_id": "kleverfruits-hcm",
}

_VENDOR_ORIGINS: dict[str, str] = {
    "việt nam": "VN",
    "nhật bản": "JP",
    "new zealand": "NZ",
    "hàn quốc": "KR",
    "mỹ": "US",
    "úc": "AU",
    "nội địa trung": "CN",
    "pháp": "FR",
    "canada": "CA",
    "áo": "AT",
    "chile": "CL",
    "nam phi": "ZA",
    "ai cập": "EG",
    "quốc đảo fiji": "FJ",
    "bỉ": "BE",
}

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\bviệt nam\b|\bvietnam\b|\bkhánh hòa\b|\bđà lạt\b|\bmộc châu\b", "VN"),
    (r"\bnew\s*ze[a]?land\b|\bnzl?\b", "NZ"),
    (r"\bnhật bản\b|\bjapan\b", "JP"),
    (r"\bhàn quốc\b|\bkorean?\b", "KR"),
    (r"\bnội địa trung\b|\btrung quốc\b|\bchina\b", "CN"),
    (r"\bnam phi\b|\bsouth africa\b", "ZA"),
    (r"\bai cập\b|\begypt\b", "EG"),
    (r"\bquốc đảo fiji\b|\bfiji\b", "FJ"),
    (r"\bcanada\b", "CA"),
    (r"\bchile\b", "CL"),
    (r"\bperu\b", "PE"),
    (r"\bpháp\b|\bfrance\b", "FR"),
    (r"\báo\b|\baustria\b", "AT"),
    (r"\bbỉ\b|\bbelgium\b", "BE"),
    (r"\búc\b|\baustralia\b", "AU"),
    (r"\bmỹ\b|\busa\b|\bhoa kỳ\b", "US"),
)

# Canonical brand names aligned verbatim with master.db.
_BRAND_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\ble\s*fruit\b", "Le Fruit"),
    (r"\baquafina\b", "Aquafina"),
    (r"\brauch\b", "Rauch"),
    (r"\bfiji\b", "Fiji"),
    (r"\bevian\b", "Evian"),
    (r"\bsanvinest\b", "Sanvinest"),
    (r"\byến\s+sào\s+(?:đảo\s+yến|khánh\s+hòa)\b", "Yến Sào Khánh Hòa"),
    (r"\bkang\s+jang\s+hyun\b", "Kang Jang Hyun"),
    (r"\bhongsam\s+ball\b", "HongSam Ball"),
    (r"\byamanashi\s+kajitsu\b", "Yamanashi Kajitsu"),
    (r"\bokf\b", "OKF"),
    (r"\bmamacare\b", "Mamacare"),
    (r"\bmia\s+(?:saigon|0?\d+)\b", "Mia Saigon"),
    (r"\bintercontinental\b", "Intercontinental"),
    (r"\byu\s*kun\b", "Yu Kun"),
    (r"\bchii?[\s-]*chan\b", "Chii Chan"),
    (r"\bmadonna\b", "Madonna"),
    (r"\bshiny\b", "Shiny"),
    (r"\bshimizu\b", "Shimizu"),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_kleverfruits_non_fnb(name: str, raw_cat: str | None) -> bool:
    pt = (raw_cat or "").strip().lower()
    low = name.lower()
    if pt == "gift card" or "gift card" in low:
        return True
    if pt == "khay/ hộp/ giỏ":
        return True
    if any(k in low for k in ("hương trầm", "hương bài", "nhang ", "bồ đề tâm")):
        return True
    return False


def _extract_origin(name: str, vendor_raw: str) -> str | None:
    nl = name.lower()
    if "evian" in nl:
        return "FR"
    if "táo envy mỹ" in nl:
        return "US"
    vl = vendor_raw.strip().lower()
    if vl in _VENDOR_ORIGINS:
        return _VENDOR_ORIGINS[vl]
    low = re.sub(
        r"báo\s+chí\s+việt\s+nam|21/6|sinh\s+nhật|trung\s+thu|ngày\s+phụ\s+nữ\s+việt\s+nam|ngày\s+nhà\s+giáo\s+việt\s+nam",
        " ",
        nl,
    )
    found = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, low)))
    return found[0] if len(found) == 1 else None


def _classify_category(name: str, ptype: str) -> tuple[str, bool]:
    low = name.lower()
    pt = ptype.strip().lower()
    if pt == "bánh trung thu" or "bánh trung thu" in low:
        return "bread_bakery", True
    if pt == "đồ uống" or "nước ép" in low or "nước khoáng" in low:
        if "sữa gạo" in low:
            return "milk_cream", True
        return "beverage_rtd", True
    if pt == "sản phẩm dinh dưỡng":
        if "sữa " in low:
            return "milk_cream", True
        return "other_packaged", True
    if "thạch " in low:
        return "other_packaged", True
    return "fresh_fruit", False


def _extract_brand(name: str, body_html: str | None, *, is_packaged: bool) -> tuple[str, str | None]:
    if not is_packaged:
        return "unbranded", None
    nl = name.lower()
    for pat, canonical in _BRAND_PATTERNS:
        if re.search(pat, nl, re.I):
            return "branded", canonical
    bl = _clean_text(body_html).lower()
    if bl:
        for pat, canonical in _BRAND_PATTERNS:
            if re.search(pat, bl, re.I):
                return "branded", canonical
    return "unbranded", None


def _fmt_num_unit(total: Decimal, u_raw: str) -> tuple[str, str]:
    if u_raw == "g" and total >= 1000 and total % 1000 == 0:
        total, u_raw = total // 1000, "kg"
    elif u_raw == "ml" and total >= 1000 and total % 1000 == 0:
        total, u_raw = total // 1000, "l"
    val_s = str(int(total)) if total == int(total) else str(total.normalize())
    return val_s, u_raw


def _parse_unit_and_content(name: str, variant_title: str, *, is_packaged: bool) -> tuple[str, str | None, str | None]:
    vt = _clean_text(variant_title).lower()
    nm = _clean_text(name).lower()
    has_vt = bool(vt and vt != "default title")
    cands = [x for x in (vt if has_vt else "", nm) if x]
    combined = f"{nm} {vt}" if has_vt else nm

    for cand in [combined, *cands]:
        # "2 chai x 720ml", "6 lọ 70ml", "4 bánh * 180g"
        m_mul = re.search(r"(\d+)\s*(?:chai|lọ|hộp|gói|lon|hũ|bánh)\s*[x×*]?\s*(\d+(?:[.,]\d+)?)\s*(ml|l|g|gr|gram|kg)\b", cand)
        if m_mul:
            qty = int(m_mul.group(1))
            val = Decimal(m_mul.group(2).replace(",", "."))
            u_raw = {"gr": "g", "gram": "g"}.get(m_mul.group(3), m_mul.group(3))
            vs, vu = _fmt_num_unit(val * qty, u_raw)
            return ("box" if "hộp" in cand else "pack"), vs, vu
        m_rev = re.search(r"(\d+(?:[.,]\d+)?)\s*(ml|l|g|gr|gram|kg)\s*[-–]\s*(?:pack|combo|set|hộp|box|lốc)\s*(\d+)\s*(?:chai|lọ|hộp|gói|lon|hũ)\b", cand)
        if m_rev:
            val = Decimal(m_rev.group(1).replace(",", "."))
            u_raw = {"gr": "g", "gram": "g"}.get(m_rev.group(2), m_rev.group(2))
            qty = int(m_rev.group(3))
            vs, vu = _fmt_num_unit(val * qty, u_raw)
            return ("box" if "hộp" in cand or "box" in cand else "pack"), vs, vu
        m_cb = re.search(r"(?:combo|pack|lốc|set|hộp)\s*0?(\d+)\s*(?:chai|lọ|lon)[^.\d]{0,40}(\d+(?:[.,]\d+)?)\s*(ml|l)\b", cand)
        if m_cb:
            qty = int(m_cb.group(1))
            val = Decimal(m_cb.group(2).replace(",", "."))
            vs, vu = _fmt_num_unit(val * qty, m_cb.group(3))
            return "pack", vs, vu
        # Variant "Set 5 chai" / "Hộp 06 chai" + parent "180ml"
        m_set_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*(ml|l)\b.*?(?:set|hộp|combo|pack|lốc)\s*0?(\d+)\s*(?:chai|lọ|lon)\b", cand)
        if m_set_ml:
            val = Decimal(m_set_ml.group(1).replace(",", "."))
            qty = int(m_set_ml.group(3))
            vs, vu = _fmt_num_unit(val * qty, m_set_ml.group(2))
            return ("box" if "hộp" in vt else "pack"), vs, vu

    for cand in cands:
        # Skip weight ranges including "gram" and Vietnamese thousands dots (e.g. "1.500-1.800gram", "500-600gram")!
        if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|g|gr|gram)?\s*[-–~]\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gr|gram)\b", cand):
            continue
        m_l = re.search(r"\b(\d+(?:[.,]\d+)?)\s*(?:lít|l)\b", cand)
        if m_l:
            return ("bottle" if ("chai" in cand or is_packaged) else "pack"), m_l.group(1).replace(",", "."), "l"
        m_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\b", cand)
        if m_ml:
            return ("bottle" if ("chai" in cand or "lọ" in cand or is_packaged) else "pack"), m_ml.group(1).replace(",", "."), "ml"
        m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", cand)
        if m_kg:
            val = m_kg.group(1).replace(",", ".")
            try:
                d = Decimal(val)
                if Decimal("0.05") <= d <= Decimal("50"):
                    if "hộp" in cand or "box" in cand:
                        return "box", val, "kg"
                    if "giỏ" in cand or "mâm" in cand or "túi" in cand:
                        return "pack", val, "kg"
                    return ("kg" if d == Decimal("1") else "pack"), val, "kg"
            except InvalidOperation:
                pass
        m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", cand)
        if m_g:
            raw_num = m_g.group(1)
            # Treat e.g. "1.500g" / "1.800gram" as Vietnamese thousands separator.
            val = raw_num.replace(".", "") if re.fullmatch(r"\d+\.\d{3}", raw_num) else raw_num.replace(",", ".")
            try:
                d = Decimal(val)
                if Decimal("1") <= d <= Decimal("50000"):
                    return ("box" if "hộp" in cand else "pack"), val, "g"
            except InvalidOperation:
                pass

    src = (vt if has_vt else nm).replace("thanh lọc", "")
    if "hộp" in src or "box" in src:
        return "box", None, None
    if "khay" in src:
        return "tray", None, None
    if any(k in src for k in ("giỏ", "mâm", "combo", "pack", "túi", "gói")):
        return "pack", None, None
    if "chai" in src or re.search(r"\blọ\b", src):
        return "bottle", None, None
    return "pcs", None, None


class KleverFruitsAdapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records from https://hcm.kleverfruits.com.vn (HCM)."""

    source_platform = "kleverfruits"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("title") or raw_record.get("name"))
        ptype = _clean_text(raw_record.get("product_type"))
        vendor_raw = _clean_text(raw_record.get("vendor"))
        body_html = raw_record.get("body_html")
        handle = str(raw_record.get("handle") or "").strip("/")
        url = f"https://hcm.kleverfruits.com.vn/products/{handle}" if handle else f"https://hcm.kleverfruits.com.vn/?p={pid}"

        category_code, is_packaged = _classify_category(parent_name, ptype)
        brand_status, brand = _extract_brand(parent_name, body_html, is_packaged=is_packaged)
        origin_country = _extract_origin(parent_name, vendor_raw)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        variants = raw_record.get("variants") or [{"id": pid, "title": "Default Title", "price": 0}]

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
                except (InvalidOperation, ValueError):
                    raw_price = None
            unit, nc_val, nc_unit = _parse_unit_and_content(parent_name, vt, is_packaged=is_packaged)
            out.append(
                {
                    "supplier": KLEVERFRUITS_SUPPLIER,
                    "distributor": KLEVERFRUITS_SUPPLIER,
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
                        "platform": "kleverfruits_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"KFV-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://hcm.kleverfruits.com.vn/collections/all/products.json",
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
