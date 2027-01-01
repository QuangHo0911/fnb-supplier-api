from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db.models import (
    Category,
    IngestionQuarantine,
    Offer,
    OfferPriceHistory,
    SourceCategoryMapping,
    Supplier,
    utc_now,
)
from ..enums import BrandPolicy, BrandStatus, QuarantineStatus, ReviewStatus, SupplierRole
from ..hard_gates import GateViolation, evaluate_brand_gate, evaluate_contact_gate, evaluate_source_gate
from ..normalize import (
    NormalizationError,
    UrlValidationError,
    compute_price_per_base_unit,
    compute_price_vat_basis,
    compute_source_key,
    compute_supplier_dedupe_key,
    compute_total_price,
    derive_unit_price_excl_vat,
    normalize_raw_category,
    normalize_raw_category_key,
    normalize_vietnamese_search_text,
    redact_sensitive_payload,
    sanitize_and_validate_url,
    suggest_category_from_text,
)
from ..schemas import (
    BatchIngestItemResult,
    BatchIngestResponse,
    IngestOfferItem,
    OfferCreateRequest,
    OfferOut,
    OfferSourceOut,
    ReprocessResponse,
    SupplierInput,
)


class HardGateError(Exception):
    def __init__(self, violations: list[GateViolation]) -> None:
        self.violations = violations
        super().__init__("; ".join(f"{v.gate_id}: {v.message}" for v in violations))


class NotFoundError(Exception):
    pass


class ConflictError(Exception):
    pass


@dataclass(frozen=True)
class _ResolvedCategory:
    category_code: str | None
    category_policy: BrandPolicy | None
    review_status: ReviewStatus
    mapping_id: str | None
    unknown_explicit_code: bool = False


@dataclass(frozen=True)
class _PreparedOffer:
    resolved_cat: _ResolvedCategory
    cleaned_brand: str | None
    brand_slug: str | None
    unit_price: Decimal | None
    total_price: Decimal | None
    price_per_base_unit: Decimal | None
    base_unit: str | None
    normalized_url: str | None
    normalized_api_endpoint: str | None
    source_key: str
    fetched_at_utc: datetime


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None or dt.utcoffset() is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def serialize_offer(offer: Offer) -> OfferOut:
    price_vat_basis = compute_price_vat_basis(
        unit_price=offer.unit_price,
        total_price=offer.total_price,
        source_raw_price=offer.source_raw_price,
        source_price_includes_vat=offer.source_price_includes_vat,
    )
    return OfferOut(
        offer_id=offer.offer_id,
        supplier_id=offer.supplier_id,
        distributor_id=offer.distributor_id,
        category_code=offer.category_code,
        category_mapping_id=offer.category_mapping_id,
        category_review_status=ReviewStatus(offer.category_review_status),
        raw_category_path=offer.raw_category_path,
        product_name=offer.product_name,
        is_packaged=offer.is_packaged,
        brand_status=BrandStatus(offer.brand_status),
        brand=offer.brand,
        brand_slug=offer.brand_slug,
        unit=offer.unit,
        net_content_value=offer.net_content_value,
        net_content_unit=offer.net_content_unit,
        currency=offer.currency,
        unit_price=offer.unit_price,
        vat_status=offer.vat_status,
        vat_rate=offer.vat_rate,
        total_price=offer.total_price,
        price_vat_basis=price_vat_basis,
        price_per_base_unit=offer.price_per_base_unit,
        base_unit=offer.base_unit,
        price_updated_at=_ensure_utc(offer.price_updated_at) if offer.price_updated_at is not None else None,
        origin_country=offer.origin_country,
        origin_region=offer.origin_region,
        source=OfferSourceOut(
            platform=offer.source_platform,
            source_type=offer.source_type,
            source_sku=offer.source_sku,
            raw_category=offer.raw_category_path,
            url=offer.source_url,
            api_endpoint=offer.source_api_endpoint,
            price_includes_vat=offer.source_price_includes_vat,
            raw_price=offer.source_raw_price,
            fetched_at=_ensure_utc(offer.source_fetched_at),
            http_status=offer.source_http_status,
        ),
        created_at=_ensure_utc(offer.created_at),
        updated_at=_ensure_utc(offer.updated_at),
    )


def _build_supplier_search_text(name: str, address: str | None, city_code: str) -> str:
    return normalize_vietnamese_search_text(f"{name} {address or ''} {city_code}")


def _build_offer_search_text(
    product_name: str,
    brand: str | None,
    category_code: str | None,
    raw_category_path: str | None,
    origin_region: str | None,
) -> str:
    return normalize_vietnamese_search_text(
        f"{product_name} {brand or ''} {category_code or ''} {raw_category_path or ''} {origin_region or ''}"
    )


def upsert_supplier(session: Session, data: SupplierInput) -> tuple[Supplier, bool]:
    contact_violations = evaluate_contact_gate(
        phone=data.phone,
        secondary_phones=data.secondary_phones,
    )
    if contact_violations:
        raise HardGateError(contact_violations)

    website_url: str | None = None
    if data.website_url is not None:
        try:
            website_url = sanitize_and_validate_url(data.website_url)
        except UrlValidationError as exc:
            raise HardGateError(
                [
                    GateViolation(
                        gate_id="HG-SRC-01",
                        reason_code="INVALID_WEBSITE_URL",
                        field="supplier.website_url",
                        message=str(exc),
                    )
                ]
            ) from exc

    existing: Supplier | None = None
    matched_by_ext = False
    if data.source_platform and data.source_supplier_id:
        existing = session.scalar(
            select(Supplier).where(
                Supplier.source_platform == data.source_platform,
                Supplier.source_supplier_id == data.source_supplier_id,
            )
        )
        matched_by_ext = existing is not None

    dedupe_key = compute_supplier_dedupe_key(data.city_code, data.name, data.phone)
    if existing is None:
        existing = session.scalar(select(Supplier).where(Supplier.dedupe_key == dedupe_key))

    if existing is not None:
        if matched_by_ext and existing.dedupe_key != dedupe_key:
            collision = session.scalar(select(Supplier).where(Supplier.dedupe_key == dedupe_key))
            if collision is not None and collision.supplier_id != existing.supplier_id:
                raise ConflictError(
                    f"Updating supplier '{existing.supplier_id}' collides with existing supplier '{collision.supplier_id}'."
                )

        existing.name = data.name
        if data.supplier_role is not None:
            existing.supplier_role = str(data.supplier_role)
        existing.city_code = str(data.city_code)
        if data.address is not None:
            existing.address = data.address
        if data.phone is not None:
            existing.phone = data.phone
        if data.secondary_phones:
            merged_phones = list(dict.fromkeys([*(existing.secondary_phones or []), *data.secondary_phones]))
            if existing.phone:
                merged_phones = [p for p in merged_phones if p != existing.phone]
            existing.secondary_phones = merged_phones
        if website_url is not None:
            existing.website_url = website_url

        # Preserve original platform binding; record additional platform IDs in external_refs.
        refs = dict(existing.external_refs or {})
        if data.source_platform and data.source_supplier_id:
            refs[data.source_platform] = data.source_supplier_id
            if existing.source_platform is None:
                existing.source_platform = data.source_platform
                existing.source_supplier_id = data.source_supplier_id
        existing.external_refs = refs
        existing.dedupe_key = dedupe_key
        existing.search_text = _build_supplier_search_text(existing.name, existing.address, existing.city_code)
        try:
            session.flush()
        except IntegrityError as exc:
            raise ConflictError("Supplier dedupe_key conflict.") from exc
        return existing, True

    refs = {}
    if data.source_platform and data.source_supplier_id:
        refs[data.source_platform] = data.source_supplier_id

    supplier = Supplier(
        name=data.name,
        supplier_role=str(data.supplier_role) if data.supplier_role is not None else None,
        city_code=str(data.city_code),
        address=data.address,
        phone=data.phone,
        secondary_phones=data.secondary_phones,
        website_url=website_url,
        source_platform=data.source_platform,
        source_supplier_id=data.source_supplier_id,
        external_refs=refs,
        dedupe_key=dedupe_key,
        search_text=_build_supplier_search_text(data.name, data.address, str(data.city_code)),
    )
    session.add(supplier)
    try:
        session.flush()
    except IntegrityError as exc:
        raise ConflictError("Supplier dedupe_key conflict.") from exc
    return supplier, False


def _get_or_create_category_mapping(
    session: Session,
    *,
    source_platform: str,
    raw_category_path: str,
    product_name: str | None,
    sample_url: str | None,
) -> SourceCategoryMapping:
    clean_path = normalize_raw_category(raw_category_path)
    # Tone-preserving lowercase NFC key so "Bơ" != "Bò" and "Đậu" != "Dầu".
    norm_path = normalize_raw_category_key(clean_path)
    mapping = session.scalar(
        select(SourceCategoryMapping).where(
            SourceCategoryMapping.source_platform == source_platform,
            SourceCategoryMapping.raw_category_norm == norm_path,
        )
    )
    if mapping is not None:
        if mapping.sample_url is None and sample_url is not None:
            mapping.sample_url = sample_url
            session.flush()
        return mapping

    suggested_code, suggested_policy = suggest_category_from_text(clean_path, product_name)
    mapping = SourceCategoryMapping(
        source_platform=source_platform,
        raw_category_path=clean_path,
        raw_category_norm=norm_path,
        category_code=None,
        review_status=str(ReviewStatus.PENDING_REVIEW),
        suggested_category_code=suggested_code,
        suggested_brand_policy=suggested_policy,
        sample_url=sample_url,
    )
    session.add(mapping)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        existing = session.scalar(
            select(SourceCategoryMapping).where(
                SourceCategoryMapping.source_platform == source_platform,
                SourceCategoryMapping.raw_category_norm == norm_path,
            )
        )
        if existing is not None:
            return existing
        raise
    return mapping


def _resolve_category(
    session: Session,
    *,
    explicit_category_code: str | None,
    source_platform: str,
    raw_category_path: str | None,
    product_name: str,
    sample_url: str | None,
    allow_create_mapping: bool,
) -> _ResolvedCategory:
    if explicit_category_code is not None:
        cat = session.get(Category, explicit_category_code)
        if cat is None:
            return _ResolvedCategory(
                category_code=None,
                category_policy=None,
                review_status=ReviewStatus.PENDING_REVIEW,
                mapping_id=None,
                unknown_explicit_code=True,
            )
        # M-01 FIX: honor actual Category.review_status (never hardcode APPROVED!).
        cat_status = ReviewStatus(cat.review_status)
        return _ResolvedCategory(
            category_code=cat.category_code,
            category_policy=BrandPolicy(cat.brand_policy) if cat_status == ReviewStatus.APPROVED else None,
            review_status=cat_status,
            mapping_id=None,
        )

    if raw_category_path:
        if allow_create_mapping:
            mapping = _get_or_create_category_mapping(
                session,
                source_platform=source_platform,
                raw_category_path=raw_category_path,
                product_name=product_name,
                sample_url=sample_url,
            )
        else:
            norm_path = normalize_raw_category_key(normalize_raw_category(raw_category_path))
            mapping = session.scalar(
                select(SourceCategoryMapping).where(
                    SourceCategoryMapping.source_platform == source_platform,
                    SourceCategoryMapping.raw_category_norm == norm_path,
                )
            )
        if mapping is not None and mapping.review_status == str(ReviewStatus.APPROVED) and mapping.category_code:
            cat = session.get(Category, mapping.category_code)
            if cat is not None:
                cat_status = ReviewStatus(cat.review_status)
                return _ResolvedCategory(
                    category_code=cat.category_code,
                    category_policy=BrandPolicy(cat.brand_policy) if cat_status == ReviewStatus.APPROVED else None,
                    review_status=cat_status,
                    mapping_id=mapping.id,
                )
        return _ResolvedCategory(
            category_code=None,
            category_policy=None,
            review_status=ReviewStatus.PENDING_REVIEW,
            mapping_id=mapping.id if mapping is not None else None,
        )

    return _ResolvedCategory(
        category_code=None,
        category_policy=None,
        review_status=ReviewStatus.PENDING_REVIEW,
        mapping_id=None,
    )


def _evaluate_and_prepare(
    session: Session,
    item: OfferCreateRequest | IngestOfferItem,
    *,
    allow_create_mapping: bool,
) -> _PreparedOffer:
    effective_unit_price = item.unit_price
    effective_total_price: Decimal | None = None
    extra_violations: list[GateViolation] = []

    if effective_unit_price is None and item.source.raw_price is not None:
        if item.source.price_includes_vat is True:
            # Final VAT-inclusive price is KNOWN even when vat_rate is absent (good-to-have!).
            effective_total_price = item.source.raw_price
            if item.vat_status is not None:
                try:
                    effective_unit_price = derive_unit_price_excl_vat(
                        item.source.raw_price,
                        True,
                        item.vat_status,
                        item.vat_rate,
                    )
                except NormalizationError as exc:
                    extra_violations.append(
                        GateViolation(
                            gate_id="HG-SRC-04",
                            reason_code="INVALID_PRICE_OR_VAT",
                            field="source.raw_price",
                            message=str(exc),
                        )
                    )
        elif item.source.price_includes_vat is False:
            try:
                effective_unit_price = derive_unit_price_excl_vat(
                    item.source.raw_price,
                    False,
                    item.vat_status,
                    item.vat_rate,
                )
            except NormalizationError as exc:
                extra_violations.append(
                    GateViolation(
                        gate_id="HG-SRC-04",
                        reason_code="INVALID_PRICE_OR_VAT",
                        field="source.raw_price",
                        message=str(exc),
                    )
                )
        # When price_includes_vat is None ("unknown"): leave both unit_price and total_price None,
        # preserving source.raw_price so downstream consumers know VAT inclusion is unknown.

    src_result = evaluate_source_gate(
        source_type=item.source.source_type,
        source_sku=item.source.source_sku,
        url=item.source.url,
        api_endpoint=item.source.api_endpoint,
        unit_price=effective_unit_price,
        vat_status=item.vat_status,
        vat_rate=item.vat_rate,
        source_price_includes_vat=item.source.price_includes_vat,
        source_raw_price=item.source.raw_price,
        fetched_at=item.source.fetched_at,
        http_status=item.source.http_status,
    )

    resolved_cat = _resolve_category(
        session,
        explicit_category_code=item.category_code,
        source_platform=item.source.platform,
        raw_category_path=item.source.raw_category,
        product_name=item.product_name,
        sample_url=src_result.normalized_url,
        allow_create_mapping=allow_create_mapping,
    )

    # Always run brand gate so HG-BRAND-03/04 violations are never masked by HG-BRAND-01.
    cleaned_brand, brand_slug, brand_violations = evaluate_brand_gate(
        category_code=resolved_cat.category_code,
        category_policy=resolved_cat.category_policy,
        category_review_status=resolved_cat.review_status,
        is_packaged=item.is_packaged,
        brand_status=item.brand_status,
        brand=item.brand,
    )
    if resolved_cat.unknown_explicit_code:
        brand_violations.insert(
            0,
            GateViolation(
                gate_id="HG-BRAND-01",
                reason_code="UNKNOWN_CATEGORY",
                field="category_code",
                message=f"category_code '{item.category_code}' does not exist in categories registry.",
            ),
        )
    elif item.category_code is None and not item.source.raw_category:
        brand_violations.insert(
            0,
            GateViolation(
                gate_id="HG-BRAND-01",
                reason_code="MISSING_CATEGORY",
                field="category_code",
                message="Provide either category_code or source.raw_category.",
            ),
        )

    all_violations = [*extra_violations, *src_result.violations, *brand_violations]
    if all_violations:
        raise HardGateError(all_violations)

    assert src_result.source_key is not None
    assert src_result.fetched_at_utc is not None
    total_price = (
        effective_total_price
        if effective_total_price is not None
        else compute_total_price(effective_unit_price, item.vat_status, item.vat_rate)
    )
    price_per_base_unit, base_unit = compute_price_per_base_unit(
        effective_unit_price, item.unit, item.net_content_value, item.net_content_unit
    )
    return _PreparedOffer(
        resolved_cat=resolved_cat,
        cleaned_brand=cleaned_brand,
        brand_slug=brand_slug,
        unit_price=effective_unit_price,
        total_price=total_price,
        price_per_base_unit=price_per_base_unit,
        base_unit=base_unit,
        normalized_url=src_result.normalized_url,
        normalized_api_endpoint=src_result.normalized_api_endpoint,
        source_key=src_result.source_key,
        fetched_at_utc=src_result.fetched_at_utc,
    )


def _record_price_history(
    session: Session,
    *,
    offer_id: str,
    unit: str,
    net_content_value: float | None,
    net_content_unit: str | None,
    unit_price: Decimal | None,
    vat_status: str | None,
    vat_rate: int | None,
    total_price: Decimal | None,
    price_per_base_unit: Decimal | None,
    base_unit: str | None,
    source_url: str | None,
    source_raw_price: Decimal | None,
    source_price_includes_vat: bool | None,
    fetched_at: datetime,
) -> None:
    session.add(
        OfferPriceHistory(
            offer_id=offer_id,
            unit=unit,
            net_content_value=net_content_value,
            net_content_unit=net_content_unit,
            unit_price=unit_price,
            vat_status=vat_status,
            vat_rate=vat_rate,
            total_price=total_price,
            price_per_base_unit=price_per_base_unit,
            base_unit=base_unit,
            source_url=source_url,
            source_raw_price=source_raw_price,
            source_price_includes_vat=source_price_includes_vat,
            fetched_at=fetched_at,
        )
    )


def _upsert_offer(
    session: Session,
    *,
    supplier_id: str,
    distributor_id: str | None,
    item: OfferCreateRequest | IngestOfferItem,
    prep: _PreparedOffer,
) -> tuple[Offer, str]:
    """Returns (offer, outcome) where outcome is 'accepted' | 'updated' | 'ignored_stale'."""
    existing = session.scalar(
        select(Offer).where(
            Offer.source_platform == item.source.platform,
            Offer.source_key == prep.source_key,
        )
    )

    raw_cat = item.source.raw_category
    net_unit_str = str(item.net_content_unit) if item.net_content_unit else None
    vat_status_str = str(item.vat_status) if item.vat_status else None
    search_text = _build_offer_search_text(
        item.product_name, prep.cleaned_brand, prep.resolved_cat.category_code, raw_cat, item.origin_region
    )

    if existing is None:
        offer = Offer(
            supplier_id=supplier_id,
            distributor_id=distributor_id,
            category_code=prep.resolved_cat.category_code,
            category_mapping_id=prep.resolved_cat.mapping_id,
            category_review_status=str(prep.resolved_cat.review_status),
            raw_category_path=raw_cat,
            product_name=item.product_name,
            is_packaged=item.is_packaged,
            brand_status=str(item.brand_status),
            brand=prep.cleaned_brand,
            brand_slug=prep.brand_slug,
            unit=str(item.unit),
            net_content_value=item.net_content_value,
            net_content_unit=net_unit_str,
            currency="VND",
            unit_price=prep.unit_price,
            vat_status=vat_status_str,
            vat_rate=item.vat_rate,
            total_price=prep.total_price,
            price_per_base_unit=prep.price_per_base_unit,
            base_unit=prep.base_unit,
            price_updated_at=(
                prep.fetched_at_utc
                if any(x is not None for x in (prep.unit_price, prep.total_price, item.source.raw_price))
                else None
            ),
            origin_country=item.origin_country,
            origin_region=item.origin_region,
            source_platform=item.source.platform,
            source_type=str(item.source.source_type),
            source_sku=item.source.source_sku,
            source_key=prep.source_key,
            source_url=prep.normalized_url,
            source_api_endpoint=prep.normalized_api_endpoint,
            source_price_includes_vat=item.source.price_includes_vat,
            source_raw_price=item.source.raw_price,
            source_fetched_at=prep.fetched_at_utc,
            source_http_status=item.source.http_status,
            search_text=search_text,
        )
        session.add(offer)
        session.flush()
        _record_price_history(
            session,
            offer_id=offer.offer_id,
            unit=offer.unit,
            net_content_value=offer.net_content_value,
            net_content_unit=offer.net_content_unit,
            unit_price=offer.unit_price,
            vat_status=offer.vat_status,
            vat_rate=offer.vat_rate,
            total_price=offer.total_price,
            price_per_base_unit=offer.price_per_base_unit,
            base_unit=offer.base_unit,
            source_url=offer.source_url,
            source_raw_price=offer.source_raw_price,
            source_price_includes_vat=offer.source_price_includes_vat,
            fetched_at=offer.source_fetched_at,
        )
        return offer, "accepted"

    # HG-SRC-05 monotonicity guard: never let an older crawl overwrite newer live offer data.
    existing_fetched = _ensure_utc(existing.source_fetched_at)
    if prep.fetched_at_utc < existing_fetched:
        _record_price_history(
            session,
            offer_id=existing.offer_id,
            unit=str(item.unit),
            net_content_value=item.net_content_value,
            net_content_unit=net_unit_str,
            unit_price=prep.unit_price,
            vat_status=vat_status_str,
            vat_rate=item.vat_rate,
            total_price=prep.total_price,
            price_per_base_unit=prep.price_per_base_unit,
            base_unit=prep.base_unit,
            source_url=prep.normalized_url,
            source_raw_price=item.source.raw_price,
            source_price_includes_vat=item.source.price_includes_vat,
            fetched_at=prep.fetched_at_utc,
        )
        session.flush()
        return existing, "ignored_stale"

    prev_price_sig = (
        existing.unit,
        existing.net_content_value,
        existing.net_content_unit,
        existing.unit_price,
        existing.vat_status,
        existing.vat_rate,
        existing.total_price,
        existing.price_per_base_unit,
        existing.base_unit,
        existing.source_raw_price,
        existing.source_price_includes_vat,
    )
    new_price_sig = (
        str(item.unit),
        item.net_content_value,
        net_unit_str,
        prep.unit_price,
        vat_status_str,
        item.vat_rate,
        prep.total_price,
        prep.price_per_base_unit,
        prep.base_unit,
        item.source.raw_price,
        item.source.price_includes_vat,
    )
    url_changed = existing.source_url != prep.normalized_url
    supplier_changed = existing.supplier_id != supplier_id
    price_changed = prev_price_sig != new_price_sig

    existing.supplier_id = supplier_id
    existing.distributor_id = distributor_id
    existing.category_code = prep.resolved_cat.category_code
    existing.category_mapping_id = prep.resolved_cat.mapping_id
    existing.category_review_status = str(prep.resolved_cat.review_status)
    existing.raw_category_path = raw_cat
    existing.product_name = item.product_name
    existing.is_packaged = item.is_packaged
    existing.brand_status = str(item.brand_status)
    existing.brand = prep.cleaned_brand
    existing.brand_slug = prep.brand_slug
    existing.unit = str(item.unit)
    existing.net_content_value = item.net_content_value
    existing.net_content_unit = net_unit_str
    existing.unit_price = prep.unit_price
    existing.vat_status = vat_status_str
    existing.vat_rate = item.vat_rate
    existing.total_price = prep.total_price
    existing.price_per_base_unit = prep.price_per_base_unit
    existing.base_unit = prep.base_unit
    # M-16 FIX: clear price_updated_at on priced->null; do NOT bump on URL-only changes.
    has_any_price = any(x is not None for x in (prep.unit_price, prep.total_price, item.source.raw_price))
    if not has_any_price:
        existing.price_updated_at = None
    elif price_changed:
        existing.price_updated_at = prep.fetched_at_utc
    existing.origin_country = item.origin_country
    existing.origin_region = item.origin_region
    existing.source_type = str(item.source.source_type)
    existing.source_sku = item.source.source_sku
    existing.source_url = prep.normalized_url
    existing.source_api_endpoint = prep.normalized_api_endpoint
    existing.source_price_includes_vat = item.source.price_includes_vat
    existing.source_raw_price = item.source.raw_price
    existing.source_fetched_at = prep.fetched_at_utc
    existing.source_http_status = item.source.http_status
    existing.search_text = search_text
    session.flush()

    if price_changed or url_changed or supplier_changed:
        _record_price_history(
            session,
            offer_id=existing.offer_id,
            unit=existing.unit,
            net_content_value=existing.net_content_value,
            net_content_unit=existing.net_content_unit,
            unit_price=existing.unit_price,
            vat_status=existing.vat_status,
            vat_rate=existing.vat_rate,
            total_price=existing.total_price,
            price_per_base_unit=existing.price_per_base_unit,
            base_unit=existing.base_unit,
            source_url=existing.source_url,
            source_raw_price=existing.source_raw_price,
            source_price_includes_vat=existing.source_price_includes_vat,
            fetched_at=existing.source_fetched_at,
        )

    return existing, "updated"


def _resolve_supplier_and_distributor(
    session: Session, item: IngestOfferItem
) -> tuple[Supplier, Supplier | None]:
    if item.supplier_id is not None:
        supplier = session.get(Supplier, item.supplier_id)
        if supplier is None:
            raise HardGateError(
                [
                    GateViolation(
                        gate_id="REF",
                        reason_code="SUPPLIER_NOT_FOUND",
                        field="supplier_id",
                        message=f"Supplier '{item.supplier_id}' not found.",
                    )
                ]
            )
    else:
        assert item.supplier is not None
        supplier, _ = upsert_supplier(session, item.supplier)

    distributor: Supplier | None = None
    if item.distributor_id is not None:
        distributor = session.get(Supplier, item.distributor_id)
        if distributor is None:
            raise HardGateError(
                [
                    GateViolation(
                        gate_id="REF",
                        reason_code="DISTRIBUTOR_NOT_FOUND",
                        field="distributor_id",
                        message=f"Distributor '{item.distributor_id}' not found.",
                    )
                ]
            )
    elif item.distributor is not None:
        dist_data = item.distributor
        if dist_data.supplier_role is None:
            dist_data = dist_data.model_copy(update={"supplier_role": SupplierRole.DISTRIBUTOR})
        distributor, _ = upsert_supplier(session, dist_data)
    return supplier, distributor


def ingest_single_strict(session: Session, req: OfferCreateRequest) -> tuple[Offer, str]:
    supplier = session.get(Supplier, req.supplier_id)
    if supplier is None:
        raise NotFoundError(f"Supplier '{req.supplier_id}' not found.")
    distributor_id = req.distributor_id
    if distributor_id is not None and session.get(Supplier, distributor_id) is None:
        raise NotFoundError(f"Distributor '{distributor_id}' not found.")

    try:
        prep = _evaluate_and_prepare(session, req, allow_create_mapping=True)
    except HardGateError:
        # Roll back any flushed pending mapping on strict 422 failure.
        session.rollback()
        raise

    offer, outcome = _upsert_offer(
        session,
        supplier_id=supplier.supplier_id,
        distributor_id=distributor_id,
        item=req,
        prep=prep,
    )
    session.commit()
    session.refresh(offer)
    return offer, outcome


def _extract_best_effort_source_meta(raw_payload: Any) -> tuple[str, str | None, str | None, str | None, str | None]:
    if not isinstance(raw_payload, dict):
        return "unknown", None, None, None, None
    src = raw_payload.get("source") if isinstance(raw_payload.get("source"), dict) else {}
    platform = str(src.get("platform") or "unknown").strip().lower()[:64] or "unknown"
    raw_cat = src.get("raw_category")
    raw_cat_str = normalize_raw_category(str(raw_cat))[:255] if isinstance(raw_cat, str) and raw_cat.strip() else None
    raw_url = src.get("url")
    safe_url: str | None = None
    if isinstance(raw_url, str) and raw_url.strip():
        try:
            safe_url = sanitize_and_validate_url(raw_url)
        except UrlValidationError:
            safe_url = None
    sku = src.get("source_sku")
    sku_str = str(sku).strip() if isinstance(sku, str) and sku.strip() else None
    source_key = compute_source_key(sku_str, safe_url, max_len=160)
    product_name = raw_payload.get("product_name")
    product_name_str = str(product_name).strip() if isinstance(product_name, str) else None
    return platform, raw_cat_str, safe_url, source_key, product_name_str


def _upsert_quarantine_row(
    session: Session,
    *,
    raw_payload: dict[str, Any],
    source_platform: str,
    source_key: str | None,
    source_url: str | None,
    raw_category_path: str | None,
    mapping_id: str | None,
    reason_code: str,
    violations: list[dict[str, str]],
    product_name: str | None,
) -> IngestionQuarantine:
    # M-02 FIX: redact sensitive URLs/params/headers before persisting raw_payload.
    sanitized_payload = redact_sensitive_payload(raw_payload)
    suggested_code, suggested_policy = suggest_category_from_text(raw_category_path, product_name)

    # M-20 FIX: deduplicate pending quarantine rows on (platform, source_key, reason_code).
    if source_key is not None:
        existing = session.scalar(
            select(IngestionQuarantine).where(
                IngestionQuarantine.source_platform == source_platform,
                IngestionQuarantine.source_key == source_key,
                IngestionQuarantine.reason_code == reason_code,
                IngestionQuarantine.status == str(QuarantineStatus.PENDING),
            )
        )
        if existing is not None:
            existing.source_url = source_url
            existing.raw_category_path = raw_category_path
            existing.mapping_id = mapping_id
            existing.violations = violations
            existing.suggested_category_code = suggested_code
            existing.suggested_brand_policy = suggested_policy
            existing.raw_payload = sanitized_payload
            session.flush()
            return existing

    row = IngestionQuarantine(
        source_platform=source_platform,
        source_key=source_key,
        source_url=source_url,
        raw_category_path=raw_category_path,
        mapping_id=mapping_id,
        reason_code=reason_code,
        violations=violations,
        suggested_category_code=suggested_code,
        suggested_brand_policy=suggested_policy,
        raw_payload=sanitized_payload,
        status=str(QuarantineStatus.PENDING),
    )
    session.add(row)
    session.flush()
    return row


def _pick_primary_reason(violations: list[GateViolation]) -> str:
    for v in violations:
        if v.reason_code == "UNKNOWN_CATEGORY_MISSING_BRAND":
            return v.reason_code
    return violations[0].reason_code


def ingest_batch(session: Session, raw_items: list[dict[str, Any]]) -> BatchIngestResponse:
    accepted = 0
    updated = 0
    ignored_stale = 0
    quarantined = 0
    results: list[BatchIngestItemResult] = []

    for idx, raw_payload in enumerate(raw_items):
        if not isinstance(raw_payload, dict):
            violations = [
                {
                    "gate_id": "SCHEMA",
                    "reason_code": "SCHEMA_VALIDATION_ERROR",
                    "field": "item",
                    "message": "Batch item must be a JSON object.",
                }
            ]
            q_row = _upsert_quarantine_row(
                session,
                raw_payload={"invalid_item_type": type(raw_payload).__name__},
                source_platform="unknown",
                source_key=None,
                source_url=None,
                raw_category_path=None,
                mapping_id=None,
                reason_code="SCHEMA_VALIDATION_ERROR",
                violations=violations,
                product_name=None,
            )
            session.commit()
            quarantined += 1
            results.append(
                BatchIngestItemResult(
                    index=idx,
                    outcome="quarantined",
                    quarantine_id=q_row.id,
                    reason_code=q_row.reason_code,
                    violations=violations,
                )
            )
            continue

        try:
            item = IngestOfferItem.model_validate(raw_payload)
        except ValidationError as exc:
            platform, raw_cat, safe_url, src_key, prod_name = _extract_best_effort_source_meta(raw_payload)
            violations = [
                {
                    "gate_id": "SCHEMA",
                    "reason_code": "SCHEMA_VALIDATION_ERROR",
                    "field": ".".join(str(p) for p in err.get("loc", ())),
                    "message": err.get("msg", "Invalid payload."),
                }
                for err in exc.errors()
            ]
            q_row = _upsert_quarantine_row(
                session,
                raw_payload=raw_payload,
                source_platform=platform,
                source_key=src_key,
                source_url=safe_url,
                raw_category_path=raw_cat,
                mapping_id=None,
                reason_code="SCHEMA_VALIDATION_ERROR",
                violations=violations,
                product_name=prod_name,
            )
            session.commit()
            quarantined += 1
            results.append(
                BatchIngestItemResult(
                    index=idx,
                    outcome="quarantined",
                    quarantine_id=q_row.id,
                    reason_code=q_row.reason_code,
                    violations=violations,
                )
            )
            continue

        savepoint = session.begin_nested()
        try:
            supplier, distributor = _resolve_supplier_and_distributor(session, item)
            prep = _evaluate_and_prepare(session, item, allow_create_mapping=True)
            offer, outcome = _upsert_offer(
                session,
                supplier_id=supplier.supplier_id,
                distributor_id=distributor.supplier_id if distributor is not None else None,
                item=item,
                prep=prep,
            )
            savepoint.commit()
            session.commit()
            if outcome == "accepted":
                accepted += 1
            elif outcome == "updated":
                updated += 1
            else:
                ignored_stale += 1
            results.append(
                BatchIngestItemResult(
                    index=idx,
                    outcome=outcome,
                    offer_id=offer.offer_id,
                    category_review_status=offer.category_review_status,
                )
            )
        except (HardGateError, ConflictError) as exc:
            savepoint.rollback()
            if isinstance(exc, ConflictError):
                v_objs = [
                    GateViolation(
                        gate_id="SUPPLIER",
                        reason_code="SUPPLIER_CONFLICT",
                        field="supplier",
                        message=str(exc),
                    )
                ]
            else:
                v_objs = exc.violations

            mapping_id: str | None = None
            safe_url: str | None = None
            if item.source.url:
                try:
                    safe_url = sanitize_and_validate_url(item.source.url)
                except UrlValidationError:
                    safe_url = None
            # Only create a pending mapping when the violation involves category/brand pending review.
            if (
                item.category_code is None
                and item.source.raw_category
                and any(v.reason_code in ("UNKNOWN_CATEGORY_MISSING_BRAND", "BRAND_REQUIRED") for v in v_objs)
            ):
                mapping = _get_or_create_category_mapping(
                    session,
                    source_platform=item.source.platform,
                    raw_category_path=item.source.raw_category,
                    product_name=item.product_name,
                    sample_url=safe_url,
                )
                mapping_id = mapping.id

            primary_reason = _pick_primary_reason(v_objs)
            q_row = _upsert_quarantine_row(
                session,
                raw_payload=raw_payload,
                source_platform=item.source.platform,
                source_key=compute_source_key(item.source.source_sku, safe_url, max_len=160),
                source_url=safe_url,
                raw_category_path=item.source.raw_category,
                mapping_id=mapping_id,
                reason_code=primary_reason,
                violations=[v.to_dict() for v in v_objs],
                product_name=item.product_name,
            )
            session.commit()
            quarantined += 1
            results.append(
                BatchIngestItemResult(
                    index=idx,
                    outcome="quarantined",
                    quarantine_id=q_row.id,
                    reason_code=q_row.reason_code,
                    violations=[v.to_dict() for v in v_objs],
                )
            )

    return BatchIngestResponse(
        accepted_count=accepted,
        updated_count=updated,
        ignored_stale_count=ignored_stale,
        quarantined_count=quarantined,
        results=results,
    )


def reprocess_quarantine(
    session: Session,
    *,
    mapping_id: str | None = None,
    source_platform: str | None = None,
    quarantine_ids: list[str] | None = None,
) -> ReprocessResponse:
    # M-11 FIX: explicit empty filter returns 0 processed instead of reprocessing the whole backlog!
    if quarantine_ids is not None and len(quarantine_ids) == 0:
        return ReprocessResponse(processed_count=0, resolved_count=0, still_blocked_count=0, resolved_offer_ids=[])
    if mapping_id is not None and not mapping_id.strip():
        return ReprocessResponse(processed_count=0, resolved_count=0, still_blocked_count=0, resolved_offer_ids=[])

    stmt = select(IngestionQuarantine).where(IngestionQuarantine.status == str(QuarantineStatus.PENDING))
    if mapping_id is not None:
        stmt = stmt.where(IngestionQuarantine.mapping_id == mapping_id)
    if source_platform is not None and source_platform.strip():
        stmt = stmt.where(IngestionQuarantine.source_platform == source_platform.lower())
    if quarantine_ids is not None:
        stmt = stmt.where(IngestionQuarantine.id.in_(quarantine_ids))

    rows = list(session.scalars(stmt.order_by(IngestionQuarantine.created_at.asc(), IngestionQuarantine.id.asc())))
    resolved_ids: list[str] = []
    still_blocked = 0

    for row in rows:
        row.reprocess_attempts += 1
        row.last_reprocessed_at = utc_now()
        savepoint = session.begin_nested()
        try:
            item = IngestOfferItem.model_validate(row.raw_payload)
            supplier, distributor = _resolve_supplier_and_distributor(session, item)
            prep = _evaluate_and_prepare(session, item, allow_create_mapping=False)
            offer, _ = _upsert_offer(
                session,
                supplier_id=supplier.supplier_id,
                distributor_id=distributor.supplier_id if distributor is not None else None,
                item=item,
                prep=prep,
            )
            savepoint.commit()
            row.status = str(QuarantineStatus.RESOLVED)
            row.resolved_offer_id = offer.offer_id
            resolved_ids.append(offer.offer_id)
        except ValidationError as exc:
            savepoint.rollback()
            row.reason_code = "SCHEMA_VALIDATION_ERROR"
            row.violations = [
                {
                    "gate_id": "SCHEMA",
                    "reason_code": "SCHEMA_VALIDATION_ERROR",
                    "field": ".".join(str(p) for p in err.get("loc", ())),
                    "message": err.get("msg", "Invalid payload."),
                }
                for err in exc.errors()
            ]
            still_blocked += 1
        except (HardGateError, ConflictError) as exc:
            savepoint.rollback()
            if isinstance(exc, ConflictError):
                v_objs = [
                    GateViolation(
                        gate_id="SUPPLIER",
                        reason_code="SUPPLIER_CONFLICT",
                        field="supplier",
                        message=str(exc),
                    )
                ]
            else:
                v_objs = exc.violations
            row.reason_code = _pick_primary_reason(v_objs)
            row.violations = [v.to_dict() for v in v_objs]
            still_blocked += 1
        session.commit()

    return ReprocessResponse(
        processed_count=len(rows),
        resolved_count=len(resolved_ids),
        still_blocked_count=still_blocked,
        resolved_offer_ids=resolved_ids,
    )
