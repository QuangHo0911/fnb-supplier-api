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

# Verified live in browser on https://likefruit.com.vn/lien-he, /gioi-thieu, and /cart:
# - CÔNG TY TNHH LIKE FRUIT, MST 0318969170
# - 473 Lạc Long Quân, P. Hoà Bình / P.5, Q.11, TP.HCM
# - Phones: 0799.577.866 / 0769.577.866
# - Zero VAT disclosure anywhere on site, policies, product pages, or /cart -> price_includes_vat=None (SP-02).
LIKEFRUIT_SUPPLIER: dict[str, Any] = {
    "name": "Like Fruit (CÔNG TY TNHH LIKE FRUIT)",
    "supplier_role": "retailer",
    "city_code": "HCM",
    "address": "473 Lạc Long Quân, Phường 5, Quận 11, TP. Hồ Chí Minh",
    "phone": "+84799577866",
    "secondary_phones": ["+84769577866"],
    "website_url": "https://likefruit.com.vn",
    "source_platform": "likefruit",
    "source_supplier_id": "likefruit-hcm",
}

_VN_RE = (
    r"\bviệt nam\b|\bvietnam\b|\bđà lạt\b|\blâm đồng\b|\btiền giang\b|\bbến tre\b|"
    r"\bmộc châu\b|\bhưng yên\b|\bphù cừ\b|\bcẩm mỹ\b"
)

_CN_RE = r"\btrung quốc\b|\bnội\s*đ[iị]a\s*trung\b|\bchina\b|\bvân nam\b|\blệ giang\b|\bbắc kinh\b|\bphúc kiến\b|\btân cương\b"

_ORIGIN_MAP: tuple[tuple[str, str], ...] = (
    (_VN_RE, "VN"),
    (_CN_RE, "CN"),
    (r"\bnew\s*zealand\b|\bnewzealang?\b|\bnz\b", "NZ"),
    (r"\búc\b|\baustralia\b", "AU"),
    (r"\bhàn quốc\b|\bhàn\b|\bkorean?\b", "KR"),
    (r"\bnhật bản\b|\bnhật\b|\bjapan\b", "JP"),
    (r"\bthái lan\b|\bthailand\b|\bthái\b", "TH"),
    (r"\bnam phi\b|\bsouth africa\b|\bnp\b", "ZA"),
    (r"\bchile\b", "CL"),
    (r"\bpháp\b|\bfrance\b", "FR"),
    (r"\bý\b|\bitaly\b", "IT"),
    (r"\bđức\b|\bgermany\b", "DE"),
    (r"\bđài loan\b|\btaiwan\b", "TW"),
    (r"\bperu\b", "PE"),
    (r"\bấn độ\b|\bindia\b", "IN"),
    (r"\bhà lan\b|\bnetherlands\b", "NL"),
    (r"\bai cập\b|\begypt\b", "EG"),
    (r"\bcanada\b", "CA"),
    (r"\bisrael\b", "IL"),
    (r"\btunn?isia\b", "TN"),
    (r"\biran\b", "IR"),
    (r"\btây ban nha\b|\bspain\b", "ES"),
    (r"(?<!cẩm\s)(?<!xã\s)(?<!nam\s)\bmỹ\b|\busa\b|\bhoa kỳ\b", "US"),
)

# Canonical brand names aligned with master.db / peer DBs (0 BRAND_SLUG_CONFLICT).
_BRAND_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bsunview\s+raisins?\b|\bsunview\b", "Sunview Raisins"),
    (r"\bferrero\s+rocher\b", "Ferrero Rocher"),
    (r"\bajinomoto\b", "Ajinomoto"),
    (r"\bbundaberg\b", "Bundaberg"),
    (r"\bchabaa\b", "Chabaa"),
    (r"\bdongwon\b", "Dongwon"),
    (r"\bmisura\b", "Misura"),
    (r"\bmiwon\b", "Miwon"),
    (r"\bknorr?\b", "Knorr"),
    (r"\bricol[ae]\b|\briocole\b", "Ricola"),
    (r"\bleibn?iz\b|\bleibinz\b", "Leibniz"),
    (r"\bhướng\s+dương\s+bà\s+già\b", "Babkiny"),
    (r"\bnuts?\s+talk\b|\bnút\s+talk\b", "Nuts Talk"),
    (r"\bvitafrut\b", "Vitafrut"),
    (r"\bbelleville\b", "Belleville"),
    (r"\bwellheim\b", "Wellheim"),
    (r"\bo\s+my\s+pop\b", "O My Pop"),
    (r"\bbột\s+pha\s+nước\s+cam\s+tang\b", "Tang"),
    (r"\bhonga\b", "Honga"),
    (r"\bmadi\b", "Madi"),
    (r"\bbonart\b", "Bonart"),
    (r"\bcocomong\b", "Cocomong"),
    (r"\bsanwan\b", "Sanwan"),
    (r"\baukobe\b", "Aukobe"),
    (r"\bnakayama\b", "Nakayama"),
    (r"\btacago\b", "Tacago"),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def is_likefruit_non_fnb(name: str, raw_cat: str | None, content: str | None = None) -> bool:
    pt = (raw_cat or "").strip().upper()
    low = name.lower()
    ct_low = _clean_text(content).lower()
    # Keep edible TRANG TRÍ fruit trays whose content describes imported fruit (MS57, MS58)
    if pt == "TRANG TRÍ":
        if "trái cây nhập khẩu" in ct_low:
            return False
        return True
    # Ornamental Tết peach tree / branch -> non-F&B
    if any(k in low for k in ("cây đào tươi", "cành đào tươi", "cây đào trưng")):
        return True
    # Do NOT match bare "nơ " (false positive on "KẸO CHOCOLATE - HONGA NƠ")!
    if any(k in low for k in ("mẫu quà tặng trái cây", "giỏ rỗng", "hộp rỗng", "túi giấy", "ruy băng", "bó hoa", "bình giữ nhiệt", "muỗng nĩa")):
        return True
    return False


def _match_single_origin(text: str) -> str | None:
    low = text.lower()
    # Prioritize explicit "trồng tại Việt Nam" & "Vân Nam" before cultivar tokens
    if "trồng tại việt nam" in low:
        return "VN"
    if "vân nam" in low and "thái" in low:
        return "CN"
    frag = re.sub(
        r"giống\s+(?:nhật(?:\s+bản)?|mỹ|úc|hàn(?:\s+quốc)?|đài\s*loan|trung\s*quốc|thái(?:\s+lan)?)|dưa\s+sữa\s+nhật",
        " ",
        low,
    )
    found = list(dict.fromkeys(code for pat, code in _ORIGIN_MAP if re.search(pat, frag)))
    return found[0] if len(found) == 1 else None


def _extract_origin(vname: str, ptype: str, content: str | None) -> str | None:
    low = vname.lower()
    pt = ptype.strip().upper()
    if pt == "SET QUÀ TẾT" or any(k in low for k in ("giỏ ", "mâm ", "khay quà")):
        return None
    if "combo " in low and not re.search(r"combo\s+\d+\s*(?:gói|hộp|chai|lon|bịch|túi)\b", low):
        return None
    hit = _match_single_origin(vname)
    if hit:
        return hit
    ct = _clean_text(content)
    m = re.search(r"(?:xuất\s*xứ|nguồn\s*gốc)\s*[:\-]\s*([^\n\r.,;|]{2,35})", ct, re.I)
    if m:
        return _match_single_origin(m.group(1))
    return None


def _classify_category(name: str, ptype: str) -> tuple[str, bool | None]:
    low = name.lower()
    pt = ptype.strip().upper()
    # 1. Explicit fresh-fruit / veg guards (avoid "hạt nhỏ", "socola", "thanh trà" traps!)
    if any(g in low for g in ("nho kẹo", "lê sữa", "dưa sữa", "vú sữa", "hồng giòn socola", "hồng socola", "thanh trà")):
        return "fresh_fruit", False
    if "vải trứng phù cừ" in low or ("hạt nhỏ" in low and "vải " in low):
        return "fresh_fruit", False
    if any(k in low for k in ("khoai lang", "cà chua cherry")) and not any(x in low for x in ("sấy", "chiên", "snack", "bánh ")):
        return "fresh_vegetable", False

    # 2. Specific packaged/processed items (catches pt=None leaks & Sapo mislabels)
    if any(k in low for k in ("trà ", "cà phê sữa hòa tan", "cà phê ")):
        return "coffee_tea", True
    if "giấm táo" in low:
        return "vinegar_cooking_wine", True
    if "đào ngâm" in low:
        return "canned_veg_fruit", True
    if any(k in low for k in ("xí muội", "mứt ")):
        return "pickled_preserved", True
    if any(k in low for k in ("dầu hoa cải", "dầu ăn", "dầu oliu", "dầu hướng dương")):
        return "cooking_oil", True
    if low.startswith("bơ ") and "bơ booth" not in low and "bơ 034" not in low and "bơ sáp" not in low:
        if "le chef" in low:
            return "butter_cheese", True
    if any(k in low for k in ("yến mạch", "hafer flocken")):
        return "rice_grain", True
    if any(k in low for k in ("thanh gạo lứt", "bánh ", "kẹo ")):
        return "bread_bakery", True
    if any(k in low for k in ("nước sương sáo", "bột pha nước cam", "đông trùng hạ thảo", "nước trái cây")):
        return "beverage_rtd", True
    if "bia " in low:
        return "alcohol_spirits", True
    if any(k in low for k in ("táo đỏ khô", "chà là khô", "chà là sấy", "nho khô", "bắp rang bơ", "bỏng ngô", "sấy dẻo", "sấy khô", "socola", "chocolate")):
        return "other_packaged", True

    # 3. Sapo product_type fallbacks
    if pt == "BÁNH KẸO":
        return "bread_bakery", True
    if pt == "RƯỢU":
        return "alcohol_spirits", True
    if pt == "SỮA":
        return "milk_cream", True
    if pt == "NƯỚC":
        return "beverage_rtd", True
    if pt == "GIA VỊ":
        return "spice_dry", True
    if pt in ("ĐỒ KHÔ", "ĐỒ ĐÔNG LẠNH", "ĐỒ MÁT", "SET QUÀ TẾT"):
        return "other_packaged", True
    if "hạt " in low.replace("không hạt", "").replace("hạt nhỏ", ""):
        return "dried_legume_nut", True
    return "fresh_fruit", False


def _extract_brand(name: str, content: str | None, is_packaged: bool | None) -> tuple[str, str | None]:
    if not is_packaged:
        return "unbranded", None
    hay = f"{name} {_clean_text(content)}".lower()
    for pat, canonical in _BRAND_PATTERNS:
        if re.search(pat, hay, re.I):
            return "branded", canonical
    return "unbranded", None


def _parse_unit_and_content(name: str, variant: dict[str, Any], *, is_packaged: bool) -> tuple[str, str | None, str | None]:
    vt = _clean_text(variant.get("title")).lower()
    vunit = _clean_text(variant.get("unit")).lower()
    nm = _clean_text(name).lower()
    has_vt = bool(vt and vt != "default title")

    # Range guard including "1–2kg" (unit only on right bound!)
    if re.search(r"\d+(?:[.,]\d+)?\s*(?:kg|g|gr)?\s*[-–~]\s*\d+(?:[.,]\d+)?\s*(?:kg|g|gr)\b", f"{vt} {nm}"):
        if "set" in nm or "giỏ" in nm:
            return "pcs", None, None

    # Multi-pack prefix multipliers: "[Lốc 6 lon] ... Lon 230ml", "[Combo 3 hộp] ... 70G", "[3 GÓI] ... 500g", "[2 chai] ... 500gr"
    m_pref = re.search(r"\[\s*(?:lốc|combo)?\s*(\d+)\s*(?:lon|hộp|gói|chai|bịch)\s*\]", nm)
    if m_pref and not has_vt:
        qty = int(m_pref.group(1))
        m_w = re.search(r"(\d+(?:[.,]\d+)?)\s*(ml|gr|gram|g|kg)\b", nm)
        if m_w:
            val = Decimal(m_w.group(1).replace(",", ".")) * qty
            u_raw = m_w.group(2)
            nu = "ml" if u_raw == "ml" else ("kg" if u_raw == "kg" else "g")
            sval = format(val.normalize(), "f")
            if "." in sval:
                sval = sval.rstrip("0").rstrip(".")
            return "pack", sval, nu

    # "KG 2 Mặc định" variant means 2 x 500g = 1 kg when parent has "500g"
    if has_vt and re.fullmatch(r"kg\s*2\s*(?:mặc định)?", vt) and "500" in nm:
        return "kg", "1", "kg"

    # Carton multipliers: "Thùng 4h", "Thùng 10h", "THÙNG (6 TÚI)", "THÙNG 12H", "THÙNG 12"
    if has_vt and "thùng" in vt:
        m_cnt = re.search(r"thùng\s*\(?\s*(\d+)\s*(?:hộp|h|túi|gói|chai|lon|bịch)?\s*\)?", vt)
        if m_cnt:
            qty = int(m_cnt.group(1))
            # Check single-unit weight in parent name (e.g., 425g, 500gr, 330gr, 125gr, 1kg)
            m_pw = re.search(r"(\d+(?:[.,]\d+)?)\s*(kg|gr|gram|g|ml)\b", nm)
            if m_pw and (is_packaged or re.search(r"\b\d+\s*(?:hộp|h|túi|gói|chai|lon|bịch)\b", vt) or qty in (12, 20, 21, 24)):
                total = Decimal(m_pw.group(1).replace(",", ".")) * qty
                u_raw = m_pw.group(2)
                nu = "kg" if u_raw == "kg" else ("ml" if u_raw == "ml" else "g")
                sval = format(total.normalize(), "f")
                if "." in sval:
                    sval = sval.rstrip("0").rstrip(".")
                return "carton", sval, nu
            if is_packaged:
                return "carton", None, None

    # Sapo fresh-fruit crate/carton variants like "Thùng 17.5 Mặc định", "Sọt 5.6 Mặc định" (omitting "kg")
    if has_vt and not is_packaged:
        m_crate = re.search(r"\b(thùng|sọt|xách)\s+(\d+(?:[.,]\d+)?)\s*(?:mặc định)?\b", vt)
        if m_crate and not re.search(r"\d\s*(?:kg|gr|g)\b", vt):
            d = Decimal(m_crate.group(2).replace(",", "."))
            if Decimal("0.5") <= d <= Decimal("30"):
                val = m_crate.group(2).replace(",", ".")
                return ("carton" if m_crate.group(1) == "thùng" else "pack"), val, "kg"

    cands = [x for x in (vt if has_vt else "", vunit, nm) if x]
    for cand in cands:
        if re.search(r"(?:^|[\s\-–(])kg\s*(?:\)|$)", cand) and not re.search(r"\d+\s*(?:kg|g|gr|ml|l|lít)\b", cand):
            return ("pack" if is_packaged else "kg"), "1", "kg"
        m_mul = re.search(r"(\d+)\s*(?:chai|lon|hộp|gói)\s*[x×]\s*(\d+(?:[.,]\d+)?)\s*(ml|gr|gram|g)\b", cand)
        if m_mul:
            val = Decimal(m_mul.group(2).replace(",", ".")) * int(m_mul.group(1))
            sval = str(int(val) if val == int(val) else val)
            return ("box" if "hộp" in cand else "pack"), sval, ("ml" if m_mul.group(3) == "ml" else "g")
        m_l = re.search(r"\b(\d+(?:[.,]\d+)?)\s*(?:lít|l)\b", cand)
        if m_l:
            return ("bottle" if "chai" in cand else "pack"), m_l.group(1).replace(",", "."), "l"
        m_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\b", cand)
        if m_ml:
            return ("bottle" if "chai" in cand else ("can" if "lon" in cand else "pack")), m_ml.group(1).replace(",", "."), "ml"
        m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", cand)
        if m_kg:
            try:
                d = Decimal(m_kg.group(1).replace(",", "."))
                if Decimal("0.05") <= d <= Decimal("50"):
                    val = m_kg.group(1).replace(",", ".")
                    if "thùng" in cand:
                        return "carton", val, "kg"
                    if "giỏ" in cand:
                        return "pcs", val, "kg"
                    if "hộp" in cand:
                        return "box", val, "kg"
                    if is_packaged or "túi" in cand or "bịch" in cand:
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
                    return ("jar" if "hũ" in cand or "hủ" in cand else ("box" if "hộp" in cand else ("tray" if "khay" in cand else "pack"))), val, "g"
            except Exception:
                pass

    src = " | ".join(cands)
    if "thùng" in src:
        return "carton", None, None
    if "hũ" in src or "hủ" in src:
        return "jar", None, None
    if "hộp" in src:
        return "box", None, None
    if "khay" in src:
        return "tray", None, None
    if "túi" in src or "gói" in src or "lốc" in src:
        return "pack", None, None
    return "pcs", None, None


class LikeFruitAdapter(BaseSourceAdapter):
    """Normalize Sapo /collections/all/products.json records from https://likefruit.com.vn (HCM)."""

    source_platform = "likefruit"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("name") or raw_record.get("title"))
        ptype = _clean_text(raw_record.get("product_type"))
        content = raw_record.get("content") or raw_record.get("body_html")
        alias = str(raw_record.get("alias") or "").strip("/")
        url = f"https://likefruit.com.vn/{alias}" if alias else f"https://likefruit.com.vn/?p={pid}"

        category_code, is_packaged = _classify_category(parent_name, ptype)
        brand_status, brand = _extract_brand(parent_name, content, is_packaged)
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
            unit, nc_val, nc_unit = _parse_unit_and_content(parent_name, v, is_packaged=bool(is_packaged))
            out.append(
                {
                    "supplier": LIKEFRUIT_SUPPLIER,
                    "distributor": LIKEFRUIT_SUPPLIER,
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
                        "platform": "likefruit_hcm",
                        "source_type": str(self.source_type),
                        "source_sku": f"LKF-{vid}",
                        "raw_category": ptype or None,
                        "url": url,
                        "api_endpoint": "https://likefruit.com.vn/collections/all/products.json",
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
