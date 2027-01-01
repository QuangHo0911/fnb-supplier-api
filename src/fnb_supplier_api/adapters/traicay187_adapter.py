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

# Verified directly from https://traicay187.com/pages/lien-he and /pages/he-thong-cua-hang
# (5 HCM branches; primary hotline 0333 187 187 + 4 branch lines).
# 0 public VAT disclosure on checked pages, /cart, or /checkout -> price_includes_vat=None (SP-02).
TRAICAY187_SUPPLIER: dict[str, Any] = {
    "name": "Trái Cây 187 (traicay187.com)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "682 Ba Tháng Hai, Phường Diên Hồng, Quận 10, TP. Hồ Chí Minh",
    "phone": "+84333187187",
    "secondary_phones": ["+84908622600", "+84938122866", "+84889262686", "+84797269886"],
    "website_url": "https://traicay187.com",
    "source_platform": "traicay187",
    "source_supplier_id": "traicay187-hcm",
}

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\bviệt nam\b|\bvietnam\b", "VN"),
    (r"\bnew\s*zealand\b", "NZ"),
    (r"\búc\b|\baustralia\b", "AU"),
    (r"\bhàn quốc\b|\bkorea\b", "KR"),
    (r"\bnhật bản\b|\bnhật\b|\bjapan\b", "JP"),
    (r"\btrung quốc\b|\bchina\b", "CN"),
    (r"\bthái lan\b|\bthailand\b|\btắc thái\b", "TH"),
    (r"\bnam phi\b|\bsouth africa\b", "ZA"),
    (r"\bchile\b", "CL"),
    (r"\bpháp\b|\bfrance\b", "FR"),
    (r"\bý\b|\bitaly\b", "IT"),
    (r"\bđài loan\b|\btaiwan\b", "TW"),
    (r"\bcanada\b", "CA"),
    (r"\btunisia\b", "TN"),
    (r"(?<!cẩm\s)(?<!xã\s)\bmỹ\b|\busa\b|\bhoa kỳ\b", "US"),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_traicay187_non_fnb(name: str, raw_cat: str | None) -> bool:
    return (raw_cat or "").lower().strip() == "hoa tươi"


def _classify_category(name: str, body_html: str | None) -> tuple[str, bool | None]:
    low = name.lower()
    if any(k in low for k in ("giỏ quà sức khỏe", "hộp quà sức khỏe", "giỏ yến", "chà là nguyên cành")):
        return "other_packaged", True
    return "fresh_fruit", False


def _match_country(text: str) -> str | None:
    low = re.sub(r"giống\s+(?:nhật|mỹ|úc|hàn|đài\s*loan|trung\s*quốc|thái|pháp|ý|chile|new\s*zealand)", " ", text.lower())
    for pat, code in _ORIGIN_MAP:
        if re.search(pat, low):
            return code
    return None


def _extract_origin(name: str, vendor: str | None, ptype: str, body_html: str | None) -> str | None:
    low = name.lower()
    pt = ptype.lower()
    if any(k in low for k in ("giỏ ", "hộp quà", "hộp trái cây", "lẵng ", "khay quà")) or "giỏ" in pt:
        return None
    v = _clean_text(vendor).lower()
    v_code = _match_country(v) if (v and v not in ("trái cây 187", "khác")) else None
    t_code = _match_country(name)
    body_clean = _clean_text(body_html)

    # Conflict guards (SP-04): NEVER emit CN when title/brand/body contradicts vendor!
    if v_code == "CN":
        if t_code and t_code != "CN":
            return None
        if "sunkist" in low:
            return None
        if "nho đỏ chile" in body_clean.lower():
            return None
    if v_code:
        return v_code
    return t_code


def _parse_unit_and_content(name: str, variant_title: str) -> tuple[str, str | None, str | None]:
    vt = _clean_text(variant_title).lower()
    nm = _clean_text(name).lower()
    has_vt = bool(vt and vt != "default title")
    cands = ([vt] if has_vt else []) + [nm]

    for cand in cands:
        if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\s*[-–~]\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\b", cand):
            continue
        if re.search(r"(?:^|[\s\-–(])kg\s*(?:\)|$)", cand) and not re.search(r"\d+\s*(?:kg|g|gr|ml|l)\b", cand):
            return "kg", "1", "kg"
        m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", cand)
        if m_kg:
            try:
                d = Decimal(m_kg.group(1).replace(",", "."))
                if Decimal("0.05") <= d <= Decimal("50"):
                    if "hộp" in cand or "box" in cand:
                        return "box", m_kg.group(1).replace(",", "."), "kg"
                    if "giỏ" in cand:
                        return "pcs", m_kg.group(1).replace(",", "."), "kg"
                    return ("kg" if d == Decimal("1") else "pack"), m_kg.group(1).replace(",", "."), "kg"
            except Exception:
                pass
        m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", cand)
        if m_g:
            try:
                d = Decimal(m_g.group(1).replace(",", "."))
                if Decimal("1") <= d <= Decimal("50000"):
                    return ("box" if ("hộp" in cand or "box" in cand) else "pack"), m_g.group(1).replace(",", "."), "g"
            except Exception:
                pass
    src = f"{vt} | {nm}" if has_vt else nm
    if "hộp" in src or "box" in src:
        return "box", None, None
    return "pcs", None, None


class TraiCay187Adapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records from https://traicay187.com (HCM)."""

    source_platform = "traicay187"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("title") or raw_record.get("name"))
        ptype = _clean_text(raw_record.get("product_type"))
        vendor = raw_record.get("vendor")
        body_html = raw_record.get("body_html")
        handle = str(raw_record.get("handle") or "").strip("/")
        url = f"https://traicay187.com/products/{handle}" if handle else f"https://traicay187.com/?p={pid}"
        origin_country = _extract_origin(parent_name, vendor, ptype, body_html)
        category_code, is_packaged = _classify_category(parent_name, body_html)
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
                    "supplier": TRAICAY187_SUPPLIER,
                    "distributor": TRAICAY187_SUPPLIER,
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
                        "platform": "traicay187_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"TC187-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://traicay187.com/collections/all/products.json",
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
