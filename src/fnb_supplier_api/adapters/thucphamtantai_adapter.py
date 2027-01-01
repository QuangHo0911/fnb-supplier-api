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

# Verified directly from https://thucphamtantai.com/lien-he/ and footer.
# 0 public VAT disclosure on checked pages or /gio-hang/ -> price_includes_vat=None (SP-02).
# Note: Store API returns prices.price='0' for the 11 composite bundles (live JS computes total,
# e.g. 15337 shows 101,700 VND vs stale price_html '59,000 VND'); keep source_raw_price=None.
THUCPHAMTANTAI_SUPPLIER: dict[str, Any] = {
    "name": "Thực Phẩm Tấn Tài (thucphamtantai.com)",
    "supplier_role": "wholesaler",
    "city_code": "HCM",
    "address": "1517 Phạm Thế Hiển, Phường 6, Quận 8, TP. Hồ Chí Minh",
    "phone": "+842862724496",
    "secondary_phones": ["+84706675696"],
    "website_url": "https://thucphamtantai.com",
    "source_platform": "thucphamtantai",
    "source_supplier_id": "thucphamtantai-hcm",
}

_BRAND_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bhaidilao\b", "Haidilao"),
    (r"\baji[\s\-]?quick\b", "Aji-Quick"),
    (r"\bajinomoto\b", "Ajinomoto"),
    (r"\btường an\b", "Tường An"),
    (r"\bknorr\b", "Knorr"),
    (r"\bmaggi\b", "Maggi"),
    (r"\bcholimex\b", "Cholimex"),
    (r"\bchin[\s\-]?su\b", "Chin-su"),
    (r"\bnam ngư\b", "Nam Ngư"),
    (r"\bkikkoman\b", "Kikkoman"),
    (r"\blee kum kee\b", "Lee Kum Kee"),
    (r"\bheinz\b", "Heinz"),
    (r"\bbarilla\b", "Barilla"),
    (r"\bvissan\b|\bvisan\b", "Vissan"),
    (r"\bsimply\b", "Simply"),
    (r"\bmeizan\b", "Meizan"),
    (r"\bneptune\b", "Neptune"),
    (r"\bvedan\b", "Vedan"),
    (r"\banchor\b", "Anchor"),
    (r"\bbà 8\b", "Bà 8"),
    (r"\bba huân\b", "Ba Huân"),
    (r"\bbiên ho[àa]\b", "Biên Hòa"),
    (r"\bcái lân\b", "Cái Lân"),
    (r"\bcon bò cười\b", "Con Bò Cười"),
    (r"\bcon heo vàng\b", "Con Heo Vàng"),
    (r"\bcon két\b", "Con Két"),
    (r"\bcrystal\b", "Crystal"),
    (r"\bdole\b", "Dole"),
    (r"\bđệ nhị\b", "Đệ Nhị"),
    (r"\bhershey'?s?\b|\bhersey\b", "Hershey's"),
    (r"\bhoa ngọc lan\b", "Hoa Ngọc Lan"),
    (r"\bhồng hạnh\b", "Hong Hanh"),
    (r"\bsốt hp\b", "HP"),
    (r"\bhưng thịnh\b", "Hung Thinh"),
    (r"\bhương việt\b", "Hương Việt"),
    (r"\bkim nga\b", "Kim Nga"),
    (r"\bliên thành\b", "Liên Thành"),
    (r"\blisa\b", "Lisa"),
    (r"\blobo\b", "Lobo"),
    (r"\blong phụng\b", "Long Phụng"),
    (r"\bmijon\b", "Mijon"),
    (r"\bmikko\b", "Mikko"),
    (r"\bmiliket\b", "Miliket"),
    (r"\bnam ấn\b", "Nam Ấn"),
    (r"\bông chà và\b", "Ông Chà Và"),
    (r"\bphú việt\b", "Phú Việt"),
    (r"\bsafoco\b", "Safoco"),
    (r"\btabasco\b", "Tabasco"),
    (r"\btài ký\b", "Tài Ký"),
    (r"\btam thái tử\b", "Tam Thai Tu"),
    (r"\bbột mì táo đỏ\b", "Táo Đỏ"),
    (r"\bteama\b", "Teama"),
    (r"\bteisseire\b", "Teisseire"),
    (r"\bthần tài\b", "Thần Tài"),
    (r"\btoscana\b", "Toscana"),
    (r"\btrí hải\b", "Trí Hải"),
    (r"\bvfresh\b", "Vfresh"),
    (r"\bviệt mỹ\b", "Việt Mỹ"),
    (r"\bwang\s*fu\b", "Wang Fu"),
    (r"\bwonderfarm\b", "Wonderfarm"),
)


def _clean_text(raw: str | None) -> str:
    txt = html.unescape(re.sub(r"<[^>]+>", " ", str(raw or "")))
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", txt).replace("\xa0", " ")).strip()


def _parse_price(prices: dict[str, Any] | None) -> int | float | None:
    if not prices:
        return None
    minor = int(prices.get("currency_minor_unit") or 0)
    ps = prices.get("price")
    if ps is None or str(ps).strip() == "":
        return None
    try:
        d = Decimal(str(ps)) / (Decimal(10) ** minor)
        if d > 10:
            return int(d) if d == int(d) else float(d)
    except Exception:
        return None
    return None


def _classify_category(name: str, cats: list[str]) -> tuple[str, bool | None]:
    low = name.lower()
    cl = " | ".join(c.lower() for c in cats)

    # Beverage / syrup / juice
    if any(k in low for k in ("nước ép", "cranberry juice", "nước giải khát")):
        return "beverage_rtd", True
    if any(k in low for k in ("syrup", "hersey", "hershey", "siro ")):
        return "syrup_puree", True

    # Eggs (fresh vs salted)
    if "trứng muối" in low:
        return "pickled_preserved", True
    if any(k in low for k in ("trứng gà", "trứng vịt", "trứng cút", "trứng bách thảo")):
        return "fresh_egg", False

    # Dairy / butter / cheese / cream
    if any(k in low for k in ("whipping cream", "cooking cream")):
        return "milk_cream", True
    if any(k in low for k in ("phô mai", "cream chesse", "cream cheese", "cheese mousse", "bơ anchor", "bơ lạt", "bơ thực vật", "margarine")):
        return "butter_cheese", True

    # Canned / coconut milk / tomato paste
    if "cà paste" in low:
        return "canned_tomato", True
    if any(k in low for k in ("nước cốt dừa", "đào hộp", "vải hộp", "măng tây – lon", "măng tây - lon", "bắp hộp", "đậu hộp", "nấm hộp")):
        return "canned_veg_fruit", True
    if any(k in low for k in ("cá hộp", "cá ngừ tuna")):
        return "processed_seafood", True

    # Pickled / preserved (never match fresh củ kiệu tươi!)
    if "củ kiệu tươi" in low:
        return "fresh_vegetable", False
    if any(k in low for k in ("dưa cải", "dưa chua", "dưa chuột ngâm giấm", "dưa giá", "dưa mắm", "ngó sen chua", "măng chua", "kim chi", "cà pháo muối", "cải muối", "chanh muối", "đồ chua", "củ kiệu", "dưa món")):
        return "pickled_preserved", True

    # Sugar & honey
    if "lê đường" in low:
        return "fresh_fruit", False
    if "củ cải đường" in low:
        return "fresh_vegetable", False
    if any(k in low for k in ("mật ong", "đường cát", "đường kiêng", "đường mạch nha", "đường phèn", "đường que", "đường thốt nốt", "đường trắng", "đường vàng", "đường xay")):
        return "sugar_sweetener", True

    # Dried seaweed
    if "rong biển" in low:
        return "dried_seaweed", True

    # Flours & starches (must precede noodle_pasta so "bột mì" never hits "mì"!)
    if any(k in low for k in ("bột mì", "bột gạo", "bột nếp", "bột năng", "bột bắp", "bột bánh", "bột chiên giòn", "bột chiên")):
        return "flour_starch", True

    # Liquid sauces, pastes, fermented fish mắm, mustard, sate
    if any(k in low for k in (
        "nước mắm", "nước tương", "hắc xì dầu", "tương ớt", "tương cà", "tương đen", "tương đỏ", "tương hột",
        "dầu hào", "xốt", "sốt ", "mắm tôm", "mắm ruốc", "mắm nêm", "mắm linh", "mắm lóc", "mắm sặc",
        "chao ", "cốt lẩu", "cốt gia vị", "sate ", "sa tế", "sweet chili sauce", "tom yum paste", "mù tạt",
    )):
        return "sauce_condiment", True

    # Oils (specialty vs cooking)
    if any(k in low for k in ("dầu mè", "dầu oliu", "dầu ô liu", "dầu olive")):
        return "specialty_oil", True
    if any(k in low for k in ("dầu ăn", "dầu đậu nành", "dầu hướng dương", "dầu cải")):
        return "cooking_oil", True

    # Vinegar / cooking wine
    if any(k in low for k in ("giấm", "dấm", "rượu nấu")):
        return "vinegar_cooking_wine", True

    # Dry seasoning mixes (must precede noodle_pasta so "gia vị bún riêu"/"gia vị nấu phở" never hit noodle_pasta!)
    if any(k in low for k in ("gia vị bún", "gia vị nấu phở", "gói bò kho", "gói lagu", "gia vị bò kho", "bột bò kho", "bột cari", "bột cà ri", "bột quế", "bột tỏi", "bột nghệ", "bột gừng", "hạt nêm", "bột ngọt", "ngũ vị hương", "tiêu đen", "tiêu trắng", "tiêu sọ", "tiêu xanh khô")):
        return "spice_dry", True

    # Fresh roots/herbs whose names contain "mì" / "bún" / "phở"
    if "khoai mì" in low:
        return "fresh_vegetable", False
    if any(k in low for k in ("ngải bún", "rau phở")):
        return "fresh_herb", False

    # Noodles & pasta (real noodles only)
    if any(k in low for k in ("bún ", "phở ", "miến ", "mì ", "hủ tiếu", "nui ", "bánh phở")):
        return "noodle_pasta", True

    # Fresh mushrooms vs dried mushrooms
    if "nấm " in low and any(k in low for k in ("khô", "mộc nhĩ", "nấm đông cô khô")):
        return "dried_legume_nut", True
    if "nấm " in low and "đóng hộp" not in low:
        return "fresh_mushroom", False

    # Processed meats & prepared seafood (catches Thực Phẩm Sơ Chế!)
    if any(k in low for k in ("chả cá",)):
        return "processed_seafood", True
    if any(k in low for k in (
        "chả lụa", "giò lụa", "chả huế", "chả chiên", "giò sống", "giò thủ", "chà bông", "dăm bông",
        "heo quay", "vịt quay", "xá xíu", "bò viên", "thịt nguội", "nem chua", "bì heo",
        "ba rọi xông khói", "lạp xưởng", "xúc xích",
    )):
        return "processed_meat", True
    if any(k in low for k in ("chả chay", "chả giò chay", "chocolate đen", "phèn chua")):
        return "other_packaged", True

    # Fresh herbs vs dry herbs/spices
    if any(k in low for k in ("hạt thì là", "ngò tây khô", "ớt hiểm khô", "quế cây khô", "hạt điều màu")):
        return "spice_dry", True
    if any(k in low for k in (
        "ớt hiểm", "ớt sừng", "ớt batri", "gừng tươi", "gừng", "sả cây", "riềng tươi", "nghệ tươi",
        "lá chanh", "lá giang", "lá lốt", "lá cách", "lá thyme", "ngò rí", "ngò tây",
        "quế tây", "rosemery", "rosemary", "hương thảo", "rau ôm", "tỏi củ", "hành tím",
        "hành tây", "hành lá", "tía tô", "húng ", "rau răm", "thì là", "lá sen",
    )) and "khô" not in low and "bột" not in low and "muối" not in low:
        return "fresh_herb", False

    # Fresh citrus / fruit that occasionally sit under Gia Vị
    if any(k in low for k in ("chanh giấy", "chanh không hạt", "chanh vàng", "tắc ", "thơm gọt sẵn")):
        if "muối" not in low:
            return "fresh_fruit", False
    if "củ sắn" in low:
        return "fresh_vegetable", False

    # Rice / grain
    if any(k in low for k in ("gạo ", "nếp ")) and not any(k in low for k in ("bột gạo", "giấm gạo", "bún gạo", "bánh tráng")):
        return "rice_grain", True

    # Category-driven fallbacks
    if "gia vị tươi" in cl:
        return "fresh_herb", False
    if "gia vị" in cl:
        if any(k in low for k in ("đậu phộng muối",)):
            return "dried_legume_nut", True
        return "spice_dry", True
    if "thịt heo" in cl or "thịt bò" in cl:
        return "fresh_meat", False
    if "gia cầm" in cl:
        return "fresh_poultry", False
    if "thuỷ sản" in cl or "thủy sản" in cl:
        if any(k in low for k in ("không đầu",)):
            return "fresh_seafood", False
        if any(k in low for k in ("khô", "một nắng", "tép khô", "tôm khô", "mực khô", "cá khô")):
            return "processed_seafood", True
        if any(k in low for k in ("đông lạnh", "cấp đông")):
            return "frozen_seafood_bulk", False
        return "fresh_seafood", False
    if "trái cây" in cl or "mâm ngũ quả" in cl:
        return "fresh_fruit", False
    if "thực phẩm đóng hộp" in cl:
        return "other_packaged", True
    if "thực phẩm khô" in cl:
        if any(k in low for k in ("đậu ", "hạt ", "mè ", "nấm khô", "nấm hương khô", "mộc nhĩ", "táo tàu", "hạt sen khô", "bạch quả khô")):
            return "dried_legume_nut", True
        return "other_packaged", True
    if "combo" in cl:
        return "fresh_vegetable", False
    if "rau - củ - quả" in cl or "thực phẩm nông sản" in cl or "thực phẩm sơ chế" in cl:
        return "fresh_vegetable", False
    return "fresh_vegetable", False


def _extract_brand(name: str, is_packaged: bool | None) -> tuple[str | None, str]:
    low = name.lower()
    for pat, label in _BRAND_PATTERNS:
        if re.search(pat, low):
            return label, "branded"
    if is_packaged is not True:
        return None, "unbranded"
    return None, "unbranded"


def _parse_unit_and_content(text: str) -> tuple[str, str | None, str | None]:
    low = _clean_text(text).lower()
    scrub = re.sub(r"\([^)]*/\s*\d*\s*kg[^)]*\)", " ", low)
    if re.search(r"(?:^|[:\-–\s])1\s*kg\b", scrub) and not re.search(r"\d+\s*(?:g|gr|ml|l)\b", scrub):
        return "kg", "1", "kg"
    m_kg = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", scrub)
    if m_kg:
        val_s = m_kg.group(1).replace(",", ".")
        try:
            d = Decimal(val_s)
            if Decimal("0.05") <= d <= Decimal("50"):
                return ("kg" if d == Decimal("1") else "pack"), val_s, "kg"
        except Exception:
            pass
    m_l = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:lít|lit|l)\b", scrub)
    if m_l:
        val_s = m_l.group(1).replace(",", ".")
        try:
            d = Decimal(val_s)
            if Decimal("0.05") <= d <= Decimal("30"):
                return "bottle", val_s, "l"
        except Exception:
            pass
    m_ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\b", scrub)
    if m_ml:
        return "bottle", m_ml.group(1).replace(",", "."), "ml"
    m_g = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:gr|gram|g)\b", scrub)
    if m_g:
        val_s = m_g.group(1).replace(",", ".")
        try:
            d = Decimal(val_s)
            if Decimal("1") <= d <= Decimal("50000"):
                return "pack", val_s, "g"
        except Exception:
            pass
    if re.search(r"(?:^|[:\-–\s])kg\s*$", scrub):
        return "kg", "1", "kg"
    # Container suffixes without numeric net weight (unit only, net_content remains None)
    if re.search(r"(?:^|[:\-–\s])(?:chai|bình)\s*$", scrub):
        return "bottle", None, None
    if re.search(r"(?:^|[:\-–\s])thùng\s*$", scrub):
        return "carton", None, None
    if re.search(r"(?:^|[:\-–\s])hộp\s*$", scrub):
        return "box", None, None
    if re.search(r"(?:^|[:\-–\s])(?:hũ|hủ)\s*$", scrub):
        return "jar", None, None
    if re.search(r"(?:^|[:\-–\s])vỉ\s*$", scrub):
        return "tray", None, None
    if re.search(r"(?:^|[:\-–\s])bó\s*$", scrub):
        return "bunch", None, None
    if re.search(r"(?:^|[:\-–\s])bộ\s*$", scrub):
        return "set", None, None
    if re.search(r"(?:^|[:\-–\s])gói\s*$", scrub):
        return "pack", None, None
    return "pcs", None, None


class ThucPhamTanTaiAdapter(BaseSourceAdapter):
    """Normalize WooCommerce Store API records (including variable variations) from https://thucphamtantai.com (HCM)."""

    source_platform = "thucphamtantai"
    source_type = SourceType.PUBLIC_WEB_API
    source_price_includes_vat = None

    def __init__(self, *, fetched_at: datetime | None = None) -> None:
        self.fetched_at = fetched_at or datetime.now(UTC)

    def _build_payload(
        self,
        *,
        sku: str,
        name: str,
        cats: list[str],
        url: str,
        prices: dict[str, Any] | None,
        unit_hint: str,
    ) -> dict[str, Any]:
        raw_cat = " > ".join(cats) if cats else None
        raw_price = _parse_price(prices)
        category_code, is_packaged = _classify_category(name, cats)
        unit, nc_val, nc_unit = _parse_unit_and_content(unit_hint or name)
        brand, brand_status = _extract_brand(name, is_packaged)
        # Preserve packaged flag when an explicit commercial brand is extracted on a packaged drink/egg/etc.
        if brand is not None and category_code == "fresh_egg":
            is_packaged = True
        fetched_iso = self.fetched_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        return {
            "supplier": THUCPHAMTANTAI_SUPPLIER,
            "distributor": THUCPHAMTANTAI_SUPPLIER,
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
            "origin_country": None,
            "origin_region": None,
            "source": {
                "platform": "thucphamtantai_hcm",
                "source_type": str(self.source_type),
                "source_sku": sku,
                "raw_category": raw_cat,
                "url": url,
                "api_endpoint": "https://thucphamtantai.com/wp-json/wc/store/v1/products",
                "price_includes_vat": None,
                "raw_price": raw_price,
                "fetched_at": fetched_iso,
                "http_status": 200,
            },
        }

    def expand_product(self, raw_record: dict[str, Any]) -> list[dict[str, Any]]:
        pid = str(raw_record["id"])
        parent_name = _clean_text(raw_record.get("name"))
        cats = [_clean_text(c.get("name")) for c in (raw_record.get("categories") or []) if c.get("name")]
        url = str(raw_record.get("permalink") or f"https://thucphamtantai.com/?p={pid}").strip()

        if raw_record.get("type") == "variable":
            vars_detail = raw_record.get("_variations_detail") or []
            if vars_detail:
                out: list[dict[str, Any]] = []
                for v in vars_detail:
                    vid = str(v["id"])
                    vlabel = _clean_text(v.get("variation"))
                    vshort = re.sub(r"\b(?:qui cách|quy cách)\s*:\s*", "", vlabel, flags=re.I).strip()
                    vname = f"{parent_name} - {vshort}" if vshort and vshort.lower() not in parent_name.lower() else parent_name
                    out.append(
                        self._build_payload(
                            sku=f"TT-{vid}",
                            name=vname,
                            cats=cats,
                            url=str(v.get("permalink") or url).strip(),
                            prices=v.get("prices"),
                            unit_hint=vshort or parent_name,
                        )
                    )
                return out

        return [
            self._build_payload(
                sku=f"TT-{pid}",
                name=parent_name,
                cats=cats,
                url=url,
                prices=raw_record.get("prices"),
                unit_hint=parent_name,
            )
        ]

    def to_raw_payload(self, raw_record: dict[str, Any]) -> dict[str, Any]:
        return self.expand_product(raw_record)[0]

    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        return IngestOfferItem.model_validate(self.to_raw_payload(raw_record))
