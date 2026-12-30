from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from ..db.models import Category, Offer, OfferPriceHistory, Supplier
from ..deps import get_db
from ..enums import BrandStatus, CityCode, ReviewStatus
from ..normalize import escape_like, normalize_vietnamese_search_text
from ..schemas import OfferCreateRequest, OfferOut, OfferPriceHistoryOut
from ..services import HardGateError, NotFoundError, ingest_single_strict, serialize_offer

router = APIRouter(prefix="/v1/offers", tags=["offers"])


@router.get("", response_model=list[OfferOut])
def list_offers(
    city_code: CityCode | None = Query(default=None),
    supplier_id: str | None = Query(default=None),
    distributor_id: str | None = Query(default=None),
    category_code: str | None = Query(default=None),
    category_group: str | None = Query(default=None),
    category_review_status: ReviewStatus | None = Query(default=None),
    brand_slug: str | None = Query(default=None),
    brand_status: BrandStatus | None = Query(default=None),
    origin_country: str | None = Query(default=None),
    source_platform: str | None = Query(default=None),
    has_price: bool | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[OfferOut]:
    stmt = select(Offer)
    if city_code:
        stmt = stmt.join(Supplier, Offer.supplier_id == Supplier.supplier_id).where(
            Supplier.city_code == str(city_code)
        )
    if supplier_id:
        stmt = stmt.where(Offer.supplier_id == supplier_id)
    if distributor_id:
        stmt = stmt.where(Offer.distributor_id == distributor_id)
    if category_group:
        stmt = stmt.join(Category, Offer.category_code == Category.category_code).where(
            Category.category_group == category_group.lower()
        )
    if category_code:
        stmt = stmt.where(Offer.category_code == category_code.lower())
    if category_review_status:
        stmt = stmt.where(Offer.category_review_status == str(category_review_status))
    if brand_slug:
        stmt = stmt.where(Offer.brand_slug == brand_slug.lower())
    if brand_status:
        stmt = stmt.where(Offer.brand_status == str(brand_status))
    if origin_country:
        stmt = stmt.where(Offer.origin_country == origin_country.upper())
    if source_platform:
        stmt = stmt.where(Offer.source_platform == source_platform.lower())
    if has_price is True:
        stmt = stmt.where(
            or_(
                Offer.unit_price.is_not(None),
                Offer.total_price.is_not(None),
                Offer.source_raw_price.is_not(None),
            )
        )
    elif has_price is False:
        stmt = stmt.where(
            and_(
                Offer.unit_price.is_(None),
                Offer.total_price.is_(None),
                Offer.source_raw_price.is_(None),
            )
        )
    if q and q.strip():
        norm_q = normalize_vietnamese_search_text(q)
        stmt = stmt.where(Offer.search_text.like(f"%{escape_like(norm_q)}%", escape="\\"))

    offers = list(
        db.scalars(stmt.order_by(Offer.updated_at.desc(), Offer.offer_id.desc()).limit(limit).offset(offset))
    )
    return [serialize_offer(o) for o in offers]


@router.post("", response_model=OfferOut, status_code=status.HTTP_201_CREATED)
def create_offer(payload: OfferCreateRequest, response: Response, db: Session = Depends(get_db)) -> OfferOut:
    try:
        offer, outcome = ingest_single_strict(db, payload)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except HardGateError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "HARD_GATE_FAILED",
                "violations": [v.to_dict() for v in exc.violations],
            },
        ) from exc
    if outcome in ("updated", "ignored_stale"):
        response.status_code = status.HTTP_200_OK
    return serialize_offer(offer)


@router.get("/{offer_id}", response_model=OfferOut)
def get_offer(offer_id: str, db: Session = Depends(get_db)) -> OfferOut:
    offer = db.get(Offer, offer_id)
    if offer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found.")
    return serialize_offer(offer)


@router.get("/{offer_id}/history", response_model=list[OfferPriceHistoryOut])
def get_offer_history(offer_id: str, db: Session = Depends(get_db)) -> list[OfferPriceHistory]:
    if db.get(Offer, offer_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found.")
    stmt = (
        select(OfferPriceHistory)
        .where(OfferPriceHistory.offer_id == offer_id)
        .order_by(
            OfferPriceHistory.fetched_at.desc(),
            OfferPriceHistory.recorded_at.desc(),
            OfferPriceHistory.id.desc(),
        )
    )
    return list(db.scalars(stmt))
