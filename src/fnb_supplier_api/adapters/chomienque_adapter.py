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

# Verified live in browser on https://chomienque.com/lien-he and /cart:
# - Công Ty Cổ Phần Đầu Tư Và Thương Mại Thanh Phương, MST 3702684236, owner Lê Minh Trường
# - Store: 164 Đường 3 tháng 2, P. Hoà Hưng, TP.HCM | HQ: Số 24, đường số 5, P. TDM, TP.HCM
# - Phone: 0903851122
# - Cart (/cart) explicitly displays "(Đã bao gồm VAT nếu có)" and adds no VAT on top
#   -> price_includes_vat=True (vat_rate=None, SP-02).
CHOMIENQUE_SUPPLIER: dict[str, Any] = {
    "name": "Chợ Miền Quê (CTCP Đầu Tư & TM Thanh Phương)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "164 Đường 3 tháng 2, Phường Hoà Hưng, TP. Hồ Chí Minh",
    "phone": "+84903851122",
    "secondary_phones": [],
    "website_url": "https://chomienque.com",
    "source_platform": "chomienque",
    "source_supplier_id": "chomienque-hcm",
}

# Canonical names aligned with peer DBs / master.db (e.g. "C'LaVie", "lumlum", "Phú Gia",
# "Quế Lâm", "Người Giữ Rừng", "TAM MINH FOOD", "Vietcoco").
_BRAND_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bc['’]\s*la\s*vie\b|\bc['’]lavie\b", "C'LaVie"),
    (r"\bmarkal\b", "Markal"),
    (r"\bdotha\s*lotus\b", "Dotha Lotus"),
    (r"\bvita\s+fresh\b", "Vita Fresh"),
    (r"\bmục\s+đồng\b", "Mục Đồng"),
    (r"\brenso\b", "Renso"),
    (r"\bhuế\s+việt\b", "Huế Việt"),
    (r"\bhương\s+phong\b", "Hương Phong"),
    (r"\ban\s+đường\b", "An Đường"),
    (r"\ban\s+mộc\b|\bam\s*-\s*(?:kg|\d+\s*gr)\b|\bgiò\s+sống/mọc\s+am\b", "An Mộc"),
    (r"\bquế\s+lâm\b|\bql\b", "Quế Lâm"),
    (r"\bcát\s+phù\s+sa\b|\bcps\b", "Cát Phù Sa"),
    (r"\bphú\s+gia\b", "Phú Gia"),
    (r"\bngười\s+giữ\s+rừng\b", "Người Giữ Rừng"),
    (r"\btâm\s+minh\s+foods?\b|\btam\s+minh\s+food\b", "TAM MINH FOOD"),
    (r"\bvietcoco\b", "Vietcoco"),
    (r"\blumlum\b", "lumlum"),
    (r"\banbio\b", "Anbio"),
    (r"\babi\b", "ABI"),
    (r"\bđông\s+dương\b", "Đông Dương"),
    (r"\bthanh\s+phương\b", "Thanh Phương"),
    (r"\bvinacua\b", "Vinacua"),
    (r"\bgia\s+hưng\b", "Gia Hưng"),
    (r"\bmann?a\s+food\b", "Manna Food"),
    (r"\bkrong\s+pa\b", "Krong Pa"),
    (r"\btami\b", "Tami"),
)

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (r"\bviệt nam\b|\bvietnam\b|\bđà lạt\b|\blâm đồng\b|\bbến tre\b|\bkrong pa\b|\bgò công\b|\bnghệ an\b|\bhuế\b|\blong an\b|\bbà rịa\b", "VN"),
    (r"\bna\s*uy\b|\bnorway\b", "NO"),
    (r"\bpakistan\b|\bhimalaya\b", "PK"),
    (r"\btrung quốc\b|\bchina\b", "CN"),
    (r"\búc\b|\baustralia\b", "AU"),
    (r"\bmỹ\b|\busa\b|\bhoa kỳ\b", "US"),
    (r"\bnhật bản\b|\bjapan\b", "JP"),
    (r"\bhàn quốc\b|\bkorea\b", "KR"),
    (r"\bpháp\b|\bfrance\b", "FR"),
    (r"\bnew\s*zealand\b", "NZ"),
    (r"\bthái lan\b|\bthailand\b", "TH"),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_chomienque_non_fnb(name: str, content: str | None = None) -> bool:
    low = name.lower()
    return "bột umikai" in low


def _extract_brand(name: str, content: str | None, vendor: str | None, is_packaged: bool | None) -> tuple[str, str | None]:
    if not is_packaged:
        return "unbranded", None
    name_low = name.lower()
    hay = f"{name} {_clean_text(vendor)} {_clean_text(content)}".lower()
    # Special guard: "PG" in name confirmed as "Phú Gia" in content
    for pat, canonical in _BRAND_PATTERNS:
        if canonical == "Quế Lâm" and not re.search(r"\bquế\s+lâm\b", hay, re.I):
            continue
        if canonical == "Cát Phù Sa" and not re.search(r"\bcát\s+phù\s+sa\b", hay, re.I):
            continue
        if canonical == "An Mộc" and not re.search(r"\ban\s+mộc\b", hay, re.I):
            if not re.search(r"\bam\b", name_low, re.I):
                continue
        if re.search(pat, hay, re.I):
            return "branded", canonical
    return "unbranded", None


def _classify_category(name: str, ptype: str, content: str | None) -> tuple[str, bool | None]:
    low = name.lower()
    pt = ptype.strip().upper()
    ct_low = _clean_text(content).lower()

    # Cross-type keyword guards (Sapo product_type occasionally mislabels items)
    if "nếp cái hoa vàng" in low:
        return "rice_grain", False
    if "dầu đậu phộng" in low or "dầu hướng dương" in low or "dầu dừa" in low or "dầu oliu" in low or "dầu ăn" in low:
        return "cooking_oil", True
    if "muối hồng" in low:
        return "salt", True
    if "rong biển sấy" in low or "rong biển " in low:
        return "dried_seaweed", True
    if any(k in low for k in ("mứt ", "dưa cải chua", "kim chi", "chao ")):
        return "pickled_preserved", True
    if any(k in low for k in ("giò sống", "mọc ", "khô bò", "bò một nắng")):
        return "processed_meat", True
    if any(k in low for k in ("chả cá", "chà bông cá", "tép rong")) and any(k in low for k in ("chả cá", "chà bông", "sấy khô")):
        return "processed_seafood", True
    if "sữa hạt sen" in low:
        return "flour_starch", True

    if pt in ("RAU ĂN LÁ", "CỦ QUẢ"):
        return "fresh_vegetable", False
    if pt == "RAU GIA VỊ":
        return "fresh_herb", False
    if pt == "NẤM":
        return "fresh_mushroom", False
    if pt in ("TRÁI CÂY VIỆT", "TRÁI CÂY NHẬP"):
        return "fresh_fruit", False
    if pt == "TRỨNG":
        return "fresh_egg", False
    if pt in ("THỊT HEO", "THỊT BÒ"):
        return "fresh_meat", False
    if pt == "THỊT GÀ - VỊT":
        return "fresh_poultry", False
    if pt in ("CÁ", "THỦY HẢI SẢN"):
        if any(k in low for k in ("sấy khô", "khô ", "một nắng", "chà bông")):
            return "processed_seafood", True
        if any(k in ct_low for k in ("-18 độ", "-18°c", "cấp đông", "bảo quản đông lạnh")):
            return "frozen_seafood", True
        return "fresh_seafood", False
    if pt == "GẠO NẾP":
        return "rice_grain", True
    if pt in ("HẠT DINH DƯỠNG", "ĐẬU DINH DƯỠNG"):
        if any(k in low for k in ("kỷ tử", "táo đỏ")):
            return "other_packaged", True
        return "dried_legume_nut", True
    if pt == "BÚN, MIẾN, PHỞ, NUI, MÌ":
        return "noodle_pasta", True
    if pt == "GIA VỊ":
        if "đường " in low:
            return "sugar_sweetener", True
        return "spice_dry", True
    if pt == "TRÀ":
        return "coffee_tea", True
    if pt == "BÁNH, KẸO, MỨT":
        return "bread_bakery", True
    if pt == "SỮA VÀ BỘT NGŨ CỐC":
        if "bột " in low:
            return "flour_starch", True
        return "beverage_rtd", True
    if pt in ("KEM", "THỰC PHẨM CHAY KHÁC", "THỰC PHẨM CHẾ BIẾN SẴN TIỆN LỢI", "THỰC PHẨM CHẾ BIẾN SẴN ĂN LIỀN", "THỰC PHẨM DINH DƯỠNG", "SẢN PHẨM KHÁC"):
        if "mật ong" in low:
            return "syrup_puree", True
        if "bánh mì" in low:
            return "bread_bakery", True
        return "other_packaged", True
    return "other_packaged", True


def _extract_origin(name: str, ptype: str, content: str | None) -> str | None:
    pt = ptype.strip().upper()
    if pt == "TRÁI CÂY VIỆT":
        return "VN"
    ct = _clean_text(content)
    for pat in (
        r"(?:xuất\s*xứ|nguồn\s*gốc|vùng\s*trồng|khai\s*thác\s+từ)\s*[:\-]?\s*([^\n\r.,;|]{2,35})",
    ):
        m = re.search(pat, ct, re.I)
        if m:
            frag = m.group(1).lower()
            found = list(dict.fromkeys(code for p, code in _ORIGIN_MAP if re.search(p, frag)))
            if len(found) == 1:
                return found[0]
    # Guard against cultivars ("xoài úc", "khoai lang tím úc")
    low = re.sub(r"(?:xoài|khoai\s+lang\s+tím)\s+úc|giống\s+(?:nhật|mỹ|úc|hàn|pháp)", " ", name.lower())
    found = list(dict.fromkeys(code for p, code in _ORIGIN_MAP if re.search(p, low)))
    return found[0] if len(found) == 1 else None


def _parse_unit_and_content(name: str, variant: dict[str, Any], content: str | None, *, is_packaged: bool) -> tuple[str, str | None, str | None]:
    vt = _clean_text(variant.get("title")).lower()
    vunit = _clean_text(variant.get("unit")).lower()
    nm = _clean_text(name).lower()
    ct = _clean_text(content).lower()
    has_vt = bool(vt and vt != "default title")
    cands = [x for x in (vt if has_vt else "", vunit, nm) if x]

    for cand in cands:
        m_mul = re.search(r"(\d+)\s*(?:túi|gói|hộp|lon|chai)\s*[x×]\s*(\d+(?:[.,]\d+)?)\s*(g|gr|ml)\b", cand)
        if m_mul:
            total = int(m_mul.group(1)) * Decimal(m_mul.group(2).replace(",", "."))
            sval = str(int(total) if total == int(total) else total)
            return ("box" if "hộp" in cand else "pack"), sval, ("ml" if m_mul.group(3) == "ml" else "g")
        if re.search(r"(?:^|[\s\-–(])kg\s*(?:\)|$)", cand) and not re.search(r"\d+\s*(?:kg|g|gr|ml|l|lít)\b", cand):
            return ("pack" if is_packaged else "kg"), "1", "kg"
        m_l = re.search(r"\b(\d+(?:[.,]\d+)?)\s*(?:lít|l)\b", cand)
        if m_l:
            val = m_l.group(1).replace(",", ".")
            unit = "bottle" if ("chai" in cand or "dầu" in nm or "nước" in nm) else "pack"
            return unit, val, "l"
        m_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\b", cand)
        if m_ml:
            return ("bottle" if ("chai" in cand or "chai" in nm) else "pack"), m_ml.group(1).replace(",", "."), "ml"
        m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", cand)
        if m_kg:
            try:
                d = Decimal(m_kg.group(1).replace(",", "."))
                if Decimal("0.05") <= d <= Decimal("50"):
                    val = m_kg.group(1).replace(",", ".")
                    if "túi" in cand or "gói" in cand or is_packaged:
                        return "pack", val, "kg"
                    return ("kg" if d == Decimal("1") else "pack"), val, "kg"
            except Exception:
                pass
        m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", cand)
        if m_g:
            try:
                d = Decimal(m_g.group(1).replace(",", "."))
                if Decimal("1") <= d <= Decimal("50000"):
                    val = m_g.group(1).replace(",", ".")
                    return ("jar" if ("hũ" in cand or "hủ" in cand) else ("box" if "hộp" in cand else "pack")), val, "g"
            except Exception:
                pass

    # Check explicit "Khối lượng tịnh:" in content when title lacks weight
    m_ct = re.search(r"(?:khối\s*lượng(?:\s*tịnh)?|trọng\s*lượng)\s*[:\-]\s*(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|ml|l)\b", ct)
    if m_ct:
        val = m_ct.group(1).replace(",", ".")
        u_raw = m_ct.group(2)
        nu = "kg" if u_raw == "kg" else ("ml" if u_raw == "ml" else ("l" if u_raw == "l" else "g"))
        unit = "bottle" if nu in ("ml", "l") else ("jar" if "hũ" in nm else ("box" if "hộp" in nm else "pack"))
        return unit, val, nu

    src = " | ".join(cands)
    if "thùng" in src:
        return "carton", None, None
    if "vỉ" in src:
        return "tray", None, None
    if "hũ" in src or "hủ" in src:
        return "jar", None, None
    if "chai" in src:
        return "bottle", None, None
    if "hộp" in src:
        return "box", None, None
    if "túi" in src or "gói" in src or "combo" in src:
        return "pack", None, None
    return "pcs", None, None


class ChoMienQueAdapter(BaseSourceAdapter):
    """Normalize Sapo /collections/all/products.json records from https://chomienque.com (HCM)."""

    source_platform = "chomienque"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = True

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("name") or raw_record.get("title"))
        ptype = _clean_text(raw_record.get("product_type"))
        vendor = raw_record.get("vendor")
        content = raw_record.get("content") or raw_record.get("body_html")
        alias = str(raw_record.get("alias") or "").strip("/")
        url = f"https://chomienque.com/{alias}" if alias else f"https://chomienque.com/?p={pid}"

        category_code, is_packaged = _classify_category(parent_name, ptype, content)
        brand_status, brand = _extract_brand(parent_name, content, vendor, is_packaged)
        # Unbranded frozen seafood belongs in frozen_seafood_bulk (HG_CAT_01_BULK_LEAK)
        if category_code == "frozen_seafood" and brand is None:
            category_code = "frozen_seafood_bulk"
            is_packaged = False
        origin_country = _extract_origin(parent_name, ptype, content)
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
                except Exception:
                    raw_price = None
            unit, nc_val, nc_unit = _parse_unit_and_content(parent_name, v, content, is_packaged=bool(is_packaged))
            out.append(
                {
                    "supplier": CHOMIENQUE_SUPPLIER,
                    "distributor": CHOMIENQUE_SUPPLIER,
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
                        "platform": "chomienque_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"CMQ-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://chomienque.com/collections/all/products.json",
                        "price_includes_vat": True,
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
