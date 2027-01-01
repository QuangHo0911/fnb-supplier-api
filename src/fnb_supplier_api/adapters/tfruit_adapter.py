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

# Verified live in browser on https://tfruit.com.vn:
# - Legal entity (on /chinh-sach/yeu-cau-thong-tin-xuat-hoa-don/ & /chinh-sach-si-dac-biet/):
#   CÔNG TY CP TRUYỀN THÔNG VÀ DỊCH VỤ TTT (no MST/GCNĐKKD displayed on site)
# - HCM street address (on 5 /chinh-sach/ posts through 23/11/2024; /lien-he/ says "đang cập nhật"):
#   330/2 Phan Văn Trị, Phường 11, Quận Bình Thạnh, TP. Hồ Chí Minh
# - Primary phone: +84938540707 | Secondary phones: +84976148740, +84936299048
# - VAT: site states "Xuất hóa đơn VAT theo yêu cầu" without stating if listed prices include VAT -> None (SP-02).
TFRUIT_SUPPLIER: dict[str, Any] = {
    "name": "Tfruit (CÔNG TY CP TRUYỀN THÔNG VÀ DỊCH VỤ TTT)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "330/2 Phan Văn Trị, Phường 11, Quận Bình Thạnh, TP. Hồ Chí Minh",
    "phone": "+84938540707",
    "secondary_phones": ["+84976148740", "+84936299048"],
    "website_url": "https://tfruit.com.vn",
    "source_platform": "tfruit",
    "source_supplier_id": "tfruit-hcm",
}

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\bvi[eệ]t[\s-]*nam\b|\bdaklak\b|\bđắk lắk\b|\bđà lạt\b|\bdalat\b|\bmộc châu\b|\btiền giang\b|\bbến tre\b|\bphú yên\b", "VN"),
    (r"\bmalaysia\b", "MY"),
    (r"\btunisia\b|\btunnisia\b", "TN"),
    (r"\bai cập\b|\begypt\b", "EG"),
    (r"\bcanada\b", "CA"),
    (r"\bnew[\s-]*ze[a]?land\b|\bnzl?\b", "NZ"),
    (r"\bnam[\s-]*phi\b|\bsouth africa\b", "ZA"),
    (r"\bhàn[\s-]*quốc\b|\bkorean?\b", "KR"),
    (r"\bnhật[\s-]*bản\b|\bnhật\b|\bjapan\b", "JP"),
    (r"\btrung[\s-]*quốc\b|\bnội địa trung\b|\bchina\b", "CN"),
    (r"\bđài[\s-]*loan\b|\btaiwan\b", "TW"),
    (r"\búc\b|\baustralia\b", "AU"),
    (r"\bph[aá]p\b|\bfrance\b", "FR"),
    (r"\bchile\b", "CL"),
    (r"\bperu\b", "PE"),
    (r"\bthái[\s-]*lan\b|\bthailand\b", "TH"),
    (r"\bmỹ\b|\busa\b|\bhoa kỳ\b", "US"),
)

_BRAND_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bmourad(?:['’]s)?\b", "Mourad's"),
    (r"\bkirkland(?:\s+signature)?\b", "Kirkland Signature"),
    (r"\bsanwan\b", "Sanwan"),
    (r"\bterrasoul\b", "Terrasoul"),
    (r"\becofarm\b", "Ecofarm"),
    (r"\bpocheon\b", "Pocheon"),
    (r"\blaba\s+king\b", "Laba King"),
    (r"\bdiamond\b", "Diamond"),
    (r"\bgolden\s+health\b", "Golden Health"),
    (r"\bsamsung\b", "Samsung"),
    (r"\bhokto\b|\bhotko\b", "Hokto"),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_tfruit_non_fnb(name: str, cats: list[str]) -> bool:
    cl = {c.strip().lower() for c in cats}
    low = name.lower()
    if "voucher" in cl or low.startswith("voucher "):
        return True
    return False


def _parse_woo_price(prices: dict[str, Any] | None) -> int | float | None:
    if not prices:
        return None
    raw = prices.get("price")
    if raw is None or str(raw).strip() == "":
        return None
    try:
        minor = int(prices.get("currency_minor_unit") or 0)
        d = Decimal(str(raw)) / (Decimal(10) ** minor)
        if d <= 10:
            return None
        return int(d) if d == int(d) else float(d)
    except (InvalidOperation, ValueError):
        return None


def _extract_origin(name: str, cats: list[str], attrs: list[dict[str, Any]] | None = None, short_desc: str | None = None, desc: str | None = None) -> str | None:
    # 1. Explicit variation/product attribute first.
    if attrs:
        for a in attrs:
            if (a.get("name") or "").strip().lower() in ("xuất xứ", "origin", "thương hiệu"):
                cands: list[str] = []
                if a.get("value"):
                    cands.append(str(a["value"]))
                for t in a.get("terms") or []:
                    if isinstance(t, dict):
                        cands.extend([str(t.get("name") or ""), str(t.get("slug") or "")])
                for val in cands:
                    f = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, val.lower())))
                    if len(f) == 1:
                        return f[0]
    # 2. Explicit "Xuất xứ:" / "nhập khẩu từ" in short_description (beats cultivar words in title like "Dâu tây Nhật Bản" grown in Đà Lạt!).
    sd_clean = _clean_text(short_desc)
    if sd_clean:
        m_xx = re.search(r"xuất\s*xứ\s*[:\-]\s*([^.,;|\n\r]{2,45})", sd_clean, re.I)
        if m_xx:
            f_xx = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, m_xx.group(1).lower())))
            if len(f_xx) == 1:
                return f_xx[0]
            if len(f_xx) > 1:
                return None
        m_nk = re.search(r"nhập\s*khẩu\s*từ\s*([^.,;|\n\r]{2,30})", sd_clean, re.I)
        if m_nk:
            f_nk = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, m_nk.group(1).lower())))
            if len(f_nk) == 1:
                return f_nk[0]
    # 3. Title origin (guarding holiday phrases).
    low = re.sub(r"sinh\s+nhật|trung\s+thu|ngày\s+phụ\s+nữ\s+việt\s+nam", " ", name.lower())
    found = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, low)))
    if len(found) == 1:
        return found[0]
    # 4. Category fallback.
    cl = " | ".join(c.lower() for c in cats)
    if "nội địa trung" in cl:
        return "CN"
    if "trái cây nội địa" in cl:
        return "VN"
    return None


def _classify_category(name: str, cats: list[str], short_desc: str | None = None, desc: str | None = None) -> tuple[str, bool]:
    low = name.lower()
    cl = {c.strip().lower() for c in cats}
    sd_low = _clean_text(short_desc).lower()
    d_low = _clean_text(desc).lower()

    if "yến chưng" in cl or any(k in low for k in ("yến chưng", "yến đông trùng", "tổ yến")):
        return "other_packaged", True
    if "nấm linh chi" in low or low.startswith("nấm "):
        return "fresh_mushroom", False
    if "bí hạt đậu hà lan" in low or "hạt sen phú yên" in low:
        return "fresh_vegetable", False
    if any(k in low for k in ("chà là khô", "chà là nguyên cành", "hồng dẻo")):
        return "other_packaged", True
    if "nhân sâm hàn quốc" in cl:
        if "nước hồng sâm" in low:
            return "beverage_rtd", True
        if any(k in low for k in ("kẹo ", "tẩm mật ong")):
            return "other_packaged", True
        return "fresh_vegetable", False
    if "sản phẩm khô" in cl:
        if any(k in low for k in ("hạt ", "hạnh nhân", "macca", "điều ", "chia ")):
            return "dried_legume_nut", True
        return "other_packaged", True
    # Gift boxes bundled with wine/liquor or bird's nest + ginseng candy in explicit short_description/description
    is_gift = any(k in low for k in ("hộp quà", "giỏ quà", "giỏ trái cây")) or bool(
        cl & {"giỏ quà trái cây", "hộp quà hoa quả", "giỏ trái cây và hoa"}
    )
    if is_gift:
        if any(k in sd_low for k in ("yến chưng", "yến đông trùng", "kẹo sâm")) or re.search(r"\brượu\b|\bvang\s+(?:ý|pháp|chile|đỏ|trắng)", f"{sd_low} {d_low}"):
            return "other_packaged", True
    return "fresh_fruit", False


def _extract_brand(name: str, *, is_packaged: bool, short_desc: str | None = None, desc: str | None = None) -> tuple[str, str | None]:
    if not is_packaged:
        return "unbranded", None
    nl = name.lower()
    for pat, canonical in _BRAND_PATTERNS:
        if re.search(pat, nl, re.I):
            return "branded", canonical
    extra = f"{_clean_text(short_desc)} {_clean_text(desc)}".lower()
    # Strip competitor-comparison phrases (e.g. "tương tự như hạt chia Ecofarm").
    extra = re.sub(r"tương\s+tự\s+(?:như\s+)?[^.,;]{0,40}", " ", extra)
    for pat, canonical in _BRAND_PATTERNS:
        if re.search(pat, extra, re.I):
            return "branded", canonical
    return "unbranded", None


def _fmt_num_unit(total: Decimal, u_raw: str) -> tuple[str, str]:
    if u_raw == "g" and total >= 1000 and total % 1000 == 0:
        total, u_raw = total // 1000, "kg"
    elif u_raw == "ml" and total >= 1000 and total % 1000 == 0:
        total, u_raw = total // 1000, "l"
    val_s = str(int(total)) if total == int(total) else str(total.normalize())
    return val_s, u_raw


def _parse_unit_and_content(name: str, attrs: list[dict[str, Any]] | None = None, short_desc: str | None = None) -> tuple[str, str | None, str | None]:
    nm = _clean_text(name).lower()
    sd = _clean_text(short_desc).lower()
    cands: list[str] = []
    if attrs:
        for a in attrs:
            if a.get("value"):
                cands.append(str(a["value"]).lower())
    cands.append(nm)

    # Check Quy cách line in short_description as fallback candidate.
    m_qc = re.search(r"quy\s*cách\s*[:\-]\s*([^|\n\r;]{1,45})", sd)
    qc_cand = m_qc.group(1).strip() if m_qc else ""
    if sd:
        # Prefer explicit carton pack count in short_description when title has a truncated typo (e.g. "2 hộp/thùng" vs "12 hộp/thùng").
        m_sd_ct = re.search(r"(\d+)\s*(?:hộp|gói|khay|lốc|hủ|hũ|túi)\s*/\s*thùng[^.\d]{0,12}(\d+(?:[.,]\d+)?)\s*(ml|l|g|gr|gram|kg)\b", sd)
        if m_sd_ct and int(m_sd_ct.group(1)) >= 6:
            cands.insert(0, sd)
        else:
            cands.append(sd)

    for cand in cands:
        # 1. Bird's nest wholesale jars e.g. "50 hủ" + "lọ 70ml" in short_desc
        m_hu = re.search(r"(\d+)\s*(?:hủ|hũ)\b", nm)
        if m_hu and "70ml" in sd:
            total = Decimal(int(m_hu.group(1))) * Decimal(70)
            vs, vu = _fmt_num_unit(total, "ml")
            return "pack", vs, vu

        # 2. Carton / multi-pack e.g. "thùng 12 hộp, 500gr/ hộp" or "125gram, thùng 30 gói" or "12 hộp/thùng, 125gr/hộp"
        m_ct1 = re.search(r"thùng\s*(\d+)\s*(?:hộp|gói|khay|lốc|hủ|hũ|túi)[^.\d]{0,12}(\d+(?:[.,]\d+)?)\s*(ml|l|g|gr|gram|kg)\b", cand)
        if m_ct1:
            qty = int(m_ct1.group(1))
            val = Decimal(m_ct1.group(2).replace(",", "."))
            u_raw = {"gr": "g", "gram": "g"}.get(m_ct1.group(3), m_ct1.group(3))
            vs, vu = _fmt_num_unit(val * qty, u_raw)
            return "carton", vs, vu
        m_ct2 = re.search(r"(\d+)\s*(?:hộp|gói|khay|lốc|hủ|hũ|túi)\s*/\s*thùng[^.\d]{0,12}(\d+(?:[.,]\d+)?)\s*(ml|l|g|gr|gram|kg)\b", cand)
        if m_ct2:
            qty = int(m_ct2.group(1))
            val = Decimal(m_ct2.group(2).replace(",", "."))
            u_raw = {"gr": "g", "gram": "g"}.get(m_ct2.group(3), m_ct2.group(3))
            vs, vu = _fmt_num_unit(val * qty, u_raw)
            return "carton", vs, vu
        m_ct3 = re.search(r"(\d+(?:[.,]\d+)?)\s*(ml|l|g|gr|gram|kg)\b[^.\d]{0,16}thùng\s*(\d+)\s*(?:hộp|gói|khay|lốc|hủ|hũ|túi)", cand)
        if m_ct3:
            val = Decimal(m_ct3.group(1).replace(",", "."))
            u_raw = {"gr": "g", "gram": "g"}.get(m_ct3.group(2), m_ct3.group(2))
            qty = int(m_ct3.group(3))
            vs, vu = _fmt_num_unit(val * qty, u_raw)
            return "carton", vs, vu

        # 3. Standard multi-pack e.g. "hộp 30 gói x 80ml", "10 lọ 70ml"
        m_mul1 = re.search(r"(\d+)\s*(?:gói|lọ|hũ|hủ|chai|hộp)\s*[*x×]?\s*(\d+(?:[.,]\d+)?)\s*(ml|l|g|gr|kg)\b", cand)
        if m_mul1:
            qty = int(m_mul1.group(1))
            val = Decimal(m_mul1.group(2).replace(",", "."))
            u_raw = {"gr": "g"}.get(m_mul1.group(3), m_mul1.group(3))
            vs, vu = _fmt_num_unit(val * qty, u_raw)
            return ("box" if "hộp" in cand else "pack"), vs, vu

        # Skip ranges like "9-10kg", "400gr/500gr/1000gr"
        if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|g|gr)?\s*[-–~/]\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\b", cand):
            continue

        # Only parse bare units from title/attr/qc_cand (not arbitrary prose in full sd!)
        if cand is sd:
            if qc_cand:
                cand = qc_cand
                if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|g|gr)?\s*[-–~/]\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\b", cand):
                    continue
            else:
                continue

        m_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\b", cand)
        if m_ml:
            u = "jar" if ("hủ" in cand or "hũ" in cand) else ("bottle" if ("lọ" in cand or "chai" in cand) else "pack")
            return u, m_ml.group(1).replace(",", "."), "ml"
        m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", cand)
        if m_kg:
            val = m_kg.group(1).replace(",", ".")
            try:
                d = Decimal(val)
                if Decimal("0.05") <= d <= Decimal("50"):
                    u = "carton" if "thùng" in cand else ("box" if "hộp" in cand else ("kg" if d == Decimal("1") else "pack"))
                    return u, val, "kg"
            except InvalidOperation:
                pass
        m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", cand)
        if m_g:
            val = m_g.group(1).replace(",", ".")
            try:
                d = Decimal(val)
                if Decimal("1") <= d <= Decimal("50000"):
                    u = "box" if "hộp" in cand else "pack"
                    return u, val, "g"
            except InvalidOperation:
                pass
        if cand is qc_cand and re.fullmatch(r"kg|1\s*kg", cand.strip()):
            return "kg", None, None

    if "thùng" in nm:
        return "carton", None, None
    if "hộp" in nm:
        return "box", None, None
    if "giỏ" in nm or "lốc" in nm or "combo" in nm:
        return "pack", None, None
    if "hủ" in nm or "hũ" in nm:
        return "jar", None, None
    if re.search(r"\bkg\b", qc_cand):
        return "kg", None, None
    return "pcs", None, None


class TfruitAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://tfruit.com.vn (HCM)."""

    source_platform = "tfruit"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("name"))
        short_desc = raw_record.get("short_description")
        desc = raw_record.get("description")
        cats = [_clean_text(c.get("name")) for c in (raw_record.get("categories") or []) if c.get("name")]
        raw_cat = cats[0] if cats else None
        url = str(raw_record.get("permalink") or f"https://tfruit.com.vn/?p={pid}")
        category_code, is_packaged = _classify_category(parent_name, cats, short_desc, desc)
        brand_status, brand = _extract_brand(parent_name, is_packaged=is_packaged, short_desc=short_desc, desc=desc)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        resolved_vars = raw_record.get("_resolved_variations")
        if resolved_vars:
            out: list[dict[str, Any]] = []
            for v in resolved_vars:
                vid = str(v["id"])
                attrs = v.get("attributes") or []
                suffix = " ".join(str(a.get("value") or "").strip() for a in attrs if a.get("value")).strip()
                vname = f"{parent_name} - {suffix}" if suffix else parent_name
                origin_country = _extract_origin(parent_name, cats, attrs, short_desc, desc)
                unit, nc_val, nc_unit = _parse_unit_and_content(vname, attrs, short_desc)
                out.append(
                    {
                        "supplier": TFRUIT_SUPPLIER,
                        "distributor": TFRUIT_SUPPLIER,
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
                            "platform": "tfruit_hcm",
                            "source_type": str(self.source_type),
                            "source_sku": f"TFR-{vid}",
                            "raw_category": raw_cat,
                            "url": str(v.get("permalink") or url),
                            "api_endpoint": "https://tfruit.com.vn/wp-json/wc/store/v1/products",
                            "price_includes_vat": None,
                            "raw_price": _parse_woo_price(v.get("prices")),
                            "fetched_at": fetched_iso,
                            "http_status": 200,
                        },
                    }
                )
            return out

        origin_country = _extract_origin(parent_name, cats, raw_record.get("attributes"), short_desc, desc)
        unit, nc_val, nc_unit = _parse_unit_and_content(parent_name, raw_record.get("attributes"), short_desc)
        return [
            {
                "supplier": TFRUIT_SUPPLIER,
                "distributor": TFRUIT_SUPPLIER,
                "category_code": category_code,
                "product_name": parent_name,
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
                    "platform": "tfruit_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"TFR-{pid}",
                    "raw_category": raw_cat,
                    "url": url,
                    "api_endpoint": "https://tfruit.com.vn/wp-json/wc/store/v1/products",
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
