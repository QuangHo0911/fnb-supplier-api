"""Hard Gate fixes: distributor role, nullable supplier contact, exact Decimal 4dp money, shrinkflation history, constraints.

Revision ID: 0002_hard_gate_fixes
Revises: 0001_initial
Create Date: 2026-12-30
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_hard_gate_fixes"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _money_type() -> sa.types.TypeEngine:
    if op.get_bind().dialect.name == "sqlite":
        return sa.String(length=32)
    return sa.Numeric(precision=20, scale=4)


def upgrade() -> None:
    money_t = _money_type()

    with op.batch_alter_table("suppliers") as batch_op:
        batch_op.add_column(sa.Column("supplier_role", sa.String(length=24), nullable=True))
        batch_op.add_column(sa.Column("external_refs", sa.JSON(), nullable=False, server_default="{}"))
        batch_op.alter_column("address", existing_type=sa.Text(), nullable=True)
        batch_op.alter_column("phone", existing_type=sa.String(length=24), nullable=True)
        batch_op.create_check_constraint(
            "ck_suppliers_role",
            "supplier_role IS NULL OR supplier_role IN ('distributor', 'manufacturer', 'wholesaler', 'retailer', 'producer')",
        )
        batch_op.create_index("ix_suppliers_source_ext", ["source_platform", "source_supplier_id"])

    with op.batch_alter_table("offers") as batch_op:
        batch_op.add_column(sa.Column("distributor_id", sa.String(length=32), nullable=True))
        batch_op.create_foreign_key(
            "fk_offers_distributor_id", "suppliers", ["distributor_id"], ["supplier_id"], ondelete="SET NULL"
        )
        batch_op.create_index("ix_offers_distributor_id", ["distributor_id"])
        batch_op.create_index("ix_offers_category_mapping_id", ["category_mapping_id"])
        batch_op.create_index("ix_offers_updated_at", ["updated_at"])
        batch_op.drop_constraint("ck_offers_unit_price_non_neg", type_="check")
        batch_op.drop_constraint("ck_offers_total_price_non_neg", type_="check")
        batch_op.alter_column("unit_price", existing_type=sa.Integer(), type_=money_t, nullable=True)
        batch_op.alter_column("total_price", existing_type=sa.Integer(), type_=money_t, nullable=True)
        batch_op.alter_column("price_per_base_unit", existing_type=sa.Integer(), type_=money_t, nullable=True)
        batch_op.alter_column("source_raw_price", existing_type=sa.Integer(), type_=money_t, nullable=True)
        batch_op.create_check_constraint(
            "ck_offers_vat_pair",
            "(vat_status = 'taxable' AND vat_rate IS NOT NULL) OR ((vat_status IS NULL OR vat_status != 'taxable') AND vat_rate IS NULL)",
        )
        batch_op.create_check_constraint(
            "ck_offers_net_content_pair",
            "(net_content_value IS NULL AND net_content_unit IS NULL) OR (net_content_value IS NOT NULL AND net_content_unit IS NOT NULL)",
        )
        batch_op.create_check_constraint("ck_offers_currency", "currency = 'VND'")

    with op.batch_alter_table("offer_price_history") as batch_op:
        batch_op.add_column(sa.Column("unit", sa.String(length=16), nullable=True))
        batch_op.add_column(sa.Column("net_content_value", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("net_content_unit", sa.String(length=8), nullable=True))
        batch_op.alter_column("unit_price", existing_type=sa.Integer(), type_=money_t, nullable=True)
        batch_op.alter_column("total_price", existing_type=sa.Integer(), type_=money_t, nullable=True)
        batch_op.alter_column("price_per_base_unit", existing_type=sa.Integer(), type_=money_t, nullable=True)
        batch_op.alter_column("source_raw_price", existing_type=sa.Integer(), type_=money_t, nullable=True)
        batch_op.create_check_constraint(
            "ck_price_history_vat_status",
            "vat_status IS NULL OR vat_status IN ('taxable', 'exempt', 'no_declaration')",
        )
        batch_op.create_check_constraint(
            "ck_price_history_vat_rate",
            "vat_rate IS NULL OR vat_rate IN (0, 5, 8, 10)",
        )

    with op.batch_alter_table("ingestion_quarantine") as batch_op:
        batch_op.create_index("ix_quarantine_dedupe", ["source_platform", "source_key", "reason_code", "status"])


def downgrade() -> None:
    with op.batch_alter_table("ingestion_quarantine") as batch_op:
        batch_op.drop_index("ix_quarantine_dedupe")

    with op.batch_alter_table("offer_price_history") as batch_op:
        batch_op.drop_constraint("ck_price_history_vat_rate", type_="check")
        batch_op.drop_constraint("ck_price_history_vat_status", type_="check")
        batch_op.alter_column("source_raw_price", existing_type=_money_type(), type_=sa.Integer(), nullable=True)
        batch_op.alter_column("price_per_base_unit", existing_type=_money_type(), type_=sa.Integer(), nullable=True)
        batch_op.alter_column("total_price", existing_type=_money_type(), type_=sa.Integer(), nullable=True)
        batch_op.alter_column("unit_price", existing_type=_money_type(), type_=sa.Integer(), nullable=True)
        batch_op.drop_column("net_content_unit")
        batch_op.drop_column("net_content_value")
        batch_op.drop_column("unit")

    with op.batch_alter_table("offers") as batch_op:
        batch_op.drop_constraint("ck_offers_currency", type_="check")
        batch_op.drop_constraint("ck_offers_net_content_pair", type_="check")
        batch_op.drop_constraint("ck_offers_vat_pair", type_="check")
        batch_op.alter_column("source_raw_price", existing_type=_money_type(), type_=sa.Integer(), nullable=True)
        batch_op.alter_column("price_per_base_unit", existing_type=_money_type(), type_=sa.Integer(), nullable=True)
        batch_op.alter_column("total_price", existing_type=_money_type(), type_=sa.Integer(), nullable=True)
        batch_op.alter_column("unit_price", existing_type=_money_type(), type_=sa.Integer(), nullable=True)
        batch_op.create_check_constraint("ck_offers_total_price_non_neg", "total_price IS NULL OR total_price >= 0")
        batch_op.create_check_constraint("ck_offers_unit_price_non_neg", "unit_price IS NULL OR unit_price >= 0")
        batch_op.drop_index("ix_offers_updated_at")
        batch_op.drop_index("ix_offers_category_mapping_id")
        batch_op.drop_index("ix_offers_distributor_id")
        batch_op.drop_constraint("fk_offers_distributor_id", type_="foreignkey")
        batch_op.drop_column("distributor_id")

    with op.batch_alter_table("suppliers") as batch_op:
        batch_op.drop_index("ix_suppliers_source_ext")
        batch_op.drop_constraint("ck_suppliers_role", type_="check")
        batch_op.alter_column("phone", existing_type=sa.String(length=24), nullable=False)
        batch_op.alter_column("address", existing_type=sa.Text(), nullable=False)
        batch_op.drop_column("external_refs")
        batch_op.drop_column("supplier_role")
