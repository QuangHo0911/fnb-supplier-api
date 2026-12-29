from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Category, Offer, SourceCategoryMapping
from ..deps import get_db
from ..enums import BrandPolicy, BrandStatus, ReviewStatus
from ..hard_gates import resolve_effective_brand_policy
from ..normalize import normalize_vietnamese_search_text
from ..schemas import (
    CategoryCreate,
    CategoryMappingOut,
    CategoryMappingUpdate,
    CategoryOut,
    CategoryUpdate,
)

router = APIRouter(prefix="/v1", tags=["categories"])


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(
    category_group: str | None = Query(default=None),
    brand_policy: BrandPolicy | None = Query(default=None),
    review_status: ReviewStatus | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[Category]:
    stmt = select(Category)
    if category_group:
        stmt = stmt.where(Category.category_group == category_group.lower())
    if brand_policy:
        stmt = stmt.where(Category.brand_policy == str(brand_policy))
    if review_status:
        stmt = stmt.where(Category.review_status == str(review_status))
    return list(db.scalars(stmt.order_by(Category.category_group, Category.category_code)))


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(payload: CategoryCreate, db: Session = Depends(get_db)) -> Category:
    if db.get(Category, payload.category_code) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Category '{payload.category_code}' already exists.",
        )
    cat = Category(
        category_code=payload.category_code,
        category_group=payload.category_group,
        display_name_vi=payload.display_name_vi,
        brand_policy=str(payload.brand_policy),
        review_status=str(payload.review_status),
        notes=payload.notes,
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


@router.patch("/categories/{category_code}", response_model=CategoryOut)
def update_category(category_code: str, payload: CategoryUpdate, db: Session = Depends(get_db)) -> Category:
    cat = db.get(Category, category_code.lower())
    if cat is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found.")

    fields = payload.model_fields_set
    if "category_group" in fields and payload.category_group is not None:
        cat.category_group = payload.category_group
    if "display_name_vi" in fields and payload.display_name_vi is not None:
        cat.display_name_vi = payload.display_name_vi
    if "brand_policy" in fields and payload.brand_policy is not None:
        cat.brand_policy = str(payload.brand_policy)
    if "review_status" in fields and payload.review_status is not None:
        cat.review_status = str(payload.review_status)
    if "notes" in fields:
        cat.notes = payload.notes

    # M-21 FIX: re-audit existing offers when category policy tightens or status flips to pending_review.
    offers = list(db.scalars(select(Offer).where(Offer.category_code == cat.category_code)))
    for offer in offers:
        if cat.review_status == str(ReviewStatus.PENDING_REVIEW):
            offer.category_review_status = str(ReviewStatus.PENDING_REVIEW)
        else:
            effective = resolve_effective_brand_policy(cat.brand_policy, offer.is_packaged)
            if effective == BrandPolicy.REQUIRED and offer.brand_status == str(BrandStatus.UNBRANDED):
                offer.category_review_status = str(ReviewStatus.PENDING_REVIEW)

    db.commit()
    db.refresh(cat)
    return cat


@router.get("/category-mappings", response_model=list[CategoryMappingOut])
def list_category_mappings(
    source_platform: str | None = Query(default=None),
    review_status: ReviewStatus | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[SourceCategoryMapping]:
    stmt = select(SourceCategoryMapping)
    if source_platform:
        stmt = stmt.where(SourceCategoryMapping.source_platform == source_platform.lower())
    if review_status:
        stmt = stmt.where(SourceCategoryMapping.review_status == str(review_status))
    return list(
        db.scalars(stmt.order_by(SourceCategoryMapping.created_at.desc(), SourceCategoryMapping.id.desc()))
    )


@router.patch("/category-mappings/{mapping_id}", response_model=CategoryMappingOut)
def update_category_mapping(
    mapping_id: str, payload: CategoryMappingUpdate, db: Session = Depends(get_db)
) -> SourceCategoryMapping:
    mapping = db.get(SourceCategoryMapping, mapping_id)
    if mapping is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category mapping not found.")

    cat = db.get(Category, payload.category_code)
    if cat is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Target category_code '{payload.category_code}' does not exist.",
        )

    # M-01 FIX: disallow approving a mapping to an unapproved category.
    if payload.review_status == ReviewStatus.APPROVED and cat.review_status != str(ReviewStatus.APPROVED):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Target category '{cat.category_code}' is still pending_review; approve the category first.",
        )

    mapping.category_code = cat.category_code
    mapping.review_status = str(payload.review_status)

    # M-21 FIX: update ALL offers bound to this mapping (remap + downgrade + backfill consistently).
    linked_offers = list(db.scalars(select(Offer).where(Offer.category_mapping_id == mapping.id)))
    for offer in linked_offers:
        offer.category_code = cat.category_code
        if payload.review_status == ReviewStatus.PENDING_REVIEW:
            offer.category_review_status = str(ReviewStatus.PENDING_REVIEW)
        else:
            effective = resolve_effective_brand_policy(cat.brand_policy, offer.is_packaged)
            if effective == BrandPolicy.REQUIRED and offer.brand_status == str(BrandStatus.UNBRANDED):
                offer.category_review_status = str(ReviewStatus.PENDING_REVIEW)
            else:
                offer.category_review_status = str(ReviewStatus.APPROVED)
        offer.search_text = normalize_vietnamese_search_text(
            f"{offer.product_name} {offer.brand or ''} {cat.category_code} "
            f"{offer.raw_category_path or ''} {offer.origin_region or ''}"
        )

    db.commit()
    db.refresh(mapping)
    return mapping
