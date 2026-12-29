from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ..enums import SourceType
from ..schemas import IngestOfferItem


class BaseSourceAdapter(ABC):
    """Contract every `rae` connector adapter must implement."""

    source_platform: str
    source_type: SourceType
    # Explicit declaration per source website: never guess whether upstream prices include VAT.
    source_price_includes_vat: bool

    @abstractmethod
    def to_ingest_item(self, raw_record: dict[str, Any]) -> IngestOfferItem:
        """Transform a single upstream JSON/record into a canonical ingest payload."""
