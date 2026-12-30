from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter, resolve_frozen_protein_category, resolve_manufacturing_origin_iso2

# Verified from https://labanfood.com/lien-he/, /gioi-thieu/, and product page warehouse blocks
LABANFOOD_BRANCHES: dict[str, dict[str, Any]] = {
    "DAD": {
        "name": "CÔNG TY CỔ PHẦN LA BÀN FOOD (Đà Nẵng)",
        "supplier_role": "wholesaler",
        "city_code": "DAD",
        "address": "22 Nước Mặn 6, Khuê Mỹ, Ngũ Hành Sơn, TP. Đà Nẵng",
        "phone": "+84935917037",
        "secondary_phones": ["+84899157037", "+84934761037"],
        "website_url": "https://labanfood.com",
        "source_platform": "labanfood",
        "source_supplier_id": "labanfood-dad",
    },
    "HAN": {
        "name": "CÔNG TY CỔ PHẦN LA BÀN FOOD (CN Hà Nội)",
        "supplier_role": "wholesaler",
        "city_code": "HAN",
        "address": "KCN Quang Minh, Mê Linh, Hà Nội",
        "phone": "+84935917037",
        "secondary_phones": ["+84899157037", "+84934761037"],
        "website_url": "https://labanfood.com",
        "source_platform": "labanfood",
        "source_supplier_id": "labanfood-han",
    },
    "HCM": {
        "name": "CÔNG TY CỔ PHẦN LA BÀN FOOD (CN TP.HCM)",
        "supplier_role": "wholesaler",
        "city_code": "HCM",
        "address": "Kho lạnh Hoàng Hà, Tân Phú, TP. Hồ Chí Minh",
        "phone": "+84935917037",
        "secondary_phones": ["+84899157037", "+84934761037"],
        "website_url": "https://labanfood.com",
        "source_platform": "labanfood",
        "source_supplier_id": "labanfood-hcm",
    },
}

# Multi-brand slash listings (e.g. "JBS/ Diamon", "Marjac/ Perdue", "Teys/ AMH", "Bảo Lâm/Điện Mai")
# are intentionally held brand=None -> BRAND_REQUIRED pending (HG-CAT-01 + SP-05).
_MULTI_BRAND_SLASH_RE = re.compile(
    r"(?:jbs\s*/|marjac\s*/|bảo\s+lâm\s*/|teys\s*/|grain\s+valley\s*/|dalia\s*/)",
    re.I,
)
_BRAND_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bhà\s+thành\s*[–-]\s*phúc\s+mơ\b", re.I), "Hà Thành – Phúc Mơ"),
    (re.compile(r"\bgolden\s+farm\b", re.I), "Golden Farm"),
    (re.compile(r"\bgrain\s+valley\b", re.I), "Grain Valley"),
    (re.compile(r"\bblack\s+gold\b", re.I), "Black Gold"),
    (re.compile(r"\bwayne\s+farm\b", re.I), "Wayne Farm"),
    (re.compile(r"\bsing\s+green\b", re.I), "Sing Green"),
    (re.compile(r"\bal-?quresh\b", re.I), "AL-Quresh"),
    (re.compile(r"\bal-?sami\b", re.I), "Al-Sami"),
    (re.compile(r"\bsan\s+hà\b", re.I), "San Hà"),
    (re.compile(r"\bngọc\s+bích\b", re.I), "Ngọc Bích"),
    (re.compile(r"\bquốc\s+khánh\b", re.I), "Quốc Khánh"),
    (re.compile(r"\bveronelli\b", re.I), "Veronelli"),
    (re.compile(r"\bagifish\b", re.I), "Agifish"),
    (re.compile(r"\bhychoice\b", re.I), "Hychoice"),
    (re.compile(r"\bwestfleich\b", re.I), "Westfleich"),
    (re.compile(r"\bmountaire\b", re.I), "Mountaire"),
    (re.compile(r"\belfering\b", re.I), "Elfering"),
    (re.compile(r"\bbolerro\b|\bborrello\b", re.I), "Borrello"),
    (re.compile(r"\brivasam\b", re.I), "Rivasam"),
    (re.compile(r"\bbratpol\b", re.I), "Bratpol"),
    (re.compile(r"\byamahei\b", re.I), "Yamahei"),
    (re.compile(r"\btonies\b", re.I), "Tonies"),
    (re.compile(r"\bolymel\b", re.I), "Olymel"),
    (re.compile(r"\brusago\b", re.I), "Rusago"),
    (re.compile(r"\bfresco\b", re.I), "Fresco"),
    (re.compile(r"\bsimmon\b", re.I), "Simmon"),
    (re.compile(r"\ballana\b", re.I), "Allana"),
    (re.compile(r"\bexcel\b", re.I), "Excel"),
    (re.compile(r"\bswift\b", re.I), "Swift"),
    (re.compile(r"\btyson\b", re.I), "Tyson"),
    (re.compile(r"\blc\s+foods?\b", re.I), "LC Foods"),
    (re.compile(r"\bjapfa\b", re.I), "JAPFA"),
    (re.compile(r"\bsadia\b", re.I), "Sadia"),
    (re.compile(r"\bseara\b", re.I), "Seara"),
    (re.compile(r"\bfrimesa\b", re.I), "Frimesa"),
    (re.compile(r"\bmidfield\b", re.I), "Midfield"),
    (re.compile(r"\bkilcoy\b", re.I), "Kilcoy"),
    (re.compile(r"\bgrace\b", re.I), "Grace"),
    (re.compile(r"\baqua\b", re.I), "Aqua"),
    (re.compile(r"\bteys\b", re.I), "Teys"),
    (re.compile(r"\bmerci\b", re.I), "Merci"),
    (re.compile(r"\bsago\b", re.I), "Sago"),
    (re.compile(r"\bvion\b", re.I), "Vion"),
    (re.compile(r"\bcrow\b", re.I), "Crow"),
    (re.compile(r"\bapk\b", re.I), "APK"),
    (re.compile(r"\bdmk\b", re.I), "DMK"),
    (re.compile(r"\bjbs\b", re.I), "JBS"),
)

_ORIGIN_LINE_RE = re.compile(r"(?:xuất\s*xứ|sản\s*xuất\s+tại|nhập\s+khẩu\s+từ)\s*:\s*([^\n.;]+)", re.I)
_WEIGHT_SINGLE_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(kg|g|gr)\b", re.I)
_WEIGHT_RANGE_RE = re.compile(r"\d+(?:[.,]\d+)?\s*-\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\b", re.I)
_PRICE_SUFFIX_RE = re.compile(r'devvn_woocommerce_price_suffix">([^<]+)<')


def _clean_text(raw: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")).strip()


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>|</tr>|</div>", "\n", raw, flags=re.I)
    text = re.sub(r"</?(?:span|strong|b|em|i|a|u|small)[^>]*>", "", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return unicodedata.normalize("NFC", html.unescape(text)).replace("\xa0", " ")


def expand_labanfood_skus(
    items: list[dict[str, Any]],
    variations: list[dict[str, Any]],
) -> list[tuple[dict[str, Any], dict[str, Any] | None]]:
    by_parent: dict[int, list[dict[str, Any]]] = {}
    for v in variations:
        pid = v.get("parent")
        if pid is not None:
            by_parent.setdefault(int(pid), []).append(v)

    expanded: list[tuple[dict[str, Any], dict[str, Any] | None]] = []
    for parent in items:
        pid = int(parent["id"])
        pvars = by_parent.get(pid)
        if pvars:
            for v in pvars:
                expanded.append((parent, v))
        elif parent.get("type") != "variable":
            expanded.append((parent, None))
    return expanded


def _extract_brand(name: str) -> str | None:
    if _MULTI_BRAND_SLASH_RE.search(name):
        return None
    for pat, canonical in _BRAND_RULES:
        if pat.search(name):
            return canonical
    return None


def _classify_category(name: str, cat_names: list[str], brand: str | None) -> str:
    low = name.lower()
    cats_low = " ".join(cat_names).lower()

    # Check processed/prepared meat & snacks BEFORE "phô mai" so "Lạp xưởng phô mai" / "Nem chua nhân phô mai" route correctly!
    if re.search(r"\b(?:lạp\s+xưởng|xông\s+khói|heo\s+xông|dồi\s+sụn)\b", low):
        return "processed_meat"
    if re.search(r"\b(?:chả\s+cá|cá\s+viên|chạo\s+cá|tàu\s+hủ\s+basa|tàu\s+hũ\s+basa)\b", low):
        return "processed_seafood"
    if re.search(r"\b(?:pizza|kimbap|hotdog|bánh\s+gà|nem\s+chua|nem\s+lụi|nem\s+nướng|set\s+lẩu|set\s+nướng)\b", low):
        return "frozen_prepared_food"
    if re.search(r"\b(?:phô\s*mai|mozzarella)\b", low):
        return "butter_cheese"
    if re.search(r"\b(?:mỳ|mì)\s+spaghetti\b", low):
        return "noodle_pasta"
    if "rau củ đông lạnh" in cats_low or re.search(r"đậu\s+hà\s+lan\s+đông\s+lạnh|bắp\s+ngọt\s+đông\s+lạnh|khoai\s+tây\s+răng\s+cưa", low):
        return "frozen_produce"

    # Guard beef/buffalo chuck-tender cut "bắp cá lóc" so it never matches fish "\bcá\s+".
    meat_cut_safe = re.sub(r"bắp\s+cá\s+lóc", "bắp_cut", low)
    is_seafood = (
        ("thủy" in cats_low or "hải sản" in cats_low or bool(re.search(r"\b(?:cá\s+|tôm\s+|mực\s+|vẹm\s+|ốc\s+)", meat_cut_safe)))
        and "thịt trâu" not in cats_low
        and "thịt bò" not in cats_low
    )
    base_cat = "frozen_seafood" if is_seafood else "frozen_meat"
    # HG-CAT-01: multi-brand slash listings are NOT unbranded bulk cuts.
    if _MULTI_BRAND_SLASH_RE.search(name):
        return base_cat
    resolved = resolve_frozen_protein_category(base_cat, name, brand)
    return resolved or base_cat


def _extract_origin(name: str, short_txt: str, cat_names: list[str]) -> tuple[str | None, str | None]:
    # Multi-country ambiguous titles ("Mỹ/ Canada", "Nauy/ Úc") -> origin_country=None, preserve origin_region!
    if re.search(r"(?:mỹ\s*/\s*canada|nauy\s*/\s*úc|na\s*uy\s*/\s*úc)", name, re.I):
        return None, _clean_text(name)
    m = _ORIGIN_LINE_RE.search(short_txt)
    if m:
        raw_o = _clean_text(m.group(1)).strip(" .,;")
        low_o = raw_o.lower()
        for tok, iso in (("chi lê", "CL"), ("chile", "CL"), ("myanmar", "MM"), ("hungari", "HU"), ("hungary", "HU")):
            if tok in low_o:
                return iso, raw_o
        code = resolve_manufacturing_origin_iso2(raw_o)
        if code is not None:
            return code, raw_o
    # Strip style names ("Hà Nội", "Nha Trang", "Lý Sơn") before matching single country.
    title_clean = re.sub(r"(?:hà\s+nội|nha\s+trang|lý\s+sơn|phố\s+cổ)", "", name, flags=re.I)
    for tok, iso, label in (
        (r"\bnew\s+zealand\b", "NZ", "New Zealand"),
        (r"\bargentina\b", "AR", "Argentina"),
        (r"\bbrazil\b", "BR", "Brazil"),
        (r"\bcanada\b", "CA", "Canada"),
        (r"\bấn\s+độ\b", "IN", "Ấn Độ"),
        (r"\bhàn\s+quốc\b", "KR", "Hàn Quốc"),
        (r"\bviệt\s+nam\b", "VN", "Việt Nam"),
        (r"\bmyanmar\b", "MM", "Myanmar"),
        (r"\bchi\s*lê\b|\bchile\b", "CL", "Chi Lê"),
        (r"\bhungari\b|\bhungary\b", "HU", "Hungari"),
        (r"\bthái\b", "TH", "Thái Lan"),
        (r"\bnhật\b", "JP", "Nhật Bản"),
        (r"\bnauy\b|\bna\s*uy\b", "NO", "Na Uy"),
        (r"\bpháp\b", "FR", "Pháp"),
        (r"\bđức\b", "DE", "Đức"),
        (r"\bnga\b", "RU", "Nga"),
        (r"\búc\b", "AU", "Úc"),
        (r"\bmỹ\b", "US", "Mỹ"),
    ):
        if re.search(tok, title_clean, re.I):
            return iso, label
    # Safe single-country WP category fallback only when title has no country.
    for cat_tok, iso, label in (
        ("Thịt bò Brazil", "BR", "Brazil"),
        ("Thịt bò Canada", "CA", "Canada"),
        ("Thịt bò Mỹ", "US", "Mỹ"),
        ("Thịt bò Úc", "AU", "Úc"),
        ("Thịt trâu Ấn Độ", "IN", "Ấn Độ"),
    ):
        if cat_tok in cat_names:
            return iso, label
    return None, None


def _parse_unit_and_content(name: str, price_html: str) -> tuple[str, str | None, str | None]:
    # devvn_woocommerce_price_suffix is the authoritative selling-price basis (e.g. DMK 2.5kg priced /Kg!).
    sm = _PRICE_SUFFIX_RE.search(price_html or "")
    suf = _clean_text(sm.group(1)).lower() if sm else ""
    if suf in ("/kg",):
        return "kg", "1", "kg"
    m_khay = re.match(r"^/khay\s+(\d+(?:[.,]\d+)?)\s*(g|kg)$", suf)
    if m_khay:
        return "tray", m_khay.group(1).replace(",", "."), m_khay.group(2)
    m_hop = re.match(r"^/hộp\s+(\d+(?:[.,]\d+)?)\s*(g|kg)$", suf)
    if m_hop:
        return "box", m_hop.group(1).replace(",", "."), m_hop.group(2)
    m_goi = re.match(r"^/gói\s+(\d+(?:[.,]\d+)?)\s*(g|kg)$", suf)
    if m_goi:
        return "pack", m_goi.group(1).replace(",", "."), m_goi.group(2)
    m_raw_g = re.match(r"^/(\d+(?:[.,]\d+)?)\s*(g|kg)$", suf)
    if m_raw_g:
        return "pack", m_raw_g.group(1).replace(",", "."), m_raw_g.group(2)
    if suf == "/cái":
        return "pcs", None, None

    # Strip "Tàu hủ" so it never triggers jar; guard weight ranges ("size 200-400g").
    cleaned = re.sub(r"tàu\s+h[ủũ]", "", name, flags=re.I)
    fallback_unit = "box" if suf == "/hộp" else ("pack" if suf == "/gói" else None)
    if _WEIGHT_RANGE_RE.search(cleaned):
        return fallback_unit or ("pack" if "đóng gói" in cleaned.lower() else "pcs"), None, None
    wm = _WEIGHT_SINGLE_RE.search(cleaned)
    if wm:
        qty = wm.group(1).replace(",", ".")
        u = "kg" if wm.group(2).lower() == "kg" else "g"
        unit = fallback_unit or ("bag" if re.search(r"\btúi\b", cleaned, re.I) else "pack")
        return unit, qty, u
    return fallback_unit or "pcs", None, None


class LabanfoodAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://labanfood.com (DAD, HAN, HCM)."""

    source_platform = "labanfood"
    source_type = SourceType.PUBLIC_WEB_API
    # No VAT incl/excl or % disclosed in API/pages -> price_includes_vat=None (SP-02).
    source_price_includes_vat = False

    def __init__(self, *, region_code: str = "DAD", fetched_at: datetime | None = None) -> None:
        rc = region_code.strip().upper()
        if rc == "HN":
            rc = "HAN"
        if rc not in LABANFOOD_BRANCHES:
            raise ValueError(f"Unsupported Labanfood region_code: {region_code!r}")
        self.region_code = rc
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any], variation: dict[str, Any] | None = None) -> dict[str, Any]:
        pid = str(raw_record["id"])
        base_name = _clean_text(raw_record.get("name"))
        if variation is not None:
            vid = str(variation["id"])
            var_label = _clean_text(variation.get("variation"))
            name = f"{base_name} ({var_label})" if var_label else base_name
            raw_sku = _clean_text(variation.get("sku"))
            sku = f"{raw_sku}-V{vid}" if raw_sku else f"LBF-{pid}-V{vid}"
            prices = variation.get("prices") or {}
            url = variation.get("permalink") or raw_record.get("permalink")
        else:
            name = base_name
            raw_sku = _clean_text(raw_record.get("sku"))
            sku = f"{raw_sku}-P{pid}" if raw_sku else f"LBF-{pid}"
            prices = raw_record.get("prices") or {}
            url = raw_record.get("permalink")

        short_txt = _strip_html(raw_record.get("short_description"))
        cats = raw_record.get("categories") or []
        cat_names = [_clean_text(c.get("name")) for c in cats if c.get("name")]
        raw_cat = " > ".join(cat_names) if cat_names else None

        brand = _extract_brand(base_name)
        category_code = _classify_category(base_name, cat_names, brand)
        price_html = str((variation or {}).get("price_html") or raw_record.get("price_html") or "")
        unit, nc_val, nc_unit = _parse_unit_and_content(name, price_html)
        origin_iso, origin_region = _extract_origin(base_name, short_txt, cat_names)

        p_str = str(prices.get("price") or "").strip()
        raw_price: int | None = int(p_str) if p_str.isdigit() and int(p_str) > 0 else None

        supplier = LABANFOOD_BRANCHES[self.region_code]
        platform = f"labanfood_{self.region_code.lower()}"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        # Only treat non-`/kg` pre-packed units (pack/bag/box/tray) or branded items as is_packaged=True;
        # raw bulk cuts priced `/Kg` (`unit='kg', nc_val='1'`) stay OPTIONAL bulk (not falsely quarantined!).
        is_packaged: bool | None = (
            True
            if (brand is not None or unit in ("pack", "bag", "box", "tray") or (nc_val is not None and unit != "kg"))
            else None
        )
        return {
            "supplier": supplier,
            "distributor": supplier,
            "category_code": category_code,
            "product_name": name,
            "is_packaged": is_packaged,
            "brand_status": "branded" if brand else "unbranded",
            "brand": brand,
            "unit": unit,
            "net_content_value": nc_val,
            "net_content_unit": nc_unit,
            "vat_status": None,
            "vat_rate": None,
            "origin_country": origin_iso,
            "origin_region": origin_region,
            "source": {
                "platform": platform,
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": raw_cat,
                "url": url,
                "api_endpoint": "https://labanfood.com/wp-json/wc/store/v1/products",
                "price_includes_vat": None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
