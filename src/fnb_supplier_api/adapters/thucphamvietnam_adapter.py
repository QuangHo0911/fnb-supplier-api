from __future__ import annotations

from datetime import UTC, datetime
import html
import re
from typing import Any
import unicodedata

from ..enums import SourceType
from ..schemas import IngestOfferItem
from .base import BaseSourceAdapter, resolve_frozen_protein_category, resolve_manufacturing_origin_iso2

# Verified from https://thucphamvietnam.com.vn/lien-he & footer (no MST published on contact page).
THUCPHAMVIETNAM_SUPPLIER: dict[str, Any] = {
    "name": "Công ty TNHH phân phối thực phẩm sạch Việt Nam",
    "supplier_role": "distributor",
    "city_code": "HAN",
    "address": "Số 45, ngõ 4, thôn Đông, Tàm Xá, Đông Anh, Hà Nội",
    "phone": "+84989603612",
    "secondary_phones": ["+842438836786", "+84911219089", "+84918989659", "+84968801056"],
    "website_url": "https://thucphamvietnam.com.vn",
    "source_platform": "thucphamvietnam",
    "source_supplier_id": "thucphamvietnam-han",
}

_COUNTRY_OR_NONBRAND_VENDORS = {
    "france", "new zealand", "việt nam", "viet nam", "singapore", "bỉ, hà lan",
    "australia", "italy", "hà lan", "uruguay", "poland eu", "poland", "frozen",
    "mỹ", "usa", "đức", "germany", "pháp", "ý", "úc", "nhật", "hàn quốc",
    "tây ban nha", "spain", "bỉ", "belgium", "canada", "ba lan", "nga",
    "brazil", "argentina", "đan mạch", "thái lan", "ấn độ", "p", "khác", "bayonne",
}

_BRAND_CANONICAL: dict[str, str] = {
    "paysan breton": "Paysan Breton",
    "paysan": "Paysan Breton",
    "pb": "Paysan Breton",
    "tatua": "Tatua",
    "emborg": "Emborg",
    "panzani": "Panzani",
    "pazani": "Panzani",
    "heinz": "Heinz",
    "heiz": "Heinz",
    "casa rinaldi": "Casa Rinaldi",
    "casa r.": "Casa Rinaldi",
    "puget": "Puget",
    "lambweston": "Lamb Weston",
    "lamb weston": "Lamb Weston",
    "dairymont": "Dairymont",
    "président": "Président",
    "president": "Président",
    "anchor": "Anchor",
    "rich's": "Rich's",
    "richs": "Rich's",
    "zelachi": "Zelachi",
    "lactalis": "Lactalis",
    "friendship": "Friendship",
    "conaprole": "Conaprole",
    "fiordinaso": "Fiordimaso",
    "fiordimaso": "Fiordimaso",
    "even": "Even",
    "victoria": "Victoria",
    "difendi": "Difendi",
    "p. jacquin & fils": "P. Jacquin & Fils",
    "pagani": "Pagani",
    "bell orto": "Bell Orto",
    "maurel": "Maurel",
    "sylva": "Sylva",
    "dallari": "Dallari",
    "crespo": "Crespo",
    "vivo": "Vivo",
    "pic's": "Pic's",
    "picot": "Picot",
    "ufc": "UFC",
    "fallot": "Fallot",
    "aviko": "Aviko",
    "allana": "Allana",
    "midfield": "Midfield",
    "isio omega 3&6": "Isio",
    "isio": "Isio",
    "labeyrie": "Labeyrie",
    "cremiere de france": "Cremiere De France",
    "sarrade": "Sarrade",
    "sabroso": "Sabroso",
    "rafael salgado (rs)": "Rafael Salgado",
    "country house": "Country House",
    "amaltal": "Amaltal",
    "pure aotearoa": "Pure Aotearoa",
}

_BRAND_TITLE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(rf"\b{re.escape(k)}\b", re.I), v)
    for k, v in sorted(_BRAND_CANONICAL.items(), key=lambda x: -len(x[0]))
    if len(k) >= 3 or k == "pb"
)

_BRAND_LABEL_RE = re.compile(r"(?:nhãn\s*hi[ệeê]u|thương\s*hiệu|hãng\s*sản\s*xuất)\s*:\s*([^\n.;]+)", re.I)
_BRAND_PROSE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:allana|aviko|midfield|cotleo)\b", re.I), ""),
)
_ORIGIN_LINE_RE = re.compile(r"(?:xuất\s*xứ(?:\s+sản\s+phẩm)?|sản\s*xuất\s+tại|nhập\s*khẩu\s+từ)\s*(?::|\s+)\s*([^\n.;]+)", re.I)
_ORIGIN_EXTRA_ISO2: tuple[tuple[str, str], ...] = (
    ("uruguay", "UY"),
    ("chile", "CL"),
    ("anh", "GB"),
)
_ORIGIN_STOP_RE = re.compile(r"\s+(?:nhãn\s*hi[ệeê]u|thương\s*hiệu|đóng\s*gói|bảo\s*quản|hạn\s*sử\s*dụng|quy\s*cách|thành\s*phần|trọng\s*lượng|khối\s*lượng|theo\s+tiêu\s+chuẩn)\b.*$", re.I)
_MEASURE_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(kg|gr|g|ml|lít|lit|l)(?=$|[\s).,;/|*×x+\-])", re.I)
_PER_PIECE_PAREN_RE = re.compile(r"\([^)]*/\s*(?:lát|con|miếng|chiếc|cái)\s*\)", re.I)
_RANGE_MEASURE_RE = re.compile(r"\d+(?:[.,]\d+)?\s*(?:kg|gr|g|ml|l)?\s*[-–—]\s*\d+(?:[.,]\d+)?\s*(?:kg|gr|g|ml|l)", re.I)
_SUMMARY_BOX_RE = re.compile(r"quy\s*cách(?:\s+đóng\s+gói)?\s*:\s*hộp\s+(\d+(?:[.,]\d+)?)\s*(kg|g)", re.I)
_SUMMARY_CARTON_ITEM_RE = re.compile(r"quy\s*cách(?:\s+đóng\s+gói)?\s*:\s*\d+\s*[x×]\s*(\d+(?:[.,]\d+)?)\s*(kg|g|ml|l)", re.I)
_OPTIONAL_BRAND_CATS = frozenset({
    "fresh_vegetable", "fresh_herb", "fresh_mushroom", "fresh_fruit",
    "fresh_meat", "fresh_poultry", "fresh_seafood",
    "frozen_meat_bulk", "frozen_seafood_bulk",
})


def _clean_text(raw: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(str(raw or ""))).replace("\xa0", " ")).strip()


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>|</p>|</li>|</tr>|</div>", "\n", raw, flags=re.I)
    text = re.sub(r"</?(?:span|strong|b|em|i|a|u|small)[^>]*>", "", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return unicodedata.normalize("NFC", html.unescape(text)).replace("\xa0", " ")


def is_thucphamvietnam_non_fnb(name: str, product_type: str) -> bool:
    pt = product_type.lower()
    low = name.lower()
    return (
        "thực phẩm chức năng" in pt
        or "placenta 40000" in low
        or low in ("cao chè vằng", "râu ngô khô sạch", "răng cưa chó đẻ", "lá sen khô sạch")
    )


def _canonicalize_brand(raw: str | None) -> str | None:
    if not raw:
        return None
    s = _clean_text(raw).strip(" .,;:-")
    if not s or len(s) < 2:
        return None
    low = s.lower()
    if low in _COUNTRY_OR_NONBRAND_VENDORS:
        return None
    if low in _BRAND_CANONICAL:
        return _BRAND_CANONICAL[low]
    return s.title() if s.isupper() and len(s) > 4 else s


def _resolve_origin_iso(text: str | None) -> str | None:
    if not text:
        return None
    low = text.lower().strip()
    if low in ("frozen", "p", "khác", "bỉ, hà lan"):
        return None
    code = resolve_manufacturing_origin_iso2(text)
    if code is not None:
        return code
    for token, iso in _ORIGIN_EXTRA_ISO2:
        if re.search(rf"(?<!\w){re.escape(token)}(?!\w)", low):
            return iso
    return None


def _extract_brand(name: str, vendor: str, body_text: str) -> str | None:
    # HG-BRAND-07: verified brand in title beats body label copy-paste typos (e.g. "Pic's" title vs "Nhãn hiệu: PICOT").
    for pat, canonical in _BRAND_TITLE_PATTERNS:
        if pat.search(name):
            if canonical == "Paysan Breton" and not re.search(r"\b(?:bơ|phô\s*mai|kem|sữa)\b", name.lower()):
                continue
            return canonical
    # Special Casa R. shorthand used in Casa Rinaldi body text.
    if re.search(r"\bcasa\s+r\.", body_text, re.I) or re.search(r"\bcasa\s+r\.?\b", name, re.I):
        return "Casa Rinaldi"
    # Structured brand label in body_text (allows typo "Nhãn hiêu: Zelachi") beats generic country vendor.
    bm = _BRAND_LABEL_RE.search(body_text)
    if bm:
        cand = _ORIGIN_STOP_RE.sub("", _clean_text(bm.group(1))).split("Đóng gói")[0].strip(" .,;:")
        cb = _canonicalize_brand(cand)
        if cb:
            return cb
    # Prose-level verified brands when structured label is missing (e.g. "nhãn hiệu Allana", "Khoai tây Aviko").
    for pat, _ in _BRAND_PROSE_PATTERNS:
        pm = pat.search(body_text)
        if pm:
            tok = pm.group(0).lower()
            return _BRAND_CANONICAL.get(tok, pm.group(0))
    # Safe brand vendor (NOT country name / "Frozen" / GI "Bayonne"!).
    return _canonicalize_brand(vendor)


def _classify_category(name: str, product_type: str, brand: str | None, body_text: str = "") -> str:
    low = name.lower().strip()
    pt = product_type.lower().strip()
    body_low = body_text.lower()

    if "thực phẩm chức năng" in pt:
        return "office_household"
    # Eggs BEFORE meat regex so "Trứng gà" / "Trứng vịt muối" never fall into frozen_meat_bulk!
    if "trứng vịt muối" in low:
        return "pickled_preserved"
    if re.search(r"^trứng\s+(?:gà|vịt|cút)\b", low):
        return "fresh_egg"
    # Dairy / milk / butter / cheese FIRST so "Sữa bò tươi" never hits meat regex!
    if re.search(r"(?:phô\s*mai|mozzarella|mozza|mascarpone|cheddar|emmental|gouda|camembert|brie|gorgonzola|provolone|grana\s+padano|edam|\bbơ\s+(?:lạt|mặn|thực\s+vật|động\s+vật|nhạt))", low) or pt in ("phô mai", "bơ"):
        return "butter_cheese"
    if re.search(r"(?:whipping|topping\s+cream|kem\s+sữa|kem\s+tươi|kem\s+béo|kem\s+chua|kem\s+nấu|kem\s+xịt|kem\s+làm\s+bánh|kem\s+trang\s+trí|kem\s+đặc\s+làm\s+bánh|sữa\s+(?:tươi|bò|chua|thanh\s+trùng|tiệt\s+trùng))", low) or pt in ("kem sữa", "kem trang trí", "sữa tươi"):
        return "milk_cream"
    # Canned / preserved fruits & sun-dried tomatoes
    if re.search(r"(?:anh\s+đào\s+ngâm|cà\s+chua\s+khô)", low):
        return "canned_veg_fruit"
    # Antipasti / olives / pickles BEFORE oils so "Atiso ngâm dầu hạt hướng dương" -> pickled_preserved!
    if re.search(r"(?:ngâm\s+dầu|ngâm\s+giấm|ngâm\s+dấm|ô\s*liu\s+(?:trái|xanh|đen)|oliu\s+(?:trái|xanh|đen)|olives?\s+|dưa\s+chuột\s+(?:bao\s+tử|ngâm)|hành\s+trắng\s+ngâm|atiso\s+ngâm|nụ\s+bạch\s+hoa)", low) and not re.search(r"^dầu\s+(?:ô\s*liu|oliu|olive)\b", low):
        return "pickled_preserved"
    if re.search(r"(?:cà\s+chua\s+(?:trái\s+)?lột\s+vỏ|cà\s+chua\s+đóng\s+hộp)", low) or (pt == "cà nghiền" and "cà" in low):
        return "canned_tomato"
    if re.search(r"(?:^dấm\s+|^giấm\s+)", low):
        return "vinegar_cooking_wine"
    if re.search(r"(?:bơ\s+đậu\s+phộng|mứt\s+|sốt\s+|xốt\s+|mayonnaise|cà\s+nghiền|cà\s+chua\s+nghiền|mustard|mù\s+tạt|tương\s+cà|tương\s+ớt|đậu\s+sốt\s+cà)", low) or pt in ("bơ đậu phộng", "sốt"):
        return "sauce_condiment"
    if re.search(r"(?:^nước\s+dừa\b|^nước\s+ép\b|^sữa\s+ngô$)", low):
        return "beverage_rtd"
    if re.search(r"(?:dầu\s+ô\s*liu|dầu\s+oliu|dầu\s+olive|truffle)", low) and "dầu" in low:
        return "specialty_oil"
    if re.search(r"\bdầu\s+", low) or pt == "dầu":
        return "cooking_oil"
    if re.search(r"(?:gnocchi|pasta|spaghetti|penne|fusilli|farfalle|linguine|fettuccine|lasagna|ravioli|mì\s+|nui\s+)", low) or pt in ("mì", "mì pháp"):
        return "noodle_pasta"
    if re.search(r"(?:gạo\s+|risotto)", low) or pt == "gạo":
        return "rice_grain"
    if re.search(r"(?:nấm\s+.*khô|nấm\s+trumpets|nấm\s+chanterelles|nấm\s+fungui|porcini|^đỗ\s+đen$)", low) or pt in ("nấm", "nâm"):
        return "dried_legume_nut"
    if re.search(r"(?:bột\s+bắp|bột\s+mì|bột\s+cous|couscous|bột\s+sắn\s+dây)", low) or pt == "bột":
        return "flour_starch"
    if re.search(r"(?:bắp\s+ngọt\s+lambweston|đậu\s+hà\s+lan\s+lambweston)", low):
        return "frozen_produce"
    if re.search(r"(?:khoai\s+tây|pomesfries|french\s+fries|pizza|nugget)", low) or pt == "khoai tây":
        return "frozen_prepared_food"
    if low in ("cà chua", "rau bí", "bí đỏ( bí ngô)", "bí đỏ", "su hào", "cà rốt", "ngô ngọt bắp", "ngô nếp bắp"):
        return "fresh_vegetable"
    if low in ("chuối tiêu", "đu đủ"):
        return "fresh_fruit"
    # Processed meats / cured ham / sausage BEFORE raw meat & seafood!
    if re.search(r"(?:xúc\s+xích|jambon|bacon|pate|pa\s*tê|hun\s+khói|xông\s+khói|gan\s+ngỗng|foie\s+gras|đùi\s+lợn\s+muối|nem\s+chua|giò\s+lụa|giò\s+bò)", low):
        if re.search(r"(?:cá\s+hồi|tôm|mực|cá\s+)", low):
            return "processed_seafood"
        return "processed_meat"
    # Buffalo beef cuts (Indian buffalo codes M64/M62/M45/M41/M46/M66 & "bắp cá lóc") MUST beat seafood regex!
    if re.search(r"(?:\b(?:m64|m62|m45|m41|m11|m46|m66)\b|bắp\s+cá\s+lóc)", low):
        return resolve_frozen_protein_category("frozen_meat", name, brand) or "frozen_meat_bulk"
    # Processed / dried seafood & caviar/roe BEFORE raw seafood!
    if re.search(r"(?:chả\s+cá|chả\s+mực|mực\s+khô|khô\s+mực|trứng\s+cá|cá\s+chỉ\s+vàng)", low):
        return "processed_seafood"
    if re.search(r"(?:ốc\s+hương\s+sống)", low):
        return "fresh_seafood"
    if re.search(r"(?:tôm\s+|cá\s+|mực\s+|bạch\s+tuộc|cua\s+|sò\s+|hàu\s+|vẹm\s+|đùi\s+ếch|ngao\b|ốc\s+hương|bề\s+bề|đầu\s+râu\s+mực)", low) or pt in ("tôm sú", "cá", "hải sản đông lạnh"):
        cat = resolve_frozen_protein_category("frozen_seafood", name, brand) or "frozen_seafood_bulk"
        if cat == "frozen_seafood_bulk" and "ướp đá lúc tươi" in body_low and "đông lạnh" not in body_low:
            return "fresh_seafood"
        return cat
    if re.search(r"(?:thịt\s+|thị\s+lợn|bò\b|heo\b|lợn\b|trâu\b|gà\b|vịt\b|cừu\b|giò\s+heo|da\s+heo|sụn\s+|sun\s+ức|xương\s+|ba\s+chỉ|ba\s+rọi|nạc\s+|thăn\b|sườn\s+|dạ\s+dày|nầm\s+|nạm\s+|xách\s+bò|tràng\s+|móng\s+giò|đuôi\s+)", low):
        cat = resolve_frozen_protein_category("frozen_meat", name, brand) or "frozen_meat_bulk"
        if cat == "frozen_meat_bulk" and re.search(r"(?:tươi\s+sống|thịt\s+tươi\s+100%)", body_low) and "đông lạnh" not in body_low:
            return "fresh_meat"
        return cat
    if re.search(r"(?:tỏi\s+đen|cao\s+tỏi|mật\s+ong)", low):
        return "other_packaged"
    return "other_packaged"


def _parse_unit_and_content(name: str, category_code: str, summary_text: str = "") -> tuple[str, str | None, str | None]:
    # HG-PACK-01: strip per-slice/per-piece parenthetical specs (e.g. "(50g/lát)", "(66g – 100g/con)")
    # before matching package net weight!
    cleaned_name = _RANGE_MEASURE_RE.sub("", _PER_PIECE_PAREN_RE.sub("", name))
    mm = _MEASURE_RE.search(cleaned_name)
    if mm:
        qty_str = mm.group(1).replace(",", ".")
        raw_u = mm.group(2).lower()
        nc_u = "ml" if raw_u == "ml" else ("l" if raw_u in ("l", "lit", "lít") else ("kg" if raw_u == "kg" else "g"))
        if category_code == "butter_cheese" and nc_u == "kg" and float(qty_str) >= 2.0:
            return "pcs", None, None
        unit = "box" if "hộp" in name.lower() else ("bottle" if ("chai" in name.lower() or "dạng xịt" in name.lower()) else "pack")
        return unit, qty_str, nc_u
    # Explicit summary spec ("Quy cách đóng gói: Hộp 1Kg, Thùng 6 hộp" or "Quy cách: 12x1,7kg")
    bm = _SUMMARY_BOX_RE.search(summary_text)
    if bm:
        qty_str = bm.group(1).replace(",", ".")
        nc_u = "kg" if bm.group(2).lower() == "kg" else "g"
        return "box", qty_str, nc_u
    cm = _SUMMARY_CARTON_ITEM_RE.search(summary_text)
    if cm and category_code != "butter_cheese":
        qty_str = cm.group(1).replace(",", ".")
        raw_u = cm.group(2).lower()
        nc_u = "ml" if raw_u == "ml" else ("l" if raw_u in ("l", "lit", "lít") else ("kg" if raw_u == "kg" else "g"))
        return "pack", qty_str, nc_u
    return "pcs", None, None


class ThucphamvietnamAdapter(BaseSourceAdapter):
    """Normalize Sapo /collections/all/products.json records from https://thucphamvietnam.com.vn (HAN)."""

    source_platform = "thucphamvietnam"
    source_type = SourceType.PUBLIC_WEB_API
    # No VAT incl/excl/% policy published on storefront -> price_includes_vat=None (SP-02).
    source_price_includes_vat = False

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def to_raw_payloads_for_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        base_name = _clean_text(raw_record.get("name"))
        alias = _clean_text(raw_record.get("alias"))
        product_type = _clean_text(raw_record.get("product_type"))
        vendor = _clean_text(raw_record.get("vendor"))
        url_path = _clean_text(raw_record.get("url")) or (f"/{alias}" if alias else "")
        url = f"https://thucphamvietnam.com.vn{url_path}" if url_path.startswith("/") else (url_path or "https://thucphamvietnam.com.vn")
        summary_text = _strip_html(raw_record.get("summary"))
        body_text = summary_text + "\n" + _strip_html(raw_record.get("content"))

        brand = _extract_brand(base_name, vendor, body_text)
        category_code = _classify_category(base_name, product_type, brand, body_text=body_text)
        unit, nc_val, nc_unit = _parse_unit_and_content(base_name, category_code, summary_text=summary_text)

        # Origin: check ALL explicit origin clauses in body_text (skipping "Frozen"), else country-valued vendor.
        origin_iso: str | None = None
        origin_region: str | None = None
        for om in _ORIGIN_LINE_RE.finditer(body_text):
            cand = _ORIGIN_STOP_RE.sub("", _clean_text(om.group(1))).strip(" .,;|")
            code = _resolve_origin_iso(cand)
            if code is not None:
                origin_iso = code
                origin_region = cand
                break
        if origin_iso is None and vendor.lower() in _COUNTRY_OR_NONBRAND_VENDORS:
            code = _resolve_origin_iso(vendor)
            if code is not None:
                origin_iso = code
                origin_region = vendor

        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        payloads: list[dict[str, Any]] = []
        for v in raw_record.get("variants") or []:
            vid = str(v["id"])
            vt = _clean_text(v.get("title"))
            name = base_name if (not vt or vt.lower() in ("default title", base_name.lower())) else f"{base_name} ({vt})"
            raw_sku = _clean_text(v.get("sku"))
            sku = f"{raw_sku}-V{vid}" if raw_sku else f"TPV-{pid}-V{vid}"
            p_raw = v.get("price")
            raw_price: int | None = int(round(float(p_raw))) if (p_raw is not None and float(p_raw) > 0) else None

            payloads.append(
                {
                    "supplier": THUCPHAMVIETNAM_SUPPLIER,
                    "distributor": THUCPHAMVIETNAM_SUPPLIER,
                    "category_code": category_code,
                    "product_name": name,
                    "is_packaged": False if category_code in _OPTIONAL_BRAND_CATS else True,
                    "brand_status": "branded" if brand else "unbranded",
                    "brand": brand,
                    "unit": unit,
                    "net_content_value": nc_val,
                    "net_content_unit": nc_unit,
                    "vat_status": None,
                    "vat_rate": None,
                    "origin_country": origin_iso,
                    "origin_region": origin_region,
                    "source": {
                        "platform": "thucphamvietnam_hn",
                        "source_type": str(self.source_type),
                        "source_sku": sku,
                        "raw_category": product_type or None,
                        "url": url,
                        "api_endpoint": "https://thucphamvietnam.com.vn/collections/all/products.json",
                        "price_includes_vat": None,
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
