from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.kingfoodmart_adapter import KingFoodMartAdapter


def test_kingfoodmart_fresh_and_vat() -> None:
    ad = KingFoodMartAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "category": "trai-cay",
        "id": "100-200",
        "name": "Nho đỏ kẹo Nam Phi hộp 500g",
        "slug": "nho-do-keo-nam-phi-hop-500g",
        "originalPrice": 120000,
        "discountPrice": 99000,
    })
    assert item.category_code == "fresh_fruit"
    assert item.origin_country == "ZA"
    assert item.source.price_includes_vat is True
    assert item.source.raw_price == 99000
    assert item.unit == "box"
    assert float(item.net_content_value) == 500.0
    assert item.net_content_unit == "g"


def test_kingfoodmart_mixed_combo_and_false_origin() -> None:
    ad = KingFoodMartAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    combo = ad.to_ingest_item({
        "category": "rau-cu-qua",
        "id": "1-2",
        "name": "Combo Lườn cá hồi Nauy vỉ 300g + Đậu bắp VietGAP vỉ 300g",
        "slug": "combo-ca-hoi",
        "originalPrice": 150000,
        "discountPrice": 0,
    })
    assert combo.category_code == "other_packaged"
    assert combo.is_packaged is True
    assert combo.source.raw_price == 150000

    mushroom = ad.to_ingest_item({
        "category": "rau-cu-qua",
        "id": "3-4",
        "name": "Combo 1 gói nấm đùi gà baby và 2 gói nấm kim châm",
        "slug": "combo-nam",
        "originalPrice": 64300,
        "discountPrice": 39900,
    })
    assert mushroom.category_code == "fresh_mushroom"
    assert mushroom.is_packaged is False

    banana = ad.to_ingest_item({
        "category": "trai-cay",
        "id": "5-6",
        "name": "Chuối già giống Nam Mỹ",
        "slug": "chuoi-gia",
        "originalPrice": 25000,
        "discountPrice": None,
    })
    assert banana.origin_country is None
