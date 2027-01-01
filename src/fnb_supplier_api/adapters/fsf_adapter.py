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

# Verified directly from https://fsf.com.vn footer and /pages/he-thong-kho-hang.
# VAT inclusion not disclosed on /pages/chinh-sach-xuat-hoa-don -> price_includes_vat=None (SP-02).
FSF_SUPPLIER: dict[str, Any] = {
    "name": "CÔNG TY TNHH THỰC PHẨM AN TOÀN FS (Fresh & Safe)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "174/1 Điện Biên Phủ, Phường 17, Quận Bình Thạnh, TP. Hồ Chí Minh",
    "phone": "+84985555654",
    "secondary_phones": ["+84909980051", "+84332546121", "+84961595715"],
    "website_url": "https://fsf.com.vn",
    "source_platform": "fsf",
    "source_supplier_id": "fsf-hcm",
}

_ORIGIN_TEXT_MAP: tuple[tuple[re.Pattern[str], tuple[str, str]], ...] = (
    (re.compile(r"\bnew\s*zealand\b", re.I), ("NZ", "New Zealand")),
    (re.compile(r"\bhàn\s*quốc\b|\bkorea\b", re.I), ("KR", "Hàn Quốc")),
    (re.compile(r"\bnhật\s*bản\b|\bjapan\b", re.I), ("JP", "Nhật Bản")),
    (re.compile(r"\bnam\s*phi\b|\bsouth\s*africa\b", re.I), ("ZA", "Nam Phi")),
    (re.compile(r"\búc\b|\baustralia\b", re.I), ("AU", "Úc")),
    (re.compile(r"\bmỹ\b|\busa?\b", re.I), ("US", "Mỹ")),
    (re.compile(r"\bcanada\b", re.I), ("CA", "Canada")),
    (re.compile(r"\bthái\s*lan\b|\bthailand\b", re.I), ("TH", "Thái Lan")),
    (re.compile(r"\btrung\s*quốc\b|\bchina\b", re.I), ("CN", "Trung Quốc")),
    (re.compile(r"\bđài\s*loan\b|\btaiwan\b", re.I), ("TW", "Đài Loan")),
    (re.compile(r"\bviệt\s*nam\b|\bđà\s*lạt\b", re.I), ("VN", "Việt Nam")),
)

_EXPLICIT_ORIGIN_RE = re.compile(r"xuất\s*[xs]ứ\s*[:\-]?\s*([^\n\r*•.,;|<]{2,30})", re.I)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _classify_category(name: str, product_type: str | None) -> tuple[str, bool | None]:
    low = name.lower()
    pt = (product_type or "").lower()
    if "nước ép" in pt or re.search(r"\bnước\s*ép\b", low):
        return "beverage_rtd", True
    if re.search(r"\bđậu\s*(?:hũ|hủ|phụ)\b", low):
        if "ichiban" in low:
            return "other_packaged", True
        return "fresh_vegetable", False
    if "cải chua" in low or "ngó sen chua" in low:
        return "pickled_preserved", True
    if re.search(r"\btrứng\b", low):
        if "bắc thảo" in low or "vịt muối" in low:
            return "pickled_preserved", True
        return "fresh_egg", False
    if "xà lách" in low:
        return "fresh_vegetable", False
    if "nấm" in low and ("khô" in low or "sấy" in low):
        return "spice_dry", True
    if "2.4" in pt or re.search(r"\bnấm\s+", low):
        return "fresh_mushroom", False
    if "1.1" in pt or "1.2" in pt or "3.1" in pt or "4.1" in pt:
        return "fresh_fruit", False
    if "2.5" in pt:
        if any(k in low for k in ("tươi", "sả", "hành", "ngò", "tỏi", "gừng", "ớt", "riềng", "nghệ", "lá ", "rau ", "húng", "tía tô", "kinh giới", "diếp cá", "quế", "thì là")):
            return "fresh_herb", False
        return "spice_dry", True
    if "2.1" in pt or "2.2" in pt or "2.3" in pt:
        return "fresh_vegetable", False
    if re.search(r"\b(?:táo|cam|bưởi|chuối|xoài|nho|dâu|dưa\s*hấu|dưa\s*lưới|dưa\s*lê|lê|đào|mận|ổi|thanh\s*long|bơ|chanh|sầu\s*riêng|mít|chôm\s*chôm|nhãn|vải|kiwi|cherry|việt\s*quất|trái\s*cây|quýt|đu\s*đủ|cóc|bòn\s*bon|lựu|fruit|hộp\s*season|tropical\s*mix|fiber\s*mix|red\s*&\s*yellow\s*mix|vitamin\s*c\s*mix|sour\s*&\s*crunchy\s*mix)\b", low):
        return "fresh_fruit", False
    return "fresh_vegetable", False


def _is_approx_weight_range(text: str) -> bool:
    low = text.lower()
    if re.search(r"(?:~|khoảng)\s*\d+", low):
        return True
    for m in re.finditer(r"(\d+(?:[.,]\d+)?)\s*-\s*(\d+(?:[.,]\d+)?)\s*(?:g|gr|gram|kg|ml|l)\b", low):
        a = float(m.group(1).replace(",", "."))
        b = float(m.group(2).replace(",", "."))
        # Distinguish real weight ranges ("150-200g", "150 - 200g") from titles like "Hộp Season 3 - 500g" or "size 9.5 - 250g"
        if a >= 10 and b > a and b <= a * 3:
            return True
    return False


def _parse_single_weight(text: str) -> tuple[str, str | None, str | None] | None:
    low = text.lower()
    if _is_approx_weight_range(low):
        return "pcs", None, None
    m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", low)
    if m_kg:
        val_s = m_kg.group(1).replace(",", ".")
        unit = "kg" if Decimal(val_s) == Decimal("1") else "pack"
        return unit, val_s, "kg"
    m_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\b", low)
    if m_ml:
        return "bottle", m_ml.group(1).replace(",", "."), "ml"
    m_l = re.search(r"(\d+(?:[.,]\d+)?)\s*l(?:ít)?\b", low)
    if m_l:
        return "bottle", m_l.group(1).replace(",", "."), "l"
    m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", low)
    if m_g:
        unit = "bag" if "túi" in low else ("box" if "hộp" in low else "pack")
        return unit, m_g.group(1).replace(",", "."), "g"
    return None


def _parse_unit_and_content(base_name: str, vtitle: str = "") -> tuple[str, str | None, str | None]:
    vt = vtitle.strip()
    if vt and vt.lower() != "default title":
        p = _parse_single_weight(vt)
        if p is not None:
            return p
        # Only fall back to base_name if variant title lacks a count like "1 quả", "5 trái", "5 gói"
        if re.search(r"\b\d+\s*(?:quả|trứng|trái|gói|bó|cây|hộp)\b", vt.lower()):
            return "pcs", None, None
    p = _parse_single_weight(base_name)
    if p is not None:
        return p
    return "pcs", None, None


class FsfAdapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records from https://fsf.com.vn (HCM)."""

    source_platform = "fsf"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payloads_for_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        base_name = _clean_text(raw_record.get("title"))
        ptype = _clean_text(raw_record.get("product_type")) or None
        body_text = _clean_text(raw_record.get("body_html"))
        handle = str(raw_record.get("handle") or pid).strip()
        url = f"https://fsf.com.vn/products/{handle}"

        variants = raw_record.get("variants") or []
        if not variants:
            return []

        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        out: list[dict[str, Any]] = []
        for v in variants:
            vid = str(v["id"])
            vtitle = _clean_text(v.get("title"))
            if not vtitle or vtitle.lower() == "default title":
                name = base_name
            elif vtitle.lower().startswith(base_name.lower()):
                name = vtitle
            else:
                name = f"{base_name} - {vtitle}"
            category_code, is_packaged = _classify_category(name, ptype)
            unit, nc_val, nc_unit = _parse_unit_and_content(base_name, vtitle)

            raw_price: int | float | None = None
            pv = v.get("price")
            if pv is not None:
                try:
                    d = Decimal(str(pv))
                    if d > 0:
                        raw_price = int(d) if d == int(d) else float(d)
                except Exception:
                    raw_price = None

            origin_iso: str | None = None
            origin_region: str | None = None
            m_orig = _EXPLICIT_ORIGIN_RE.search(body_text)
            if m_orig:
                frag = m_orig.group(1).split("quy cách")[0].split("Quy cách")[0]
                best_pos = len(frag) + 1
                for pat, (iso, reg) in _ORIGIN_TEXT_MAP:
                    mm = pat.search(frag)
                    if mm and mm.start() < best_pos:
                        best_pos = mm.start()
                        origin_iso, origin_region = iso, reg

            # Vendor is strictly "FS Hồ Chí Minh" or "Khác" -> NEVER promoted to brand (SP-01).
            # Only explicit third-party manufacturer brand ("Ichiban") verbatim in title is assigned.
            brand: str | None = None
            brand_status = "unbranded"
            if is_packaged is True and "ichiban" in name.lower():
                brand = "Ichiban"
                brand_status = "branded"

            sku = f"FSF-{vid}"
            out.append(
                {
                    "supplier": FSF_SUPPLIER,
                    "distributor": FSF_SUPPLIER,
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
                    "origin_country": origin_iso,
                    "origin_region": origin_region,
                    "source": {
                        "platform": "fsf_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": sku,
                        "raw_category": ptype,
                        "url": url,
                        "api_endpoint": "https://fsf.com.vn/collections/all/products.json",
                        "price_includes_vat": None,
                        "raw_price": raw_price,
                        "fetched_at": fetched_iso,
                        "http_status": 200,
                    },
                }
            )
        return out

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        return self.to_raw_payloads_for_product(raw_record)[0]

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
