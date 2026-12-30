from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..enums import PriceVatBasis
from ..normalize import compute_price_vat_basis, format_decimal
from .base import Base


class ExactDecimal(TypeDecorator[Decimal]):
    """Lossless decimal column: exact string on SQLite (no float drift), NUMERIC(20,4) on Postgres."""

    impl = Numeric(20, 4, asdecimal=True)
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "sqlite":
            return dialect.type_descriptor(String(32))
        return dialect.type_descriptor(Numeric(20, 4, asdecimal=True))

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
        if dialect.name == "sqlite":
            return format_decimal(dec)
        return dec

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value if isinstance(value, Decimal) else Decimal(str(value))


def utc_now() -> datetime:
    return datetime.now(UTC)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


class Category(Base):
    __tablename__ = "categories"

    category_code: Mapped[str] = mapped_column(String(64), primary_key=True)
    category_group: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    display_name_vi: Mapped[str] = mapped_column(String(160), nullable=False)
    brand_policy: Mapped[str] = mapped_column(String(16), nullable=False)
    review_status: Mapped[str] = mapped_column(String(24), nullable=False, default="approved")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    __table_args__ = (
        CheckConstraint(
            "brand_policy IN ('REQUIRED', 'OPTIONAL', 'CONDITIONAL')",
            name="ck_categories_brand_policy",
        ),
        CheckConstraint(
            "review_status IN ('approved', 'pending_review')",
            name="ck_categories_review_status",
        ),
    )


class SourceCategoryMapping(Base):
    __tablename__ = "source_category_mappings"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("map"))
    source_platform: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    raw_category_path: Mapped[str] = mapped_column(String(255), nullable=False)
    # Tone-PRESERVING lowercase NFC key so 'Bơ' != 'Bò' and 'Đậu' != 'Dầu'.
    raw_category_norm: Mapped[str] = mapped_column(String(255), nullable=False)
    category_code: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("categories.category_code", ondelete="RESTRICT"), nullable=True, index=True
    )
    review_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending_review")
    suggested_category_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    suggested_brand_policy: Mapped[str | None] = mapped_column(String(16), nullable=True)
    sample_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    category: Mapped[Category | None] = relationship("Category")

    __table_args__ = (
        UniqueConstraint("source_platform", "raw_category_norm", name="uq_source_cat_mapping"),
        CheckConstraint(
            "review_status IN ('approved', 'pending_review')",
            name="ck_source_cat_mapping_review_status",
        ),
        CheckConstraint(
            "review_status = 'pending_review' OR category_code IS NOT NULL",
            name="ck_source_cat_mapping_approved_has_code",
        ),
    )


class Supplier(Base):
    __tablename__ = "suppliers"

    supplier_id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("sup"))
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    supplier_role: Mapped[str | None] = mapped_column(String(24), nullable=True)
    city_code: Mapped[str] = mapped_column(String(3), nullable=False, index=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(24), nullable=True)
    secondary_phones: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    website_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_platform: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_supplier_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    external_refs: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False, default=dict)
    dedupe_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    search_text: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    offers: Mapped[list[Offer]] = relationship(
        "Offer", back_populates="supplier", foreign_keys="Offer.supplier_id"
    )

    __table_args__ = (
        CheckConstraint("city_code IN ('HCM', 'HAN', 'DAD')", name="ck_suppliers_city_code"),
        CheckConstraint(
            "supplier_role IS NULL OR supplier_role IN ('distributor', 'manufacturer', 'wholesaler', 'retailer', 'producer')",
            name="ck_suppliers_role",
        ),
        Index("ix_suppliers_source_ext", "source_platform", "source_supplier_id"),
    )


class Offer(Base):
    __tablename__ = "offers"

    offer_id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("off"))
    supplier_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("suppliers.supplier_id", ondelete="CASCADE"), nullable=False, index=True
    )
    distributor_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("suppliers.supplier_id", ondelete="SET NULL"), nullable=True, index=True
    )
    category_code: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("categories.category_code", ondelete="RESTRICT"), nullable=True, index=True
    )
    category_mapping_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("source_category_mappings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    category_review_status: Mapped[str] = mapped_column(String(24), nullable=False, default="approved")
    raw_category_path: Mapped[str | None] = mapped_column(String(255), nullable=True)

    product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_packaged: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    brand_status: Mapped[str] = mapped_column(String(16), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(160), nullable=True)
    brand_slug: Mapped[str | None] = mapped_column(String(160), nullable=True, index=True)

    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    net_content_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_content_unit: Mapped[str | None] = mapped_column(String(8), nullable=True)

    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="VND")
    unit_price: Mapped[Decimal | None] = mapped_column(ExactDecimal(), nullable=True)
    vat_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    vat_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_price: Mapped[Decimal | None] = mapped_column(ExactDecimal(), nullable=True)
    price_per_base_unit: Mapped[Decimal | None] = mapped_column(ExactDecimal(), nullable=True)
    base_unit: Mapped[str | None] = mapped_column(String(4), nullable=True)
    price_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    origin_country: Mapped[str | None] = mapped_column(String(2), nullable=True, index=True)
    origin_region: Mapped[str | None] = mapped_column(String(160), nullable=True)

    # Provenance (HG-SRC-01..05)
    source_platform: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_sku: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_key: Mapped[str] = mapped_column(String(160), nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_api_endpoint: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_price_includes_vat: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    source_raw_price: Mapped[Decimal | None] = mapped_column(ExactDecimal(), nullable=True)
    source_fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)

    search_text: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    supplier: Mapped[Supplier] = relationship(
        "Supplier", back_populates="offers", foreign_keys=[supplier_id]
    )
    distributor: Mapped[Supplier | None] = relationship("Supplier", foreign_keys=[distributor_id])
    category: Mapped[Category | None] = relationship("Category")
    price_history: Mapped[list[OfferPriceHistory]] = relationship(
        "OfferPriceHistory", back_populates="offer", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("source_platform", "source_key", name="uq_offer_source_key"),
        CheckConstraint(
            "category_review_status IN ('approved', 'pending_review')",
            name="ck_offers_category_review_status",
        ),
        CheckConstraint(
            "category_review_status = 'pending_review' OR category_code IS NOT NULL",
            name="ck_offers_approved_has_category",
        ),
        CheckConstraint(
            "brand_status IN ('branded', 'house_brand', 'unbranded')",
            name="ck_offers_brand_status",
        ),
        CheckConstraint(
            "(brand_status = 'unbranded' AND brand IS NULL) OR (brand_status IN ('branded', 'house_brand') AND brand IS NOT NULL)",
            name="ck_offers_brand_consistency",
        ),
        CheckConstraint(
            "vat_status IS NULL OR vat_status IN ('taxable', 'exempt', 'no_declaration')",
            name="ck_offers_vat_status",
        ),
        CheckConstraint(
            "vat_rate IS NULL OR vat_rate IN (0, 5, 8, 10)",
            name="ck_offers_vat_rate",
        ),
        CheckConstraint(
            "(vat_status = 'taxable' AND vat_rate IS NOT NULL) OR ((vat_status IS NULL OR vat_status != 'taxable') AND vat_rate IS NULL)",
            name="ck_offers_vat_pair",
        ),
        CheckConstraint(
            "(net_content_value IS NULL AND net_content_unit IS NULL) OR (net_content_value IS NOT NULL AND net_content_unit IS NOT NULL)",
            name="ck_offers_net_content_pair",
        ),
        CheckConstraint(
            "net_content_value IS NULL OR net_content_value > 0",
            name="ck_offers_net_content_pos",
        ),
        CheckConstraint("currency = 'VND'", name="ck_offers_currency"),
        Index("ix_offers_compare", "brand_slug", "category_code", "net_content_value", "net_content_unit"),
        Index("ix_offers_updated_at", "updated_at"),
    )


class OfferPriceHistory(Base):
    __tablename__ = "offer_price_history"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("ph"))
    offer_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("offers.offer_id", ondelete="CASCADE"), nullable=False, index=True
    )
    unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    net_content_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_content_unit: Mapped[str | None] = mapped_column(String(8), nullable=True)
    unit_price: Mapped[Decimal | None] = mapped_column(ExactDecimal(), nullable=True)
    vat_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    vat_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_price: Mapped[Decimal | None] = mapped_column(ExactDecimal(), nullable=True)
    price_per_base_unit: Mapped[Decimal | None] = mapped_column(ExactDecimal(), nullable=True)
    base_unit: Mapped[str | None] = mapped_column(String(4), nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_raw_price: Mapped[Decimal | None] = mapped_column(ExactDecimal(), nullable=True)
    source_price_includes_vat: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    offer: Mapped[Offer] = relationship("Offer", back_populates="price_history")

    @property
    def price_vat_basis(self) -> PriceVatBasis:
        return compute_price_vat_basis(
            unit_price=self.unit_price,
            total_price=self.total_price,
            source_raw_price=self.source_raw_price,
            source_price_includes_vat=self.source_price_includes_vat,
        )

    __table_args__ = (
        CheckConstraint(
            "vat_status IS NULL OR vat_status IN ('taxable', 'exempt', 'no_declaration')",
            name="ck_price_history_vat_status",
        ),
        CheckConstraint(
            "vat_rate IS NULL OR vat_rate IN (0, 5, 8, 10)",
            name="ck_price_history_vat_rate",
        ),
    )


class IngestionQuarantine(Base):
    __tablename__ = "ingestion_quarantine"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: new_id("qrn"))
    source_platform: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_key: Mapped[str | None] = mapped_column(String(160), nullable=True, index=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_category_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mapping_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("source_category_mappings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    reason_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    violations: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    suggested_category_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    suggested_brand_policy: Mapped[str | None] = mapped_column(String(16), nullable=True)
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending", index=True)
    reprocess_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    resolved_offer_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("offers.offer_id", ondelete="SET NULL"), nullable=True
    )
    last_reprocessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'resolved', 'discarded')",
            name="ck_quarantine_status",
        ),
        Index("ix_quarantine_dedupe", "source_platform", "source_key", "reason_code", "status"),
    )
