from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.tufarm_adapter import TuFarmAdapter


def test_tufarm_fresh() -> None:
    ad = TuFarmAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "category": "trai-cay-nhap-khau",
        "path": "/products/cam-vang-my",
        "name": "Cam Vàng Mỹ",
        "price": 145000,
        "url": "https://www.tu-farm.com/products/cam-vang-my",
    })
    assert item.category_code == "fresh_fruit"
    assert item.origin_country == "US"
    assert item.source.price_includes_vat is None


def test_tufarm_r2_classifications() -> None:
    ad = TuFarmAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    hana = ad.to_ingest_item({
        "category": "trai-cay-noi-dia",
        "path": "/products/dau-nhat-hana",
        "name": "Dâu Nhật Hana",
        "price": 195000,
    })
    assert hana.origin_country is None
    assert hana.category_code == "fresh_fruit"
    assert hana.is_packaged is False

    pizza = ad.to_ingest_item({
        "category": "trai-cay-noi-dia",
        "path": "/products/pizza-sau-rieng-pho-mai",
        "name": "Pizza \u200c\u200cSầu Riêng Phô Mai",
        "price": 120000,
    })
    assert pizza.product_name == "Pizza Sầu Riêng Phô Mai"
    assert pizza.category_code == "other_packaged"
    assert pizza.is_packaged is True

    frozen = ad.to_ingest_item({
        "category": "trai-cay-noi-dia",
        "path": "/products/sau-rieng-cap-dong-chin-cay",
        "name": "Sầu Riêng cấp đông ( Chín Cây )",
        "price": 180000,
    })
    assert frozen.category_code == "frozen_produce"
    assert frozen.is_packaged is True

    jicama = ad.to_ingest_item({
        "category": "trai-cay-noi-dia",
        "path": "/products/cu-san",
        "name": "Củ sắn",
        "price": 25000,
    })
    assert jicama.category_code == "fresh_vegetable"
