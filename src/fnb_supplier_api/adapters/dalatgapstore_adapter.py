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

# Verified directly from https://dalatgapstore.com/lien-he and /cua-hang (MST 0312080949 NOT stored in phone!)
# VAT inclusion explicitly disclosed on https://dalatgapstore.com/dieu-khoan-dieu-kien (Section 8. Giá cả):
# "Giá cả sản phẩm được niêm yết tại DalatGAPStore.com là giá bán cuối cùng đã bao gồm thuế Giá trị gia tăng (VAT)."
# Specific VAT rate is NOT disclosed -> vat_rate=None, vat_status=None.
DALATGAPSTORE_SUPPLIER: dict[str, Any] = {
    "name": "Cửa Hàng Thực Phẩm Sạch Dalat G.A.P. (DalatGAP Store)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "403 Hai Bà Trưng, Phường Võ Thị Sáu, Quận 3, TP. Hồ Chí Minh",
    "phone": "+84799702876",
    "secondary_phones": ["+842838202720", "+842838355438"],
    "website_url": "https://dalatgapstore.com",
    "source_platform": "dalatgapstore",
    "source_supplier_id": "dalatgapstore-hcm",
}

_ORIGIN_TEXT_MAP: tuple[tuple[re.Pattern[str], tuple[str, str]], ...] = (
    (re.compile(r"\bnew\s*zealand\b", re.I), ("NZ", "New Zealand")),
    (re.compile(r"\b(?:na\s*uy|nauy)\b", re.I), ("NO", "Na Uy")),
    (re.compile(r"\bđức\b", re.I), ("DE", "Đức")),
    (re.compile(r"\bcanada\b", re.I), ("CA", "Canada")),
    (re.compile(r"\bmỹ\b|\busa?\b", re.I), ("US", "Mỹ")),
    (re.compile(r"\búc\b|\baustralia\b", re.I), ("AU", "Úc")),
    (re.compile(r"\bthụy\s*sĩ\b", re.I), ("CH", "Thụy Sĩ")),
    (re.compile(r"\bđà\s*lạt\b", re.I), ("VN", "Đà Lạt")),
    (re.compile(r"\bviệt\s*nam\b", re.I), ("VN", "Việt Nam")),
)

_EXPLICIT_ORIGIN_RE = re.compile(r"xuất\s*xứ\s*[:\-]\s*([^.,;\n|]{2,40})", re.I)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _classify_category(name: str, product_type: str | None, content_text: str = "") -> tuple[str, bool | None]:
    low = name.lower()
    pt = (product_type or "").lower()
    clow = content_text.lower()
    if "khoai sọ" in low or re.fullmatch(r"hạt sen(?:\s*-\s*.*)?", low):
        return "fresh_vegetable", False
    if "thịt heo" in pt:
        return "fresh_meat", False
    if "thịt gà" in pt:
        return "fresh_poultry", False
    if "cá biển" in pt:
        if "đông lạnh" in clow or "ngăn đông" in clow:
            return "frozen_seafood_bulk", False
        return "fresh_seafood", False
    if "trứng" in pt:
        return "fresh_egg", False
    if "nấm" in pt or re.search(r"\bnấm\s+", low):
        return "fresh_mushroom", False
    if "rau gia vị" in pt:
        return "fresh_herb", False
    if "trái cây" in pt:
        return "fresh_fruit", False
    if "dầu dinh dưỡng" in pt:
        return "cooking_oil", True
    if "giấm" in low:
        return "vinegar_cooking_wine", True
    if "nước sốt" in pt or "tương ớt" in low or "tương cà" in low or "nước tương" in low:
        return "sauce_condiment", True
    if "gia vị" in pt:
        return "spice_dry", True
    if "hạt" in pt and "đậu, hạt tươi" not in pt:
        return "dried_legume_nut", True
    if "ngũ cốc" in pt:
        return "rice_grain", True
    if "nui" in pt or "mì" in pt:
        return "noodle_pasta", True
    if "kẹo" in pt:
        return "other_packaged", True
    return "fresh_vegetable", False


def _parse_single_weight(text: str) -> tuple[str, str | None, str | None] | None:
    low = text.lower()
    if re.search(r"\d+\s*-\s*\d+\s*(?:g|gr|gram|kg|ml|l)\b", low) or re.search(r"(?:~|khoảng)\s*\d+", low):
        return "pcs", None, None
    m_multi = re.search(r"(\d+)\s*(?:gói|hộp|chai|lon)\s*[x×]\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|ml|l)\b", low)
    if m_multi:
        cnt = int(m_multi.group(1))
        qty = Decimal(m_multi.group(2).replace(",", "."))
        raw_u = m_multi.group(3)
        u = "g" if raw_u in ("gr", "gram", "g") else raw_u
        total = cnt * qty
        total_s = str(int(total)) if total == int(total) else str(total.normalize())
        return "pack", total_s, u
    if low.strip() == "kg":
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
    p = _parse_single_weight(base_name)
    if p is not None:
        return p
    return "pcs", None, None


class DalatGapStoreAdapter(BaseSourceAdapter):
    """Normalize Sapo /products.json records from https://dalatgapstore.com (HCM)."""

    source_platform = "dalatgapstore"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = True

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payloads_for_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        base_name = _clean_text(raw_record.get("name"))
        ptype = _clean_text(raw_record.get("product_type")) or None
        vendor = _clean_text(raw_record.get("vendor")) or None
        content_text = _clean_text(raw_record.get("content"))
        url_path = str(raw_record.get("url") or f"/{raw_record.get('alias') or pid}").strip()
        url = url_path if url_path.startswith("http") else f"https://dalatgapstore.com{url_path if url_path.startswith('/') else '/' + url_path}"

        variants = raw_record.get("variants") or []
        if not variants:
            return []

        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        out: list[dict[str, Any]] = []
        for v in variants:
            vid = str(v["id"])
            vtitle = _clean_text(v.get("title"))
            name = base_name if not vtitle or vtitle.lower() == "default title" else f"{base_name} - {vtitle}"
            category_code, is_packaged = _classify_category(name, ptype, content_text)
            unit, nc_val, nc_unit = _parse_unit_and_content(base_name, vtitle)
            if unit == "pack" and ("đóng chai" in content_text.lower() or "tương ớt heinz" in name.lower() or "tương cà chua heinz" in name.lower()):
                unit = "bottle"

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
            m_orig = _EXPLICIT_ORIGIN_RE.search(content_text)
            if m_orig:
                frag = m_orig.group(1)
                for pat, (iso, reg) in _ORIGIN_TEXT_MAP:
                    if pat.search(frag):
                        origin_iso, origin_region = iso, reg
                        break
            elif vendor and vendor.lower() == "nk na uy":
                origin_iso, origin_region = "NO", "Na Uy"
            elif vendor and vendor.lower() == "gà ta gò công":
                origin_iso, origin_region = "VN", "Gò Công"

            # Retailer/distributor vendors ("DalatGAP Store", "NK Na Uy", "Ân Nam", "Mekong") are NEVER promoted to brand (SP-01).
            # Only explicit manufacturer brands verified verbatim in product title, description, or packaging are kept.
            brand: str | None = None
            brand_status = "unbranded"
            if is_packaged is True:
                low_name = base_name.lower()
                low_content = content_text.lower()
                if vendor and vendor.lower() == "fau":
                    brand, brand_status = "Fau", "branded"
                elif re.search(r"\bricola\b", low_name):
                    brand, brand_status = "Ricola", "branded"
                elif re.search(r"\bheinz\b", low_name):
                    brand, brand_status = "Heinz", "branded"
                elif re.search(r"\bbarilla\b", low_name) or "thương hiệu barilla" in low_content:
                    brand, brand_status = "Barilla", "branded"
                elif "kikkoman" in low_content or "kikkoman" in low_name:
                    brand, brand_status = "Kikkoman", "branded"
                elif "latino bella" in low_content:
                    brand, brand_status = "Latino Bella", "branded"
                elif "cocovie" in low_content or "dầu dừa thượng hạng" in low_name:
                    brand, brand_status = "Cocovie", "branded"
                elif "quê tôi" in low_content:
                    brand, brand_status = "Quê Tôi", "branded"

            # Merchant SKUs in Sapo collide across distinct products (e.g. 07030000 on 5 seafoods).
            # Always key by unique Sapo variant ID so zero products overwrite each other.
            sku = f"DGS-{vid}"
            out.append(
                {
                    "supplier": DALATGAPSTORE_SUPPLIER,
                    "distributor": DALATGAPSTORE_SUPPLIER,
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
                        "platform": "dalatgapstore_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": sku,
                        "raw_category": ptype,
                        "url": url,
                        "api_endpoint": "https://dalatgapstore.com/products.json",
                        "price_includes_vat": True,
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
