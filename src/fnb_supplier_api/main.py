from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .config import Settings, get_settings
from .db import Base, create_db_engine, create_session_factory, seed_starter_categories
from .routes import categories, health, ingestion, offers, suppliers


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    engine = create_db_engine(cfg.database_url)
    session_factory = create_session_factory(engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if cfg.auto_create_schema:
            Base.metadata.create_all(bind=engine)
        if cfg.auto_seed_categories:
            with session_factory() as session:
                seed_starter_categories(session)
        yield
        engine.dispose()

    app = FastAPI(
        title="fnb-supplier-api",
        version="0.1.0",
        description=(
            "API tổng hợp nhà cung cấp F&B tại HCM, Hà Nội, Đà Nẵng với Hard Gate thương hiệu "
            "(fail-closed), provenance nguồn URL và ánh xạ danh mục động."
        ),
        lifespan=lifespan,
    )
    app.state.engine = engine
    app.state.session_factory = session_factory

    app.include_router(health.router)
    app.include_router(categories.router)
    app.include_router(suppliers.router)
    app.include_router(offers.router)
    app.include_router(ingestion.router)
    return app


app = create_app()
