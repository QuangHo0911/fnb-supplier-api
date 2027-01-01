from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..deps import get_db
from ..services.lookup import (
    get_offer_alternatives,
    get_snapshot,
    match_menu_items,
    search_offers,
)

router = APIRouter(prefix="/v1/lookup", tags=["lookup"])


class MenuMatchItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    row_id: str = Field(..., min_length=1, max_length=64)
    item_name: str = Field(..., min_length=1, max_length=255)
    current_cogs: Decimal | None = Field(default=None, gt=0)
    current_qty: Decimal | None = Field(default=Decimal("1"), gt=0)
    current_unit: str | None = Field(default=None, max_length=64)
    current_supplier: str | None = Field(default=None, max_length=255)
    category_code: str | None = Field(default=None, max_length=64)


class MenuMatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    city_code: Literal["HCM", "HAN", "DAD", "ALL"] = "HCM"
    menu_vat_basis: Literal["excluded_vat", "included_vat", "unknown"] = "excluded_vat"
    approved_only: bool = True
    include_alcohol: bool = False
    items: list[MenuMatchItemIn] = Field(..., min_length=1, max_length=200)


@router.get("/summary")
def lookup_summary(db: Session = Depends(get_db)) -> dict[str, Any]:
    snap = get_snapshot(db)
    return snap.summary_payload


@router.get("/offers")
def lookup_offers(
    q: str | None = Query(default=None, max_length=200),
    city_code: Literal["HCM", "HAN", "DAD", "ALL"] = Query(default="HCM"),
    scope: Literal["all", "kitchen", "alcohol"] = Query(default="all"),
    category_code: str | None = Query(default=None, max_length=64),
    category_group: str | None = Query(default=None, max_length=64),
    supplier_id: str | None = Query(default=None, max_length=64),
    brand_slug: str | None = Query(default=None, max_length=160),
    vat_basis: Literal["excluded_vat", "included_vat", "unknown", "no_price"] | None = Query(default=None),
    has_price: bool | None = Query(default=None),
    approved_only: bool = Query(default=False),
    accent_mode: Literal["auto", "exact", "folded"] = Query(default="auto"),
    sort: Literal["by_basis_grouped", "price_asc", "base_price_asc", "updated_desc"] = Query(default="by_basis_grouped"),
    price_basis_target: Literal["excluded_vat", "included_vat", "raw"] = Query(default="included_vat"),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return search_offers(
        db,
        q=q,
        city_code=city_code,
        scope=scope,
        category_code=category_code,
        category_group=category_group,
        supplier_id=supplier_id,
        brand_slug=brand_slug,
        vat_basis=vat_basis,
        has_price=has_price,
        approved_only=approved_only,
        accent_mode=accent_mode,
        sort=sort,
        price_basis_target=price_basis_target,
        limit=limit,
        offset=offset,
    )


@router.get("/offers/{offer_id}/alternatives")
def lookup_alternatives(
    offer_id: str,
    city_code: Literal["HCM", "HAN", "DAD", "ALL"] | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    res = get_offer_alternatives(db, offer_id, city_code=city_code, limit=limit)
    if res is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Offer not found.")
    return res


@router.post("/menu-match")
def lookup_menu_match(payload: MenuMatchRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    return match_menu_items(
        db,
        items=[item.model_dump() for item in payload.items],
        city_code=payload.city_code,
        menu_vat_basis=payload.menu_vat_basis,
        approved_only=payload.approved_only,
        include_alcohol=payload.include_alcohol,
    )
