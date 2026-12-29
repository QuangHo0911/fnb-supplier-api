from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db.models import IngestionQuarantine, SourceCategoryMapping
from ..deps import get_db
from ..enums import QuarantineStatus
from ..schemas import (
    BatchIngestRequest,
    BatchIngestResponse,
    QuarantineOut,
    QuarantineUpdate,
    ReprocessRequest,
    ReprocessResponse,
)
from ..services import ingest_batch, reprocess_quarantine

router = APIRouter(prefix="/v1", tags=["ingestion"])


@router.post("/ingest/offers", response_model=BatchIngestResponse)
def ingest_offers_batch(payload: BatchIngestRequest, db: Session = Depends(get_db)) -> BatchIngestResponse:
    return ingest_batch(db, payload.items)


@router.get("/quarantine", response_model=list[QuarantineOut])
def list_quarantine(
    status_filter: QuarantineStatus | None = Query(default=QuarantineStatus.PENDING, alias="status"),
    include_all: bool = Query(default=False),
    source_platform: str | None = Query(default=None),
    mapping_id: str | None = Query(default=None),
    reason_code: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[IngestionQuarantine]:
    stmt = select(IngestionQuarantine)
    if not include_all and status_filter is not None:
        stmt = stmt.where(IngestionQuarantine.status == str(status_filter))
    if source_platform:
        stmt = stmt.where(IngestionQuarantine.source_platform == source_platform.lower())
    if mapping_id:
        stmt = stmt.where(IngestionQuarantine.mapping_id == mapping_id)
    if reason_code:
        stmt = stmt.where(IngestionQuarantine.reason_code == reason_code)
    return list(
        db.scalars(
            stmt.order_by(IngestionQuarantine.created_at.desc(), IngestionQuarantine.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )


@router.patch("/quarantine/{quarantine_id}", response_model=QuarantineOut)
def update_quarantine_status(
    quarantine_id: str, payload: QuarantineUpdate, db: Session = Depends(get_db)
) -> IngestionQuarantine:
    row = db.get(IngestionQuarantine, quarantine_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quarantine item not found.")
    row.status = str(payload.status)
    db.commit()
    db.refresh(row)
    return row


@router.get("/quarantine/summary")
def quarantine_summary(
    status_filter: QuarantineStatus = Query(default=QuarantineStatus.PENDING, alias="status"),
    source_platform: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    # M-20 FIX: group strictly by (source_platform, mapping_id, raw_category_path, reason_code)
    # so mixed items under 1 unknown raw_category do NOT split into multiple summary rows.
    stmt = (
        select(
            IngestionQuarantine.source_platform,
            IngestionQuarantine.mapping_id,
            IngestionQuarantine.raw_category_path,
            IngestionQuarantine.reason_code,
            func.count(IngestionQuarantine.id).label("item_count"),
            SourceCategoryMapping.suggested_category_code.label("mapping_suggested_code"),
            SourceCategoryMapping.suggested_brand_policy.label("mapping_suggested_policy"),
            func.max(IngestionQuarantine.suggested_category_code).label("fallback_suggested_code"),
            func.max(IngestionQuarantine.suggested_brand_policy).label("fallback_suggested_policy"),
        )
        .outerjoin(SourceCategoryMapping, IngestionQuarantine.mapping_id == SourceCategoryMapping.id)
        .where(IngestionQuarantine.status == str(status_filter))
    )
    if source_platform:
        stmt = stmt.where(IngestionQuarantine.source_platform == source_platform.lower())
    stmt = stmt.group_by(
        IngestionQuarantine.source_platform,
        IngestionQuarantine.mapping_id,
        IngestionQuarantine.raw_category_path,
        IngestionQuarantine.reason_code,
        SourceCategoryMapping.suggested_category_code,
        SourceCategoryMapping.suggested_brand_policy,
    ).order_by(func.count(IngestionQuarantine.id).desc())

    return [
        {
            "source_platform": row.source_platform,
            "mapping_id": row.mapping_id,
            "raw_category_path": row.raw_category_path,
            "reason_code": row.reason_code,
            "suggested_category_code": row.mapping_suggested_code or row.fallback_suggested_code,
            "suggested_brand_policy": row.mapping_suggested_policy or row.fallback_suggested_policy,
            "item_count": row.item_count,
        }
        for row in db.execute(stmt)
    ]


@router.post("/quarantine/reprocess", response_model=ReprocessResponse)
def trigger_reprocess(payload: ReprocessRequest, db: Session = Depends(get_db)) -> ReprocessResponse:
    return reprocess_quarantine(
        db,
        mapping_id=payload.mapping_id,
        source_platform=payload.source_platform,
        quarantine_ids=payload.quarantine_ids,
    )
