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

# Verified from https://vinfruits.com/gioi-thieu/, /lien-he/, /chinh-sach-bao-mat-va-chia-se-thong-tin/
# (Công ty TNHH Xuất Nhập Khẩu VinFruits, MST 0314502191 in JSON-LD, 169 Nguyễn Đình Chiểu, P. Xuân Hoà, TP.HCM).
# Policy /chinh-sach-xuat-hoa-don-gtgt-vat/ & /cart/ give no include/exclude VAT rule -> None (SP-02).
VINFRUITS_SUPPLIER: dict[str, Any] = {
    "name": "VinFruits (Công ty TNHH Xuất Nhập Khẩu VinFruits)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "169 Nguyễn Đình Chiểu, Phường Xuân Hoà, TP. Hồ Chí Minh",
    "phone": "+84914411293",
    "secondary_phones": [],
    "website_url": "https://vinfruits.com",
    "source_platform": "vinfruits",
    "source_supplier_id": "vinfruits-hcm",
}

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\bviệt nam\b|\bvietnam\b|\bđà lạt\b|\blâm đồng\b|\btiền giang\b|\bbến tre\b", "VN"),
    (r"\bnew\s*zealand\b", "NZ"),
    (r"\búc\b|\baustralia\b|\bvictoria\b", "AU"),
    (r"\bhàn quốc\b|\bkorea\b", "KR"),
    (r"\bnhật bản\b|\bnhật\b|\bjapan\b", "JP"),
    (r"\btrung quốc\b|\bchina\b", "CN"),
    (r"\bthái lan\b|\bthailand\b", "TH"),
    (r"\bnam phi\b|\bsouth africa\b", "ZA"),
    (r"\bchile\b", "CL"),
    (r"\bpháp\b|\bfrance\b", "FR"),
    (r"\bperu\b", "PE"),
    (r"\bđài loan\b|\btaiwan\b", "TW"),
    (r"\bcanada\b", "CA"),
    (r"\bấn độ\b|\bindia\b", "IN"),
    (r"\bisrael\b", "IL"),
    (r"\bai cập\b|\begypt\b", "EG"),
    (r"\biran\b", "IR"),
    (r"\bthổ nhĩ kỳ\b|\bturkey\b", "TR"),
    (r"(?<!cẩm\s)(?<!xã\s)\bmỹ\b|\busa\b|\bhoa kỳ\b|\bcalifornia\b", "US"),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _parse_price(prices: dict[str, Any] | None) -> int | float | None:
    if not prices:
        return None
    minor = int(prices.get("currency_minor_unit") or 0)
    ps = prices.get("price")
    if ps is None or str(ps).strip() == "":
        return None
    try:
        d = Decimal(str(ps)) / (Decimal(10) ** minor)
        if d > 10:
            return int(d) if d == int(d) else float(d)
    except Exception:
        return None
    return None


def _matched_countries(text: str) -> set[str]:
    low = text.lower()
    found: set[str] = set()
    for pat, code in _ORIGIN_MAP:
        if re.search(pat, low):
            found.add(code)
    return found


def _extract_origin(name: str, desc_html: str | None, cats: list[str]) -> str | None:
    low_name = name.lower()
    cl = " | ".join(c.lower() for c in cats)
    # Never stamp a single country on multi-origin gift baskets/boxes/trays!
    is_basket = any(k in low_name for k in ("giỏ quà", "giỏ trái cây", "gift box", "sweet box", "khay quà", "khay trái cây", "mâm ngũ quả")) or any(
        k in cl for k in ("giỏ quà trái cây", "giỏ trái cây +", "quà tặng tết")
    )
    if is_basket:
        return None

    txt = _clean_text(desc_html)
    m = re.search(r"xuất\s*xứ\s*[:\-]\s*([^\n\r.;|]{2,60})", txt, re.I)
    if m:
        cs = _matched_countries(m.group(1))
        if len(cs) == 1:
            return next(iter(cs))
        if len(cs) > 1:
            return None

    # Prefer explicit single country in product TITLE over potentially mis-assigned Woo category!
    title_cs = _matched_countries(name)
    if len(title_cs) == 1:
        return next(iter(title_cs))
    if len(title_cs) > 1:
        return None

    # Fallback strictly on explicit single-origin category labels
    origin_cats: set[str] = set()
    for c in cats:
        ck = c.lower().strip()
        if ck == "trái cây mỹ":
            origin_cats.add("US")
        elif ck == "trái cây hàn quốc":
            origin_cats.add("KR")
        elif ck == "trái cây úc":
            origin_cats.add("AU")
        elif ck in ("trái cây nhật bản", "trái cây nhật"):
            origin_cats.add("JP")
        elif ck == "trái cây new zealand":
            origin_cats.add("NZ")
        elif ck == "trái cây nam phi":
            origin_cats.add("ZA")
    return next(iter(origin_cats)) if len(origin_cats) == 1 else None


def _classify_category(name: str, cats: list[str]) -> tuple[str, bool | None]:
    low = name.lower()
    cl = " | ".join(c.lower() for c in cats)
    if "hạt sấy khô" in cl or any(k in low for k in ("hạt dẻ cười", "hạt óc chó", "hạt hạnh nhân", "hạt hồ đào", "hạt macca", "yến mạch cán")):
        return "dried_legume_nut", True
    if "giỏ quà khô" in cl:
        return "other_packaged", True
    if "trái cây khô" in cl or any(k in low for k in ("sấy khô", "sấy dẻo", "nho khô", "chà là khô", "mơ sấy", "táo đỏ khô", "granola")):
        return "other_packaged", True
    if any(k in low for k in ("nước ép", "sinh tố đóng chai")):
        return "beverage_rtd", True
    return "fresh_fruit", False


def _extract_brand(name: str, desc_html: str | None, is_packaged: bool | None) -> tuple[str | None, str]:
    if is_packaged is not True:
        return None, "unbranded"
    desc_clean = _clean_text(desc_html)
    hay = f"{name} {desc_clean}".lower()
    if "sunview" in hay:
        return "Sunview Raisins", "branded"
    if "natural delights" in hay:
        return "Natural Delights", "branded"
    if "the nuts valley" in hay or "the nut valley" in hay:
        return "The Nuts Valley", "branded"
    # House brand strictly when description explicitly says "thương hiệu VinFruits" (NOT "phân phối bởi VinFruits"!)
    if re.search(r"thương\s*hiệu\s+vinfruits", desc_clean, re.I):
        return "VinFruits", "house_brand"
    return None, "unbranded"


def _parse_unit_and_content(parent_name: str, vshort: str) -> tuple[str, str | None, str | None]:
    pn = _clean_text(parent_name).lower()
    vs = _clean_text(vshort).lower()
    is_basket = "giỏ" in pn or "giỏ" in vs
    target = vs if vs else pn

    if "thùng" in target:
        m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", target)
        if m_kg:
            return "carton", m_kg.group(1).replace(",", "."), "kg"
        return "carton", None, None

    if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\s*[-–~]\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\b", target):
        return ("box" if ("hộp" in target or "box" in target) else "pcs"), None, None
    m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", target)
    if m_kg:
        try:
            d = Decimal(m_kg.group(1).replace(",", "."))
            if Decimal("0.05") <= d <= Decimal("50"):
                if is_basket:
                    return "pcs", m_kg.group(1).replace(",", "."), "kg"
                if "khay" in target:
                    return "tray", m_kg.group(1).replace(",", "."), "kg"
                if "hộp" in target or "box" in target:
                    return "box", m_kg.group(1).replace(",", "."), "kg"
                return ("kg" if d == Decimal("1") else "pack"), m_kg.group(1).replace(",", "."), "kg"
        except Exception:
            pass
    m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", target)
    if m_g:
        try:
            d = Decimal(m_g.group(1).replace(",", "."))
            if Decimal("1") <= d <= Decimal("50000"):
                return ("box" if ("hộp" in target or "box" in target) else "pack"), m_g.group(1).replace(",", "."), "g"
        except Exception:
            pass
    if any(k in pn for k in ("gift box", "sweet box", "hộp")) or "hộp" in vs:
        return "box", None, None
    if "khay" in pn or "khay" in vs:
        return "tray", None, None
    return "pcs", None, None


class VinFruitsAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records (including variable variations) from https://vinfruits.com (HCM)."""

    source_platform = "vinfruits"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def _build_payload(
        self,
        *,
        sku: str,
        name: str,
        parent_name: str,
        cats: list[str],
        url: str,
        prices: dict[str, Any] | None,
        desc_html: str | None,
        vshort: str,
    ) -> dict[str, Any]:
        raw_cat = " > ".join(cats[:5]) if cats else None
        raw_price = _parse_price(prices)
        category_code, is_packaged = _classify_category(name, cats)
        unit, nc_val, nc_unit = _parse_unit_and_content(parent_name, vshort)
        origin_country = _extract_origin(parent_name, desc_html, cats)
        brand, brand_status = _extract_brand(name, desc_html, is_packaged)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return {
            "supplier": VINFRUITS_SUPPLIER,
            "distributor": VINFRUITS_SUPPLIER,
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
            "origin_country": origin_country,
            "origin_region": None,
            "source": {
                "platform": "vinfruits_hcm",
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": raw_cat,
                "url": url,
                "api_endpoint": "https://vinfruits.com/wp-json/wc/store/v1/products",
                "price_includes_vat": None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("name"))
        cats = [_clean_text(c.get("name")) for c in (raw_record.get("categories") or []) if c.get("name")]
        url = str(raw_record.get("permalink") or f"https://vinfruits.com/?p={pid}").strip()
        desc = f"{raw_record.get('short_description') or ''} {raw_record.get('description') or ''}"

        if raw_record.get("type") == "variable":
            vars_detail = raw_record.get("_variations_detail") or []
            if vars_detail:
                out: list[dict[str, Any]] = []
                for v in vars_detail:
                    vid = str(v["id"])
                    vlabel = _clean_text(v.get("variation"))
                    vshort = re.sub(r"\b(?:quy cách|qui cách|trọng lượng|kích thước)\s*:\s*", "", vlabel, flags=re.I).strip()
                    vname = f"{parent_name} - {vshort}" if vshort and vshort.lower() not in parent_name.lower() else parent_name
                    out.append(
                        self._build_payload(
                            sku=f"VF-{vid}",
                            name=vname,
                            parent_name=parent_name,
                            cats=cats,
                            url=str(v.get("permalink") or url).strip(),
                            prices=v.get("prices"),
                            desc_html=desc,
                            vshort=vshort,
                        )
                    )
                return out

        return [
            self._build_payload(
                sku=f"VF-{pid}",
                name=parent_name,
                parent_name=parent_name,
                cats=cats,
                url=url,
                prices=raw_record.get("prices"),
                desc_html=desc,
                vshort="",
            )
        ]

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        return self.expand_product(raw_record)[0]

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
