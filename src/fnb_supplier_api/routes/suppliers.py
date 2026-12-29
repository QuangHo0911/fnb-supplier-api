from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db.models import Supplier
from ..deps import get_db
from ..enums import CityCode, SupplierRole
from ..normalize import (
    UrlValidationError,
    compute_supplier_dedupe_key,
    escape_like,
    normalize_vietnamese_search_text,
    sanitize_and_validate_url,
)
from ..schemas import SupplierInput, SupplierOut, SupplierUpdate
from ..services import ConflictError, HardGateError, upsert_supplier

router = APIRouter(prefix="/v1/suppliers", tags=["suppliers"])


@router.get("", response_model=list[SupplierOut])
def list_suppliers(
    city_code: CityCode | None = Query(default=None),
    supplier_role: SupplierRole | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[Supplier]:
    stmt = select(Supplier)
    if city_code:
        stmt = stmt.where(Supplier.city_code == str(city_code))
    if supplier_role:
        stmt = stmt.where(Supplier.supplier_role == str(supplier_role))
    if q and q.strip():
        norm_q = normalize_vietnamese_search_text(q)
        stmt = stmt.where(Supplier.search_text.like(f"%{escape_like(norm_q)}%", escape="\\"))
    return list(
        db.scalars(stmt.order_by(Supplier.name.asc(), Supplier.supplier_id.asc()).limit(limit).offset(offset))
    )


@router.post("", response_model=SupplierOut, status_code=status.HTTP_201_CREATED)
def create_supplier(payload: SupplierInput, response: Response, db: Session = Depends(get_db)) -> Supplier:
    try:
        supplier, updated = upsert_supplier(db, payload)
    except HardGateError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "HARD_GATE_FAILED", "violations": [v.to_dict() for v in exc.violations]},
        ) from exc
    except ConflictError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    db.commit()
    db.refresh(supplier)
    if updated:
        response.status_code = status.HTTP_200_OK
    return supplier


@router.get("/{supplier_id}", response_model=SupplierOut)
def get_supplier(supplier_id: str, db: Session = Depends(get_db)) -> Supplier:
    supplier = db.get(Supplier, supplier_id)
    if supplier is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found.")
    return supplier


@router.patch("/{supplier_id}", response_model=SupplierOut)
def update_supplier(supplier_id: str, payload: SupplierUpdate, db: Session = Depends(get_db)) -> Supplier:
    supplier = db.get(Supplier, supplier_id)
    if supplier is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found.")

    fields = payload.model_fields_set
    if "name" in fields and payload.name is not None:
        supplier.name = payload.name
    if "supplier_role" in fields:
        supplier.supplier_role = str(payload.supplier_role) if payload.supplier_role is not None else None
    if "city_code" in fields and payload.city_code is not None:
        supplier.city_code = str(payload.city_code)
    if "address" in fields:
        supplier.address = payload.address
    if "phone" in fields:
        supplier.phone = payload.phone
    if "secondary_phones" in fields and payload.secondary_phones is not None:
        phones = [p for p in payload.secondary_phones if p != supplier.phone]
        supplier.secondary_phones = phones
    if "website_url" in fields:
        if payload.website_url is None:
            supplier.website_url = None
        else:
            try:
                supplier.website_url = sanitize_and_validate_url(payload.website_url)
            except UrlValidationError as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail={
                        "code": "HARD_GATE_FAILED",
                        "violations": [
                            {
                                "gate_id": "HG-SRC-01",
                                "reason_code": "INVALID_WEBSITE_URL",
                                "field": "website_url",
                                "message": str(exc),
                            }
                        ],
                    },
                ) from exc

    supplier.dedupe_key = compute_supplier_dedupe_key(supplier.city_code, supplier.name, supplier.phone)
    supplier.search_text = normalize_vietnamese_search_text(
        f"{supplier.name} {supplier.address or ''} {supplier.city_code}"
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Updating this supplier collides with an existing supplier (city_code + name + phone).",
        ) from exc
    db.refresh(supplier)
    return supplier
