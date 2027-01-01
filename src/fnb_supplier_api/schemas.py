from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
import re
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator, model_validator

from .enums import (
    ALLOWED_VAT_RATES,
    BrandPolicy,
    BrandStatus,
    CityCode,
    NetContentUnit,
    PriceVatBasis,
    QuarantineStatus,
    ReviewStatus,
    SourceType,
    SupplierRole,
    UnitCode,
    VatStatus,
)
from .normalize import (
    MONEY_MAX,
    format_decimal,
    normalize_city_code,
    normalize_net_content_unit,
    normalize_raw_category,
    normalize_unit,
    normalize_vn_phone,
    quantize_money,
)

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_ISO2_RE = re.compile(r"^[A-Z]{2}$")

MoneyOut = Annotated[
    Decimal | None,
    PlainSerializer(lambda v: format_decimal(v), return_type=str | None, when_used="json"),
]


def _parse_money_input(value: Any) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("Boolean is not a valid monetary value.")
    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, (int, float, str)):
        if isinstance(value, str) and not value.strip():
            raise ValueError("Monetary value cannot be empty string.")
        try:
            dec = Decimal(str(value))
        except InvalidOperation as exc:
            raise ValueError(f"Invalid decimal monetary value '{value}'.") from exc
    else:
        raise ValueError("Monetary value must be numeric or decimal string.")
    if not dec.is_finite():
        raise ValueError("Monetary value must be finite.")
    if dec < 0 or dec > MONEY_MAX:
        raise ValueError(f"Monetary value must be between 0 and {MONEY_MAX}.")
    return quantize_money(dec)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# --- Categories & Mappings ---


class CategoryCreate(StrictModel):
    category_code: str = Field(..., min_length=2, max_length=64)
    category_group: str = Field(..., min_length=2, max_length=64)
    display_name_vi: str = Field(..., min_length=2, max_length=160)
    brand_policy: BrandPolicy
    review_status: ReviewStatus = ReviewStatus.APPROVED
    notes: str | None = None

    @field_validator("category_code", "category_group")
    @classmethod
    def _validate_slug(cls, value: str) -> str:
        low = value.lower()
        if not _SLUG_RE.match(low):
            raise ValueError("Must be a lowercase slug matching ^[a-z0-9][a-z0-9_-]{0,63}$.")
        return low


class CategoryUpdate(StrictModel):
    category_group: str | None = Field(default=None, min_length=2, max_length=64)
    display_name_vi: str | None = Field(default=None, min_length=2, max_length=160)
    brand_policy: BrandPolicy | None = None
    review_status: ReviewStatus | None = None
    notes: str | None = None

    @field_validator("category_group")
    @classmethod
    def _validate_slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        low = value.lower()
        if not _SLUG_RE.match(low):
            raise ValueError("Must be a lowercase slug matching ^[a-z0-9][a-z0-9_-]{0,63}$.")
        return low


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    category_code: str
    category_group: str
    display_name_vi: str
    brand_policy: BrandPolicy
    review_status: ReviewStatus
    notes: str | None
    created_at: datetime
    updated_at: datetime


class CategoryMappingUpdate(StrictModel):
    category_code: str = Field(..., min_length=2, max_length=64)
    review_status: ReviewStatus = ReviewStatus.APPROVED

    @field_validator("category_code")
    @classmethod
    def _validate_slug(cls, value: str) -> str:
        low = value.lower()
        if not _SLUG_RE.match(low):
            raise ValueError("Must be a lowercase slug matching ^[a-z0-9][a-z0-9_-]{0,63}$.")
        return low


class CategoryMappingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    source_platform: str
    raw_category_path: str
    category_code: str | None
    review_status: ReviewStatus
    suggested_category_code: str | None
    suggested_brand_policy: BrandPolicy | None
    sample_url: str | None
    created_at: datetime
    updated_at: datetime


# --- Suppliers & Distributors ---


class SupplierInput(StrictModel):
    name: str = Field(..., min_length=2, max_length=255)
    supplier_role: SupplierRole | None = None
    city_code: CityCode
    # Nullable when genuinely undisclosed publicly (zero-fabrication rule C2.1 / M-13 Option A).
    address: str | None = Field(default=None, min_length=4, max_length=500)
    phone: str | None = Field(default=None, min_length=8, max_length=32)
    secondary_phones: list[str] = Field(default_factory=list)
    website_url: str | None = Field(default=None, max_length=2048)
    source_platform: str | None = Field(default=None, max_length=64)
    source_supplier_id: str | None = Field(default=None, max_length=128)

    @field_validator("city_code", mode="before")
    @classmethod
    def _norm_city(cls, value: Any) -> CityCode:
        return normalize_city_code(str(value))

    @field_validator("phone")
    @classmethod
    def _norm_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalize_vn_phone(value)

    @field_validator("secondary_phones")
    @classmethod
    def _norm_secondary_phones(cls, values: list[str]) -> list[str]:
        seen: list[str] = []
        for v in values:
            p = normalize_vn_phone(v)
            if p not in seen:
                seen.append(p)
        return seen

    @field_validator("source_platform")
    @classmethod
    def _norm_platform(cls, value: str | None) -> str | None:
        if value is None:
            return None
        low = value.lower()
        if not _SLUG_RE.match(low):
            raise ValueError("source_platform must be a lowercase slug.")
        return low

    @model_validator(mode="after")
    def _dedupe_secondary(self) -> SupplierInput:
        if self.phone:
            self.secondary_phones = [p for p in self.secondary_phones if p != self.phone]
        return self


class SupplierUpdate(StrictModel):
    name: str | None = Field(default=None, min_length=2, max_length=255)
    supplier_role: SupplierRole | None = None
    city_code: CityCode | None = None
    address: str | None = Field(default=None, min_length=4, max_length=500)
    phone: str | None = Field(default=None, min_length=8, max_length=32)
    secondary_phones: list[str] | None = None
    website_url: str | None = Field(default=None, max_length=2048)

    @field_validator("city_code", mode="before")
    @classmethod
    def _norm_city(cls, value: Any) -> CityCode | None:
        if value is None:
            return None
        return normalize_city_code(str(value))

    @field_validator("phone")
    @classmethod
    def _norm_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalize_vn_phone(value)

    @field_validator("secondary_phones")
    @classmethod
    def _norm_secondary_phones(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        seen: list[str] = []
        for v in values:
            p = normalize_vn_phone(v)
            if p not in seen:
                seen.append(p)
        return seen


class SupplierOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    supplier_id: str
    name: str
    supplier_role: SupplierRole | None
    city_code: CityCode
    address: str | None
    phone: str | None
    secondary_phones: list[str]
    website_url: str | None
    source_platform: str | None
    source_supplier_id: str | None
    external_refs: dict[str, str]
    created_at: datetime
    updated_at: datetime


# --- Offer Source Provenance ---


class OfferSourceInput(StrictModel):
    platform: str = Field(..., min_length=2, max_length=64)
    source_type: SourceType
    source_sku: str | None = Field(default=None, max_length=128)
    raw_category: str | None = Field(default=None, max_length=255)
    url: str | None = Field(default=None, max_length=2048)
    api_endpoint: str | None = Field(default=None, max_length=2048)
    price_includes_vat: bool | None = None
    raw_price: Decimal | None = None
    fetched_at: datetime
    http_status: int | None = Field(default=None, ge=100, le=599)

    @field_validator("platform")
    @classmethod
    def _validate_platform(cls, value: str) -> str:
        low = value.lower()
        if not _SLUG_RE.match(low):
            raise ValueError("source.platform must be a lowercase slug.")
        return low

    @field_validator("raw_category")
    @classmethod
    def _norm_raw_cat(cls, value: str | None) -> str | None:
        if value is None:
            return None
        norm = normalize_raw_category(value)
        return norm or None

    @field_validator("raw_price", mode="before")
    @classmethod
    def _parse_raw_price(cls, value: Any) -> Decimal | None:
        return _parse_money_input(value)


class OfferSourceOut(BaseModel):
    platform: str
    source_type: SourceType
    source_sku: str | None
    raw_category: str | None
    url: str | None
    api_endpoint: str | None
    price_includes_vat: bool | None
    raw_price: MoneyOut
    fetched_at: datetime
    http_status: int | None


# --- Offers & Ingestion ---


class OfferInputBase(StrictModel):
    category_code: str | None = Field(default=None, max_length=64)
    product_name: str = Field(..., min_length=2, max_length=255)
    is_packaged: bool | None = None
    brand_status: BrandStatus
    brand: str | None = Field(default=None, max_length=160)
    unit: UnitCode
    net_content_value: float | None = Field(default=None, ge=0.001, le=1_000_000, allow_inf_nan=False)
    net_content_unit: NetContentUnit | None = None
    unit_price: Decimal | None = None
    vat_status: VatStatus | None = None
    vat_rate: int | None = None
    origin_country: str | None = None
    origin_region: str | None = Field(default=None, max_length=160)
    source: OfferSourceInput

    @field_validator("category_code")
    @classmethod
    def _norm_cat(cls, value: str | None) -> str | None:
        if value is None:
            return None
        low = value.lower()
        if not _SLUG_RE.match(low):
            raise ValueError("category_code must be a lowercase slug.")
        return low

    @field_validator("unit", mode="before")
    @classmethod
    def _norm_unit(cls, value: Any) -> UnitCode:
        return normalize_unit(str(value))

    @field_validator("net_content_unit", mode="before")
    @classmethod
    def _norm_net_unit(cls, value: Any) -> NetContentUnit | None:
        if value is None:
            return None
        return normalize_net_content_unit(str(value))

    @field_validator("unit_price", mode="before")
    @classmethod
    def _parse_unit_price(cls, value: Any) -> Decimal | None:
        return _parse_money_input(value)

    @field_validator("vat_rate", mode="before")
    @classmethod
    def _strict_vat_rate(cls, value: Any) -> int | None:
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("vat_rate must be an integer (0, 5, 8, 10) or null.")
        return value

    @field_validator("origin_country")
    @classmethod
    def _norm_country(cls, value: str | None) -> str | None:
        if value is None:
            return None
        up = value.upper()
        if not _ISO2_RE.match(up):
            raise ValueError("origin_country must be an ISO-3166 alpha-2 code (e.g., VN, IT, AU).")
        return up

    @model_validator(mode="after")
    def _check_pairs_and_unit_consistency(self) -> OfferInputBase:
        if (self.net_content_value is None) != (self.net_content_unit is None):
            raise ValueError("net_content_value and net_content_unit must both be provided or both be null.")
        if self.vat_status == VatStatus.TAXABLE:
            if self.vat_rate is None or self.vat_rate not in ALLOWED_VAT_RATES:
                raise ValueError("When vat_status is 'taxable', vat_rate must be one of 0, 5, 8, 10.")
        elif self.vat_rate is not None:
            raise ValueError("vat_rate must be null when vat_status is not 'taxable'.")

        # Prevent contradictions such as unit="kg" with net_content="500 g" or "1000 ml".
        if self.net_content_value is not None and self.net_content_unit is not None:
            u = self.unit
            nv = Decimal(str(self.net_content_value))
            nu = self.net_content_unit
            if u == UnitCode.KG:
                ok = (nu == NetContentUnit.KG and nv == 1) or (nu == NetContentUnit.G and nv == 1000)
                if not ok:
                    raise ValueError("unit='kg' must match net_content of 1 kg (or 1000 g); use a pack unit otherwise.")
            elif u == UnitCode.G:
                ok = (nu == NetContentUnit.G and nv == 1) or (nu == NetContentUnit.KG and nv == Decimal("0.001"))
                if not ok:
                    raise ValueError("unit='g' must match net_content of 1 g (or 0.001 kg).")
            elif u == UnitCode.L:
                ok = (nu == NetContentUnit.L and nv == 1) or (nu == NetContentUnit.ML and nv == 1000)
                if not ok:
                    raise ValueError("unit='l' must match net_content of 1 l (or 1000 ml); use a pack unit otherwise.")
            elif u == UnitCode.ML:
                ok = (nu == NetContentUnit.ML and nv == 1) or (nu == NetContentUnit.L and nv == Decimal("0.001"))
                if not ok:
                    raise ValueError("unit='ml' must match net_content of 1 ml (or 0.001 l).")
        return self


class OfferCreateRequest(OfferInputBase):
    supplier_id: str = Field(..., min_length=3, max_length=32)
    distributor_id: str | None = Field(default=None, min_length=3, max_length=32)


class IngestOfferItem(OfferInputBase):
    supplier_id: str | None = Field(default=None, min_length=3, max_length=32)
    supplier: SupplierInput | None = None
    distributor_id: str | None = Field(default=None, min_length=3, max_length=32)
    distributor: SupplierInput | None = None

    @model_validator(mode="after")
    def _require_supplier_ref(self) -> IngestOfferItem:
        if not self.supplier_id and self.supplier is None:
            raise ValueError("Provide either supplier_id or supplier object.")
        return self


class BatchIngestRequest(StrictModel):
    items: list[dict[str, Any]] = Field(..., min_length=1, max_length=1000)


class OfferOut(BaseModel):
    offer_id: str
    supplier_id: str
    distributor_id: str | None
    category_code: str | None
    category_mapping_id: str | None
    category_review_status: ReviewStatus
    raw_category_path: str | None
    product_name: str
    is_packaged: bool | None
    brand_status: BrandStatus
    brand: str | None
    brand_slug: str | None
    unit: UnitCode
    net_content_value: float | None
    net_content_unit: NetContentUnit | None
    currency: str
    unit_price: MoneyOut
    vat_status: VatStatus | None = Field(default=None, description="Optional good-to-have VAT status.")
    vat_rate: int | None = Field(default=None, description="Optional good-to-have VAT % rate (0, 5, 8, 10).")
    total_price: MoneyOut
    price_vat_basis: PriceVatBasis = Field(
        ...,
        description="Whether price includes VAT ('included_vat'), excludes VAT ('excluded_vat'), is unknown ('unknown'), or has no price ('no_price').",
    )
    price_per_base_unit: MoneyOut
    base_unit: str | None
    price_updated_at: datetime | None
    origin_country: str | None
    origin_region: str | None
    source: OfferSourceOut
    created_at: datetime
    updated_at: datetime


class OfferPriceHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    offer_id: str
    unit: str | None
    net_content_value: float | None
    net_content_unit: NetContentUnit | None
    unit_price: MoneyOut
    vat_status: VatStatus | None = Field(default=None, description="Optional good-to-have VAT status.")
    vat_rate: int | None = Field(default=None, description="Optional good-to-have VAT % rate (0, 5, 8, 10).")
    total_price: MoneyOut
    price_vat_basis: PriceVatBasis = Field(
        ...,
        description="Whether price includes VAT ('included_vat'), excludes VAT ('excluded_vat'), is unknown ('unknown'), or has no price ('no_price').",
    )
    price_per_base_unit: MoneyOut
    base_unit: str | None
    source_url: str | None
    source_raw_price: MoneyOut
    source_price_includes_vat: bool | None
    fetched_at: datetime
    recorded_at: datetime

    @field_validator("fetched_at", "recorded_at", mode="after")
    @classmethod
    def _ensure_utc_ts(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


class QuarantineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    source_platform: str
    source_key: str | None
    source_url: str | None
    raw_category_path: str | None
    mapping_id: str | None
    reason_code: str
    violations: list[dict[str, str]]
    suggested_category_code: str | None
    suggested_brand_policy: BrandPolicy | None
    raw_payload: dict[str, Any]
    status: QuarantineStatus
    reprocess_attempts: int
    resolved_offer_id: str | None
    last_reprocessed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class QuarantineUpdate(StrictModel):
    status: QuarantineStatus


class BatchIngestItemResult(BaseModel):
    index: int
    outcome: str  # "accepted" | "updated" | "ignored_stale" | "quarantined"
    offer_id: str | None = None
    quarantine_id: str | None = None
    reason_code: str | None = None
    category_review_status: str | None = None
    violations: list[dict[str, str]] = Field(default_factory=list)


class BatchIngestResponse(BaseModel):
    accepted_count: int
    updated_count: int
    ignored_stale_count: int
    quarantined_count: int
    results: list[BatchIngestItemResult]


class ReprocessRequest(StrictModel):
    mapping_id: str | None = None
    source_platform: str | None = None
    quarantine_ids: list[str] | None = None


class ReprocessResponse(BaseModel):
    processed_count: int
    resolved_count: int
    still_blocked_count: int
    resolved_offer_ids: list[str]
