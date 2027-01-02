from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.greenspacepht_adapter import GreenSpaceAdapter


def test_greenspacepht_vat_and_origin() -> None:
    ad = GreenSpaceAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    item = ad.to_ingest_item({
        "slug": "kiwi-vang-italia-1054",
        "name": "KIWI VÀNG ITALIA",
        "price": 149000,
        "origin": "ITALIA",
        "url": "http://greenspacepht.com/san-pham/kiwi-vang-italia-1054.html",
    })
    assert item.category_code == "fresh_fruit"
    assert item.origin_country == "IT"
    assert item.source.price_includes_vat is True
    assert item.vat_rate == 5


def test_greenspacepht_r3_edge_cases() -> None:
    ad = GreenSpaceAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    nho_do_keo = ad.to_ingest_item({
        "slug": "nho-do-keo-my-777",
        "name": "NHO ĐỎ KẸO MỸ",
        "price": 189000,
        "origin": "MỸ",
    })
    assert nho_do_keo.category_code == "fresh_fruit"
    assert nho_do_keo.is_packaged is False

    mo_tnk = ad.to_ingest_item({
        "slug": "mo-tho-nhy-ky-995",
        "name": "MƠ THỔ NHỸ KỲ",
        "price": 179000,
        "origin": "THỔ NHỸ KỲ",
    })
    assert mo_tnk.category_code == "dried_legume_nut"
    assert mo_tnk.is_packaged is True
    assert mo_tnk.origin_country == "TR"

    combo_gss1 = ad.to_ingest_item({
        "slug": "combo-gss1-604",
        "name": "COMBO GSS1",
        "price": 799000,
        "origin": "MỸ",
    })
    assert combo_gss1.category_code == "other_packaged"
    assert combo_gss1.is_packaged is True

    sunview = ad.to_ingest_item({
        "slug": "nho-kho-my-raisins-772",
        "name": "NHO KHÔ MỸ RAISINS",
        "price": 99000,
        "origin": "MỸ",
    })
    assert sunview.brand == "Sunview Raisins"
    assert sunview.net_content_value == 425
    assert sunview.net_content_unit == "g"
