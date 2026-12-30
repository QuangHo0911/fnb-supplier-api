from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter, resolve_manufacturing_origin_iso2

# Verified from https://redapron.vn/pages/gioi-thieu & footer (ĐKKD 0105228065 NOT stored in phone).
# Note: 91 Xuân Diệu is listed "(Tạm đóng cửa)"; using active flagship branches per city.
REDAPRON_SUPPLIERS: dict[str, dict[str, Any]] = {
    "HAN": {
        "name": "Công ty TNHH Tạp Dề Đỏ (Red Apron) — Hà Nội",
        "supplier_role": "distributor",
        "city_code": "HAN",
        "address": "61 Lý Thái Tổ (Lối vào: 9 Lý Đạo Thành), Hà Nội",
        "phone": "+842432668509",
        "secondary_phones": ["+84936469028", "+842437198337", "+84936376038"],
        "website_url": "https://redapron.vn",
        "source_platform": "redapron",
        "source_supplier_id": "redapron-hn",
    },
    "HCM": {
        "name": "Công ty TNHH Tạp Dề Đỏ (Red Apron) — TP. Hồ Chí Minh",
        "supplier_role": "distributor",
        "city_code": "HCM",
        "address": "2 Chu Mạnh Trinh, TP. Hồ Chí Minh",
        "phone": "+842838228260",
        "secondary_phones": ["+84901825800", "+842838226655", "+84902382912"],
        "website_url": "https://redapron.vn",
        "source_platform": "redapron",
        "source_supplier_id": "redapron-hcm",
    },
    "DAD": {
        "name": "Công ty TNHH Tạp Dề Đỏ (Red Apron) — Đà Nẵng",
        "supplier_role": "distributor",
        "city_code": "DAD",
        "address": "46 Phan Châu Trinh, Hải Châu, Đà Nẵng",
        "phone": "+842363889126",
        "secondary_phones": ["+84904584556"],
        "website_url": "https://redapron.vn",
        "source_platform": "redapron",
        "source_supplier_id": "redapron-dad",
    },
}

_REGION_PLATFORMS = {"HAN": "redapron_hn", "HCM": "redapron_hcm", "DAD": "redapron_dad"}

# Resolves all internal accent/ligature/hyphen/order brand_slug collisions verified on redapron_raw.json.
_CANONICAL_BRAND_BY_SLUG: dict[str, str] = {
    "chateau-canon": "Château Canon",
    "chateau-certan-de-may": "Château Certan de May",
    "chateau-d-yquem": "Château d'Yquem",
    "chateau-du-tertre": "Château du Tertre",
    "chateau-gazin": "Château Gazin",
    "chateau-grand-puy-lacoste": "Château Grand Puy Lacoste",
    "chateau-haut-marbuzet": "Château Haut-Marbuzet",
    "chateau-larrivet-haut-brion": "Château Larrivet Haut Brion",
    "larrivet-haut-brion": "Château Larrivet Haut Brion",
    "chateau-latour": "Château Latour",
    "chateau-leoville-las-cases": "Château Léoville-Las Cases",
    "chateau-les-carmes-haut-brion": "Château Les Carmes Haut-Brion",
    "chateau-margaux": "Château Margaux",
    "chateau-tertre-roteboeuf": "Château Tertre Roteboeuf",
    "domaine-camus-pere-et-fils": "Domaine Camus Père et Fils",
    "domaine-de-l-arlot": "Domaine de l'Arlot",
    "domaine-de-la-romanee-conti": "Domaine de la Romanée-Conti",
    "domaine-des-lambrays": "Domaine des Lambrays",
    "domaine-jaboulet-vercherre": "Domaine Jaboulet-Vercherre",
    "petrus": "Pétrus",
    "vieux-chateau-certan": "Vieux Château Certan",
    # Round 2 HG-BRAND-06 merges (typo, œ ligature, Château/Domaine prefix, word order)
    "sasicaia": "Sassicaia",
    "chateau-l-evangile": "Château L'Evangile",
    "chateau-l-evangile-": "Château L'Evangile",
    "domaine-gros-frere-et-s-ur": "Domaine Gros Frère et Soeur",
    "domaine-gros-frere-et-soeur": "Domaine Gros Frère et Soeur",
    "haut-bailly": "Château Haut-Bailly",
    "haut-bages-liberal": "Château Haut Bages Liberal",
    "branaire-ducru": "Château Branaire-Ducru",
    "brane-cantenac": "Château Brane-Cantenac",
    "calon-segur": "Château Calon Ségur",
    "clerc-milon": "Château Clerc Milon",
    "gruaud-larose": "Château Gruaud-Larose",
    "mont-redon": "Château Mont Redon",
    "poujeaux": "Château Poujeaux",
    "rouget": "Château Rouget",
    "beychevelle": "Château Beychevelle",
    "chateau-beychevelle": "Château Beychevelle",
    "grand-verdus": "Château Grand Verdus",
    "marquis-de-terme": "Château Marquis de Terme",
    "charles-vienot": "Domaine Charles Viénot",
    "domaine-charles-vienot": "Domaine Charles Viénot",
    "jacques-frederic-mugnier": "Domaine Jacques Frederic Mugnier",
    "jean-louis-chave": "Domaine Jean Louis Chave",
    "zind-humbrecht": "Domaine Zind Humbrecht",
    "domaine-r-ampeau": "Domaine Robert Ampeau",
    "leroy-maison": "Leroy",
    "leflaive-olivier": "Olivier Leflaive",
    "chandon-de-briailles-domaine": "Domaine Chandon de Briailles",
    "domaine-lamarche-francois": "Domaine Francois Lamarche",
}

# Verified HG-BRAND-07 overrides where upstream Haravan vendor contradicts title/body_html.
_SKU_BRAND_OVERRIDES: dict[str, str | None] = {
    "0101150.21": "Paolo Scavino",
    "0101189.20": "Francois de Nicolay",
    "0200745.21": "Francois de Nicolay",
    "0901057": "Marques de Riscal",
    "0901058": "Marques de Riscal",
    "0900571.21": "Château Labegorce",
    "0900989.22": "Château Les Carmes Haut-Brion",
    "0900384.23": "Château L'Evangile",
    "0100804": "Château Larrivaux",
    # Corrupted Franken-record on storefront (title Bonneau du Martray vs handle/body Pio Cesare) -> SP-04 quarantine.
    "0902083.01": None,
}

_NON_BRAND_VENDORS = {"mix brands", "red apron", ""}
_ORIGIN_LABEL_RE = re.compile(r"XUẤT\s*XỨ\s*:\s*([^\n.;<]+)", re.I)
_VOLUME_RE = re.compile(r"(?<![a-zA-Z0-9])(\d+(?:[.,]\d+)?)\s*(ml|cl|l|lít|lit|g|gr|kg)(?![a-zA-Z])", re.I)

_EXTRA_ORIGIN_ISO2: tuple[tuple[str, str], ...] = (
    ("chile", "CL"),
    ("chi-lê", "CL"),
    ("argentina", "AR"),
    ("bồ đào nha", "PT"),
    ("portugal", "PT"),
    ("hungary", "HU"),
    ("áo", "AT"),
    ("austria", "AT"),
    ("uruguay", "UY"),
    ("martinique", "FR"),
    ("anh", "GB"),
)


def _clean_text(raw: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")).strip()


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>|</tr>|</div>", "\n", raw, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return unicodedata.normalize("NFC", html.unescape(text)).replace("\xa0", " ")


def _slug_ascii(text: str) -> str:
    folded = text.replace("œ", "oe").replace("Œ", "OE")
    s = unicodedata.normalize("NFKD", folded).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def _fmt_dec(val: Decimal) -> str:
    s = format(val.normalize(), "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def is_redapron_non_fnb(title: str, product_type: str) -> bool:
    pt = (product_type or "").lower().strip()
    low = (title or "").lower()
    return pt == "hộp quà" or "e-gift voucher" in low or "khóa học" in low


def _canonicalize_brand(vendor: str | None) -> str | None:
    cleaned = _clean_text(vendor)
    if not cleaned or cleaned.lower() in _NON_BRAND_VENDORS:
        return None
    sl = _slug_ascii(cleaned)
    return _CANONICAL_BRAND_BY_SLUG.get(sl, cleaned)


def _resolve_origin(title: str, body_text: str) -> tuple[str | None, str | None]:
    om = _ORIGIN_LABEL_RE.search(body_text)
    if om:
        cand = _clean_text(om.group(1)).strip(" .,;|")
        code = resolve_manufacturing_origin_iso2(cand)
        if code is None:
            low = cand.lower()
            for tok, iso in _EXTRA_ORIGIN_ISO2:
                if re.search(rf"(?<!\w){re.escape(tok)}(?!\w)", low):
                    code = iso
                    break
        if code is not None:
            return code, cand
    # Explicit trailing country in title (e.g. "Jean Loret, Cidre Bouche Brut, France", "Martinique").
    for tok, iso in (
        ("france", "FR"), ("martinique", "FR"), ("italy", "IT"), ("italia", "IT"),
        ("spain", "ES"), ("chile", "CL"), ("australia", "AU"), ("argentina", "AR"),
        ("new zealand", "NZ"), ("usa", "US"), ("germany", "DE"), ("portugal", "PT"),
        ("austria", "AT"), ("hungary", "HU"), ("south africa", "ZA"), ("scotland", "GB"),
    ):
        if re.search(rf",\s*{re.escape(tok)}\s*(?:\d{{4}})?$", title.strip(), re.I):
            return iso, tok.title()
    return None, None


def _classify_category(title: str, product_type: str) -> str:
    low = title.lower()
    pt = (product_type or "").lower().strip()
    if pt == "hộp quà" or "e-gift voucher" in low:
        return "office_household"
    if "candied cherries" in low:
        return "canned_veg_fruit"
    if "sucre de canne sirop" in low or "syrup" in low and pt == "sản phẩm khác":
        return "syrup_puree"
    if "bottega zero" in low or "nồng độ dưới 0.5%" in low:
        return "beverage_rtd"
    return "alcohol_spirits"


def _parse_unit_and_content(title: str, product_type: str) -> tuple[str, str | None, str | None]:
    low = title.lower()
    pt = (product_type or "").lower().strip()
    is_combo = pt in ("combo rượu vang", "giỏ quà tết", "set quà") or low.startswith("combo rượu vang")
    unit = "jar" if "glass jar" in low else ("pack" if is_combo else "bottle")
    if is_combo:
        return unit, None, None
    matches = list(_VOLUME_RE.finditer(title))
    if not matches:
        return unit, None, None
    # Use the explicit bottle volume match (preferring last match when vintage/ABV appear earlier? Filter plausible bottle sizes).
    for m in reversed(matches):
        qty = Decimal(m.group(1).replace(",", "."))
        raw_u = m.group(2).lower()
        if raw_u == "cl":
            return unit, _fmt_dec(qty * Decimal("10")), "ml"
        if raw_u == "ml":
            return unit, _fmt_dec(qty), "ml"
        if raw_u in ("l", "lit", "lít"):
            if qty <= Decimal("30"):
                return unit, _fmt_dec(qty), "l"
        if raw_u in ("g", "gr"):
            return unit, _fmt_dec(qty), "g"
        if raw_u == "kg":
            return unit, _fmt_dec(qty), "kg"
    return unit, None, None


class RedapronAdapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records from https://redapron.vn (HAN, HCM, DAD)."""

    source_platform = "redapron"
    source_type = SourceType.PUBLIC_WEB_API
    # Verified on 5/5 live product pages: "Giá sản phẩm đã bao gồm VAT (có hỗ trợ xuất hóa đơn đỏ)" (no VAT % stated).
    source_price_includes_vat = True

    def __init__(self, *, region: str = "HAN", fetched_at: datetime | None = None) -> None:
        self.region = region.upper()
        if self.region not in REDAPRON_SUPPLIERS:
            raise ValueError(f"Unsupported region for RedapronAdapter: {region!r}")
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payloads_for_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        base_title = _clean_text(raw_record.get("title"))
        handle = _clean_text(raw_record.get("handle"))
        product_type = _clean_text(raw_record.get("product_type"))
        vendor = _clean_text(raw_record.get("vendor"))
        url = f"https://redapron.vn/products/{handle}" if handle else "https://redapron.vn"
        body_text = _strip_html(raw_record.get("body_html"))

        brand = _canonicalize_brand(vendor)
        category_code = _classify_category(base_title, product_type)
        unit, nc_val, nc_unit = _parse_unit_and_content(base_title, product_type)
        origin_iso, origin_region = _resolve_origin(base_title, body_text)
        supplier = REDAPRON_SUPPLIERS[self.region]
        platform = _REGION_PLATFORMS[self.region]
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        payloads: list[dict[str, Any]] = []
        for v in raw_record.get("variants") or []:
            vid = str(v["id"])
            vt = _clean_text(v.get("title"))
            name = base_title if (not vt or vt.lower() in ("default title", base_title.lower())) else f"{base_title} ({vt})"
            raw_sku = _clean_text(v.get("sku"))
            sku = raw_sku if raw_sku else f"RA-{pid}-V{vid}"
            eff_brand = _SKU_BRAND_OVERRIDES[sku] if sku in _SKU_BRAND_OVERRIDES else brand
            p_raw = v.get("price")
            raw_price: int | None = int(round(float(p_raw))) if (p_raw is not None and float(p_raw) > 0) else None

            payloads.append(
                {
                    "supplier": supplier,
                    "distributor": supplier,
                    "category_code": category_code,
                    "product_name": name,
                    "is_packaged": True,
                    "brand_status": "branded" if eff_brand else "unbranded",
                    "brand": eff_brand,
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
                        "raw_category": product_type or None,
                        "url": url,
                        "api_endpoint": "https://redapron.vn/collections/all/products.json",
                        "price_includes_vat": True,
                        "raw_price": raw_price,
                        "fetched_at": fetched_iso,
                        "http_status": 200,
                    },
                }
            )
        return payloads

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        return self.to_raw_payloads_for_product(raw_record)[0]

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
