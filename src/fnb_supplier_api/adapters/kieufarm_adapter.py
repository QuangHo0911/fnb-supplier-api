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

# Verified on https://kieufarm.vn/gioi-thieu and /lien-he:
# - CÔNG TY TNHH KIEUFARM (MST: 0314167289)
# - Address: 21/8 Đường số 25, Khu phố 5, Phường Hiệp Bình Chánh, TP. Thủ Đức, TP. Hồ Chí Minh
# - Phone: +84343709005
# - Zero VAT wording observed on /cart or /lien-he -> price_includes_vat=None (SP-02).
KIEUFARM_SUPPLIER: dict[str, Any] = {
    "name": "Kieufarm (CÔNG TY TNHH KIEUFARM)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "21/8 Đường số 25, Khu phố 5, Phường Hiệp Bình Chánh, TP. Thủ Đức, TP. Hồ Chí Minh",
    "phone": "+84343709005",
    "secondary_phones": ["1900633527"],
    "website_url": "https://kieufarm.vn",
    "source_platform": "kieufarm",
    "source_supplier_id": "kieufarm-hcm",
}

_NON_FNB_PTYPES: frozenset[str] = frozenset({"phân đơn hòa tan", "vật tư nông nghiệp", "dịch vụ"})
_NON_FNB_KWS: tuple[str, ...] = (
    "phân bón",
    "phân tăng cường",
    "phân ",
    "hạt giống",
    "cây giống",
    "nhà màng",
    "màng phủ",
    "màng sunmaster",
    "giá thể",
    "xơ dừa",
    "mật rỉ đường",
    "dung dịch thụ phấn",
    "tưới",
    "nhỏ giọt",
    "ống ",
    "béc ",
    "van ",
    "đo ",
    "bút đo",
    "máy ",
    "cảm biến",
    "bẫy",
    "thuốc ",
    "chế phẩm",
    "vi sinh",
    "nấm đối kháng",
    "trichoderma",
    "humic",
    "fulvic",
    "amino",
    "canxi",
    "kali",
    "magie",
    "dây treo",
    "kẹp ",
    "khay ",
    "chậu",
    "túi lưới",
    "túi ",
    "thùng ",
    "lưới ",
    "bạt ",
    "lò xo",
    "dây rút",
    "dịch vụ",
    "tư vấn",
    "đào tạo",
    "chuyển giao",
    "khảo sát",
    "thiết kế",
    "lắp đặt",
    "combo ",
    "keo ",
    "cân ",
    "đèn ",
    "quạt ",
    "bình ",
    "bơm ",
    "dụng cụ",
    "vật tư",
    "nẹp",
    "vít",
    "cáp",
    "màng pe",
)
_PRODUCE_KWS: tuple[str, ...] = (
    "dưa lưới",
    "dưa hấu",
    "dưa lê",
    "xoài ",
    "cam ",
    "bưởi ",
    "thanh nhãn",
    "thanh long",
    "quýt ",
    "mãng cầu",
    "dừa xiêm",
    "lê mật",
    "bơ 034",
    "bí ngô",
    "bí dha",
    "ớt ngọt",
    "đu đủ",
)

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\bviệt nam\b|\bvietgap\b|\blâm đồng\b|\bhà giang\b|\blai vung\b|\bhiếu liêm\b|\bđà lạt\b|\bhà nội\b|\blong an\b|\btiền giang\b|\bbình dương\b|\bbình thuận\b|\bđồng tháp\b|\bbến tre\b|\bbà rịa\b", "VN"),
    (r"\bhàn quốc\b|\bkorean?\b", "KR"),
    (r"\bnhật bản\b|\bjapan\b", "JP"),
    (r"\bmỹ\b|\busa\b", "US"),
    (r"\búc\b|\baustralia\b", "AU"),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_kieufarm_non_fnb(name: str, raw_cat: str | None) -> bool:
    pt = (raw_cat or "").strip().lower()
    low = name.lower()
    if pt in _NON_FNB_PTYPES:
        return True
    if "hạt giống" in low or "cây giống" in low:
        return True
    # Protect "Dưa lưới" from "lưới " and standalone "giống" from "ống ".
    low_chk = low.replace("dưa lưới", "dua_luoi").replace("giống", "giong_cultivar")
    if any(k in low_chk for k in _NON_FNB_KWS):
        return True
    if pt in ("gift box", "bơ 034", "rau củ"):
        return False
    return not any(k in low for k in _PRODUCE_KWS)


def _extract_origin(name: str, summary: str | None = None, content: str | None = None) -> str | None:
    low = re.sub(r"hắc\s+mỹ\s+nhân|giống\s+nhật", " ", name.lower())
    found = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, low)))
    if len(found) == 1:
        return found[0]
    sc = _clean_text(summary)
    if sc:
        m_sx = re.search(r"sản\s*xuất\s*tại\s*[:\-]\s*([^.|;\n\r]{2,55})", sc, re.I)
        if m_sx:
            f_sx = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, m_sx.group(1).lower())))
            if len(f_sx) == 1:
                return f_sx[0]
        m_xx = re.search(r"(?:nguồn\s*gốc\s*)?xuất\s*xứ\s*[:\-]\s*([^.|;\n\r]{2,55})", sc, re.I)
        if m_xx:
            f_xx = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, m_xx.group(1).lower())))
            if len(f_xx) == 1:
                return f_xx[0]
    cc = _clean_text(content).lower()
    if "bến tre" in cc or "đồng tháp" in cc:
        return "VN"
    return None


def _classify_category(name: str, ptype: str) -> str:
    low = name.lower()
    pt = ptype.strip().lower()
    if pt == "rau củ" or any(k in low for k in ("bí ngô", "bí dha", "ớt ngọt")):
        return "fresh_vegetable"
    return "fresh_fruit"


def _parse_unit_and_content(name: str, variant_unit: str | None, *, variant_weight: Any = None, variant_weight_unit: str | None = None, summary: str | None = None) -> tuple[str, str | None, str | None]:
    nm = _clean_text(name).lower()
    vu = _clean_text(variant_unit).lower()
    sc = _clean_text(summary).lower()
    m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", nm)
    if m_kg:
        val = m_kg.group(1).replace(",", ".")
        try:
            d = Decimal(val)
            if Decimal("0.05") <= d <= Decimal("50"):
                return ("box" if ("hộp" in nm or "gift box" in nm) else ("kg" if d == Decimal("1") else "pack")), val, "kg"
        except InvalidOperation:
            pass
    m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", nm)
    if m_g:
        return ("box" if ("hộp" in nm or "gift box" in nm) else "pack"), m_g.group(1).replace(",", "."), "g"
    if "gift box" in nm or "hộp quà" in nm:
        m_box = re.search(r"(?:quy\s*cách|trọng\s*lượng)\s*[:\-]\s*(?:khoảng\s*)?(\d+(?:[.,]\d+)?)\s*kg\b", sc)
        if m_box:
            return "box", m_box.group(1).replace(",", "."), "kg"
        if variant_weight and str(variant_weight_unit or "").lower() == "kg":
            try:
                dw = Decimal(str(variant_weight))
                if Decimal("0.5") <= dw <= Decimal("30"):
                    return "box", (str(int(dw)) if dw == int(dw) else str(dw)), "kg"
            except InvalidOperation:
                pass
        return "box", None, None
    if variant_weight and str(variant_weight_unit or "").lower() == "kg":
        try:
            dw = Decimal(str(variant_weight))
            if dw == Decimal("1") and "xoài cát chu vàng" in nm:
                return "kg", "1", "kg"
        except InvalidOperation:
            pass
    if vu in ("kg", "kilogram"):
        return "kg", None, None
    return "pcs", None, None


class KieuFarmAdapter(BaseSourceAdapter):
    """Normalize Sapo /collections/all/products.json records from https://kieufarm.vn (HCM)."""

    source_platform = "kieufarm"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("name") or raw_record.get("title"))
        ptype = _clean_text(raw_record.get("product_type"))
        alias = str(raw_record.get("alias") or "").strip("/")
        url = f"https://kieufarm.vn/{alias}" if alias else f"https://kieufarm.vn/?p={pid}"
        summary = raw_record.get("summary")
        content = raw_record.get("content") or raw_record.get("body_html")
        category_code = _classify_category(parent_name, ptype)
        origin_country = _extract_origin(parent_name, summary, content)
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
            unit, nc_val, nc_unit = _parse_unit_and_content(
                vname, v.get("unit"),
                variant_weight=v.get("weight"),
                variant_weight_unit=v.get("weight_unit"),
                summary=summary,
            )
            out.append(
                {
                    "supplier": KIEUFARM_SUPPLIER,
                    "distributor": KIEUFARM_SUPPLIER,
                    "category_code": category_code,
                    "product_name": vname,
                    "is_packaged": False,
                    "brand_status": "unbranded",
                    "brand": None,
                    "unit": unit,
                    "net_content_value": nc_val,
                    "net_content_unit": nc_unit,
                    "vat_status": None,
                    "vat_rate": None,
                    "origin_country": origin_country,
                    "origin_region": None,
                    "source": {
                        "platform": "kieufarm_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"KF-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://kieufarm.vn/collections/all/products.json",
                        "price_includes_vat": None,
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
