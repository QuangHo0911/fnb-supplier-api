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

# Verified directly from https://morningfruit.com.vn/pages/lien-he (Công ty TNHH Morning Fruit, MST 0316077880).
# CN1: 183 Nguyễn Thái Học, P. Bến Thành, TP.HCM | CN2: 42B Trần Huy Liệu, P. Phú Nhuận.
# Verified via Checker 3 live browser: policy/cart/checkout do NOT add or disclose VAT globally,
# while 408 gift/product descriptions explicitly print "*Giá [tiền] chưa bao gồm [phí] VAT và phí vận chuyển".
MORNINGFRUIT_SUPPLIER: dict[str, Any] = {
    "name": "Morning Fruit (Công ty TNHH Morning Fruit)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "183 Nguyễn Thái Học, Phường Bến Thành, TP. Hồ Chí Minh",
    "phone": "+84865660775",
    "secondary_phones": ["+84327400880"],
    "website_url": "https://morningfruit.com.vn",
    "source_platform": "morningfruit",
    "source_supplier_id": "morningfruit-hcm",
}

_NON_FNB_TOKENS: tuple[str, ...] = (
    "đế tròn",
    "túi mica",
    "bìa giấy hộp thư",
    "set phụ kiện trái cây",
    "mẹt tre",
    "lẵng cốt",
    "giỏ mây",
    "giỏ oval",
    "giỏ vuông",
    "mâm tròn bọc nhung",
    "hộp carton lạnh",
    "thành phần hộp quà mica",
    "phụ liệu trang trí",
    "bó hoa",
)

_BRAND_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bnonglamfood\b|\bnông lâm food\b", "Nonglamfood"),
    (r"\bsokfarm\b", "Sokfarm"),
    (r"\blangfarm\b", "Langfarm"),
    (r"\bsunview(?:\s+raisins)?\b", "Sunview Raisins"),
    (r"\bred\s*bull\b", "Red Bull"),
    (r"\bpocari\s+sweat\b", "Pocari Sweat"),
    (r"\bla\s*vie\b", "La Vie"),
    (r"\bsprite\b", "Sprite"),
    (r"\bcoca[\s\-]?cola\b", "Coca-Cola"),
    (r"\baquafina\b", "Aquafina"),
    (r"\bzespri\b", "Zespri"),
    (r"\bozblu\b", "OZBLU"),
    (r"\bterrisa\b", "Terrisa"),
)

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\bviệt nam\b|\bvietnam\b|\bđồng nai\b|\btiền giang\b|\bho[àa] bình\b|\bsơn la\b|\bđà lạt\b|\bmộc châu\b|\bbến tre\b|\blâm đồng\b|\bvĩnh long\b|\bcần thơ\b|\bbình dương\b|\btây ninh\b|\btuyên quang\b|\bhải dương\b|\bhưng yên\b|\bhà nội\b|\bđắk lắk\b|\blào cai\b|\bquảng nam\b|\bninh thuận\b|\bthanh h[óo]a\b|\bbắc giang\b|\bhậu giang\b|\bđồng tháp\b|\blong an\b|\bsóc trăng\b|\ban giang\b|\btrà vinh\b", "VN"),
    (r"\bnew\s*zealand\b|\bmount maunganui\b|\bcromwell\b", "NZ"),
    (r"\búc\b|\baustralia\b|\btasmania\b|\bmoorook\b", "AU"),
    (r"\bhàn quốc\b|\bkorea\b", "KR"),
    (r"\bnhật bản\b|\bnhật\b|\bjapan\b", "JP"),
    (r"\btrung quốc\b|\bnội địa trung\b|\bchina\b|\btứ xuyên\b|\bvân nam\b", "CN"),
    (r"\bthái lan\b|\bthailand\b", "TH"),
    (r"\bnam phi\b|\bsouth africa\b", "ZA"),
    (r"\bchile\b", "CL"),
    (r"\bpháp\b|\bfrance\b", "FR"),
    (r"\bperu\b", "PE"),
    (r"\btây ban nha\b|\bspain\b", "ES"),
    (r"\bý\b|\bitaly\b", "IT"),
    (r"\bấn độ\b|\bindia\b", "IN"),
    (r"\bđài loan\b|\btaiwan\b", "TW"),
    (r"\bcanada\b", "CA"),
    (r"(?<!cẩm\s)(?<!xã\s)\bmỹ\b(?!\s+(?:lợi|ho[àa]|tho|đức|thạnh|tú|xuyên))|\busa\b|\bhoa kỳ\b|\boregon\b|\bcalifornia\b|\bwashington\b", "US"),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_morningfruit_non_fnb(name: str, raw_cat: str | None) -> bool:
    low = name.lower()
    rc = (raw_cat or "").lower()
    if "phụ liệu trang trí" in rc:
        return True
    if any(t in low for t in _NON_FNB_TOKENS):
        return True
    if rc.strip() == "bao bì" and any(k in low for k in ("hộp quà", "túi ", "hộp ", "giỏ ", "đế ", "khay ", "mâm ", "lẵng ", "mẹt ", "bìa ")):
        return True
    return False


def _extract_vat_flag(body_html: str | None) -> bool | None:
    if not body_html:
        return None
    txt = _clean_text(body_html)
    if re.search(r"chưa\s+(?:bao\s+)?gồm\s*(?:phí\s*|thuế\s*)?(?:vat|gtgt)", txt, re.I):
        return False
    if re.search(r"đã\s+(?:bao\s+)?gồm\s*(?:phí\s*|thuế\s*)?(?:vat|gtgt)", txt, re.I):
        return True
    return None


def _first_country(frag: str) -> str | None:
    low = frag.lower()
    # Always check Vietnam provinces BEFORE generic countries (prevents "Cẩm Mỹ, Đồng Nai" -> US!)
    if re.search(_ORIGIN_MAP[0][0], low):
        return "VN"
    best: tuple[int, str] | None = None
    for pat, code in _ORIGIN_MAP[1:]:
        mm = re.search(pat, low)
        if mm and (best is None or mm.start() < best[0]):
            best = (mm.start(), code)
    return best[1] if best else None


def _extract_origin(body_html: str | None) -> str | None:
    if not body_html:
        return None
    txt = _clean_text(body_html)
    # Anchor strictly on the explicit "Xuất xứ:" field header and stop before subsequent sections!
    m = re.search(r"xuất\s*xứ\s*[:\-]\s*([^\n\r;|]{2,60})", txt, re.I)
    if not m:
        return None
    frag = re.split(
        r"\b(?:tiêu\s*chuẩn|bảo\s*quản|hướng\s*dẫn|thành\s*phần|công\s*dụng|quy\s*cách|mô\s*tả|đặc\s*điểm)\b",
        m.group(1),
        flags=re.I,
    )[0].strip(" .,-:&")
    if not frag:
        return None
    return _first_country(frag)


def _classify_category(name: str, ptype: str) -> tuple[str, bool | None]:
    low = name.lower()
    pt = ptype.lower().strip()

    if pt in ("nước ép", "nước giải khát") or (pt == "nước ép / trái cây cắt sẵn" and "nước ép" in low):
        return "beverage_rtd", True
    if "hộp trà" in low or low.startswith("trà "):
        return "coffee_tea", True
    if "muối" in low or pt == "muối":
        return "salt", True
    if "mật hoa dừa" in low:
        return "sugar_sweetener", True
    # Exclude fresh table-grape cultivar names ("Nho kẹo Candy Crunch / Cotton Candy")!
    is_candy_grape = "nho kẹo" in low
    if not is_candy_grape and (pt == "bánh kẹo" or any(k in low for k in ("bánh ", "kẹo ", "socola", "chocolate"))):
        return "bread_bakery", True
    if pt == "trái cây sấy khô" or any(k in low for k in ("sấy giòn", "sấy dẻo", "sấy thăng hoa", "sấy khô", "nho khô", "long nhãn")):
        return "other_packaged", True
    return "fresh_fruit", False


def _parse_unit_and_content(name: str, variant_title: str) -> tuple[str, str | None, str | None]:
    vt = _clean_text(variant_title).lower()
    nm = _clean_text(name).lower()
    has_vt = bool(vt and vt != "default title")
    cands = ([vt] if has_vt else []) + [nm]

    for cand in cands:
        if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\s*[-–~]\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\b", cand):
            continue
        if re.search(r"(?:^\s*|\(\s*)kg\s*(?:\)|$)", cand) and not re.search(r"\d+\s*(?:kg|g|gr|ml|l)\b", cand):
            return "kg", "1", "kg"
        m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", cand)
        if m_kg:
            try:
                d = Decimal(m_kg.group(1).replace(",", "."))
                if Decimal("0.05") <= d <= Decimal("50"):
                    return ("kg" if d == Decimal("1") else "pack"), m_kg.group(1).replace(",", "."), "kg"
            except Exception:
                pass
        m_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\b", cand)
        if m_ml:
            return "bottle", m_ml.group(1).replace(",", "."), "ml"
        m_l = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:lít|lit|l)\b", cand)
        if m_l:
            try:
                d = Decimal(m_l.group(1).replace(",", "."))
                if Decimal("0.05") <= d <= Decimal("30"):
                    return "bottle", m_l.group(1).replace(",", "."), "l"
            except Exception:
                pass
        m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", cand)
        if m_g:
            try:
                d = Decimal(m_g.group(1).replace(",", "."))
                if Decimal("1") <= d <= Decimal("50000"):
                    return "pack", m_g.group(1).replace(",", "."), "g"
            except Exception:
                pass

    src = f"{vt} | {nm}" if has_vt else nm
    if "thùng" in src:
        return "carton", None, None
    if "hộp" in src:
        return "box", None, None
    if "chai" in src:
        return "bottle", None, None
    return "pcs", None, None


class MorningFruitAdapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records from https://morningfruit.com.vn (HCM)."""

    source_platform = "morningfruit"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("title") or raw_record.get("name"))
        ptype = _clean_text(raw_record.get("product_type"))
        handle = str(raw_record.get("handle") or "").strip("/")
        url = f"https://morningfruit.com.vn/products/{handle}" if handle else f"https://morningfruit.com.vn/?p={pid}"
        body_html = raw_record.get("body_html")
        body_clean = _clean_text(body_html)
        price_inc_vat = _extract_vat_flag(body_html)
        origin_country = _extract_origin(body_html)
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

            category_code, is_packaged = _classify_category(vname, ptype)
            unit, nc_val, nc_unit = _parse_unit_and_content(parent_name, vt)
            brand: str | None = None
            brand_status = "unbranded"
            if is_packaged is True:
                haystack = f"{vname} {body_clean}".lower()
                for pat, label in _BRAND_PATTERNS:
                    if re.search(pat, haystack):
                        brand, brand_status = label, "branded"
                        break

            out.append(
                {
                    "supplier": MORNINGFRUIT_SUPPLIER,
                    "distributor": MORNINGFRUIT_SUPPLIER,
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
                        "platform": "morningfruit_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"MF-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://morningfruit.com.vn/collections/all/products.json",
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
