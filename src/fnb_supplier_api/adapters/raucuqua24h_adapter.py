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

# Verified live in browser on https://raucuqua24h.com:
# - Hợp tác xã Nông nghiệp G27 (Mã số HTX: 5801555997)
# - HCM pickup/delivery point: D0.02, Cổng 3, Block D, Chung cư EhomeS, Phú Hữu (Quận 9 cũ), TP.HCM
# - Primary phone: +84898614268 | Wholesale/B2B phone: +84386573068
# - Split VAT verified live on /chinh-sach-gia-thanh-toan vs DKG/VHP product pages:
#   * Site-wide default (/chinh-sach-gia-thanh-toan): "Giá đã gồm thuế giá trị gia tăng (nếu có)." -> True
#   * Per-product override on Korean ginseng/VHP distributor items (132 parents): "chưa bao gồm VAT" -> False
RAUCUQUA24H_SUPPLIER: dict[str, Any] = {
    "name": "Rau Củ Quả 24h (Hợp tác xã Nông nghiệp G27)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "D0.02, Cổng 3, Block D, Chung cư EhomeS, Phú Hữu, TP. Hồ Chí Minh",
    "phone": "+84898614268",
    "secondary_phones": ["+84386573068"],
    "website_url": "https://raucuqua24h.com",
    "source_platform": "raucuqua24h",
    "source_supplier_id": "raucuqua24h-hcm",
}

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\bviệt nam\b|\bvietnam\b|\bđà lạt\b|\bcầu đất\b|\btrạm hành\b|\blâm đồng\b|\bphước hải\b|\bbảo lộc\b", "VN"),
    (r"\bhàn quốc\b|\bkorean?\b", "KR"),
    (r"\bnhật bản\b|\bnhật\b|\bjapan\b", "JP"),
    (r"\bđài loan\b|\btaiwan\b", "TW"),
    (r"\btrung quốc\b|\bchina\b", "CN"),
    (r"\bthái lan\b|\bthailand\b", "TH"),
    (r"\búc\b|\baustralia\b", "AU"),
    (r"\bmỹ\b|\busa\b|\bhoa kỳ\b", "US"),
)

_VENDOR_ALIASES: dict[str, str] = {
    "daedong korea ginseng (dkg)": "Daedong Korea Ginseng",
    "tằng vĩnh an": "Tằng Vĩnh An",
    "cosmax nbt": "Cosmax NBT",
    "korean ginseng lab": "Korean Ginseng Lab",
    "vhp ginseng": "VHP Ginseng",
    "nonghuyp": "Nonghuyp",
}

_KR_VENDORS: frozenset[str] = frozenset(
    {
        "daedong korea ginseng (dkg)",
        "korean ginseng lab",
        "cosmax nbt",
        "vhp ginseng",
        "nonghuyp",
    }
)

_PACKAGED_PTYPES: frozenset[str] = frozenset(
    {
        "set quà sâm hàn quốc",
        "trà ô long - matcha",
        "nước hồng sâm, thạch sâm",
        "hồng sâm củ khô, thái lát",
        "hắc sâm hàn quốc",
        "thái cực sâm",
        "trà sâm, kẹo sâm",
        "linh chi, đông trùng, táo đỏ",
        "sâm tẩm mật ong",
        "cao hồng sâm",
        "hồng sâm trẻ em",
    }
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_raucuqua24h_non_fnb(name: str, raw_cat: str | None, *, summary: str | None = None, content: str | None = None) -> bool:
    pt = (raw_cat or "").strip().lower()
    low = name.lower()
    if pt == "viên uống, thông đỏ":
        return True
    if any(
        k in low
        for k in (
            "viên uống",
            "tinh dầu thông đỏ",
            "túi giấy",
            "nước rửa chén",
            "xà phòng",
            "quả bồ kết",
            "lá xông giải cảm",
            "cây ngũ trảo",
            "sa-nmn",
            "sa nmn",
        )
    ):
        return True
    # Gift sets containing discarded capsule supplements (e.g. SA-NMN 15000).
    if pt == "set quà sâm hàn quốc":
        extra = f"{_clean_text(summary)} {_clean_text(content)}".lower()
        if any(k in extra for k in ("viên uống", "sa-nmn", "sa nmn")):
            return True
    return False


def _extract_price_includes_vat(summary: str | None, content: str | None, vendor: str) -> bool:
    blob = f"{_clean_text(summary)} {_clean_text(content)}".lower()
    if "chưa bao gồm vat" in blob or "chưa gồm vat" in blob or "nhà phân phối vhp" in blob:
        return False
    if vendor.strip().lower() in _KR_VENDORS:
        return False
    return True


def _extract_origin(name: str, raw_cat: str, vendor: str, content: str | None) -> str | None:
    vl = vendor.strip().lower()
    if vl == "tằng vĩnh an":
        return "VN"
    if vl in _KR_VENDORS:
        return "KR"
    pt = raw_cat.strip().lower()
    if "hàn quốc" in pt:
        return "KR"
    low = re.sub(
        r"khoai\s+lang\s+nhật|bí\s+đỏ\s+nhật|bí\s+mỹ|bắp\s+mỹ|xà\s+lách\s+mỹ|nam\s+mỹ|mỹ\s+nhân|"
        r"đậu\s+nành\s+lông\s+nhật|đậu\s+cove\s+nhật|dưa\s+chuột\s+nhật|dưa\s+leo\s+nhật|"
        r"cà\s+chua\s+mỹ|cải\s+thảo\s+hàn\s+quốc|ớt\s+nhăn\s+hàn\s+quốc|dưa\s+lưới\s+đài\s+loan|"
        r"nấm\s+(?:linh\s+chi(?:\s+\w+){0,2}|kim\s+châm)\s+hàn\s+quốc|"
        r"táo\s+mỹ|nếp\s+nhật|sinh\s+nhật|giống\s+(?:nhật|mỹ|úc|hàn|đài\s*loan|trung\s*quốc|thái)",
        " ",
        name.lower(),
    )
    found = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, low)))
    if len(found) == 1:
        return found[0]
    if content:
        m = re.search(r"xuất\s*xứ\s*[:\-]\s*([^\n\r.,;|]{2,35})", _clean_text(content), re.I)
        if m:
            f2 = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, m.group(1).lower())))
            if len(f2) == 1:
                return f2[0]
    return None


def _classify_category(name: str, ptype: str, vendor: str) -> tuple[str, bool]:
    low = name.lower()
    pt = ptype.strip().lower()

    if pt == "trà ô long - matcha" or pt == "trà sâm, kẹo sâm":
        return ("coffee_tea" if "kẹo" not in low else "other_packaged"), True
    if pt in _PACKAGED_PTYPES:
        if pt in ("nước hồng sâm, thạch sâm", "hắc sâm hàn quốc", "linh chi, đông trùng, táo đỏ"):
            if any(k in low for k in ("nước ", "dạng nước", "tinh chất")) and "thạch" not in low:
                return "beverage_rtd", True
        return "other_packaged", True
    if pt == "bách hóa online":
        if any(k in low for k in ("trứng vịt muối", "trứng bắc thảo")):
            return "other_packaged", True
        if "trứng " in low:
            return "fresh_egg", False
        if "chả cá" in low:
            return "processed_seafood", True
        if "hủ tíu" in low or "phở khô" in low:
            return "noodle_pasta", True
        if "mật ong" in low:
            return "sugar_sweetener", True
        return "other_packaged", True
    if pt == "trái cây":
        if any(k in low for k in ("bắp mỹ", "bắp nếp")):
            return "fresh_vegetable", False
        if any(k in low for k in ("hồng treo gió", "hồng sấy dẻo", "bộ đôi quà hồng", "bộ ba hồng")):
            return "other_packaged", True
        return "fresh_fruit", False
    if pt == "nấm - măng":
        if any(k in low for k in ("nấm hương khô", "nấm đông cô khô", "mộc nhĩ", "nấm mèo khô", "măng khô")):
            return "other_packaged", True
        return "fresh_mushroom", False
    if pt == "đậu, hạt":
        if " khô" in low:
            return "dried_legume_nut", True
        return "fresh_vegetable", False
    if pt == "củ quả hạt gia vị":
        if "bột nghệ" in low:
            return "flour_starch", True
        if "tiêu " in low:
            if "tươi" in low or "tiêu xanh" in low:
                return "fresh_herb", False
            return "pepper", True
        return "fresh_vegetable", False
    if pt == "rau thơm, rau gia vị":
        return "fresh_herb", False
    if pt in ("sản phẩm sơ chế", "rau ăn bông") and any(k in low for k in ("muối khô", "bông atiso khô")):
        return "other_packaged", True
    if pt in ("sản phẩm sơ chế", "rau ăn lá", "rau ăn quả", "các loại củ - khoai", "quả cà chua, ớt", "rau rừng - cây thảo dược", "rau ăn bông", "combo dinh dưỡng"):
        return "fresh_vegetable", False
    return "fresh_vegetable", False


def _extract_brand(name: str, vendor: str, *, is_packaged: bool) -> tuple[str, str | None]:
    if not is_packaged:
        return "unbranded", None
    v_clean = vendor.strip()
    vl = v_clean.lower()
    if vl in _VENDOR_ALIASES:
        return "branded", _VENDOR_ALIASES[vl]
    if v_clean and vl != "g27 green farm":
        return "branded", v_clean
    if "daedong" in name.lower():
        return "branded", "Daedong Korea Ginseng"
    return "unbranded", None


def _parse_unit_and_content(name: str, variant_title: str, variant_unit: str | None, *, is_packaged: bool) -> tuple[str, str | None, str | None]:
    vt = _clean_text(variant_title).lower()
    vu = _clean_text(variant_unit).lower()
    nm = _clean_text(name).lower()
    has_vt = bool(vt and vt != "default title")
    cands = [x for x in (vt if has_vt else "", nm) if x]

    for cand in cands:
        # Multi-pack e.g. "2 hộp 500g", "Set Matcha Việt 7 gói 10g"
        m_box = re.search(r"(\d+)\s*(?:hộp|gói|túi|lọ|lon|chai)\s*(\d+(?:[.,]\d+)?)\s*(g|gr|kg|ml|l)\b", cand)
        if m_box:
            qty = int(m_box.group(1))
            val = Decimal(m_box.group(2).replace(",", "."))
            u_raw = {"gr": "g"}.get(m_box.group(3), m_box.group(3))
            total = val * qty
            if u_raw == "g" and total >= 1000 and total % 1000 == 0:
                total, u_raw = total // 1000, "kg"
            elif u_raw == "ml" and total >= 1000 and total % 1000 == 0:
                total, u_raw = total // 1000, "l"
            return "pack", (str(int(total)) if total == int(total) else str(total)), u_raw

        # Multi-pack e.g. "150ml x 10 túi", "60ml*30gói/hộp", "100g*3lọ/hộp", "10ml*30stick/hộp"
        m_mul = re.search(r"(\d+(?:[.,]\d+)?)\s*(ml|l|g|gr|kg)\s*[*x×]\s*(\d+)(?!\d|[.,]\d)(?!\s*(?:mg|mcg)\b)", cand)
        if m_mul:
            val = Decimal(m_mul.group(1).replace(",", "."))
            u_raw = {"gr": "g"}.get(m_mul.group(2), m_mul.group(2))
            qty = int(m_mul.group(3))
            total = val * qty
            if u_raw == "g" and total >= 1000 and total % 1000 == 0:
                total, u_raw = total // 1000, "kg"
            elif u_raw == "ml" and total >= 1000 and total % 1000 == 0:
                total, u_raw = total // 1000, "l"
            u = "box" if "hộp" in cand else "pack"
            return u, (str(int(total)) if total == int(total) else str(total)), u_raw

        # Skip weight ranges like "khoảng 400 - 500g" for exact net_content_value
        if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|g|gr)?\s*[-–~]\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\b", cand):
            continue

        m_l = re.search(r"\b(\d+(?:[.,]\d+)?)\s*(?:lít|l)\b", cand)
        if m_l:
            u = "box" if "hộp" in cand else ("bottle" if "chai" in cand else "pack")
            return u, m_l.group(1).replace(",", "."), "l"
        m_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\b", cand)
        if m_ml:
            u = "box" if "hộp" in cand else ("bottle" if "chai" in cand else "pack")
            return u, m_ml.group(1).replace(",", "."), "ml"
        m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", cand)
        if m_kg:
            val = m_kg.group(1).replace(",", ".")
            try:
                d = Decimal(val)
                if Decimal("0.05") <= d <= Decimal("50"):
                    if "hộp" in cand:
                        return "box", val, "kg"
                    if "túi" in cand or "gói" in cand or is_packaged:
                        return "pack", val, "kg"
                    return ("kg" if d == Decimal("1") else "pack"), val, "kg"
            except InvalidOperation:
                pass
        m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", cand)
        if m_g:
            val = m_g.group(1).replace(",", ".")
            try:
                d = Decimal(val)
                if Decimal("1") <= d <= Decimal("50000"):
                    u = "box" if "hộp" in cand else ("can" if "lon" in cand else "pack")
                    return u, val, "g"
            except InvalidOperation:
                pass

    if vu in ("kg", "2kg"):
        return ("kg" if vu == "kg" else "pack"), ("2" if vu == "2kg" else None), ("kg" if vu == "2kg" else None)
    if vu == "hộp":
        return "box", None, None
    if vu == "lon":
        return "can", None, None
    if vu in ("gói", "túi", "set"):
        return "pack", None, None
    if "hộp" in (vt if has_vt else nm):
        return "box", None, None
    if any(k in (vt if has_vt else nm) for k in ("gói", "túi", "combo", "set ", "sét ")):
        return "pack", None, None
    return ("pack" if is_packaged else "pcs"), None, None


class RauCuQua24hAdapter(BaseSourceAdapter):
    """Normalize Sapo /products.json records from https://raucuqua24h.com (HCM)."""

    source_platform = "raucuqua24h"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = True

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("name") or raw_record.get("title"))
        ptype = _clean_text(raw_record.get("product_type"))
        vendor_raw = _clean_text(raw_record.get("vendor"))
        summary = raw_record.get("summary")
        content = raw_record.get("content") or raw_record.get("body_html")
        alias = str(raw_record.get("alias") or "").strip("/")
        url = f"https://raucuqua24h.com/{alias}" if alias else f"https://raucuqua24h.com/?p={pid}"

        category_code, is_packaged = _classify_category(parent_name, ptype, vendor_raw)
        brand_status, brand = _extract_brand(parent_name, vendor_raw, is_packaged=is_packaged)
        origin_country = _extract_origin(parent_name, ptype, vendor_raw, content)
        price_inc_vat = _extract_price_includes_vat(summary, content, vendor_raw)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        variants = raw_record.get("variants") or [{"id": pid, "title": "Default Title", "price": 0}]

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
                except (InvalidOperation, ValueError):
                    raw_price = None
            unit, nc_val, nc_unit = _parse_unit_and_content(parent_name, vt, v.get("unit"), is_packaged=is_packaged)
            out.append(
                {
                    "supplier": RAUCUQUA24H_SUPPLIER,
                    "distributor": RAUCUQUA24H_SUPPLIER,
                    "category_code": category_code,
                    "product_name": vname,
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
                        "platform": "raucuqua24h_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"RCQ-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://raucuqua24h.com/products.json",
                        "price_includes_vat": price_inc_vat,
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
