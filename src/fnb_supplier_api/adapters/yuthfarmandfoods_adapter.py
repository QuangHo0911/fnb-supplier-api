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

# Verified directly from https://yuthfarmandfoods.com footer and /pages/lien-he (MST 0315029972 NOT in phone!)
# 0 public VAT disclosure on /pages/dieu-khoan-dich-vu or /pages/payment-policy -> price_includes_vat=None (SP-02).
YUTHFARM_SUPPLIER: dict[str, Any] = {
    "name": "CÔNG TY TNHH XUẤT NHẬP KHẨU THƯƠNG MẠI VÀ SẢN XUẤT MT FOOD (Yuth Farm & Foods)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "183/72/6 Đường số 10, Phường 8, Quận Gò Vấp, Thành phố Hồ Chí Minh, Việt Nam",
    "phone": "+84935279933",
    "secondary_phones": ["+84901097368", "+84989428318"],
    "website_url": "https://yuthfarmandfoods.com",
    "source_platform": "yuthfarmandfoods",
    "source_supplier_id": "yuthfarmandfoods-hcm",
}

_ORIGIN_TEXT_MAP: tuple[tuple[re.Pattern[str], tuple[str, str]], ...] = (
    (re.compile(r"\bnew\s*zealand\b", re.I), ("NZ", "New Zealand")),
    (re.compile(r"\bhàn\s*quốc\b|\bkorea\b", re.I), ("KR", "Hàn Quốc")),
    (re.compile(r"\bnhật\s*bản\b|\bjapan\b", re.I), ("JP", "Nhật Bản")),
    (re.compile(r"\bnam\s*phi\b|\bsouth\s*africa\b", re.I), ("ZA", "Nam Phi")),
    (re.compile(r"\búc\b|\baustralia\b", re.I), ("AU", "Úc")),
    (re.compile(r"\bmỹ\b|\busa?\b", re.I), ("US", "Mỹ")),
    (re.compile(r"\bcanada\b", re.I), ("CA", "Canada")),
    (re.compile(r"\bthái\s*lan\b|\bthailand\b", re.I), ("TH", "Thái Lan")),
    (re.compile(r"\btrung\s*quốc\b|\bchina\b", re.I), ("CN", "Trung Quốc")),
    (re.compile(r"\bđài\s*loan\b|\btaiwan\b", re.I), ("TW", "Đài Loan")),
    (re.compile(r"\bviệt\s*nam\b|\bđà\s*lạt\b", re.I), ("VN", "Việt Nam")),
)

_EXPLICIT_ORIGIN_RE = re.compile(r"(?:^|[•*\n\r|])\s*xuất\s*[xs]ứ\s*[:\-]\s*([^\n\r*•.,;|<]{2,25})", re.I)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_yuthfarm_non_fnb(name: str, product_type: str | None) -> bool:
    pt = (product_type or "").lower()
    low = name.lower()
    if "cây chậu" in pt:
        return True
    if low.startswith("cây giống ") or low.startswith("cây chậu "):
        return True
    return False


def _classify_category(name: str, product_type: str | None) -> tuple[str, bool | None]:
    low = name.lower()
    pt = (product_type or "").lower()
    if "kombucha" in low or "nước ép" in low or "yuth healthy" in pt:
        return "beverage_rtd", True
    if "gạo" in pt or re.search(r"\bgạo\b", low):
        return "rice_grain", True
    if "tiêu đen" in low or "muối hồng" in low:
        return "pepper" if "tiêu đen" in low else "salt", True
    if (
        "hàng khô" in pt
        or "sấy dẻo" in low
        or "dried" in low
        or "yuth foods" in pt
        or "pate " in low
        or "cấp đông" in low
        or "hộp quà" in low
        or "set quà" in low
        or "phần quà" in low
        or "măng lưỡi lợn khô" in low
        or "hạt sen khô" in low
    ):
        return "other_packaged", True
    if "nấm" in pt or re.search(r"\bnấm\s+", low):
        if "sốt" in low or "kho" in low or "khô" in low:
            return "other_packaged", True
        return "fresh_mushroom", False
    if "khổ qua" in low or "combo rau" in low:
        return "fresh_vegetable", False
    if "combo trái cây" in low or "combo lễ hội" in low:
        return "fresh_fruit", False
    if "gia vị" in pt or re.search(r"\b(?:lá mè|húng quế|tía tô|rau răm|thì là|ngò rí|lá chanh|sả cây|củ gừng|tỏi tím)\b", low):
        return "fresh_herb", False
    if "trái cây" in pt or "sp tết" in pt:
        return "fresh_fruit", False
    if re.search(r"\b(?:na |vú sữa|ổi|bưởi|cam|xoài|nho|táo|dưa|chuối|thanh long|sầu riêng|mận|chôm chôm|nhãn|vải|bơ|chanh|lựu|quýt|cóc|mít|chà là|dừa|hồng|thơm victoria|mây bali|tắc mỹ)\b", low):
        return "fresh_fruit", False
    if "rau củ" in pt:
        return "fresh_vegetable", False
    return "fresh_vegetable", False


def _is_approx_weight_range(text: str) -> bool:
    low = text.lower()
    if re.search(r"(?:~|khoảng)\s*\d+", low):
        return True
    for m in re.finditer(r"(\d+(?:[.,]\d+)?)\s*-\s*(\d+(?:[.,]\d+)?)\s*(?:g|gr|gram|kg|ml|l)\b", low):
        a = float(m.group(1).replace(",", "."))
        b = float(m.group(2).replace(",", "."))
        u_kg = "kg" in m.group(0) or "l" in m.group(0)
        if ((u_kg and a >= 0.1) or (not u_kg and a >= 10)) and b > a and b <= a * 3:
            return True
    return False


def _parse_single_weight(text: str) -> tuple[str, str | None, str | None] | None:
    low = re.sub(r"\[[^\]]*\]", " ", text).lower().strip()
    if _is_approx_weight_range(low):
        return "pcs", None, None
    m_multi = re.search(r"(\d+)\s*(?:gói|hộp|chai|lon)\s*[x×/ ]?\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|ml|l)\b", low)
    if m_multi and ("x" in m_multi.group(0) or "×" in m_multi.group(0)):
        cnt = int(m_multi.group(1))
        qty = Decimal(m_multi.group(2).replace(",", "."))
        ru = m_multi.group(3)
        u = "g" if ru in ("gr", "gram", "g") else ru
        tot = cnt * qty
        return "pack", str(int(tot)) if tot == int(tot) else str(tot.normalize()), u
    if low.strip("() ") == "kg":
        return "kg", "1", "kg"
    m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", low)
    if m_kg:
        val_s = m_kg.group(1).replace(",", ".")
        unit = "kg" if Decimal(val_s) == Decimal("1") else "pack"
        return unit, val_s, "kg"
    if re.search(r"\(\s*kg\s*\)\s*$", low):
        return "kg", "1", "kg"
    m_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\b", low)
    if m_ml:
        return "bottle", m_ml.group(1).replace(",", "."), "ml"
    m_l = re.search(r"(\d+(?:[.,]\d+)?)\s*l(?:ít)?\b", low)
    if m_l:
        return "bottle", m_l.group(1).replace(",", "."), "l"
    m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", low)
    if m_g:
        unit = "bag" if "túi" in low else ("box" if "hộp" in low else "pack")
        return unit, m_g.group(1).replace(",", "."), "g"
    return None


def _parse_unit_and_content(base_name: str, vtitle: str = "") -> tuple[str, str | None, str | None]:
    vt = vtitle.strip()
    if vt and vt.lower() != "default title":
        p = _parse_single_weight(vt)
        if p is not None:
            return p
        if re.search(r"\b\d+\s*(?:quả|trứng|trái|gói|bó|cây|hộp)\b", vt.lower()):
            return "pcs", None, None
    p = _parse_single_weight(base_name)
    if p is not None:
        return p
    return "pcs", None, None


class YuthFarmAdapter(BaseSourceAdapter):
    """Normalize Haravan /collections/all/products.json records from https://yuthfarmandfoods.com (HCM)."""

    source_platform = "yuthfarmandfoods"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payloads_for_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        base_name = _clean_text(raw_record.get("title"))
        ptype = _clean_text(raw_record.get("product_type")) or None
        vendor = _clean_text(raw_record.get("vendor")) or ""
        body_text = _clean_text(raw_record.get("body_html"))
        handle = str(raw_record.get("handle") or pid).strip()
        url = f"https://yuthfarmandfoods.com/products/{handle}"

        variants = raw_record.get("variants") or []
        if not variants:
            return []

        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        out: list[dict[str, Any]] = []
        for v in variants:
            vid = str(v["id"])
            vtitle = _clean_text(v.get("title"))
            if not vtitle or vtitle.lower() == "default title":
                name = base_name
            elif vtitle.lower().startswith(base_name.lower()):
                name = vtitle
            else:
                name = f"{base_name} - {vtitle}"
            category_code, is_packaged = _classify_category(name, ptype)
            unit, nc_val, nc_unit = _parse_unit_and_content(base_name, vtitle)

            raw_price: int | float | None = None
            pv = v.get("price")
            if pv is not None:
                try:
                    d = Decimal(str(pv))
                    # Filter placeholder/sentinel prices (0 VND, 1 VND e.g. Arugula/Cà pháo/Chanh dây) per SP-03.
                    if d > 10:
                        raw_price = int(d) if d == int(d) else float(d)
                except Exception:
                    raw_price = None

            origin_iso: str | None = None
            origin_region: str | None = None
            m_orig = _EXPLICIT_ORIGIN_RE.search(body_text)
            if m_orig:
                frag = m_orig.group(1).split("quy cách")[0].split("Quy cách")[0]
                best_pos = len(frag) + 1
                for pat, (iso, reg) in _ORIGIN_TEXT_MAP:
                    mm = pat.search(frag)
                    if mm and mm.start() < best_pos:
                        best_pos = mm.start()
                        origin_iso, origin_region = iso, reg

            brand: str | None = None
            brand_status = "unbranded"
            if is_packaged is True:
                low_all = f"{name} {vendor}".lower()
                if "yuth foods" in low_all:
                    brand, brand_status = "Yuth Foods", "branded"
                elif "yuth healthy" in low_all:
                    brand, brand_status = "Yuth Healthy", "branded"
                elif "yuth farm" in low_all or "yuthfarm" in low_all:
                    brand, brand_status = "Yuth Farm", "branded"

            sku = f"YFF-{vid}"
            out.append(
                {
                    "supplier": YUTHFARM_SUPPLIER,
                    "distributor": YUTHFARM_SUPPLIER,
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
                    "origin_country": origin_iso,
                    "origin_region": origin_region,
                    "source": {
                        "platform": "yuthfarmandfoods_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": sku,
                        "raw_category": ptype,
                        "url": url,
                        "api_endpoint": "https://yuthfarmandfoods.com/collections/all/products.json",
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
