from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_DATABASE_URL = "sqlite:///./fnb_suppliers.db"


@dataclass(frozen=True)
class Settings:
    database_url: str
    auto_create_schema: bool
    auto_seed_categories: bool


def get_settings() -> Settings:
    return Settings(
        database_url=os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL),
        auto_create_schema=os.getenv("AUTO_CREATE_SCHEMA", "true").lower() in ("1", "true", "yes"),
        auto_seed_categories=os.getenv("AUTO_SEED_CATEGORIES", "true").lower() in ("1", "true", "yes"),
    )
