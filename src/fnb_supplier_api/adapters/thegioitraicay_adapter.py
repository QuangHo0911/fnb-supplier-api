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

# Verified live in browser on https://thegioitraicay.net/pages/lien-he, /pages/about-us,
# and /pages/khach-hang-doanh-nghiep:
# - Hộ kinh doanh Võ Trần Cương, MST 8125704849, ĐKKD 41A8037733 (13/04/2015)
# - 338 Hai Bà Trưng, P. Tân Định, Q.1, TP.HCM, 0909131418 / 0798531637
# - Site-wide policy (/pages/khach-hang-doanh-nghiep): "Tất cả các sản phẩm bán ra tại
#   Thế Giới Trái Cây đều đã bao gồm VAT cho khách." (VAT trực tiếp, rate not fixed -> vat_rate=None)
# - Cart (/cart) adds no VAT on top. Default price_includes_vat=True; override to False
#   when body_html explicitly says "chưa bao gồm ... VAT" (e.g. TGTC-1064430899..901).
THEGIOITRAICAY_SUPPLIER: dict[str, Any] = {
    "name": "Thế Giới Trái Cây (HKD Võ Trần Cương)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "338 Hai Bà Trưng, Phường Tân Định, Quận 1, TP. Hồ Chí Minh",
    "phone": "+84909131418",
    "secondary_phones": ["+84798531637"],
    "website_url": "https://thegioitraicay.net",
    "source_platform": "thegioitraicay",
    "source_supplier_id": "thegioitraicay-hcm",
}

_VN_PROVINCES_RE = (
    r"\bviệt nam\b|\bvietnam\b|\bbến tre\b|\bhưng yên\b|\bđà lạt\b|\blâm đồng\b|"
    r"\btiền giang\b|\bđồng nai\b|\bcẩm mỹ\b|\bsóc trăng\b|\blong an\b|\bninh thuận\b|"
    r"\bcao lãnh\b|\bvũng tàu\b|\bbà rịa\b|\bmộc châu\b|\bđăk\s*lăk\b|\bđắk\s*lắk\b|"
    r"\btân triều\b|\bbảo lộc\b|\bnghệ an\b|\bphan thiết\b|\bkhánh hòa\b"
)

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (_VN_PROVINCES_RE, "VN"),
    (r"\bnew\s*zealand\b|\bnewzealand\b", "NZ"),
    (r"\búc\b|\baustralia\b", "AU"),
    (r"\bhàn quốc\b|\bkorea\b|\bk[\-\s]?grape\b", "KR"),
    (r"\bnhật bản\b|\bnhật\b|\bjapan\b", "JP"),
    (r"\btrung quốc\b|\bnội\s*đ[iị]a\s*trung\b|\bchina\b|\blệ giang\b|\bvân nam\b", "CN"),
    (r"\bthái lan\b|\bthailand\b", "TH"),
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
    (r"\bindonesia\b|\bindo\b", "ID"),
    (r"\bmalaysia\b|\bmusang king\b", "MY"),
    (r"(?<!cẩm\s)(?<!xã\s)\bmỹ\b|\busa\b|\bhoa kỳ\b", "US"),
)

_BRAND_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bviệt phan\b", "Việt Phan"),
    (r"\bmelagrana\b", "Melagrana"),
    (r"\bthe excellent\b", "The Excellent"),
    (r"\bsala\b", "Sala"),
    (r"\bsanwan\b", "Sanwan"),
    (r"\bnouri\b", "Nouri"),
)

_VAT_INC_RE = re.compile(r"(?:đã|bao)\s*gồm\s*(?:giỏ\s*và\s*)?(?:thuế\s*)?vat|giá\s*trên\s*đã\s*vat", re.I)
_VAT_EXC_RE = re.compile(r"chưa\s*(?:bao\s*)?gồm\s*[^.]{0,25}\bvat\b", re.I)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _detect_vat_included(body_html: str | None) -> bool:
    txt = _clean_text(body_html)
    if txt and _VAT_EXC_RE.search(txt) and not _VAT_INC_RE.search(txt):
        return False
    return True


def _match_single_origin(text: str) -> str | None:
    frag = re.sub(r"giống\s+(?:nhật(?:\s+bản)?|mỹ|úc|hàn(?:\s+quốc)?|đài\s*loan|trung\s*quốc|thái(?:\s+lan)?)", " ", text.lower())
    frag = re.sub(r"ngày\s+(?:phụ\s+nữ|nhà\s+giáo|quốc\s+khánh)\s+việt\s+nam|\bhắc mỹ nhân\b", " ", frag)
    found = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, frag)))
    return found[0] if len(found) == 1 else None


def _extract_origin(name: str, vendor: str | None, ptype: str) -> str | None:
    low = name.lower()
    pt = ptype.lower()
    if pt == "trái cây việt nam":
        return "VN"
    if any(k in low for k in ("giỏ quà bánh kẹo", "mâm ", "combo ", "hộp mica")) or any(k in pt for k in ("mâm cúng", "combo")):
        return None
    if any(k in low for k in ("giỏ ", "hộp quà", "set quà")) or "giỏ quà" in pt:
        # Allow single-origin gift boxes/sets only if title names exactly 1 country and not mixed fruit keywords
        if any(k in low for k in ("tổng hợp", "mix", "đa dạng", "bánh kẹo", "kính viếng", "sinh nhật", "bác sỹ", "chúc mừng")):
            return None
        return _match_single_origin(name)
    hit = _match_single_origin(name)
    if hit:
        return hit
    v = _clean_text(vendor)
    if v and v.lower() not in ("khác", "thế giới trái cây"):
        return _match_single_origin(v)
    return None


def _classify_category(name: str, ptype: str) -> tuple[str, bool | None]:
    low = name.lower()
    pt = ptype.lower()
    if any(k in low for k in ("nước ép", "sữa óc chó", "yến sào")):
        return "beverage_rtd", True
    if any(k in low for k in ("chà là sấy", "vải sấy khô", "nho khô", "hồng treo gió", "hồng dẻo", "me ngào đường", "giỏ quà bánh kẹo", "hộp mica")):
        return "other_packaged", True
    if pt == "kem và bánh nhập khẩu" or any(k in low for k in ("kem viên", "kem túi", "kem trân châu", "kem matcha", "kem sữa tươi", "tàu hủ singapore")):
        return "other_packaged", True
    return "fresh_fruit", False


def _extract_brand(name: str, body_html: str | None, is_packaged: bool | None) -> tuple[str, str | None]:
    if not is_packaged:
        return "unbranded", None
    hay = f"{name} {_clean_text(body_html)}".lower()
    for pat, canonical in _BRAND_PATTERNS:
        if re.search(pat, hay, re.I):
            return "branded", canonical
    return "unbranded", None


def _parse_unit_and_content(name: str, variant_title: str) -> tuple[str, str | None, str | None]:
    vt = _clean_text(variant_title).lower()
    nm = _clean_text(name).lower()
    has_vt = bool(vt and vt != "default title")

    # Strip per-fruit size specs like "size từ 500gr/quả" before matching net content
    vt_clean = re.sub(r"size\s+(?:từ\s+)?\d+(?:[.,]\d+)?\s*(?:kg|gr|gram|g)\s*/\s*(?:quả|trái|chùm)", " ", vt)
    if has_vt and re.fullmatch(r"(?:chùm|nải)", vt_clean.strip()):
        return "pcs", None, None

    # Multi-item combo weight sum (e.g. "Combo 1kg ... 900gr" -> 1.9 kg; "Combo 1kg ... 1kg" -> 2 kg)
    if "combo" in nm:
        weights_g = Decimal(0)
        hits = list(re.finditer(r"(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g)\b", nm))
        if len(hits) >= 2:
            for m in hits:
                val = Decimal(m.group(1).replace(",", "."))
                weights_g += val * Decimal(1000) if m.group(2) == "kg" else val
            kg_val = (weights_g / Decimal(1000)).normalize()
            sval = format(kg_val, "f").rstrip("0").rstrip(".") if "." in format(kg_val, "f") else format(kg_val, "f")
            return "pack", sval, "kg"

    cands = ([vt_clean] if has_vt else []) + [nm]
    for cand in cands:
        if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\s*[-–~]\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\b", cand):
            continue
        if re.search(r"(?:^|[\s\-–(])kg\s*(?:\)|$)", cand) and not re.search(r"\d+\s*(?:kg|g|gr|ml|l)\b", cand):
            if "bịch" in cand or "túi" in cand:
                return "pack", "1", "kg"
            return "kg", "1", "kg"
        m_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\b", cand)
        if m_ml:
            vol = m_ml.group(1).replace(",", ".")
            unit = "bottle" if ("lọ" in cand or "chai" in cand) else ("pack" if "túi" in cand else "pcs")
            return unit, vol, "ml"
        m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", cand)
        if m_kg:
            try:
                d = Decimal(m_kg.group(1).replace(",", "."))
                if Decimal("0.05") <= d <= Decimal("50"):
                    val = m_kg.group(1).replace(",", ".")
                    if "giỏ" in cand:
                        return "pcs", val, "kg"
                    if "hộp" in cand:
                        return "box", val, "kg"
                    if "túi" in cand or "bịch" in cand:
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
                    return ("box" if "hộp" in cand else "pack"), val, "g"
            except Exception:
                pass

    if has_vt and "giỏ" in vt:
        return "pcs", None, None
    src = f"{vt} | {nm}" if has_vt else nm
    if "giỏ" in src and not ("hộp" in vt):
        return "pcs", None, None
    if "túi" in src or "bịch" in src or "lốc" in src:
        return "pack", None, None
    if "hộp" in src:
        return "box", None, None
    return "pcs", None, None


class TheGioiTraiCayAdapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records from https://thegioitraicay.net (HCM)."""

    source_platform = "thegioitraicay"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = True

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("title") or raw_record.get("name"))
        ptype = _clean_text(raw_record.get("product_type"))
        vendor = raw_record.get("vendor")
        body_html = raw_record.get("body_html")
        handle = str(raw_record.get("handle") or "").strip("/")
        url = f"https://thegioitraicay.net/products/{handle}" if handle else f"https://thegioitraicay.net/?p={pid}"

        price_includes_vat = _detect_vat_included(body_html)
        category_code, is_packaged = _classify_category(parent_name, ptype)
        brand_status, brand = _extract_brand(parent_name, body_html, is_packaged)
        origin_country = _extract_origin(parent_name, vendor, ptype)
        if not origin_country and ptype.lower() == "trái cây thái lan" and "giỏ" not in parent_name.lower():
            origin_country = "TH"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        variants = raw_record.get("variants") or [{"id": pid, "title": "Default Title", "price": "0"}]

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
            unit, nc_val, nc_unit = _parse_unit_and_content(parent_name, vt)
            out.append(
                {
                    "supplier": THEGIOITRAICAY_SUPPLIER,
                    "distributor": THEGIOITRAICAY_SUPPLIER,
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
                        "platform": "thegioitraicay_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"TGTC-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://thegioitraicay.net/collections/all/products.json",
                        "price_includes_vat": price_includes_vat,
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
