from __future__ import annotations

from abc import ABC, abstractmethod
import re
import unicodedata
from typing import Any

from ..enums import SourceType
from ..schemas import IngestOfferItem

_PROCESSED_PROTEIN_RE = re.compile(
    r"(?:xông\s*khói|hun\s*khói|smoked|tẩm\s*bột|áp\s*chảo|nướng\s*sẵn|chín\s*sẵn|"
    r"surimi|thanh\s*cua|ghẹ\s*farci|cá\s+trích\s+ép\s+trứng|hấp\s+size|\bhấp\b|\bluộc\b)",
    re.IGNORECASE,
)
_VEGAN_IMITATION_RE = re.compile(r"(?:\bchay\b|\bvegan\b)", re.IGNORECASE)
_FRESH_PROTEIN_RE = re.compile(r"(?:\btươi\b|\bfresh\b|ướp\s+lạnh)", re.IGNORECASE)
_FROZEN_EXPLICIT_RE = re.compile(r"(?:đông\s*lạnh|cấp\s*đông|\bfrozen\b|\biqf\b)", re.IGNORECASE)
_CHEESE_DAIRY_GUARD_RE = re.compile(r"(?:mozzarella|phô\s*mai|cheese|\bbơ\s+lạt\b)", re.IGNORECASE)

# Shared Group A non-F&B discard classifier (HG-SCOPE-01).
# NOTE: ISI/Whip-it gas chargers -> kitchen_consumable; IPOS speaker & LED menu stands -> office_household (NOT discarded!).
NON_FNB_DISCARD_RE = re.compile(
    r"(?:khóa\s*học|khoa\s*hoc|lớp\s+latte|dịch\s*vụ|set\s*up\s*quán|chành\s*xe|"
    r"tài\s*liệu\s*gửi|túi\s*mù|charm\s*mini|khẩu\s*trang\s+vải|"
    r"cánh\s*thiên\s*thần|vương\s*miện|vỏ\s*hộp\s*quà|\bvoucher\b|"
    r"in\s*logo|in\s*màng|in\s*phiếu|phí\s*ship|gửi\s*hàng|"
    r"decor\s+chụp\s+ảnh|que\s+cắm\s+trang\s+trí\s+bánh|que\s+cắm\s+mica|"
    r"nến\s+số\s+cắm\s+bánh|mô\s+hình\s+ly\s+trà\s+sữa|"
    r"thẻ\s+tích\s+điểm\s+in\s+sẵn|^sách\s+\d+\s*-)",
    re.IGNORECASE,
)

# Shared guard for empty containers/utensils whose capacity (1.5L, 700ml) is NOT food net weight (HG-PACK-01).
EMPTY_CONTAINER_RE = re.compile(
    r"^(?:hộp\s+nhựa|lon\s+nhựa|bình\s+nhựa|bình\s+giữ\s+nhiệt|bình\s+ủ|bình\s+đun|bình\s+làm\s+kem|"
    r"nồi\s|lò\s|máy\s|tủ\s|phin\s|cân\s|ca\s+đong|ly\s+đong|rây\s+lọc|vợt\s+lược|túi\s+đựng|hộp\s+đựng|"
    r"pump\s+|vòi\s+bơm)",
    re.IGNORECASE,
)

# Shared origin map covering Vietnamese & English names + U.A.E / Sri Lanka / South Africa / Singapore / Netherlands.
COMMON_ORIGIN_ISO2: tuple[tuple[str, str], ...] = (
    ("u.a.e", "AE"), ("uae", "AE"), ("các tiểu vương quốc", "AE"),
    ("việt nam", "VN"), ("viet nam", "VN"), ("vietnam", "VN"), ("đà lạt", "VN"), ("gia lai", "VN"), ("mộc châu", "VN"), ("quảng ngãi", "VN"), ("tây ninh", "VN"), ("phú quốc", "VN"), ("hà nội", "VN"),
    ("đài loan", "TW"), ("taiwan", "TW"),
    ("thái lan", "TH"), ("thailand", "TH"),
    ("malaysia", "MY"),
    ("indonesia", "ID"),
    ("singapore", "SG"),
    ("nhật bản", "JP"), ("japan", "JP"), ("nhật", "JP"),
    ("hàn quốc", "KR"), ("korea", "KR"),
    ("trung quốc", "CN"), ("china", "CN"),
    ("ấn độ", "IN"), ("india", "IN"),
    ("sri lanka", "LK"), ("srilanka", "LK"),
    ("nam phi", "ZA"), ("south africa", "ZA"),
    ("mỹ", "US"), ("hoa kỳ", "US"), ("usa", "US"), ("alaska", "US"),
    ("canada", "CA"),
    ("brazil", "BR"), ("brasil", "BR"),
    ("úc", "AU"), ("australia", "AU"),
    ("new zealand", "NZ"), ("newzeland", "NZ"),
    ("na uy", "NO"), ("nauy", "NO"), ("norway", "NO"),
    ("anh quốc", "GB"), ("uk", "GB"), ("scotland", "GB"),
    ("ireland", "IE"),
    ("pháp", "FR"), ("france", "FR"),
    ("ý", "IT"), ("italy", "IT"), ("italia", "IT"),
    ("đức", "DE"), ("germany", "DE"),
    ("hà lan", "NL"), ("netherlands", "NL"),
    ("bỉ", "BE"), ("belgium", "BE"),
    ("tây ban nha", "ES"), ("spain", "ES"),
    ("ba lan", "PL"), ("poland", "PL"),
    ("đan mạch", "DK"), ("denmark", "DK"),
    ("nga", "RU"), ("russia", "RU"),
    ("hy lạp", "GR"), ("greece", "GR"),
)

_MFG_CLAUSE_RE = re.compile(
    r"(?:đóng\s+gói|đóng\s+chai|sản\s+xuất)\s+(?:tại|ở)\s+([^\n,;()]+)",
    re.IGNORECASE,
)
_MFG_CLAUSE_WIDE_RE = re.compile(
    r"(?:đóng\s+gói|đóng\s+chai|sản\s+xuất)\s+(?:tại|ở)\s+([^\n;()]+)",
    re.IGNORECASE,
)


def match_single_country_iso2(raw_text: str) -> str | None:
    """Return ISO-2 country code only when raw_text maps unambiguously to exactly 1 country."""
    if not raw_text:
        return None
    low = unicodedata.normalize("NFC", raw_text).lower().strip(" .;,:")
    if low == "vn" or re.search(r"(?<![\w.])vn(?![\w.])", low):
        hits: set[str] = {"VN"}
    else:
        hits = set()
    for token, code in COMMON_ORIGIN_ISO2:
        if token == "nhật" and "nhật bản" in low:
            continue
        if token == "ý" and not re.search(r"(?<!\w)ý(?!\w)", low):
            continue
        if re.search(rf"(?<!\w){re.escape(token)}(?!\w)", low):
            hits.add(code)
    return next(iter(hits)) if len(hits) == 1 else None


def resolve_manufacturing_origin_iso2(raw_origin_text: str | None) -> str | None:
    """HG-ORIGIN-01: when text names brand country + packaging/bottling country, pick the manufacturing country."""
    if not raw_origin_text:
        return None
    nfc = unicodedata.normalize("NFC", raw_origin_text).strip(" .;,:")
    # Prefer explicit manufacturing/bottling clause FIRST (so "công nghệ Nhật và sản xuất tại Đài Loan" -> TW!).
    for mfg_re in (_MFG_CLAUSE_RE, _MFG_CLAUSE_WIDE_RE):
        mc = mfg_re.search(nfc)
        if mc:
            mfg_code = match_single_country_iso2(mc.group(1))
            if mfg_code is not None:
                return mfg_code
    # Handle "Việt Nam – được sản xuất theo công nghệ <X>" (product IS made in Vietnam!)
    if re.search(r"công\s+nghệ", nfc, re.IGNORECASE):
        before_tech = re.split(r"(?:–|-|,)?\s*(?:được\s+)?sản\s+xuất\s+theo\s+công\s+nghệ|công\s+nghệ", nfc, maxsplit=1, flags=re.IGNORECASE)[0]
        tech_code = match_single_country_iso2(before_tech)
        if tech_code is not None:
            return tech_code
    return match_single_country_iso2(nfc)


def is_non_fnb_discard(product_name: str, raw_category_path: str | None = None) -> bool:
    """HG-SCOPE-01: identify non-F&B junk, vouchers, courses, shipping, printing, and decor props."""
    return bool(NON_FNB_DISCARD_RE.search(product_name or "") or NON_FNB_DISCARD_RE.search(raw_category_path or ""))


def is_empty_container_or_machine(product_name: str) -> bool:
    """HG-PACK-01: avoid treating empty container or machine capacity as food net content."""
    return bool(EMPTY_CONTAINER_RE.search((product_name or "").strip()))


def resolve_frozen_protein_category(
    category_code: str | None,
    product_name: str,
    brand: str | None,
) -> str | None:
    """HG-CAT-01: prevent cheese, vegan imitation, cooked/smoked/processed, fresh, or branded cuts leaking into *_bulk."""
    if category_code not in ("frozen_meat", "frozen_seafood"):
        return category_code
    if _CHEESE_DAIRY_GUARD_RE.search(product_name) and not re.search(r"(?:xúc\s*xích|\bcá\b|\btôm\b|\bbò\b|\bheo\b|\bgà\b|\bcừu\b|\bmực\b)", product_name, re.IGNORECASE):
        return "butter_cheese"
    if _VEGAN_IMITATION_RE.search(product_name):
        return "frozen_prepared_food"
    if _PROCESSED_PROTEIN_RE.search(product_name):
        return "processed_meat" if category_code == "frozen_meat" else "processed_seafood"
    if _FRESH_PROTEIN_RE.search(product_name) and not _FROZEN_EXPLICIT_RE.search(product_name):
        return "fresh_meat" if category_code == "frozen_meat" else "fresh_seafood"
    if brand is None:
        return "frozen_meat_bulk" if category_code == "frozen_meat" else "frozen_seafood_bulk"
    return category_code


class BaseSourceAdapter(ABC):
    """Contract every `rae` connector adapter must implement."""

    source_platform: str
    source_type: SourceType
    # Explicit declaration per source website: never guess whether upstream prices include VAT.
    source_price_includes_vat: bool

    @abstractmethod
    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        """Transform a single upstream JSON/record into a canonical ingest payload."""
