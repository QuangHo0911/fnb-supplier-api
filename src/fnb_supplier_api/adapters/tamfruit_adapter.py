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

# Verified live in browser on https://tamfruit.vn:
# - HỘ KINH DOANH TAM FRUIT (Mã số HKD: 034092004997, HQ Hà Nội: Số 61B Trương Định, Phường Tương Mai, TP. Hà Nội)
# - HCM Branch 1: 74/2A Tân Cảng, Phường Thạnh Mỹ Tây, TP.HCM (also branches in Thủ Đức, Q.11, Gò Vấp, Q.10)
# - Phone: +84982288333
# - /chinh-sach-thanh-toan/ (4. Chính sách VAT): "Giá trị VAT sẽ được cộng thêm vào tổng giá trị đơn hàng." -> False!
TAMFRUIT_SUPPLIER: dict[str, Any] = {
    "name": "Tam Fruit (HỘ KINH DOANH TAM FRUIT)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "74/2A Tân Cảng, Phường Thạnh Mỹ Tây, TP. Hồ Chí Minh",
    "phone": "+84982288333",
    "secondary_phones": [],
    "website_url": "https://tamfruit.vn",
    "source_platform": "tamfruit",
    "source_supplier_id": "tamfruit-hcm",
}

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\bviệt nam\b|\bvietnam\b|\bninh thuận\b|\bđà lạt\b|\bmộc châu\b", "VN"),
    (r"\bnew[\s-]*ze[a]?land\b|\bnzl?\b", "NZ"),
    (r"\bnam[\s-]*phi\b|\bsouth africa\b", "ZA"),
    (r"\bhàn[\s-]*quốc\b|\blê hàn\b|\bnho sữa hàn\b|\bkorean?\b", "KR"),
    (r"\bnhật[\s-]*bản\b|\bnhật\b|\bjapan\b", "JP"),
    (r"\btrung[\s-]*quốc\b|\bchina\b|\bnội địa trung\b", "CN"),
    (r"\bđài[\s-]*loan\b|\btaiwan\b", "TW"),
    (r"\búc\b|\baustralia\b", "AU"),
    (r"\bpháp\b|\bfrance\b", "FR"),
    (r"\bchile\b", "CL"),
    (r"\bperu\b", "PE"),
    (r"\bthái[\s-]*lan\b|\bthailand\b", "TH"),
    (r"\bmỹ\b|\busa\b|\bhoa kỳ\b", "US"),
)

_ATTR_LABEL: dict[str, str] = {
    "mini-0-5kg": "0.5kg",
    "nho-01kg": "1kg",
    "trung-02kg": "2kg",
    "lon-03kg": "3kg",
    "6-qua": "6 quả",
    "8-qua": "8 quả",
}


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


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


def _extract_origin(name: str, attrs: list[dict[str, Any]] | None = None, description: str | None = None) -> str | None:
    if attrs:
        for a in attrs:
            if (a.get("name") or "").strip().lower() in ("thương hiệu", "xuất xứ", "origin"):
                candidates: list[str] = []
                if a.get("value"):
                    candidates.append(str(a["value"]))
                for t in a.get("terms") or []:
                    if isinstance(t, dict):
                        candidates.extend([str(t.get("name") or ""), str(t.get("slug") or "")])
                for val in candidates:
                    found_a = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, val.lower())))
                    if len(found_a) == 1:
                        return found_a[0]
    low = re.sub(
        r"trung\s+thu|sinh\s+nhật|trung\s+bình|bình\s+trung|ngày\s+phụ\s+nữ\s+việt\s+nam|quốc\s+tế\s+phụ\s+nữ",
        " ",
        name.lower(),
    )
    found = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, low)))
    if len(found) == 1:
        return found[0]
    if description:
        dc = _clean_text(description).lower()
        dc = re.sub(r"trung\s+thu|sinh\s+nhật|trung\s+bình|tìm\s+hiểu\s+về\s+cherry\s+úc", " ", dc)
        # Only inspect explicit composition lines for single-origin gift boxes.
        if "thành phần hộp quà" in dc or "dâu tây mộc châu" in dc:
            found_d = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, dc)))
            if len(found_d) == 1:
                return found_d[0]
    return None


def _classify_category(name: str, description: str | None = None, raw_cat: str | None = None) -> tuple[str, bool]:
    low = name.lower()
    rc = (raw_cat or "").lower()
    if "hộp quà bánh trung thu" in low:
        return "bread_bakery", True
    if any(k in low for k in ("bánh trung thu", "rượu vang", "yến xào")) or "giỏ yến" in rc:
        return "other_packaged", True
    if description:
        dc = _clean_text(description).lower()
        # Check explicit fixed-contents lines for wine/tobacco/confectionery hampers.
        if any(k in dc for k in ("thuốc lá", "bao thuốc", "hộp bánh", "bánh kẹo", "rượu vang")) and any(
            m in low for m in ("dạm ngõ", "lễ chùa", "mâm lễ")
        ):
            return "other_packaged", True
    return "fresh_fruit", False


def _parse_unit_and_content(name: str, attrs: list[dict[str, Any]] | None = None, description: str | None = None) -> tuple[str, str | None, str | None]:
    nm = _clean_text(name).lower()
    if attrs:
        for a in attrs:
            val = str(a.get("value") or "").lower()
            m_akg = re.search(r"0?(\d+)(?:-(\d+))?kg", val)
            if m_akg:
                if m_akg.group(2):
                    return "pack", f"{int(m_akg.group(1))}.{m_akg.group(2)}", "kg"
                n = int(m_akg.group(1))
                return ("kg" if n == 1 else "pack"), str(n), "kg"
            if re.search(r"\d+-qua", val):
                return ("box" if ("hộp" in nm or "hôp" in nm) else "pcs"), None, None
            for t in a.get("terms") or []:
                if isinstance(t, dict):
                    tv = str(t.get("name") or "").lower()
                    mg = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gram|gr|g)\b", tv)
                    if mg:
                        u = "box" if "hộp" in (a.get("name") or "").lower() or "hộp" in nm else "pack"
                        return u, mg.group(1).replace(",", "."), "g"
    m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", nm)
    if m_kg:
        val = m_kg.group(1).replace(",", ".")
        try:
            d = Decimal(val)
            if Decimal("0.05") <= d <= Decimal("50"):
                if "hộp" in nm or "hôp" in nm:
                    return "box", val, "kg"
                return ("kg" if d == Decimal("1") else "pack"), val, "kg"
        except InvalidOperation:
            pass
    m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", nm)
    if m_g:
        val = m_g.group(1).replace(",", ".")
        return ("box" if ("hộp" in nm or "hôp" in nm) else "pack"), val, "g"
    if description and "hộp quà cherry" in nm:
        mc = re.search(r"hộp\s+quà\s+cherry\s+(\d+(?:[.,]\d+)?)\s*kg\b", _clean_text(description).lower())
        if mc:
            return "box", mc.group(1).replace(",", "."), "kg"
    if "hộp" in nm or "hôp" in nm:
        return "box", None, None
    if "khay" in nm:
        return "tray", None, None
    if any(k in nm for k in ("giỏ", "mâm ", "tráp", "tháp")):
        return "pack", None, None
    return "pcs", None, None


class TamFruitAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://tamfruit.vn (HCM branch)."""

    source_platform = "tamfruit"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("name"))
        desc = raw_record.get("description")
        cats = [_clean_text(c.get("name")) for c in (raw_record.get("categories") or []) if c.get("name")]
        raw_cat = cats[0] if cats else None
        url = str(raw_record.get("permalink") or f"https://tamfruit.vn/?p={pid}")
        category_code, is_packaged = _classify_category(parent_name, desc, raw_cat)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        resolved_vars = raw_record.get("_resolved_variations")
        if resolved_vars:
            out: list[dict[str, Any]] = []
            for v in resolved_vars:
                vid = str(v["id"])
                attrs = v.get("attributes") or []
                labels = [_ATTR_LABEL.get(str(a.get("value") or "").lower(), str(a.get("value") or "")) for a in attrs if (a.get("name") or "").lower() not in ("thương hiệu",)]
                suffix = " ".join(x for x in labels if x).strip()
                vname = f"{parent_name} - {suffix}" if suffix else parent_name
                origin_country = _extract_origin(parent_name, attrs, desc)
                unit, nc_val, nc_unit = _parse_unit_and_content(vname, attrs, desc)
                out.append(
                    {
                        "supplier": TAMFRUIT_SUPPLIER,
                        "distributor": TAMFRUIT_SUPPLIER,
                        "category_code": category_code,
                        "product_name": vname,
                        "is_packaged": is_packaged,
                        "brand_status": "unbranded",
                        "brand": None,
                        "unit": unit,
                        "net_content_value": nc_val,
                        "net_content_unit": nc_unit,
                        "vat_status": None,
                        "vat_rate": None,
                        "origin_country": origin_country,
                        "origin_region": None,
                        "source": {
                            "platform": "tamfruit_hcm",
                            "source_type": str(self.source_type),
                            "source_sku": f"TF-{vid}",
                            "raw_category": raw_cat,
                            "url": str(v.get("permalink") or url),
                            "api_endpoint": "https://tamfruit.vn/wp-json/wc/store/v1/products",
                            "price_includes_vat": False,
                            "raw_price": _parse_woo_price(v.get("prices")),
                            "fetched_at": fetched_iso,
                            "http_status": 200,
                        },
                    }
                )
            return out

        origin_country = _extract_origin(parent_name, raw_record.get("attributes"), desc)
        unit, nc_val, nc_unit = _parse_unit_and_content(parent_name, raw_record.get("attributes"), desc)
        return [
            {
                "supplier": TAMFRUIT_SUPPLIER,
                "distributor": TAMFRUIT_SUPPLIER,
                "category_code": category_code,
                "product_name": parent_name,
                "is_packaged": is_packaged,
                "brand_status": "unbranded",
                "brand": None,
                "unit": unit,
                "net_content_value": nc_val,
                "net_content_unit": nc_unit,
                "vat_status": None,
                "vat_rate": None,
                "origin_country": origin_country,
                "origin_region": None,
                "source": {
                    "platform": "tamfruit_hcm",
                    "source_type": str(self.source_type),
                    "source_sku": f"TF-{pid}",
                    "raw_category": raw_cat,
                    "url": url,
                    "api_endpoint": "https://tamfruit.vn/wp-json/wc/store/v1/products",
                    "price_includes_vat": False,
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
