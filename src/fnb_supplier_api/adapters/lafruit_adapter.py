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

# Verified directly from https://lafruit.com.vn/lien-he and footer.
# 0 public VAT disclosure -> price_includes_vat=None (SP-02).
LAFRUIT_SUPPLIER: dict[str, Any] = {
    "name": "Là Fruit (lafruit.com.vn)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "127E Cô Giang, Phường 2, Quận Phú Nhuận, TP. Hồ Chí Minh",
    "phone": "+84329310711",
    "secondary_phones": [],
    "website_url": "https://lafruit.com.vn",
    "source_platform": "lafruit",
    "source_supplier_id": "lafruit-hcm",
}

_ORIGIN_TEXT_MAP: tuple[tuple[re.Pattern[str], tuple[str, str]], ...] = (
    (re.compile(r"\bnew\s*zealand\b", re.I), ("NZ", "New Zealand")),
    (re.compile(r"\bhàn\s*quốc\b|\bkorea\b", re.I), ("KR", "Hàn Quốc")),
    (re.compile(r"\bnhật\s*bản\b|\bjapan\b", re.I), ("JP", "Nhật Bản")),
    (re.compile(r"\bnam\s*phi\b|\bsouth\s*africa\b", re.I), ("ZA", "Nam Phi")),
    (re.compile(r"\búc\b|\baustralia\b", re.I), ("AU", "Úc")),
    (re.compile(r"\bmỹ\b|\busa?\b", re.I), ("US", "Mỹ")),
    (re.compile(r"\bcanada\b", re.I), ("CA", "Canada")),
    (re.compile(r"\bindonesia\b|\bindo\b", re.I), ("ID", "Indonesia")),
    (re.compile(r"\bthái\s*lan\b|\bthailand\b", re.I), ("TH", "Thái Lan")),
    (re.compile(r"\btrung\s*quốc\b|\bchina\b", re.I), ("CN", "Trung Quốc")),
    (re.compile(r"\bviệt\s*nam\b|\bđà\s*lạt\b", re.I), ("VN", "Việt Nam")),
)

_EXPLICIT_ORIGIN_RE = re.compile(r"(?:^|[•*\n\r|])\s*xuất\s*[xs]ứ\s*[:\-]\s*([^\n\r*•.,;|<]{2,25})", re.I)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _classify_category(name: str, product_type: str | None) -> tuple[str, bool | None]:
    low = name.lower()
    pt = (product_type or "").lower()
    if "nước ép" in pt or "sinh tố" in pt or re.search(r"\b(?:nước\s*ép|sinh\s*tố)\b", low):
        return "beverage_rtd", True
    if "socola" in low or "đồ khô" in pt or "sấy" in low or ("hạt" in low and "không hạt" not in low):
        return "other_packaged", True
    if "teabreak" in pt:
        return "other_packaged", True
    return "fresh_fruit", False


def _parse_single_weight(text: str) -> tuple[str, str | None, str | None] | None:
    low = text.lower().strip()
    if re.search(r"(?:~|khoảng)\s*\d+", low):
        return "pcs", None, None
    for m in re.finditer(r"(\d+(?:[.,]\d+)?)\s*-\s*(\d+(?:[.,]\d+)?)\s*(?:g|gr|gram|kg|ml|l)\b", low):
        a = float(m.group(1).replace(",", "."))
        b = float(m.group(2).replace(",", "."))
        u_kg = "kg" in m.group(0) or "l" in m.group(0)
        if ((u_kg and a >= 0.1) or (not u_kg and a >= 10)) and b > a and b <= a * 3:
            return "pcs", None, None
    if low.strip("() ") == "kg":
        return "kg", "1", "kg"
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
        if re.search(r"\b\d+\s*(?:quả|trứng|trái|gói|bó|cây|hộp)\b", vt.lower()):
            return "pcs", None, None
    p = _parse_single_weight(base_name)
    if p is not None:
        return p
    return "pcs", None, None


class LaFruitAdapter(BaseSourceAdapter):
    """Normalize Sapo /products.json records from https://lafruit.com.vn (HCM)."""

    source_platform = "lafruit"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payloads_for_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        base_name = _clean_text(raw_record.get("name"))
        ptype = _clean_text(raw_record.get("product_type")) or None
        content_text = _clean_text(raw_record.get("content"))
        url_path = str(raw_record.get("url") or f"/{raw_record.get('alias') or pid}").strip()
        url = url_path if url_path.startswith("http") else f"https://lafruit.com.vn{url_path if url_path.startswith('/') else '/' + url_path}"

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
                    if d > 10:
                        raw_price = int(d) if d == int(d) else float(d)
                except Exception:
                    raw_price = None

            origin_iso: str | None = None
            origin_region: str | None = None
            m_orig = _EXPLICIT_ORIGIN_RE.search(content_text)
            if m_orig:
                frag = m_orig.group(1)
                best_pos = len(frag) + 1
                for pat, (iso, reg) in _ORIGIN_TEXT_MAP:
                    mm = pat.search(frag)
                    if mm and mm.start() < best_pos:
                        best_pos = mm.start()
                        origin_iso, origin_region = iso, reg

            # Third-party brands verbatim (Dragonberry®) and house-made Là Fruit drinks/teabreak (verified on cups/content).
            # Generic dried foods ("đồ khô") stay unbranded -> BRAND_REQUIRED (SP-01).
            brand: str | None = None
            brand_status = "unbranded"
            if is_packaged is True:
                pt_low = (ptype or "").lower()
                if "dragonberry" in name.lower():
                    brand, brand_status = "Dragonberry", "branded"
                elif ("nước ép" in pt_low or "sinh tố" in pt_low or "teabreak" in pt_low) and "bánh mom" not in name.lower():
                    brand, brand_status = "Là Fruit", "branded"

            sku = f"LFR-{vid}"
            out.append(
                {
                    "supplier": LAFRUIT_SUPPLIER,
                    "distributor": LAFRUIT_SUPPLIER,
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
                        "platform": "lafruit_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": sku,
                        "raw_category": ptype,
                        "url": url,
                        "api_endpoint": "https://lafruit.com.vn/products.json",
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
