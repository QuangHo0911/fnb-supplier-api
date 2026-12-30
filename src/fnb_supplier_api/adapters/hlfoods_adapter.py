from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter, resolve_frozen_protein_category, resolve_manufacturing_origin_iso2

# Verified public retailer contact details from https://hlfoods.vn/lien-he/
HLFOODS_RETAILER: dict[str, Any] = {
    "name": "Hoàng Linh Foods (HLFoods)",
    "supplier_role": "retailer",
    "city_code": "DAD",
    "address": "92 Trần Huy Liệu, P. Khuê Trung, Q. Cẩm Lệ, TP. Đà Nẵng",
    "phone": "+84901135239",
    "secondary_phones": ["+84905440771"],
    "website_url": "https://hlfoods.vn",
    "source_platform": "hlfoods",
    "source_supplier_id": "hlfoods-dad",
}

_ORIGIN_LINE_RE = re.compile(r"(?:xuất\s*[xs]ứ)\s*:\s*([^\n<|•]+)", re.IGNORECASE)
_DVT_CARTON_KG_RE = re.compile(r"đơn\s*vị\s*tính\s*:\s*thùng\s*(\d+(?:[.,]\d+)?)\s*kg\b", re.IGNORECASE)
_TITLE_GRAM_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:gram|gr|g)\b", re.IGNORECASE)

_EXTRA_COUNTRY_ISO2: tuple[tuple[re.Pattern[str], str, str], ...] = tuple(
    (re.compile(pat, re.IGNORECASE), iso, label)
    for pat, iso, label in (
        (r"\bai\s+cập\b|\begypt\b", "EG", "Ai Cập"),
        (r"\bperu\b", "PE", "Peru"),
        (r"\bnam\s+phi\b|\bsouth\s+africa\b", "ZA", "Nam Phi"),
        (r"\bnew\s+zealand\b", "NZ", "New Zealand"),
        (r"\bhàn\s+quốc\b", "KR", "Hàn Quốc"),
        (r"\bđà\s+nẵng\b|\bnghệ\s+an\b|\bviệt\s+nam\b", "VN", "Việt Nam"),
        (r"\bnga\b", "RU", "Nga"),
        (r"\bmỹ\b|\bhoa\s+kỳ\b", "US", "Mỹ"),
    )
)

_FRUIT_CAT_NAMES: frozenset[str] = frozenset({"cam", "cherry", "nho", "táo", "lê", "dâu tây", "hồng", "kiwi", "việt quất"})


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>", "\n", raw, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    return unicodedata.normalize("NFC", html.unescape(text)).replace("\xa0", " ")


def _clean_text(raw: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")).strip()


def _classify_category(name: str, cat_names: list[str], brand: str | None) -> str | None:
    nl = name.lower()
    cats_low = {c.lower() for c in cat_names}
    if cats_low & _FRUIT_CAT_NAMES:
        return "fresh_fruit"
    if "rong biển" in nl:
        return "dried_seaweed"
    if "kim chi" in nl:
        return "pickled_preserved"
    if "bánh khô mè" in nl:
        return "bread_bakery"
    if "nem hải sản" in nl:
        return "frozen_prepared_food"
    if "mực khô" in nl:
        return "processed_seafood"
    if "mực cấp đông" in nl:
        return resolve_frozen_protein_category("frozen_seafood", name, brand)
    if "thịt cá sấu" in nl:
        return resolve_frozen_protein_category("frozen_meat", name, brand)
    if "thực phẩm xông khói" in cats_low or any(k in nl for k in ("xông khói", "ủ muối", "ủ xì dầu", "gà bó xôi", "gà quay", "giò bê", "chả bò")):
        return "processed_meat"
    return None


_WEIGHT_PACK_LINE_RE = re.compile(
    r"trọng\s*lượng\s*:\s*(\d+(?:[.,]\d+)?)\s*(gram|gr|g|kg)\s*/\s*(gói|hộp|túi|khay|bịch)\b",
    re.IGNORECASE,
)


def _extract_origin(name: str, short_txt: str, full_txt: str) -> tuple[str | None, str | None]:
    # 1. Explicit origin line in short_description wins.
    m = _ORIGIN_LINE_RE.search(short_txt)
    if m:
        raw_o = re.sub(r"\s+", " ", m.group(1)).strip(" .;,")[:160]
        iso = resolve_manufacturing_origin_iso2(raw_o)
        if iso is None:
            for pat, code, _lbl in _EXTRA_COUNTRY_ISO2:
                if pat.search(raw_o):
                    iso = code
                    break
        return (iso, raw_o) if iso is not None else (None, raw_o)
    # 2. Avoid inferring country from culinary style name like "Kim Chi Hàn Quốc (nhà làm, nhập khẩu)".
    if re.search(r"kim\s*chi", name, re.IGNORECASE) and re.search(r"nhà\s+làm", short_txt, re.IGNORECASE):
        return None, None
    # 3. Country stated verbatim in product title (beats contradictory SEO copy in long description, e.g. HLF-1444).
    for pat, code, lbl in _EXTRA_COUNTRY_ISO2:
        if pat.search(name):
            return code, lbl
    # 4. Fallback: explicit "Xuất xứ:" line in long description (e.g. "01" Mực cấp đông -> Đà Nẵng – Quảng Nam).
    m2 = _ORIGIN_LINE_RE.search(full_txt)
    if m2:
        raw_o = re.sub(r"\s+", " ", m2.group(1)).strip(" .;,")[:160]
        iso = resolve_manufacturing_origin_iso2(raw_o)
        if iso is None:
            for pat, code, _lbl in _EXTRA_COUNTRY_ISO2:
                if pat.search(raw_o):
                    iso = code
                    break
        return (iso, raw_o) if iso is not None else (None, raw_o)
    return None, None


def _extract_unit_net(name: str, short_txt: str, full_txt: str) -> tuple[str, float | None, str | None]:
    nl = name.lower()
    m_carton = _DVT_CARTON_KG_RE.search(short_txt)
    if m_carton:
        return "carton", float(m_carton.group(1).replace(",", ".")), "kg"
    if "1/2 con" in nl or "nguyên con" in nl:
        return "pcs", None, None
    mg = _TITLE_GRAM_RE.search(name)
    if mg:
        return "pack", float(mg.group(1).replace(",", ".")), "g"
    m_wp = _WEIGHT_PACK_LINE_RE.search(full_txt)
    if m_wp:
        u_raw = m_wp.group(2).lower()
        return "pack", float(m_wp.group(1).replace(",", ".")), ("kg" if u_raw == "kg" else "g")
    # Never guess weight for fresh fruit / smoked meat when page omits exact unit size!
    return "pcs", None, None


class HLFoodsAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://hlfoods.vn (Đà Nẵng)."""

    source_platform = "hlfoods"
    source_type = SourceType.PUBLIC_WEB_API
    # Zero VAT declaration on website or policy pages -> keep price_includes_vat=None.
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        short_txt = _strip_html(raw_record.get("short_description"))
        full_txt = short_txt + "\n" + _strip_html(raw_record.get("description"))
        cats = raw_record.get("categories") or []
        cat_names = [_clean_text(c.get("name")) for c in cats if c.get("name")]
        raw_cat = " > ".join(cat_names) if cat_names else None

        brand: str | None = None
        if re.search(r"\bbà\s+liễu\b", name, re.IGNORECASE):
            brand = "Bà Liễu"
        brand_status = "branded" if brand else "unbranded"

        mapped_cat = _classify_category(name, cat_names, brand)
        unit, net_val, net_unit = _extract_unit_net(name, short_txt, full_txt)
        origin_iso, origin_region = _extract_origin(name, short_txt, full_txt)

        prices = raw_record.get("prices") or {}
        p_str = str(prices.get("price") or "").strip()
        raw_price: int | None = int(p_str) if p_str.isdigit() and int(p_str) > 0 else None

        sku = _clean_text(raw_record.get("sku")) or f"HLF-{pid}"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        return {
            "supplier": HLFOODS_RETAILER,
            "distributor": HLFOODS_RETAILER,
            "category_code": mapped_cat,
            "product_name": name,
            "is_packaged": None,
            "brand_status": brand_status,
            "brand": brand,
            "unit": unit,
            "net_content_value": net_val,
            "net_content_unit": net_unit,
            "vat_status": None,
            "vat_rate": None,
            "origin_country": origin_iso,
            "origin_region": origin_region,
            "source": {
                "platform": "hlfoods_dad",
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": raw_cat,
                "url": raw_record.get("permalink"),
                "api_endpoint": "https://hlfoods.vn/wp-json/wc/store/v1/products",
                "price_includes_vat": None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
