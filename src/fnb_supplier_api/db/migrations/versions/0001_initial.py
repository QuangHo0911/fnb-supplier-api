"""Initial F&B supplier schema.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-30
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column("category_code", sa.String(length=64), nullable=False),
        sa.Column("category_group", sa.String(length=64), nullable=False),
        sa.Column("display_name_vi", sa.String(length=160), nullable=False),
        sa.Column("brand_policy", sa.String(length=16), nullable=False),
        sa.Column("review_status", sa.String(length=24), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "brand_policy IN ('REQUIRED', 'OPTIONAL', 'CONDITIONAL')",
            name="ck_categories_brand_policy",
        ),
        sa.CheckConstraint(
            "review_status IN ('approved', 'pending_review')",
            name="ck_categories_review_status",
        ),
        sa.PrimaryKeyConstraint("category_code"),
    )
    op.create_index("ix_categories_category_group", "categories", ["category_group"])

    op.create_table(
        "suppliers",
        sa.Column("supplier_id", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("city_code", sa.String(length=3), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("phone", sa.String(length=24), nullable=False),
        sa.Column("secondary_phones", sa.JSON(), nullable=False),
        sa.Column("website_url", sa.Text(), nullable=True),
        sa.Column("source_platform", sa.String(length=64), nullable=True),
        sa.Column("source_supplier_id", sa.String(length=128), nullable=True),
        sa.Column("dedupe_key", sa.String(length=64), nullable=False),
        sa.Column("search_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("city_code IN ('HCM', 'HAN', 'DAD')", name="ck_suppliers_city_code"),
        sa.PrimaryKeyConstraint("supplier_id"),
        sa.UniqueConstraint("dedupe_key"),
    )
    op.create_index("ix_suppliers_city_code", "suppliers", ["city_code"])
    op.create_index("ix_suppliers_search_text", "suppliers", ["search_text"])

    op.create_table(
        "source_category_mappings",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("source_platform", sa.String(length=64), nullable=False),
        sa.Column("raw_category_path", sa.String(length=255), nullable=False),
        sa.Column("raw_category_norm", sa.String(length=255), nullable=False),
        sa.Column("category_code", sa.String(length=64), nullable=True),
        sa.Column("review_status", sa.String(length=24), nullable=False),
        sa.Column("suggested_category_code", sa.String(length=64), nullable=True),
        sa.Column("suggested_brand_policy", sa.String(length=16), nullable=True),
        sa.Column("sample_url", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "review_status IN ('approved', 'pending_review')",
            name="ck_source_cat_mapping_review_status",
        ),
        sa.CheckConstraint(
            "review_status = 'pending_review' OR category_code IS NOT NULL",
            name="ck_source_cat_mapping_approved_has_code",
        ),
        sa.ForeignKeyConstraint(["category_code"], ["categories.category_code"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_platform", "raw_category_norm", name="uq_source_cat_mapping"),
    )
    op.create_index("ix_source_category_mappings_category_code", "source_category_mappings", ["category_code"])
    op.create_index("ix_source_category_mappings_source_platform", "source_category_mappings", ["source_platform"])

    op.create_table(
        "offers",
        sa.Column("offer_id", sa.String(length=32), nullable=False),
        sa.Column("supplier_id", sa.String(length=32), nullable=False),
        sa.Column("category_code", sa.String(length=64), nullable=True),
        sa.Column("category_mapping_id", sa.String(length=32), nullable=True),
        sa.Column("category_review_status", sa.String(length=24), nullable=False),
        sa.Column("raw_category_path", sa.String(length=255), nullable=True),
        sa.Column("product_name", sa.String(length=255), nullable=False),
        sa.Column("is_packaged", sa.Boolean(), nullable=True),
        sa.Column("brand_status", sa.String(length=16), nullable=False),
        sa.Column("brand", sa.String(length=160), nullable=True),
        sa.Column("brand_slug", sa.String(length=160), nullable=True),
        sa.Column("unit", sa.String(length=16), nullable=False),
        sa.Column("net_content_value", sa.Float(), nullable=True),
        sa.Column("net_content_unit", sa.String(length=8), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("unit_price", sa.Integer(), nullable=True),
        sa.Column("vat_status", sa.String(length=24), nullable=True),
        sa.Column("vat_rate", sa.Integer(), nullable=True),
        sa.Column("total_price", sa.Integer(), nullable=True),
        sa.Column("price_per_base_unit", sa.Integer(), nullable=True),
        sa.Column("base_unit", sa.String(length=4), nullable=True),
        sa.Column("price_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("origin_country", sa.String(length=2), nullable=True),
        sa.Column("origin_region", sa.String(length=160), nullable=True),
        sa.Column("source_platform", sa.String(length=64), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("source_sku", sa.String(length=128), nullable=True),
        sa.Column("source_key", sa.String(length=160), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("source_api_endpoint", sa.Text(), nullable=True),
        sa.Column("source_price_includes_vat", sa.Boolean(), nullable=True),
        sa.Column("source_raw_price", sa.Integer(), nullable=True),
        sa.Column("source_fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_http_status", sa.Integer(), nullable=True),
        sa.Column("search_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "category_review_status IN ('approved', 'pending_review')",
            name="ck_offers_category_review_status",
        ),
        sa.CheckConstraint(
            "category_review_status = 'pending_review' OR category_code IS NOT NULL",
            name="ck_offers_approved_has_category",
        ),
        sa.CheckConstraint(
            "brand_status IN ('branded', 'house_brand', 'unbranded')",
            name="ck_offers_brand_status",
        ),
        sa.CheckConstraint(
            "(brand_status = 'unbranded' AND brand IS NULL) OR (brand_status IN ('branded', 'house_brand') AND brand IS NOT NULL)",
            name="ck_offers_brand_consistency",
        ),
        sa.CheckConstraint(
            "vat_status IS NULL OR vat_status IN ('taxable', 'exempt', 'no_declaration')",
            name="ck_offers_vat_status",
        ),
        sa.CheckConstraint("vat_rate IS NULL OR vat_rate IN (0, 5, 8, 10)", name="ck_offers_vat_rate"),
        sa.CheckConstraint("unit_price IS NULL OR unit_price >= 0", name="ck_offers_unit_price_non_neg"),
        sa.CheckConstraint("total_price IS NULL OR total_price >= 0", name="ck_offers_total_price_non_neg"),
        sa.CheckConstraint("net_content_value IS NULL OR net_content_value > 0", name="ck_offers_net_content_pos"),
        sa.ForeignKeyConstraint(["category_code"], ["categories.category_code"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["category_mapping_id"], ["source_category_mappings.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.supplier_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("offer_id"),
        sa.UniqueConstraint("source_platform", "source_key", name="uq_offer_source_key"),
    )
    op.create_index("ix_offers_brand_slug", "offers", ["brand_slug"])
    op.create_index("ix_offers_category_code", "offers", ["category_code"])
    op.create_index("ix_offers_compare", "offers", ["brand_slug", "category_code", "net_content_value", "net_content_unit"])
    op.create_index("ix_offers_origin_country", "offers", ["origin_country"])
    op.create_index("ix_offers_search_text", "offers", ["search_text"])
    op.create_index("ix_offers_source_platform", "offers", ["source_platform"])
    op.create_index("ix_offers_supplier_id", "offers", ["supplier_id"])

    op.create_table(
        "offer_price_history",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("offer_id", sa.String(length=32), nullable=False),
        sa.Column("unit_price", sa.Integer(), nullable=True),
        sa.Column("vat_status", sa.String(length=24), nullable=True),
        sa.Column("vat_rate", sa.Integer(), nullable=True),
        sa.Column("total_price", sa.Integer(), nullable=True),
        sa.Column("price_per_base_unit", sa.Integer(), nullable=True),
        sa.Column("base_unit", sa.String(length=4), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("source_raw_price", sa.Integer(), nullable=True),
        sa.Column("source_price_includes_vat", sa.Boolean(), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["offer_id"], ["offers.offer_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_offer_price_history_fetched_at", "offer_price_history", ["fetched_at"])
    op.create_index("ix_offer_price_history_offer_id", "offer_price_history", ["offer_id"])

    op.create_table(
        "ingestion_quarantine",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("source_platform", sa.String(length=64), nullable=False),
        sa.Column("source_key", sa.String(length=160), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("raw_category_path", sa.String(length=255), nullable=True),
        sa.Column("mapping_id", sa.String(length=32), nullable=True),
        sa.Column("reason_code", sa.String(length=64), nullable=False),
        sa.Column("violations", sa.JSON(), nullable=False),
        sa.Column("suggested_category_code", sa.String(length=64), nullable=True),
        sa.Column("suggested_brand_policy", sa.String(length=16), nullable=True),
        sa.Column("raw_payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("reprocess_attempts", sa.Integer(), nullable=False),
        sa.Column("resolved_offer_id", sa.String(length=32), nullable=True),
        sa.Column("last_reprocessed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('pending', 'resolved', 'discarded')", name="ck_quarantine_status"),
        sa.ForeignKeyConstraint(["mapping_id"], ["source_category_mappings.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["resolved_offer_id"], ["offers.offer_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ingestion_quarantine_mapping_id", "ingestion_quarantine", ["mapping_id"])
    op.create_index("ix_ingestion_quarantine_reason_code", "ingestion_quarantine", ["reason_code"])
    op.create_index("ix_ingestion_quarantine_source_key", "ingestion_quarantine", ["source_key"])
    op.create_index("ix_ingestion_quarantine_source_platform", "ingestion_quarantine", ["source_platform"])
    op.create_index("ix_ingestion_quarantine_status", "ingestion_quarantine", ["status"])


def downgrade() -> None:
    op.drop_index("ix_ingestion_quarantine_status", table_name="ingestion_quarantine")
    op.drop_index("ix_ingestion_quarantine_source_platform", table_name="ingestion_quarantine")
    op.drop_index("ix_ingestion_quarantine_source_key", table_name="ingestion_quarantine")
    op.drop_index("ix_ingestion_quarantine_reason_code", table_name="ingestion_quarantine")
    op.drop_index("ix_ingestion_quarantine_mapping_id", table_name="ingestion_quarantine")
    op.drop_table("ingestion_quarantine")

    op.drop_index("ix_offer_price_history_offer_id", table_name="offer_price_history")
    op.drop_index("ix_offer_price_history_fetched_at", table_name="offer_price_history")
    op.drop_table("offer_price_history")

    op.drop_index("ix_offers_supplier_id", table_name="offers")
    op.drop_index("ix_offers_source_platform", table_name="offers")
    op.drop_index("ix_offers_search_text", table_name="offers")
    op.drop_index("ix_offers_origin_country", table_name="offers")
    op.drop_index("ix_offers_compare", table_name="offers")
    op.drop_index("ix_offers_category_code", table_name="offers")
    op.drop_index("ix_offers_brand_slug", table_name="offers")
    op.drop_table("offers")

    op.drop_index("ix_source_category_mappings_source_platform", table_name="source_category_mappings")
    op.drop_index("ix_source_category_mappings_category_code", table_name="source_category_mappings")
    op.drop_table("source_category_mappings")

    op.drop_index("ix_suppliers_search_text", table_name="suppliers")
    op.drop_index("ix_suppliers_city_code", table_name="suppliers")
    op.drop_table("suppliers")

    op.drop_index("ix_categories_category_group", table_name="categories")
    op.drop_table("categories")
