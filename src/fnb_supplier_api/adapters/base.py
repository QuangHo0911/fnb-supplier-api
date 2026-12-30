from __future__ import annotations

from abc import ABC, abstractmethod
import re
from typing import Any

from ..enums import SourceType
from ..schemas import IngestOfferItem

_PROCESSED_PROTEIN_RE = re.compile(
    r"(?:xông\s*khói|hun\s*khói|smoked|tẩm\s*bột|áp\s*chảo|nướng\s*sẵn|chín\s*sẵn)",
    re.IGNORECASE,
)


def resolve_frozen_protein_category(
    category_code: str | None,
    product_name: str,
    brand: str | None,
) -> str | None:
    """Keep branded or processed/smoked frozen proteins on REQUIRED codes; route raw unbranded cuts to *_bulk (OPTIONAL)."""
    if category_code not in ("frozen_meat", "frozen_seafood"):
        return category_code
    if _PROCESSED_PROTEIN_RE.search(product_name):
        return "processed_meat" if category_code == "frozen_meat" else "processed_seafood"
    if brand is None:
        return "frozen_meat_bulk" if category_code == "frozen_meat" else "frozen_seafood_bulk"
    return category_code


class BaseSourceAdapter(ABC):
    """Contract every `rae` connector adapter must implement."""

    source_platform: str
    source_type: SourceType
    # Explicit declaration per source website: never guess whether upstream prices include VAT.
    source_price_includes_vat: bool

    @abstractmethod
    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        """Transform a single upstream JSON/record into a canonical ingest payload."""
