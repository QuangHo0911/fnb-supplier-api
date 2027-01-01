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

# Verified on https://veemart.vn/lien-he and /cart:
# - CÔNG TY TNHH NPFOOD VIỆT NAM (brand: Veemart)
# - GCNĐKKD: 0312291509 (23/05/2013)
# - Address: 7A Ngô Tri Hòa, Ấp 4, Xã Tân An Hội, TP. Hồ Chí Minh, Việt Nam
# - Phone: +84931062070
# - Cart supports company invoice ("Xuất hóa đơn công ty") without stating whether listed prices include VAT -> None (SP-02).
VEEMART_SUPPLIER: dict[str, Any] = {
    "name": "Veemart (CÔNG TY TNHH NPFOOD VIỆT NAM)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "7A Ngô Tri Hòa, Ấp 4, Xã Tân An Hội, TP. Hồ Chí Minh",
    "phone": "+84931062070",
    "secondary_phones": ["+84369120619"],
    "website_url": "https://veemart.vn",
    "source_platform": "veemart",
    "source_supplier_id": "veemart-hcm",
}

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\bviệt nam\b|\bvietnam\b|\bcái mơn\b|\bhà giang\b|\bninh thuận\b|\bbến tre\b|\bri6\b", "VN"),
    (r"\bnew\s*ze[a]?land\b|\bnzl?\b", "NZ"),
    (r"\bnam phi\b|\bsouth africa\b", "ZA"),
    (r"\blê hàn\b|\bhàn quốc\b|\bkorean?\b", "KR"),
    (r"\btứ xuyên\b|\btrung quốc\b|\bchina\b", "CN"),
    (r"\bnhật bản\b|\bjapan\b", "JP"),
    (r"\búc\b|\baustralia\b", "AU"),
    (r"\bmỹ\b|\busa\b|\bhoa kỳ\b", "US"),
    (r"\bthái lan\b|\bthailand\b", "TH"),
    (r"\bmalaysia\b", "MY"),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_veemart_non_fnb(name: str, raw_cat: str | None) -> bool:
    low = name.lower()
    return "túi giấy" in low


def _extract_origin(name: str, content: str | None, *, is_packaged: bool) -> str | None:
    low = name.lower()
    found = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, low)))
    if len(found) == 1:
        return found[0]
    if is_packaged:
        return None
    clean_c = _clean_text(content)
    m = re.search(r"xuất\s*xứ\s*[:\-]\s*([^\n\r.,;|]{2,35})", clean_c, re.I)
    if m:
        f2 = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, m.group(1).lower())))
        if len(f2) == 1:
            return f2[0]
    if re.search(r"\bcái mơn\b|\bviệt nam\b", clean_c, re.I):
        # Only tag VN when title doesn't suggest foreign cultivar/origin.
        if not any(k in low for k in ("musang king", "cherry", "fuji", "aladin", "mẫu đơn", "ruby")):
            return "VN"
    return None


def _classify_category(name: str, vendor: str) -> tuple[str, bool]:
    low = name.lower()
    v_low = vendor.strip().lower()
    if v_low == "npfood" or "mr lee" in low or "kimchi" in low or "tàu hũ" in low:
        return "other_packaged", True
    return "fresh_fruit", False


def _extract_brand(name: str, vendor: str, *, is_packaged: bool) -> tuple[str, str | None]:
    if not is_packaged:
        return "unbranded", None
    if "mr lee" in name.lower():
        return "branded", "Mr Lee"
    v_clean = vendor.strip()
    if v_clean and v_clean.lower() not in ("việt nam", "viet nam"):
        return "branded", v_clean
    return "unbranded", None


def _parse_unit_and_content(name: str, variant_unit: str | None, content: str | None, *, is_packaged: bool) -> tuple[str, str | None, str | None]:
    nm = _clean_text(name).lower()
    vu = _clean_text(variant_unit).lower()
    c_clean = _clean_text(content).lower()

    # Combo multiplier e.g. "(500g*2)"
    m_mul = re.search(r"(\d+(?:[.,]\d+)?)\s*(g|gr|kg)\s*[*x×]\s*(\d+)\b", nm)
    if m_mul:
        val = Decimal(m_mul.group(1).replace(",", "."))
        unit_raw = "g" if m_mul.group(2) in ("g", "gr") else "kg"
        qty = int(m_mul.group(3))
        total = val * qty
        if unit_raw == "g" and total >= 1000 and total % 1000 == 0:
            return "pack", str(int(total // 1000)), "kg"
        return "pack", (str(int(total)) if total == int(total) else str(total)), unit_raw

    m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", nm)
    if m_kg:
        val = m_kg.group(1).replace(",", ".")
        u = "box" if "hộp" in nm else "pack"
        return u, val, "kg"

    m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", nm)
    if m_g:
        val = m_g.group(1).replace(",", ".")
        u = "box" if "hộp" in nm else "pack"
        return u, val, "g"

    if "theo kg" in nm or "bán nguyên trái theo kg" in c_clean or "bán theo kg" in c_clean:
        return "kg", None, None

    if "hộp" in nm:
        return "box", None, None
    if "giỏ" in nm:
        return "pack", None, None
    if vu in ("kg", "kilogram"):
        return "kg", None, None
    if vu in ("hộp", "hop", "box"):
        return "box", None, None
    if vu in ("túi", "gói", "bịch", "pack"):
        return "pack", None, None
    return ("pack" if is_packaged else "pcs"), None, None


class VeemartAdapter(BaseSourceAdapter):
    """Normalize Sapo /products.json records from https://veemart.vn (HCM)."""

    source_platform = "veemart"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("name") or raw_record.get("title"))
        ptype = _clean_text(raw_record.get("product_type"))
        vendor_raw = _clean_text(raw_record.get("vendor"))
        content = raw_record.get("content") or raw_record.get("body_html")
        alias = str(raw_record.get("alias") or "").strip("/")
        url = f"https://veemart.vn/{alias}" if alias else f"https://veemart.vn/?p={pid}"

        category_code, is_packaged = _classify_category(parent_name, vendor_raw)
        brand_status, brand = _extract_brand(parent_name, vendor_raw, is_packaged=is_packaged)
        origin_country = _extract_origin(parent_name, content, is_packaged=is_packaged)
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
            unit, nc_val, nc_unit = _parse_unit_and_content(vname, v.get("unit"), content, is_packaged=is_packaged)
            out.append(
                {
                    "supplier": VEEMART_SUPPLIER,
                    "distributor": VEEMART_SUPPLIER,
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
                        "platform": "veemart_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"VM-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://veemart.vn/products.json",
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
