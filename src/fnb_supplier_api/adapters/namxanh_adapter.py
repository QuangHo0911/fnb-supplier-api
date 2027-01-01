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

# Verified directly from https://namxanh.vn/lien-he/ (MST 0317078076 NOT stored in phone!)
# VAT inclusion explicitly disclosed on 62/65 product price_html ("(đã gồm VAT)") and /hinh-thuc-thanh-toan/ Section 3.
# Exact per-SKU VAT rate (5% vs 8%) is left None per SP-02 so dried/powder/floss items aren't guessed.
NAMXANH_SUPPLIER: dict[str, Any] = {
    "name": "Công ty TNHH Agrikigai (Nấm Xanh)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "50/164 - 50/166 Vườn Lài, Phường An Phú Đông, TP. Hồ Chí Minh",
    "phone": "+84868819484",
    "secondary_phones": ["+84777488992"],
    "website_url": "https://namxanh.vn",
    "source_platform": "namxanh",
    "source_supplier_id": "namxanh-hcm",
}

_ORIGIN_TEXT_MAP: tuple[tuple[re.Pattern[str], tuple[str, str]], ...] = (
    (re.compile(r"\bhàn\s*quốc\b|\bkorea\b", re.I), ("KR", "Hàn Quốc")),
    (re.compile(r"\bnhật\s*bản\b|\bjapan\b", re.I), ("JP", "Nhật Bản")),
    (re.compile(r"\btrung\s*quốc\b|\bchina\b", re.I), ("CN", "Trung Quốc")),
    (re.compile(r"\bviệt\s*nam\b|\bđà\s*lạt\b", re.I), ("VN", "Việt Nam")),
)

_EXPLICIT_ORIGIN_RE = re.compile(r"(?:^|[•*\n\r|])\s*xuất\s*[xs]ứ\s*[:\-]\s*([^\n\r*•.,;|<]{2,25})", re.I)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_namxanh_non_fnb(name: str, raw_category: str | None) -> bool:
    low = name.lower()
    rc = (raw_category or "").lower()
    if "phôi nấm" in rc or "phôi nấm" in low:
        return True
    if any(k in low for k in ("gấu bông", "túi tote", "móc khóa", "bao lì xì", "túi kraft")):
        return True
    return False


def _classify_category(name: str, cats: list[str]) -> tuple[str, bool | None]:
    low = name.lower()
    cl = " ".join(cats).lower()
    if "nấm khô" in cl:
        return "dried_legume_nut", True
    if "nấm dược liệu" in cl or "bột nấm" in cl or "chà bông" in cl:
        return "other_packaged", True
    if any(k in low for k in ("khô", "sấy")):
        return "dried_legume_nut", True
    if any(k in low for k in ("bột ", "chà bông", "bào tử")):
        return "other_packaged", True
    return "fresh_mushroom", False


def _parse_unit_and_content(text: str) -> tuple[str, str | None, str | None]:
    low = text.lower().strip()
    m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", low)
    if m_kg:
        val_s = m_kg.group(1).replace(",", ".")
        unit = "kg" if Decimal(val_s) == Decimal("1") else "pack"
        return unit, val_s, "kg"
    m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", low)
    if m_g:
        unit = "jar" if "hũ" in low else ("bag" if "túi" in low else ("box" if "hộp" in low else "pack"))
        return unit, m_g.group(1).replace(",", "."), "g"
    return "pcs", None, None


def _extract_attr_brand(raw_record: dict[str, Any]) -> str | None:
    for attr in raw_record.get("attributes") or []:
        if str(attr.get("name") or "").strip().lower() == "thương hiệu":
            terms = attr.get("terms") or []
            if terms:
                bname = _clean_text(terms[0].get("name"))
                if bname:
                    return bname
    return None


class NamXanhAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records (including variations) from https://namxanh.vn (HCM)."""

    source_platform = "namxanh"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = True

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payloads_for_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        base_name = _clean_text(raw_record.get("name"))
        cats = [_clean_text(c.get("name")) for c in (raw_record.get("categories") or []) if c.get("name")]
        raw_cat = " > ".join(cats) if cats else None
        url = str(raw_record.get("permalink") or f"https://namxanh.vn/?p={pid}").strip()
        desc_text = _clean_text(str(raw_record.get("short_description") or "") + " " + str(raw_record.get("description") or ""))
        category_code, is_packaged = _classify_category(base_name, cats)

        origin_iso: str | None = None
        origin_region: str | None = None
        m_orig = _EXPLICIT_ORIGIN_RE.search(desc_text)
        if m_orig:
            frag = m_orig.group(1)
            best_pos = len(frag) + 1
            for pat, (iso, reg) in _ORIGIN_TEXT_MAP:
                mm = pat.search(frag)
                if mm and mm.start() < best_pos:
                    best_pos = mm.start()
                    origin_iso, origin_region = iso, reg

        attr_brand = _extract_attr_brand(raw_record)
        brand: str | None = None
        brand_status = "unbranded"
        if is_packaged is True and attr_brand:
            brand = attr_brand
            brand_status = "branded"

        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        vdetails = raw_record.get("_variations_detail") or []
        targets = vdetails if vdetails else [raw_record]
        out: list[dict[str, Any]] = []
        for t in targets:
            is_var = t is not raw_record
            tid = str(t["id"])
            vlabel = _clean_text(re.sub(r"Quy\s*cách\s*:\s*", "", str(t.get("variation") or ""), flags=re.I)) if is_var else ""
            vlabel = re.sub(r",\s*Tình\s*trạng\s*:\s*", " - ", vlabel, flags=re.I).strip(" ,-")
            name = f"{base_name} - {vlabel}" if vlabel else base_name
            unit, nc_val, nc_unit = _parse_unit_and_content(vlabel if vlabel else base_name)

            prices = t.get("prices") or {}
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

            phtml = str(t.get("price_html") or raw_record.get("price_html") or "").lower()
            incl_vat: bool | None = True if ("đã gồm vat" in phtml or "đã bao gồm vat" in phtml) else (True if raw_price is not None else None)
            sku = f"NMX-{pid}-{tid}" if is_var else f"NMX-{pid}"
            out.append(
                {
                    "supplier": NAMXANH_SUPPLIER,
                    "distributor": NAMXANH_SUPPLIER,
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
                        "platform": "namxanh_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": sku,
                        "raw_category": raw_cat,
                        "url": url,
                        "api_endpoint": "https://namxanh.vn/wp-json/wc/store/v1/products",
                        "price_includes_vat": incl_vat,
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
