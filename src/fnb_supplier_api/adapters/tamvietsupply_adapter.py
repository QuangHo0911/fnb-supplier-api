from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter, resolve_manufacturing_origin_iso2

# Verified public distributor contact details from https://tamvietsupply.vn/chinh-sach-thanh-toan/ & homepage
TAMVIETSUPPLY_DISTRIBUTOR: dict[str, Any] = {
    "name": "Công ty TNHH Thương Mại MITC (Tâm Việt Supply)",
    "supplier_role": "distributor",
    "city_code": "HCM",
    "address": "153/12/29 Nguyễn Thông, Phường Nhiêu Lộc, TP.HCM",
    "phone": "+84902527600",
    "secondary_phones": [],
    "website_url": "https://tamvietsupply.vn",
    "source_platform": "tamvietsupply",
    "source_supplier_id": "tamvietsupply-hcm",
}

_ORIGIN_LINE_RE = re.compile(r"xuất\s*xứ\s*:\s*([^\n<|•]+)", re.IGNORECASE)
_LIT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:lít|l)\b", re.IGNORECASE)
_ML_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*ml\b", re.IGNORECASE)
_KG_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*kg\b", re.IGNORECASE)

_TITLE_BRAND_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pat, re.IGNORECASE), canonical)
    for pat, canonical in (
        (r"\bkongkam\b", "KongKam"),
        (r"\bgoodmaid\b", "Goodmaid PRO"),
        (r"\bultra\s*chem\s+labs\b", "Ultra Chem Labs"),
        (r"\bultra\s*chem\s+korea\b|\bkorea\s+ultra\s+chem\b", "UltraChem Korea"),
        (r"\bultra\s+trade\b", "Ultra Trade"),
    )
)

_BODY_MFG_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pat, re.IGNORECASE), canonical)
    for pat, canonical in (
        (r"\bhb\s+global\b", "KongKam"),
        (r"\bgoodmaid\s+chemicals?\b|\bgoodmaid\s+pro\b", "Goodmaid PRO"),
        (r"\bultra\s*chem\s+labs\b", "Ultra Chem Labs"),
        (r"\bultra\s*chem\s+korea\b|\bkorea\s+ultra\s+chem\b", "UltraChem Korea"),
        (r"\bultra\s+trade\s+co\b", "Ultra Trade"),
    )
)


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>", "\n", raw, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    return unicodedata.normalize("NFC", html.unescape(text)).replace("\xa0", " ")


def _clean_text(raw: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")).strip()


def _detect_brand(title: str, full_txt: str) -> str | None:
    # Check title FIRST, then explicit legal/manufacturer names in body (avoids cross-reference leaks like "thay vì KongKam").
    for pat, canonical in _TITLE_BRAND_PATTERNS:
        if pat.search(title):
            return canonical
    for pat, canonical in _BODY_MFG_PATTERNS:
        if pat.search(full_txt):
            return canonical
    return None


_BRAND_STRIP_RE = re.compile(
    r"(?:ultra\s*chem\s+(?:korea|labs)|korea\s+ultra\s+chem|ultra\s+trade\s+co\.?,?\s*ltd\.?)",
    re.IGNORECASE,
)
_EXPLICIT_ORIGIN_PHRASE_RE = re.compile(r"\b(MADE\s+IN\s+KOREA|KOREA|Hàn\s+Quốc|Malaysia)\b", re.IGNORECASE)


def _detect_origin(title: str, full_txt: str, brand: str | None) -> tuple[str | None, str | None]:
    m = _ORIGIN_LINE_RE.search(full_txt)
    if m:
        region_raw = re.sub(r"\s+", " ", m.group(1)).strip(" .;,—–-")[:160]
        if region_raw:
            iso = resolve_manufacturing_origin_iso2(region_raw)
            if iso is None and re.search(r"hàn\s+quốc|korea|ultrachem\s+korea", region_raw, re.IGNORECASE):
                iso = "KR"
            return iso, region_raw
    # Strip brand names before scanning prose so "Ultra Chem Korea" does NOT fabricate origin="KR"!
    scrubbed = _BRAND_STRIP_RE.sub(" ", f"{title}\n{full_txt}")
    mo = _EXPLICIT_ORIGIN_PHRASE_RE.search(scrubbed)
    if mo:
        raw_tok = mo.group(1).strip()
        iso = "MY" if raw_tok.lower() == "malaysia" else "KR"
        return iso, raw_tok
    return None, None


def _parse_pack(title: str, variation_label: str | None, full_txt: str) -> tuple[str, float | None, str | None]:
    is_powder = bool(re.search(r"^bột\s+", title.strip(), re.IGNORECASE))
    src = variation_label or ""
    if not src:
        m_spec = re.search(r"(?:quy\s*cách|đóng\s*gói|dung\s*tích)\s*:\s*([^\n|•]{1,60})", full_txt, re.IGNORECASE)
        src = m_spec.group(1) if m_spec else ""

    sl = src.lower()
    unit = "pail" if "can" in sl else ("bottle" if "ml" in sl else "pail")

    if is_powder:
        mk = _KG_RE.search(src)
        if mk:
            return unit, float(mk.group(1).replace(",", ".")), "kg"

    # Goodmaid PRO Extra Soft uses reused Woo variation "Can 20kg (18.75L)" while spec & label state "Dung tích: 20 Lít".
    if variation_label and "18.75" in variation_label:
        m_override = re.search(r"dung\s*tích\s*:\s*20\s*lít\b", full_txt, re.IGNORECASE)
        if m_override:
            return "pail", 20.0, "l"

    # For liquids, prefer liters (e.g. "Can 20kg (18.75L)" -> 18.75 l, "Can 20 lít" -> 20 l).
    ml_lit = _LIT_RE.search(src)
    if ml_lit:
        return unit, float(ml_lit.group(1).replace(",", ".")), "l"
    mm = _ML_RE.search(src)
    if mm:
        return ("bottle" if "can" not in sl else "pail"), float(mm.group(1).replace(",", ".")), "ml"
    mk = _KG_RE.search(src)
    if mk:
        return unit, float(mk.group(1).replace(",", ".")), "kg"
    return unit, None, None


class TamVietSupplyAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records (simple + variations) from https://tamvietsupply.vn (TP.HCM)."""

    source_platform = "tamvietsupply"
    source_type = SourceType.PUBLIC_WEB_API
    # Homepage says "đầy đủ hóa đơn VAT" without stating whether listed prices include/exclude VAT.
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def _build_payload(
        self,
        *,
        record: dict[str, Any],
        parent: dict[str, Any] | None,
    ) -> dict[str, Any]:
        meta_src = parent if parent is not None else record
        rid = str(record["id"])
        base_name = _clean_text(meta_src.get("name") or record.get("name"))
        var_label = _clean_text(record.get("variation")) if parent is not None else ""
        # Strip leading "Trọng lượng:" prefix for cleaner display name while keeping exact pack cue
        var_short = re.sub(r"^trọng\s+lượng\s*:\s*", "", var_label, flags=re.IGNORECASE).strip()
        full_name = f"{base_name} ({var_short})" if var_short else base_name

        short_txt = _strip_html(meta_src.get("short_description"))
        full_txt = short_txt + "\n" + _strip_html(meta_src.get("description"))

        cats = meta_src.get("categories") or []
        cat_names = [_clean_text(c.get("name")) for c in cats if c.get("name")]
        raw_cat = " > ".join(cat_names) if cat_names else None

        brand = _detect_brand(base_name, full_txt)
        brand_status = "branded" if brand else "unbranded"
        origin_iso, origin_region = _detect_origin(base_name, full_txt, brand)

        unit, net_val, net_unit = _parse_pack(base_name, var_short or None, full_txt)

        prices = record.get("prices") or {}
        p_str = str(prices.get("price") or "").strip()
        raw_price: int | None = int(p_str) if p_str.isdigit() and int(p_str) > 0 else None

        sku = _clean_text(record.get("sku")) or f"TVS-{rid}"
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")

        return {
            "supplier": TAMVIETSUPPLY_DISTRIBUTOR,
            "distributor": TAMVIETSUPPLY_DISTRIBUTOR,
            "category_code": "cleaning_supplies",
            "product_name": full_name,
            "is_packaged": True,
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
                "platform": "tamvietsupply_hcm",
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": raw_cat,
                "url": record.get("permalink"),
                "api_endpoint": "https://tamvietsupply.vn/wp-json/wc/store/v1/products",
                "price_includes_vat": None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def to_raw_payloads_for_catalog(
        self,
        parents: list[dict[str, Any]],
        variations: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        parent_map = {int(p["id"]): p for p in parents}
        out: list[dict[str, Any]] = []
        # Emit simple products directly
        for p in parents:
            if p.get("type") != "variable":
                out.append(self._build_payload(record=p, parent=None))
        # Emit every variation as an individual exact-price SKU
        for v in variations:
            parent_id = v.get("parent")
            parent = parent_map.get(int(parent_id)) if parent_id is not None else None
            if parent is None:
                continue
            out.append(self._build_payload(record=v, parent=parent))
        return out

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self._build_payload(record=raw_record, parent=None))
