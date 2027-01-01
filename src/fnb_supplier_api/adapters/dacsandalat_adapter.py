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

# Verified directly from https://dacsandalat.com.vn/lien-he/
# HCM branch: 851 Trường Chinh, P. Tây Thạnh, TP.HCM (Tel: 028.3888.4688)
# 0 public VAT disclosure -> price_includes_vat=None (SP-02).
DACSANDALAT_SUPPLIER: dict[str, Any] = {
    "name": "CÔNG TY TNHH DALAVI (dacsandalat.com.vn)",
    "supplier_role": "producer",
    "city_code": "HCM",
    "address": "851 Trường Chinh, Phường Tây Thạnh, TP. Hồ Chí Minh",
    "phone": "+84914107107",
    "secondary_phones": ["+842838884688", "+842633814814", "+842633798888"],
    "website_url": "https://dacsandalat.com.vn",
    "source_platform": "dacsandalat",
    "source_supplier_id": "dacsandalat-hcm",
}


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_dacsandalat_non_fnb(name: str) -> bool:
    return "hoa bất tử" in name.lower()


def _classify_category(name: str, cats: list[str]) -> tuple[str, bool | None]:
    low = name.lower()
    cl = " ".join(cats).lower()
    if "đông lạnh" in cl or "cấp đông" in low or "đông lạnh" in low:
        return "frozen_produce", True
    if "bột" in cl or "bột " in low:
        return "other_packaged", True
    if "đồ uống" in cl or "trà" in cl or "cafe" in low or "cà phê" in low or "nước cốt" in low:
        if "dầu " in low:
            return "cooking_oil", True
        return "coffee_tea" if ("trà" in low or "cafe" in low or "cà phê" in low) else "beverage_rtd", True
    if "sấy" in cl or "sấy" in low or "mứt" in low or "quà tết" in cl or "đặc sản việt" in cl or "mật ong" in low:
        return "other_packaged", True
    if "nông sản tươi" in cl:
        if any(k in low for k in ("dâu tây", "dâu tằm", "dâu mỹ", "sung mỹ", "quả sung", "tầm bóp", "thù lù", "chanh dây", "bơ", "hồng", "táo", "cam", "dưa", "mít", "chuối", "xoài", "phúc bồn tử")):
            return "fresh_fruit", False
        return "fresh_vegetable", False
    return "other_packaged", True


def _extract_packaged_brand(name: str, cats: list[str], desc_text: str) -> str | None:
    cl = " ".join(cats).lower()
    nl = name.lower()
    dl = desc_text.lower()
    # Third-party Dalahouse (DALA GROUP) freeze-dried vegetable powders — NEVER mislabel DaLaVi!
    if "bột rau củ quả sấy lạnh" in cl or "dalahouse" in nl or "dala group" in dl or "dalahouse" in dl:
        return "Dalahouse"
    # Exclude pure seller/contact boilerplate SKUs (DSDL-16904, 16980? No! Checker 3 verified Dầu hạt mắc ca photo has DaLaVi®!)
    if "dầu hạt mắc ca" in nl:
        return "DaLaVi"
    if re.search(r"/\s*dalavi\s*/", dl) or "thương hiệu: dalavi" in dl or "do dalavi sản xuất" in dl or "quy trình dalavi sản xuất" in dl or "dalavi" in nl:
        return "DaLaVi"
    if any(k in nl for k in ("sữa chua sấy thăng hoa", "khoai lang sấy dẻo", "trà bồ công anh", "chuối sấy giòn", "khoai lang vàng sấy mật ong", "hạt điều rang muối")):
        return "DaLaVi"
    return None


def _parse_unit_and_content(text: str) -> tuple[str, str | None, str | None]:
    low = text.lower().strip()
    m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", low)
    if m_kg:
        val_s = m_kg.group(1).replace(",", ".")
        unit = "kg" if Decimal(val_s) == Decimal("1") else "pack"
        return unit, val_s, "kg"
    m_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\b", low)
    if m_ml:
        return "bottle", m_ml.group(1).replace(",", "."), "ml"
    m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", low)
    if m_g:
        unit = "box" if "hộp" in low else ("jar" if "hũ" in low else "pack")
        return unit, m_g.group(1).replace(",", "."), "g"
    return "pcs", None, None


class DacSanDaLatAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records (including variations) from https://dacsandalat.com.vn."""

    source_platform = "dacsandalat"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payloads_for_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        base_name = _clean_text(raw_record.get("name"))
        cats = [_clean_text(c.get("name")) for c in (raw_record.get("categories") or []) if c.get("name")]
        raw_cat = " > ".join(cats) if cats else None
        url = str(raw_record.get("permalink") or f"https://dacsandalat.com.vn/?p={pid}").strip()
        desc_text = _clean_text(str(raw_record.get("short_description") or "") + " " + str(raw_record.get("description") or ""))
        category_code, is_packaged = _classify_category(base_name, cats)

        pkg_brand = _extract_packaged_brand(base_name, cats, desc_text) if is_packaged is True else None
        brand_status = "branded" if pkg_brand else "unbranded"

        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        vdetails = raw_record.get("_variations_detail") or []
        targets = vdetails if vdetails else [raw_record]
        out: list[dict[str, Any]] = []
        for t in targets:
            is_var = t is not raw_record
            tid = str(t["id"])
            vlabel = _clean_text(re.sub(r"^[^:]+:\s*", "", str(t.get("variation") or ""))) if is_var else ""
            name = f"{base_name} - {vlabel}" if vlabel else base_name
            unit, nc_val, nc_unit = _parse_unit_and_content(vlabel if vlabel else base_name)
            if unit == "pcs" and vlabel:
                unit, nc_val, nc_unit = _parse_unit_and_content(base_name)
            if unit == "pcs":
                m_spec = re.search(r"(?:quy\s*cách(?:\s*gói)?|khối\s*lượng\s*tịnh)\s*[:\-]\s*([^.;\n]{2,35})", desc_text, re.I)
                if m_spec:
                    unit, nc_val, nc_unit = _parse_unit_and_content(m_spec.group(1))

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

            sku = f"DSDL-{pid}-{tid}" if is_var else f"DSDL-{pid}"
            out.append(
                {
                    "supplier": DACSANDALAT_SUPPLIER,
                    "distributor": DACSANDALAT_SUPPLIER,
                    "category_code": category_code,
                    "product_name": name,
                    "is_packaged": is_packaged,
                    "brand_status": brand_status,
                    "brand": pkg_brand,
                    "unit": unit,
                    "net_content_value": nc_val,
                    "net_content_unit": nc_unit,
                    "vat_status": None,
                    "vat_rate": None,
                    "origin_country": None,
                    "origin_region": None,
                    "source": {
                        "platform": "dacsandalat_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": sku,
                        "raw_category": raw_cat,
                        "url": url,
                        "api_endpoint": "https://dacsandalat.com.vn/wp-json/wc/store/v1/products",
                        "price_includes_vat": None,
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
