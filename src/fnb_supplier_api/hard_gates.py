from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
import re
import unicodedata

from .enums import BrandPolicy, BrandStatus, ReviewStatus, SourceType, VatStatus
from .normalize import (
    NormalizationError,
    UrlValidationError,
    compute_source_key,
    derive_unit_price_excl_vat,
    fold_for_blocklist,
    looks_like_vn_tax_code,
    normalize_brand_slug,
    normalize_vietnamese_search_text,
    normalize_vn_phone,
    sanitize_and_validate_url,
    strip_invisible_chars,
)

# Blocklist checked on folded lowercase + unaccented lowercase + separator-collapsed forms.
BRAND_BLOCKLIST: frozenset[str] = frozenset(
    {
        "",
        "n/a",
        "na",
        "n.a",
        "n.a.",
        "n/d",
        "none",
        "null",
        "nil",
        "unknown",
        "unk",
        "no brand",
        "nobrand",
        "no-brand",
        "no name",
        "noname",
        "no-name",
        "unbranded",
        "generic",
        "khong co",
        "ko co",
        "chua co",
        "khong ro",
        "k ro",
        "chua ro",
        "khong xac dinh",
        "chua xac dinh",
        "khong thuong hieu",
        "khong co thuong hieu",
        "khong hieu",
        "khong nhan hieu",
        "khong ten",
        "chua cap nhat",
        "dang cap nhat",
        "khac",
        "tu do",
        "cho",
        "hang cho",
        "cho dau moi",
        "hang cho dau moi",
        "noi dia",
        "hang noi dia",
        "hang viet nam",
        "dia phuong",
        "nha lam",
        "handmade",
        "thu cong",
        "nha trong",
        "nong san",
        "dac san",
        "other",
        "tbd",
        "tba",
        "todo",
        "private label",
        "house brand",
        "oem",
        "odm",
    }
)

# Strip all leading/trailing brackets, quotes, punctuation, and invisible chars.
_OUTER_PUNCT_RE = re.compile(r"^[\s\-_.!?,;:/\\|()\[\]{}<>\"'«»“”‘’*@#$%^&*~`+=–—…]+|[\s\-_.!?,;:/\\|()\[\]{}<>\"'«»“”‘’*@#$%^&*~`+=–—…]+$")
_INTERNAL_SEP_RE = re.compile(r"[\s\-_./\\|]+")
_MULTI_SPACE_RE = re.compile(r"\s+")
_ALNUM_RE = re.compile(r"[^\W_]", re.UNICODE)
_INTERNAL_DOT_ABBR_RE = re.compile(r"(?:[A-Za-z]\.){2,}$|\b(?:Co|Inc|Ltd|Corp)\.$")
_PRICE_TOLERANCE = Decimal("0.01")

# Cross-DB canonical display names (HG-BRAND-05/06) keyed by normalized slug (eliminates casing/spacing splits).
BRAND_CANONICAL_ALIASES: dict[str, str] = {
    "nissi": "Nissi",
    "tasany": "Tasany",
    "king": "King",
    "osterberg": "Osterberg",
    "boddob": "Boddob",
    "boduo": "Boduo",
    "ewald": "Ewald",
    "foodclub": "FoodClub",
    "hosen": "Hosen",
    "icehot": "Icehot",
    "lermao": "Lermao",
    "monin": "Monin",
    "rich-s": "Rich's",
    "vinamilk": "Vinamilk",
    "kun-han": "Kun Han",
    "kunhan": "Kun Han",
    "lavie": "La Vie",
    "la-vie": "La Vie",
    "red-bull": "Red Bull",
    "redbull": "Red Bull",
    "sunup": "SunUp",
    "sun-up": "SunUp",
    "con-bo-cuoi": "Con Bò Cười",
    "midfiled": "Midfield",
    "milaac": "Millac",
    "wondeful": "Wonderful",
    "wonderfull": "Wonderful",
    "zestty": "Zesty",
    "omninblend": "Omniblend",
    "nesle": "Nestlé",
    "mama-rosa": "Mama Rosa",
    "golden-farm": "Golden Farm",
    "da-vinci": "DaVinci",
    "davinci": "DaVinci",
    "hang-huy": "Hàng Huy",
    "mao-mao": "Mao Mao",
    "maomao": "Mao Mao",
    "bibi": "BiBi",
    "isi": "iSi",
    "baker-s-choice": "Bakers' Choice",
    "bakers-choice": "Bakers' Choice",
    "da-lat-milk": "Đà Lạt Milk",
    "dalat-milk": "Đà Lạt Milk",
    "minh-hanh": "Minh Hạnh",
    "ami": "Ami",
    "oasis": "Oasis",
    "bach-phuoc-sang": "Bách Phước Sang",
    "hukobe": "Hukobe",
    "gia-thinh-phat": "Gia Thịnh Phát",
    "ipos": "iPOS",
    "hiep-long": "Hiệp Long",
    "whip-it": "Whip-it",
    "yelanshan": "YeLanShan",
    "nissin": "Nissin",
    # Wave 3 wine/champagne house aliases (approved by Quang, 2026-12-30).
    "bouchard-pere-fils": "Bouchard Père & Fils",
    "bouchard-pere-et-fils": "Bouchard Père & Fils",
    "chateau-camensac": "Château De Camensac",
    "chateau-de-camensac": "Château De Camensac",
    "champagne-charles-heidsieck": "Charles Heidsieck",
    "charles-heidsieck": "Charles Heidsieck",
    "champagne-dom-perignon": "Dom Perignon",
    "dom-perignon": "Dom Perignon",
    # Produce supplier legal-entity casing alias (CÔNG TY TNHH TM DV VIFOOD).
    "vifood": "VIFOOD",
}


@dataclass(frozen=True)
class GateViolation:
    gate_id: str
    reason_code: str
    field: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {
            "gate_id": self.gate_id,
            "reason_code": self.reason_code,
            "field": self.field,
            "message": self.message,
        }


_CLOSING_TO_OPENING = {")": "(", "]": "[", "}": "{"}


def clean_display_brand(brand: str) -> str:
    """HG-BRAND-05: normalize display brand (NFC, strip invisibles, collapse spaces, trim outer noise).

    Preserves trailing dot on abbreviations like "U.S." and preserves balanced closing brackets
    like "Cá Ngựa (Morskoi Konek Vodka Osobaya)".
    """
    nfc = strip_invisible_chars(unicodedata.normalize("NFC", brand))
    collapsed = _MULTI_SPACE_RE.sub(" ", nfc.strip())
    leading = " -_.!?,;:/\\|()[]{}<>\"'«»“”‘’*@#$%^&*~`+=–—…"
    trailing = (
        " -_!?,;:/\\|()[]{}<>\"'«»“”‘’*@#$%^&*~`+=–—…"
        if _INTERNAL_DOT_ABBR_RE.search(collapsed)
        else " -_.!?,;:/\\|()[]{}<>\"'«»“”‘’*@#$%^&*~`+=–—…"
    )
    trimmed = collapsed.lstrip(leading)
    # Trim trailing noise char-by-char while keeping balanced closing bracket(s) that match an internal opener.
    while trimmed and trimmed[-1] in trailing:
        ch = trimmed[-1]
        opener = _CLOSING_TO_OPENING.get(ch)
        if opener is not None and trimmed.count(opener) >= trimmed.count(ch):
            break
        trimmed = trimmed[:-1]
    if trimmed:
        alias = BRAND_CANONICAL_ALIASES.get(normalize_brand_slug(trimmed))
        if alias is not None:
            return alias
    return trimmed


def evaluate_contact_gate(
    *,
    phone: str | None,
    secondary_phones: list[str] | tuple[str, ...] = (),
) -> list[GateViolation]:
    """HG-CONTACT-01: ensure any provided contact phone is a valid VN phone number (never a tax code/MST).

    phone=None remains allowed when genuinely undisclosed publicly (zero-fabrication rule M-13 Option A).
    """
    violations: list[GateViolation] = []
    checks: list[tuple[str, str]] = []
    if phone is not None:
        checks.append(("supplier.phone", phone))
    for idx, sp in enumerate(secondary_phones):
        checks.append((f"supplier.secondary_phones[{idx}]", sp))

    for field, raw_val in checks:
        try:
            normalize_vn_phone(raw_val)
        except NormalizationError as exc:
            is_mst = looks_like_vn_tax_code(raw_val)
            violations.append(
                GateViolation(
                    gate_id="HG-CONTACT-01",
                    reason_code="TAX_CODE_NOT_PHONE" if is_mst else "INVALID_CONTACT_PHONE",
                    field=field,
                    message=(
                        f"'{raw_val}' looks like a tax code (MST), not a contact phone number."
                        if is_mst
                        else str(exc)
                    ),
                )
            )
    return violations


def _blocklist_variants(brand: str) -> set[str]:
    folded = fold_for_blocklist(brand)
    collapsed = _MULTI_SPACE_RE.sub(" ", folded.strip())
    trimmed = _OUTER_PUNCT_RE.sub("", collapsed)
    low = trimmed.lower()
    unaccented = normalize_vietnamese_search_text(trimmed)
    sep_space = _MULTI_SPACE_RE.sub(" ", _INTERNAL_SEP_RE.sub(" ", unaccented)).strip()
    sep_tight = _INTERNAL_SEP_RE.sub("", unaccented)
    return {low, unaccented, sep_space, sep_tight}


def resolve_effective_brand_policy(
    category_policy: BrandPolicy | str | None,
    is_packaged: bool | None,
) -> BrandPolicy:
    # Fail-closed: unknown category defaults to REQUIRED.
    if category_policy is None:
        return BrandPolicy.REQUIRED
    policy = BrandPolicy(category_policy)
    if policy == BrandPolicy.REQUIRED:
        return BrandPolicy.REQUIRED
    if policy == BrandPolicy.CONDITIONAL:
        return BrandPolicy.OPTIONAL if is_packaged is False else BrandPolicy.REQUIRED
    # OPTIONAL (fresh produce/meat/seafood): approved R-01 -> None still allowed as OPTIONAL; explicit True -> REQUIRED.
    return BrandPolicy.REQUIRED if is_packaged is True else BrandPolicy.OPTIONAL


def evaluate_brand_gate(
    *,
    category_code: str | None,
    category_policy: BrandPolicy | str | None,
    category_review_status: ReviewStatus | str,
    is_packaged: bool | None,
    brand_status: BrandStatus | str,
    brand: str | None,
) -> tuple[str | None, str | None, list[GateViolation]]:
    """Evaluate HG-BRAND-01..05. Returns (cleaned_brand, brand_slug, violations)."""
    violations: list[GateViolation] = []
    status = BrandStatus(brand_status)
    review_status = ReviewStatus(category_review_status)

    # HG-BRAND-01: fail-closed when category is missing and not explicitly pending_review.
    if category_code is None and review_status != ReviewStatus.PENDING_REVIEW:
        violations.append(
            GateViolation(
                gate_id="HG-BRAND-01",
                reason_code="MISSING_CATEGORY",
                field="category_code",
                message="category_code is required when category mapping is not pending_review.",
            )
        )

    effective_policy = resolve_effective_brand_policy(
        category_policy if review_status == ReviewStatus.APPROVED else None,
        is_packaged,
    )

    # HG-BRAND-05: clean display brand + generate guaranteed non-empty brand_slug.
    cleaned_brand: str | None = None
    brand_slug: str | None = None
    if brand is not None:
        cleaned_brand = clean_display_brand(brand)
        if cleaned_brand:
            brand_slug = normalize_brand_slug(cleaned_brand)
            if not brand_slug:
                violations.append(
                    GateViolation(
                        gate_id="HG-BRAND-05",
                        reason_code="EMPTY_BRAND_SLUG",
                        field="brand",
                        message="brand could not produce a non-empty brand_slug.",
                    )
                )

    # HG-BRAND-04: consistency between brand_status and brand.
    if status == BrandStatus.UNBRANDED and brand is not None:
        violations.append(
            GateViolation(
                gate_id="HG-BRAND-04",
                reason_code="BRAND_STATUS_MISMATCH",
                field="brand",
                message="brand must be null when brand_status is 'unbranded'.",
            )
        )
    elif status in (BrandStatus.BRANDED, BrandStatus.HOUSE_BRAND) and (cleaned_brand is None or cleaned_brand == ""):
        violations.append(
            GateViolation(
                gate_id="HG-BRAND-04",
                reason_code="BRAND_STATUS_MISMATCH",
                field="brand",
                message=f"brand must be provided when brand_status is '{status}'.",
            )
        )

    # HG-BRAND-03: anti-junk blocklist (NFKC, Cf/Cc stripped, homoglyph-folded, separator-collapsed) & alnum length.
    if cleaned_brand is not None and cleaned_brand != "":
        variants = _blocklist_variants(brand or "")
        alnum_count = len(_ALNUM_RE.findall(cleaned_brand))
        if variants & BRAND_BLOCKLIST:
            violations.append(
                GateViolation(
                    gate_id="HG-BRAND-03",
                    reason_code="BRAND_BLOCKLISTED",
                    field="brand",
                    message=f"brand '{brand}' is a placeholder/blocklisted value.",
                )
            )
        elif alnum_count < 2:
            violations.append(
                GateViolation(
                    gate_id="HG-BRAND-03",
                    reason_code="BRAND_TOO_SHORT",
                    field="brand",
                    message=f"brand '{brand}' must contain at least 2 alphanumeric characters.",
                )
            )

    # HG-BRAND-02: enforce REQUIRED policy.
    if effective_policy == BrandPolicy.REQUIRED and (status == BrandStatus.UNBRANDED or cleaned_brand in (None, "")):
        reason = (
            "UNKNOWN_CATEGORY_MISSING_BRAND"
            if review_status == ReviewStatus.PENDING_REVIEW or category_policy is None
            else "BRAND_REQUIRED"
        )
        violations.append(
            GateViolation(
                gate_id="HG-BRAND-02",
                reason_code=reason,
                field="brand",
                message=(
                    "Category is pending_review (fail-closed REQUIRED); supply a valid brand or approve mapping as OPTIONAL."
                    if reason == "UNKNOWN_CATEGORY_MISSING_BRAND"
                    else "A valid brand is required for this category/packaging policy."
                ),
            )
        )

    return cleaned_brand or None, brand_slug, violations


@dataclass(frozen=True)
class SourceGateResult:
    normalized_url: str | None
    normalized_api_endpoint: str | None
    source_key: str | None
    fetched_at_utc: datetime | None
    violations: list[GateViolation]


def evaluate_source_gate(
    *,
    source_type: SourceType | str,
    source_sku: str | None,
    url: str | None,
    api_endpoint: str | None,
    unit_price: Decimal | None,
    vat_status: VatStatus | str | None,
    vat_rate: int | None,
    source_price_includes_vat: bool | None,
    source_raw_price: Decimal | None,
    fetched_at: datetime,
    http_status: int | None,
) -> SourceGateResult:
    violations: list[GateViolation] = []
    src_type = SourceType(source_type)

    normalized_url: str | None = None
    normalized_api_endpoint: str | None = None

    # HG-SRC-01: sanitize and block secret query params / SSRF / malformed hosts.
    if url is not None:
        try:
            normalized_url = sanitize_and_validate_url(url)
        except UrlValidationError as exc:
            violations.append(
                GateViolation(
                    gate_id="HG-SRC-01",
                    reason_code="INVALID_SOURCE_URL",
                    field="source.url",
                    message=str(exc),
                )
            )
    if api_endpoint is not None:
        try:
            normalized_api_endpoint = sanitize_and_validate_url(api_endpoint)
        except UrlValidationError as exc:
            violations.append(
                GateViolation(
                    gate_id="HG-SRC-01",
                    reason_code="INVALID_API_ENDPOINT",
                    field="source.api_endpoint",
                    message=str(exc),
                )
            )

    # HG-SRC-02: public web/pdf sources require a URL.
    if src_type in (SourceType.PUBLIC_WEB_API, SourceType.PUBLIC_WEB_PAGE, SourceType.PUBLIC_CATALOG_PDF) and url is None:
        violations.append(
            GateViolation(
                gate_id="HG-SRC-02",
                reason_code="MISSING_SOURCE_URL",
                field="source.url",
                message=f"source.url is required for source_type '{src_type}'.",
            )
        )

    # HG-SRC-03: require idempotent upsert key (source_sku or valid normalized_url).
    source_key = compute_source_key(source_sku, normalized_url)
    if source_key is None and not any(v.gate_id == "HG-SRC-01" and v.field == "source.url" for v in violations):
        violations.append(
            GateViolation(
                gate_id="HG-SRC-03",
                reason_code="MISSING_SOURCE_KEY",
                field="source.source_sku",
                message="Provide source.source_sku or a valid source.url for idempotent upsert.",
            )
        )

    # HG-SRC-04: VAT rate/status are good-to-have (optional). Keep audit checks when caller explicitly supplies
    # an excl-VAT unit_price alongside a VAT-inclusive raw_price, and allow unknown VAT basis without blocking.
    if unit_price is not None and source_price_includes_vat is True and source_raw_price is None:
        violations.append(
            GateViolation(
                gate_id="HG-SRC-04",
                reason_code="MISSING_SOURCE_RAW_PRICE",
                field="source.raw_price",
                message="source.raw_price is required to audit VAT stripping when source.price_includes_vat is true.",
            )
        )
    elif unit_price is not None and source_raw_price is not None and source_price_includes_vat is not None:
        expected = derive_unit_price_excl_vat(source_raw_price, source_price_includes_vat, vat_status, vat_rate)
        if expected is None:
            violations.append(
                GateViolation(
                    gate_id="HG-SRC-04",
                    reason_code="VAT_RECONCILIATION_IMPOSSIBLE",
                    field="vat_status",
                    message="Cannot strip VAT from VAT-inclusive source.raw_price when vat_status/vat_rate is missing.",
                )
            )
        elif abs(unit_price - expected) > _PRICE_TOLERANCE:
            violations.append(
                GateViolation(
                    gate_id="HG-SRC-04",
                    reason_code="SOURCE_PRICE_MISMATCH",
                    field="unit_price",
                    message=(
                        f"unit_price ({unit_price}) differs from VAT-adjusted source.raw_price ({expected}) by more than {_PRICE_TOLERANCE} VND."
                    ),
                )
            )

    # HG-SRC-05: timezone-aware UTC fetched_at & reject HTTP error pages (>= 400).
    fetched_at_utc: datetime | None = None
    if fetched_at.tzinfo is None or fetched_at.utcoffset() is None:
        violations.append(
            GateViolation(
                gate_id="HG-SRC-05",
                reason_code="NAIVE_FETCHED_AT",
                field="source.fetched_at",
                message="source.fetched_at must include a timezone offset (e.g., 'Z' or '+07:00').",
            )
        )
    else:
        fetched_at_utc = fetched_at.astimezone(UTC)

    if http_status is not None and http_status >= 400:
        violations.append(
            GateViolation(
                gate_id="HG-SRC-05",
                reason_code="SOURCE_HTTP_ERROR",
                field="source.http_status",
                message=f"Refusing to ingest upstream error response (HTTP {http_status}).",
            )
        )

    return SourceGateResult(
        normalized_url=normalized_url,
        normalized_api_endpoint=normalized_api_endpoint,
        source_key=source_key,
        fetched_at_utc=fetched_at_utc,
        violations=violations,
    )
