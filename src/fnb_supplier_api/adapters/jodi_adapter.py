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

# Verified live in browser on https://jodi.vn/lien-he, /chinh-sach-bao-mat, /huong-dan-thanh-toan,
# and 4 product pages:
# - Công ty Cổ phần Xuất Nhập Khẩu Thương Mại Jodi Việt Nam, ĐKKD 0314657188 (03/10/2017)
# - Address: 69/40 Nguyễn Gia Trí, P. Thạnh Mỹ Tây, TP.HCM
# - Phones: 0988839699, 0972472299, 0923047979
# - All inspected live product pages explicitly state "(Giá chưa bao gồm VAT)" / "(Chưa bao gồm VAT)"
#   under the price -> price_includes_vat=False (vat_rate=None, SP-02).
JODI_SUPPLIER: dict[str, Any] = {
    "name": "Jodi (CTCP XNK TM Jodi Việt Nam)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "69/40 Nguyễn Gia Trí, Phường Thạnh Mỹ Tây, TP. Hồ Chí Minh",
    "phone": "+84988839699",
    "secondary_phones": ["+84972472299", "+84923047979"],
    "website_url": "https://jodi.vn",
    "source_platform": "jodi",
    "source_supplier_id": "jodi-hcm",
}

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\bviệt nam\b|\bvietnam\b|\bđà lạt\b|\blâm đồng\b|\btiền giang\b|\bbến tre\b|\bmộc châu\b|\bcẩm mỹ\b", "VN"),
    (r"\bnew\s*ze[a]?land\b|\bnzl?\b", "NZ"),
    (r"\búc\b|\baustralia\b", "AU"),
    (r"\bhàn quốc\b|\bkorean?\b", "KR"),
    (r"\bnhật bản\b|\bnhật\b|\bjapan\b", "JP"),
    (r"\btrung quốc\b|\bnội\s*đ[iị]a\s*trung\b|\bchina\b", "CN"),
    (r"\bthái lan\b|\bthailand\b|\bthái\b", "TH"),
    (r"\bnam phi\b|\bsouth africa\b", "ZA"),
    (r"\bchile\b", "CL"),
    (r"\bpháp\b|\bfrance\b", "FR"),
    (r"\bý\b|\bitaly\b|\bpuglia\b", "IT"),
    (r"\bđài loan\b|\btaiwan\b", "TW"),
    (r"\bperu\b", "PE"),
    (r"\bấn độ\b|\bindia\b", "IN"),
    (r"\bhà lan\b|\bnetherlands\b", "NL"),
    (r"\bai cập\b|\begypt\b", "EG"),
    (r"\bcanada\b", "CA"),
    (r"\bisr?a[e]?r?el\b|\bisarel\b", "IL"),
    (r"\btunn?isia\b", "TN"),
    (r"\biran\b", "IR"),
    (r"\btây ban nha\b|\bspain\b|\bcastilla\b", "ES"),
    (r"(?<!cẩm\s)(?<!xã\s)\bmỹ\b|\busa\b|\bhoa kỳ\b", "US"),
)

_BRAND_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bvinatea\b", "Vinatea"),
    (r"\bbotter(?:\s+winery)?\b", "Botter"),
    (r"\bbodegas\s+vidal\s+del\s+saz\b", "Bodegas Vidal Del Saz"),
)

_PACKAGED_HAMPER_KW: tuple[str, ...] = (
    "rượu vang",
    "sâm banh",
    "thuốc lá",
    "bánh quy",
    "socola",
    "chocolate",
    "chivas",
    "ferrero",
    "kẹo",
    "trà ",
    "cà phê",
    "yến sào",
    "hạt ",
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _extract_origin(vname: str, ptype: str, content: str | None) -> str | None:
    low = vname.lower()
    pt = ptype.strip().upper()
    if "QUÀ TẾT" in pt or any(k in low for k in ("giỏ ", "mâm ", "set quà", "hộp quà trái cây")):
        return None
    frag = re.sub(r"sinh\s+nhật|giống\s+(?:nhật|mỹ|úc|hàn|đài\s*loan|trung\s*quốc|thái)", " ", low)
    found = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, frag)))
    if len(found) == 1:
        return found[0]
    m = re.search(r"xuất\s*xứ\s*[:\-]\s*([^\n\r.,;|]{2,35})", _clean_text(content), re.I)
    if m:
        f2 = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, m.group(1).lower())))
        return f2[0] if len(f2) == 1 else None
    return None


def _classify_category(name: str, ptype: str, content: str | None) -> tuple[str, bool | None]:
    low = name.lower()
    pt = ptype.strip().upper()
    ct_low = _clean_text(content).lower()
    if any(g in low for g in ("nho kẹo", "lê sữa", "dưa sữa", "vú sữa", "thanh trà", "hồng socola")):
        return "fresh_fruit", False
    if pt == "TRÀ/CAFE" or low.startswith("trà "):
        return "coffee_tea", True
    if "rượu vang" in low or "hộp rượu vang" in low:
        return "alcohol_spirits", True
    if "rong biển" in low:
        return "dried_seaweed", True
    if "nhân sâm" in low or "hovenia" in low:
        return "beverage_rtd", True
    if pt == "ĐỒ KHÔ" or any(k in low for k in ("chà là khô", "chà là sấy", "nho khô", "táo đỏ khô", "sữa chua sấy", "sấy dẻo", "sấy khô", "bánh ", "kẹo ", "rượu ", "hạt ")):
        if "không hạt" not in low or "nho khô" in low or "đồ khô" in pt:
            return "other_packaged", True
    if "QUÀ TẾT" in pt:
        # Fail-closed: empty-content or mixed packaged Quà Tết hampers -> other_packaged (pending BRAND_REQUIRED)
        if not ct_low or any(k in ct_low for k in _PACKAGED_HAMPER_KW):
            return "other_packaged", True
    # Wedding tráp/baskets mixing fresh fruit with wine/tobacco/tea/cakes
    if any(k in low for k in ("tráp", "dạm ngõ", "ăn hỏi", "tgcn", "tbdđ")) and any(k in ct_low for k in ("rượu vang", "sâm banh", "thuốc lá")):
        return "other_packaged", True
    return "fresh_fruit", False


def _extract_brand(name: str, ptype: str, content: str | None, is_packaged: bool | None) -> tuple[str, str | None]:
    if not is_packaged:
        return "unbranded", None
    nl = name.lower()
    if ("quà tết" in ptype.lower() or "giỏ quà" in nl or "hộp quà" in nl) and "hộp rượu vang" not in nl:
        return "unbranded", None
    hay = f"{name} {_clean_text(content)}".lower()
    for pat, canonical in _BRAND_PATTERNS:
        if re.search(pat, hay, re.I):
            return "branded", canonical
    return "unbranded", None


def _parse_unit_and_content(name: str, variant: dict[str, Any], content: str | None, *, is_packaged: bool) -> tuple[str, str | None, str | None]:
    vt = _clean_text(variant.get("title")).lower()
    vunit = _clean_text(variant.get("unit")).lower()
    nm = _clean_text(name).lower()
    ct = _clean_text(content).lower()
    has_vt = bool(vt and vt != "default title")

    # 1. Variant-level "/KG" (e.g. "S100/KG", "S90/KG")
    if has_vt and re.search(r"/\s*kg\b", vt) and "thùng" not in vt:
        return "kg", "1", "kg"

    # 2. Variant-level "Thùng <qty> ..." -> NEVER fall back to single-unit parent box/pack weight!
    if has_vt and "thùng" in vt:
        m_tkg = re.search(r"thùng\s*(\d+(?:[.,]\d+)?)\s*kg\b", vt)
        if m_tkg:
            return "carton", m_tkg.group(1).replace(",", "."), "kg"
        m_t = re.search(r"thùng\s*(\d+)", vt)
        if m_t:
            qty = int(m_t.group(1))
            if re.search(r"/\s*kg\b", vt):
                return "carton", str(qty), "kg"
            m_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\s*/?\s*(?:chai|gói|lon|hộp)?", f"{nm} {ct}")
            if "chai" in vt and m_ml:
                total_ml = Decimal(m_ml.group(1).replace(",", ".")) * qty
                return "carton", str(int(total_ml) if total_ml == int(total_ml) else total_ml), "ml"
            m_pw = re.search(r"(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g)\b", nm)
            if m_pw and ("hộp" in vt or qty in (4, 12)):
                total = Decimal(m_pw.group(1).replace(",", ".")) * qty
                u_raw = m_pw.group(2)
                nu = "kg" if u_raw == "kg" else "g"
                sval = format(total.normalize(), "f")
                if "." in sval:
                    sval = sval.rstrip("0").rstrip(".")
                return "carton", sval, nu
        return "carton", None, None

    # 3. Single-variant bottle/box/pack multi-pack ml (e.g., "10 chai x 120ml", "120ml/chai")
    if has_vt and vt == "chai":
        m_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\b", f"{nm} {ct}")
        if m_ml:
            return "bottle", m_ml.group(1).replace(",", "."), "ml"
        return "bottle", None, None
    m_mul = re.search(r"(\d+)\s*(?:chai|gói|lon|hộp)\s*[x×]\s*(\d+(?:[.,]\d+)?)\s*(ml|gr|gram|g)\b", f"{nm} {ct}")
    if m_mul:
        total = int(m_mul.group(1)) * Decimal(m_mul.group(2).replace(",", "."))
        sval = str(int(total) if total == int(total) else total)
        nu = "ml" if m_mul.group(3) == "ml" else "g"
        return ("box" if "hộp" in nm else "pack"), sval, nu
    m_rev = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\s*/\s*chai[^.\d]{0,16}(\d+)\s*chai\s*/\s*1?\s*hộp", f"{nm} {ct}")
    if m_rev:
        total = Decimal(m_rev.group(1).replace(",", ".")) * int(m_rev.group(2))
        return "box", str(int(total) if total == int(total) else total), "ml"

    cands = [x for x in (vt if has_vt else "", vunit, nm) if x]
    for cand in cands:
        if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|g|gr)?\s*[-–~]\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\b", cand):
            continue
        if re.search(r"(?:^|[\s\-–(])kg\s*(?:\)|$)", cand) and not re.search(r"\d+\s*(?:kg|g|gr|ml|l)\b", cand):
            return ("pack" if is_packaged else "kg"), "1", "kg"
        m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", cand)
        if m_kg:
            try:
                d = Decimal(m_kg.group(1).replace(",", "."))
                if Decimal("0.05") <= d <= Decimal("50"):
                    val = m_kg.group(1).replace(",", ".")
                    if "giỏ" in cand:
                        return "pcs", val, "kg"
                    if "hộp" in cand:
                        return "box", val, "kg"
                    if is_packaged:
                        return "pack", val, "kg"
                    return ("kg" if d == Decimal("1") else "pack"), val, "kg"
            except Exception:
                pass
        m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", cand)
        if m_g:
            try:
                d = Decimal(m_g.group(1).replace(",", "."))
                if Decimal("1") <= d <= Decimal("50000"):
                    u = "can" if "lon" in cand else ("box" if "hộp" in cand else ("tray" if "khay" in cand else "pack"))
                    return u, m_g.group(1).replace(",", "."), "g"
            except Exception:
                pass

    # 4. Content fallback for single packs ("Khối lượng: 64g", "Một gói 16g")
    m_ct = re.search(r"(?:khối\s*lượng|một\s+gói)\s*[:\-]?\s*(\d+(?:[.,]\d+)?)\s*(g|gr|kg|ml)\b", ct)
    if m_ct:
        u_raw = m_ct.group(2)
        nu = "kg" if u_raw == "kg" else ("ml" if u_raw == "ml" else "g")
        return "pack", m_ct.group(1).replace(",", "."), nu

    src = " | ".join(cands)
    if "lon" in src:
        return "can", None, None
    if "hộp" in src:
        return "box", None, None
    if "khay" in src:
        return "tray", None, None
    return "pcs", None, None


class JodiAdapter(BaseSourceAdapter):
    """Normalize Sapo /collections/all/products.json records from https://jodi.vn (HCM)."""

    source_platform = "jodi"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("name") or raw_record.get("title"))
        ptype = _clean_text(raw_record.get("product_type"))
        content = raw_record.get("content") or raw_record.get("body_html")
        alias = str(raw_record.get("alias") or "").strip("/")
        url = f"https://jodi.vn/{alias}" if alias else f"https://jodi.vn/?p={pid}"

        category_code, is_packaged = _classify_category(parent_name, ptype, content)
        brand_status, brand = _extract_brand(parent_name, ptype, content, is_packaged)
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        variants = raw_record.get("variants") or [{"id": pid, "title": "Default Title", "price": 0}]

        out: list[dict[str, Any]] = []
        for v in variants:
            vid = str(v["id"])
            vt = _clean_text(v.get("title"))
            vname = f"{parent_name} - {vt}" if vt and vt.lower() != "default title" and vt.lower() not in parent_name.lower() else parent_name
            origin_country = _extract_origin(vname, ptype, content)
            raw_price: int | float | None = None
            ps = v.get("price")
            if ps is not None and str(ps).strip() != "":
                try:
                    d = Decimal(str(ps))
                    if d > 10:
                        raw_price = int(d) if d == int(d) else float(d)
                except Exception:
                    raw_price = None
            unit, nc_val, nc_unit = _parse_unit_and_content(parent_name, v, content, is_packaged=bool(is_packaged))
            out.append(
                {
                    "supplier": JODI_SUPPLIER,
                    "distributor": JODI_SUPPLIER,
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
                        "platform": "jodi_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"JOD-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://jodi.vn/collections/all/products.json",
                        "price_includes_vat": False,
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
