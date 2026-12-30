from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter, is_empty_container_or_machine, resolve_manufacturing_origin_iso2

# Verified from https://winecellar.vn/lien-he/ & /chinh-sach-mua-hang-va-thanh-toan/ (ĐKKD 0107950420 NOT stored in phone).
WINECELLAR_SUPPLIERS: dict[str, dict[str, Any]] = {
    "HAN": {
        "name": "Công ty TNHH Hầm Rượu Việt Nam (WINECELLAR.vn) — Hà Nội",
        "supplier_role": "distributor",
        "city_code": "HAN",
        "address": "Số 78 Phố Vũ Phạm Hàm, Phường Yên Hòa, Thành Phố Hà Nội",
        "phone": "+84946698008",
        "secondary_phones": ["+84986587836", "+84904339881", "+84987577836", "+84968497836", "+84903082366"],
        "website_url": "https://winecellar.vn",
        "source_platform": "winecellar",
        "source_supplier_id": "winecellar-hn",
    },
    "HCM": {
        "name": "Công ty TNHH Hầm Rượu Việt Nam (WINECELLAR.vn) — TP. Hồ Chí Minh",
        "supplier_role": "distributor",
        "city_code": "HCM",
        "address": "Số 188 Nguyễn Văn Thủ, Phường Tân Định, TP. Hồ Chí Minh",
        "phone": "+84916733416",
        "secondary_phones": ["+84904966009", "+84916733415", "+84904339881"],
        "website_url": "https://winecellar.vn",
        "source_platform": "winecellar",
        "source_supplier_id": "winecellar-hcm",
    },
    "DAD": {
        "name": "Công ty TNHH Hầm Rượu Việt Nam (WINECELLAR.vn) — Đà Nẵng",
        "supplier_role": "distributor",
        "city_code": "DAD",
        "address": "Số 21 Hùng Vương, Phường Hải Châu, TP. Đà Nẵng",
        "phone": "+84935567172",
        "secondary_phones": ["+84946698008"],
        "website_url": "https://winecellar.vn",
        "source_platform": "winecellar",
        "source_supplier_id": "winecellar-dad",
    },
}

_REGION_PLATFORMS = {"HAN": "winecellar_hn", "HCM": "winecellar_hcm", "DAD": "winecellar_dad"}

# Canonical brand spellings aligned with all 25 active peer DBs.
_BRAND_CANONICAL: dict[str, str] = {
    "lheraud cognac": "Lheraud Cognac",
    "lhéraud cognac": "Lheraud Cognac",
    "château cantenac brown": "Chateau Cantenac Brown",
    "domini castellare di castellina": "Domini Castellare Di Castellina",
    "château du tertre": "Château du Tertre",
    "maison les alexandrins": "Maison les Alexandrins",
    "château lafon-rochet": "Château Lafon Rochet",
    "domaine comte georges de vogue": "Domaine Comte Georges de Vogüé",
    "château pédesclaux": "Château Pedesclaux",
    "domaine zind-humbrecht": "Domaine Zind Humbrecht",
    "château canon-la-gaffelière": "Château Canon-la-Gaffelière",
    "château de meursault": "Chateau de Meursault",
    "clos rené": "Clos Rene",
    "château franc mayne": "Chateau Franc Mayne",
    "champagne piper-heidsieck": "Champagne Piper Heidsieck",
    "woodbridge by robert mondavi": "Woodbridge by Robert Mondavi",
    "chateau la conseillante": "Château La Conseillante",
    "château timberlay": "Chateau Timberlay",
    "château leoville las cases": "Château Léoville-Las Cases",
    "château la vieille cure": "Château la Vieille Cure",
    "domaine des comtes lafon": "Domaine des Comtes Lafon",
    "château latour-martillac": "Château Latour Martillac",
    "château lynch bages": "Château Lynch-Bages",
    "château d'aiguilhe": "Château d'Aiguilhe",
    "château la gaffelière": "Château la Gaffeliere",
    "château croizet-bages": "Château Croizet Bages",
    "château lamothe castéra": "Chateau Lamothe Castera",
    "château durand laplagne": "Château Durand-Laplagne",
    "château cos d'estournel": "Château Cos d'Estournel",
}

_ORIGIN_EXTRA_ISO2: dict[str, str] = {
    "pháp": "FR", "ý": "IT", "italy": "IT", "áo": "AT", "đức": "DE", "scotland": "GB",
    "anh quốc": "GB", "anh": "GB", "tây ban nha": "ES", "mỹ": "US", "new zealand": "NZ",
    "chile": "CL", "argentina": "AR", "slovakia": "SK", "úc": "AU", "bồ đào nha": "PT",
    "bỉ": "BE", "bia bỉ": "BE", "hungary": "HU", "đan mạch": "DK", "georgia": "GE",
    "nam phi": "ZA", "nhật bản": "JP", "ireland": "IE", "mexico": "MX", "canada": "CA",
    "việt nam": "VN", "hà lan": "NL", "thụy sĩ": "CH", "thụy điển": "SE", "hy lạp": "GR",
}

_GLASSWARE_CATS = {
    "pha lê riedel", "ly pha lê riedel", "ly pha lê sản xuất máy",
    "ly pha lê thủ công cao cấp", "ly vang đỏ", "ly vang trắng", "ly chân màu",
    "ưu đãi 50% pha lê riedel", "phụ kiện", "phụ kiện cao cấp", "phụ kiện rượu vang",
    "decanter", "decanter handmade", "decanter handmade rq", "decanter machine made",
    "decanter riedel", "bình thở rượu vang", "ly uống rượu", "ly rượu vang",
    "mở rượu", "tủ bảo quản rượu vang", "pha lê rona", "pha lê zalto", "glencairn",
    "máy chiết rượu", "ly cocktail", "ly champagne", "grape@riedel",
}
_VOL_RE = re.compile(r"^(\d+(?:[.,]\d+)?)\s*(ml|cl|l|lít|lit|g|kg)(?!\w)", re.I)
_TITLE_VOL_RE = re.compile(r"(?<!\w)(\d+(?:[.,]\d+)?)\s*(ml|cl|l|lít|lit|g|kg)(?!\w)", re.I)
_MULTIPACK_RE = re.compile(r"(?<!\w)(\d+)\s*gói\s*(\d+(?:[.,]\d+)?)\s*(g|gr|kg|ml)(?!\w)", re.I)
_BST_BOTTLES_RE = re.compile(r"(?:bst|combo|set|hộp)\s*(?:quà\s*tặng\s*)?(?:hộp\s*)?(\d+)\s*chai(?!\w)", re.I)


def _clean_text(raw: str | None) -> str:
    txt = unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")
    txt = "".join(ch for ch in txt if unicodedata.category(ch) != "Cf")
    return re.sub(r"\s+", " ", txt).strip()


def _fmt_dec(val: Decimal) -> str:
    s = format(val.normalize(), "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def _get_attr(raw_record: dict[str, Any], taxonomy: str) -> str | None:
    for attr in raw_record.get("attributes") or []:
        if attr.get("taxonomy") == taxonomy:
            vals = [_clean_text(t.get("name")) for t in (attr.get("terms") or []) if t.get("name")]
            return ", ".join(vals) if vals else None
    return None


def _get_brand_attr(raw_record: dict[str, Any], product_name: str) -> str | None:
    for attr in raw_record.get("attributes") or []:
        if attr.get("taxonomy") == "pa_nha-san-xuat":
            vals = [_clean_text(t.get("name")) for t in (attr.get("terms") or []) if t.get("name")]
            if not vals:
                return None
            if len(vals) == 1:
                return vals[0]
            # Multi-term producer attr (e.g. ["Cathiard Family", "Château Smith Haut Lafitte"]):
            # prefer the term explicitly named in product_name to prevent internal slug splits.
            nl = product_name.lower()
            for v in vals:
                if v.lower() in nl:
                    return v
            return vals[-1]
    return None


def _normalize_brand(raw_brand: str | None) -> str | None:
    if not raw_brand:
        return None
    s = _clean_text(raw_brand).replace("\u2019", "'")
    if not s:
        return None
    return _BRAND_CANONICAL.get(s.lower(), s)


def _resolve_origin(raw_origin: str | None) -> tuple[str | None, str | None]:
    if not raw_origin:
        return None, None
    cand = _clean_text(raw_origin).strip(" .,;|")
    if not cand:
        return None, None
    stripped = re.sub(r"^vang\s+", "", cand, flags=re.I).strip()
    stripped_no_paren = re.sub(r"\s*\([^)]*\)\s*", "", stripped).strip().lower()
    if stripped_no_paren in _ORIGIN_EXTRA_ISO2:
        return _ORIGIN_EXTRA_ISO2[stripped_no_paren], cand
    code = resolve_manufacturing_origin_iso2(stripped)
    return (code, cand) if code is not None else (None, None)


def _classify_category(name: str, cats: list[str], short_desc: str = "") -> str:
    low = name.lower()
    cat_low = {c.lower() for c in cats}
    desc_low = _clean_text(re.sub(r"<[^>]+>", " ", short_desc)).lower()
    if (
        cat_low & _GLASSWARE_CATS
        or re.search(
            r"(?:^ly\s+(?:vang|uống|pha\s+lê|rượu|champagne|whisky|cocktail|rona|zalto)|bình\s+thở|bình\s+chiết|decanter|dụng\s+cụ\s+mở|^mở\s+(?:champagne|vang)|^set\s+mở\s+vang|tủ\s+(?:bảo\s+quản|rượu)|coravin|phễu\s+lọc|bi\s+rửa\s+bình|kim\s+chiết|nắp\s+đậy)",
            low,
        )
        or ("hộp quà" in low and "ly " in desc_low and not re.search(r"(?:chai\s+rượu|chai\s+vang|whisky|rượu\s+vang|rượu\s+mạnh)", desc_low))
    ):
        return "kitchen_equipment"
    if (
        "nước khoáng" in cat_low
        or "rượu vang không cồn" in cat_low
        or re.search(r"(?:nước\s+khoáng|không\s+cồn|\b0(?:\.0)?%\b|non[- ]alcohol|de[- ]alcoholi[sz]ed)", low)
    ):
        return "beverage_rtd"
    if "trà" in cat_low or re.search(r"^trà\s+", low):
        return "coffee_tea"
    if (
        "bánh bỉ jules destrooper" in cat_low
        or "bánh nhập khẩu" in cat_low
        or "jacobsens bakery" in cat_low
        or re.search(r"^bánh\s+(?:bỉ|quy\s+bơ)\b", low)
    ):
        return "bread_bakery"
    if "mật ong manuka" in cat_low or re.search(r"^mật\s+ong\b", low):
        return "other_packaged"
    return "alcohol_spirits"


def _to_canonical_ml_or_g(qty: Decimal, raw_unit: str) -> tuple[Decimal, str]:
    ru = raw_unit.lower()
    if ru == "cl":
        return qty * Decimal("10"), "ml"
    if ru == "ml":
        return qty, "ml"
    if ru in ("l", "lit", "lít"):
        return qty * Decimal("1000"), "ml"
    if ru == "kg":
        return qty * Decimal("1000"), "g"
    return qty, "g"


def _to_base_vol_tuple(qty: Decimal, raw_unit: str, *, unify_volume_ml: bool = False) -> tuple[str, str]:
    ru = raw_unit.lower()
    if ru == "cl":
        return _fmt_dec(qty * Decimal("10")), "ml"
    if ru == "ml":
        return _fmt_dec(qty), "ml"
    if ru in ("l", "lit", "lít"):
        if unify_volume_ml:
            return _fmt_dec(qty * Decimal("1000")), "ml"
        return _fmt_dec(qty), "l"
    if ru == "kg":
        return _fmt_dec(qty), "kg"
    return _fmt_dec(qty), "g"


def _parse_single_vol(text: str | None, *, unify_volume_ml: bool = False) -> tuple[Decimal, str] | None:
    if not text:
        return None
    m = _VOL_RE.match(_clean_text(text))
    if not m:
        return None
    qty = Decimal(m.group(1).replace(",", "."))
    if qty < Decimal("0.001"):
        return None
    val_s, u_s = _to_base_vol_tuple(qty, m.group(2), unify_volume_ml=unify_volume_ml)
    return Decimal(val_s), u_s


def _parse_unit_and_content(
    name: str,
    raw_vol: str | None,
    category_code: str,
    *,
    cats: list[str] | None = None,
    raw_sku: str = "",
) -> tuple[str, str | None, str | None]:
    low = name.lower()
    cat_low = {c.lower() for c in (cats or [])}
    if category_code == "kitchen_equipment":
        if re.search(r"(?:\bset\b|\bbộ\b)", low) or "set ly" in cat_low:
            return "set", None, None
        if re.search(r"^hộp\s+\d+", low):
            return "box", None, None
        return "pcs", None, None
    if is_empty_container_or_machine(name):
        return "pcs", None, None

    unify_ml = category_code in ("alcohol_spirits", "beverage_rtd")

    # Resolve attribute volume (supports identical synonyms like "1.5L Luminous, 1500ml", rejects multi-size like "3000ml, 750ml").
    attr_vol: tuple[Decimal, str] | None = None
    if raw_vol:
        parts = [_parse_single_vol(p, unify_volume_ml=unify_ml) for p in raw_vol.split(",") if p.strip()]
        valid = [p for p in parts if p is not None]
        if len(valid) == len(parts) and valid:
            norms = {
                (p[0] * (Decimal("1000") if p[1] in ("l", "kg") else Decimal("1")), "ml" if p[1] in ("ml", "l") else "g")
                for p in valid
            }
            if len(norms) == 1:
                attr_vol = valid[0]

    # Parse unambiguous single volume/weight token from product title.
    title_matches = _TITLE_VOL_RE.findall(name)
    title_vol: tuple[Decimal, str] | None = None
    title_raw_token: str | None = None
    if len(title_matches) == 1:
        tq, tu = title_matches[0]
        if Decimal(tq.replace(",", ".")) >= Decimal("0.001"):
            tv_s, tu_s = _to_base_vol_tuple(Decimal(tq.replace(",", ".")), tu, unify_volume_ml=unify_ml)
            title_vol = (Decimal(tv_s), tu_s)
            title_raw_token = f"{tq}{tu}".lower().replace(",", ".")

    # If title and SKU agree on a magnum/format volume that contradicts copy-pasted pa_dung-tich, trust title+SKU.
    if attr_vol and title_vol and title_raw_token:
        an = _to_canonical_ml_or_g(attr_vol[0], attr_vol[1])
        tn = _to_canonical_ml_or_g(title_vol[0], title_vol[1])
        if an != tn and title_raw_token in raw_sku.lower():
            attr_vol = title_vol

    # Multi-pack biscuits (e.g. "Hộp 6 Gói 18G" -> box, 108 g).
    mp = _MULTIPACK_RE.search(name)
    if mp and category_code in ("bread_bakery", "coffee_tea", "other_packaged"):
        cnt = int(mp.group(1))
        qty = Decimal(mp.group(2).replace(",", ".")) * cnt
        if qty >= Decimal("0.001"):
            val_s, u_s = _to_base_vol_tuple(qty, mp.group(3))
            unit = "box" if "hộp" in low else "pack"
            return unit, val_s, u_s

    # Multi-bottle sets / gift boxes (e.g. "BST 6 chai ... 750ml" -> set, 4500 ml).
    bm = _BST_BOTTLES_RE.search(name)
    if bm and category_code in ("alcohol_spirits", "beverage_rtd"):
        cnt = int(bm.group(1))
        unit = "set" if (low.startswith(("bst ", "combo ", "set ")) or "ly " in low) else "box"
        if attr_vol and cnt >= 2 and "ly " not in low and "xô đá" not in low:
            total_qty = attr_vol[0] * cnt
            return unit, _fmt_dec(total_qty), attr_vol[1]
        return unit, None, None

    if category_code == "bread_bakery":
        unit = "box"
    elif category_code == "coffee_tea":
        unit = "box"
    elif category_code == "other_packaged":
        unit = "jar" if "mật ong" in low else "pack"
    elif re.search(r"\blon\b", low):
        unit = "can"
    elif "bịch" in low:
        unit = "bag"
    elif low.startswith("hộp quà tặng"):
        unit = "box"
    else:
        unit = "bottle"

    if attr_vol:
        return unit, _fmt_dec(attr_vol[0]), attr_vol[1]
    if title_vol:
        return unit, _fmt_dec(title_vol[0]), title_vol[1]
    return unit, None, None


class WinecellarAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records from https://winecellar.vn (HAN, HCM, DAD)."""

    source_platform = "winecellar"
    source_type = SourceType.PUBLIC_WEB_API
    # Verified on 3/3 live product pages: "Giá sản phẩm đã bao gồm VAT" (no VAT % stated).
    source_price_includes_vat = True

    def __init__(self, *, region: str = "HAN", fetched_at: datetime | None = None) -> None:
        self.region = region.upper()
        if self.region not in WINECELLAR_SUPPLIERS:
            raise ValueError(f"Unsupported region for WinecellarAdapter: {region!r}")
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        pid = str(raw_record["id"])
        name = _clean_text(raw_record.get("name"))
        cats = [_clean_text(c.get("name")) for c in (raw_record.get("categories") or []) if c.get("name")]
        brand = _normalize_brand(_get_brand_attr(raw_record, name))
        origin_iso, origin_region = _resolve_origin(_get_attr(raw_record, "pa_quoc-gia"))
        raw_vol = _get_attr(raw_record, "pa_dung-tich") or _get_attr(raw_record, "pa_khoi-luong-tinh")
        raw_sku = _clean_text(raw_record.get("sku"))
        category_code = _classify_category(name, cats, str(raw_record.get("short_description") or ""))
        unit, nc_val, nc_unit = _parse_unit_and_content(name, raw_vol, category_code, cats=cats, raw_sku=raw_sku)

        prices = raw_record.get("prices") or {}
        p_str = str(prices.get("price") or "").strip()
        minor = int(prices.get("currency_minor_unit") or 0)
        raw_price: str | None = None
        if p_str:
            p_dec = Decimal(p_str) / (Decimal(10) ** minor)
            if p_dec > 0:
                raw_price = _fmt_dec(p_dec)

        sku = raw_sku if raw_sku else f"WCL-{pid}"
        url = _clean_text(raw_record.get("permalink")) or "https://winecellar.vn"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        supplier = WINECELLAR_SUPPLIERS[self.region]
        platform = _REGION_PLATFORMS[self.region]

        return {
            "supplier": supplier,
            "distributor": supplier,
            "category_code": category_code,
            "product_name": name,
            "is_packaged": True,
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
                "raw_category": " > ".join(cats[:2]) if cats else None,
                "url": url,
                "api_endpoint": "https://winecellar.vn/wp-json/wc/store/v1/products",
                "price_includes_vat": True,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
