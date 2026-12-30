from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from fnb_supplier_api.db import create_db_engine, create_session_factory, seed_starter_categories


def test_alembic_upgrade_downgrade_roundtrip_and_seed(tmp_path: Path) -> None:
    db_file = tmp_path / "migrated.db"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file}")

    command.upgrade(cfg, "head")
    engine = create_db_engine(f"sqlite:///{db_file}")
    insp = inspect(engine)
    assert {
        "categories",
        "source_category_mappings",
        "suppliers",
        "offers",
        "offer_price_history",
        "ingestion_quarantine",
    }.issubset(set(insp.get_table_names()))
    sup_cols = {c["name"] for c in insp.get_columns("suppliers")}
    assert {"supplier_role", "external_refs"}.issubset(sup_cols)
    off_cols = {c["name"] for c in insp.get_columns("offers")}
    assert "distributor_id" in off_cols

    session_factory = create_session_factory(engine)
    with session_factory() as session:
        assert seed_starter_categories(session) == 45
        assert seed_starter_categories(session) == 0
    engine.dispose()

    # Verify full downgrade -> upgrade round-trip cleanly!
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
