from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.grandmarket_adapter import GrandMarketAdapter


def test_grandmarket_fresh_and_dried() -> None:
    ad = GrandMarketAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "category": "trai-cay-tuoi-moi-moi-ngay",
        "slug": "tao-fuji-red-nam-phi-tui-3kg",
        "name": "Táo Fuji Red Nam Phi - Túi 3kg",
        "price": 90000,
        "url": "https://grandmarket.vn/tao-fuji-red-nam-phi-tui-3kg",
    })
    assert item.category_code == "fresh_fruit"
    assert item.origin_country == "ZA"
    assert float(item.net_content_value) == 3.0
    assert item.source.price_includes_vat is None
