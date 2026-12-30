from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from ..adapters.base import is_non_fnb_discard
from ..db.models import IngestionQuarantine
from ..normalize import format_decimal


def _json_safe(val: Any) -> Any:
    if isinstance(val, datetime):
        return val.isoformat().replace("+00:00", "Z")
    if isinstance(val, Decimal):
        return format_decimal(val)
    if isinstance(val, dict):
        return {k: _json_safe(v) for k, v in val.items()}
    if isinstance(val, list):
        return [_json_safe(v) for v in val]
    return val


def split_non_fnb_payloads(payloads: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Partition payloads into (in-scope F&B items, HG-SCOPE-01 non-F&B discards)."""
    keep: list[dict[str, Any]] = []
    discards: list[dict[str, Any]] = []
    for p in payloads:
        src = p.get("source") or {}
        raw_cat = p.get("raw_category_path") or src.get("raw_category")
        if is_non_fnb_discard(str(p.get("product_name") or ""), raw_cat):
            discards.append(p)
        else:
            keep.append(p)
    return keep, discards


def record_non_fnb_discards(session: Session, discards: list[dict[str, Any]]) -> int:
    """Idempotently persist HG-SCOPE-01 discards in ingestion_quarantine with real source_key."""
    inserted = 0
    for p in discards:
        src = p.get("source") or {}
        platform = str(src.get("platform") or "")
        raw_sku = src.get("source_sku") or src.get("sku")
        url = src.get("url")
        source_key = f"sku:{raw_sku}" if raw_sku else (f"url:{url}" if url else None)
        if source_key is not None:
            exists = (
                session.query(IngestionQuarantine.id)
                .filter_by(
                    source_platform=platform,
                    source_key=source_key,
                    reason_code="NON_FNB_DISCARDED",
                    status="discarded",
                )
                .first()
            )
            if exists is not None:
                continue
        session.add(
            IngestionQuarantine(
                source_platform=platform,
                source_key=source_key,
                source_url=url,
                raw_category_path=p.get("raw_category_path") or src.get("raw_category"),
                mapping_id=None,
                reason_code="NON_FNB_DISCARDED",
                violations=[
                    {
                        "gate_id": "HG-SCOPE-01",
                        "reason_code": "NON_FNB_DISCARDED",
                        "field": "product_name",
                        "message": "Non-F&B service, course, voucher, shipping, printing, or decor item.",
                    }
                ],
                suggested_category_code=None,
                suggested_brand_policy=None,
                raw_payload=_json_safe(p),
                status="discarded",
            )
        )
        inserted += 1
    if inserted:
        session.commit()
    return inserted
