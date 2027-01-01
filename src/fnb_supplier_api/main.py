from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import Settings, get_settings
from .db import Base, create_db_engine, create_session_factory, seed_starter_categories
from .routes import categories, health, ingestion, lookup, offers, suppliers


def _resolve_web_dist() -> Path | None:
    repo_dist = Path(__file__).resolve().parents[2] / "web" / "dist"
    if (repo_dist / "index.html").is_file():
        return repo_dist
    return None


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

    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    app.include_router(health.router)
    app.include_router(categories.router)
    app.include_router(suppliers.router)
    app.include_router(offers.router)
    app.include_router(ingestion.router)
    app.include_router(lookup.router)

    web_dist = _resolve_web_dist()
    if web_dist is not None:
        assets_dir = web_dist / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="web-assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str) -> FileResponse:
            if full_path.startswith(("v1/", "api/", "docs", "openapi.json", "redoc")) or full_path == "health":
                raise HTTPException(status_code=404, detail="Not found")
            candidate = (web_dist / full_path).resolve()
            if full_path and candidate.is_file() and candidate.is_relative_to(web_dist.resolve()):
                return FileResponse(str(candidate))
            return FileResponse(str(web_dist / "index.html"))

    return app


app = create_app()
