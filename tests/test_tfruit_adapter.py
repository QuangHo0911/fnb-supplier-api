from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.tfruit_adapter import TfruitAdapter, is_tfruit_non_fnb
from fnb_supplier_api.connectors.tfruit_client import TfruitClient
from fnb_supplier_api.scripts.refresh_tfruit import main as refresh_main


def test_tfruit_adapter_rules() -> None:
    adapter = TfruitAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))

    # Multi-origin variable durian
    exp = adapter.expand_product({
        "id": 8723,
        "name": "Sầu riêng Musang King SRM",
        "categories": [{"name": "Trái cây nhập khẩu"}],
        "_resolved_variations": [
            {"id": 13168, "prices": {"price": "400000", "currency_minor_unit": 0}, "attributes": [{"name": "Xuất xứ", "value": "viet-nam"}]},
            {"id": 13167, "prices": {"price": "800000", "currency_minor_unit": 0}, "attributes": [{"name": "Xuất xứ", "value": "malaysia"}]},
        ],
    })
    assert exp[0]["origin_country"] == "VN" and exp[1]["origin_country"] == "MY"

    # Dried nuts brand casing aligned to master.db
    mr = adapter.to_raw_payload({"id": 1709, "name": "Hạt dẻ cười Mourad&#8217;s", "categories": [{"name": "Sản phẩm khô"}], "prices": {"price": "199000", "currency_minor_unit": 0}})
    assert mr["brand"] == "Mourad's" and mr["category_code"] == "dried_legume_nut" and mr["is_packaged"] is True
    kk = adapter.to_raw_payload({"id": 1933, "name": "Hạt dẻ cười Kirkland", "categories": [{"name": "Sản phẩm khô"}], "prices": {"price": "190000", "currency_minor_unit": 0}})
    assert kk["brand"] == "Kirkland Signature"

    # Multi-pack liquid ginseng & bird's nest
    pg = adapter.to_raw_payload({"id": 12950, "name": "Nước hồng sâm cao cấp Pocheon Hàn Quốc 100% hộp 30 gói x 80ml", "categories": [{"name": "Nhân sâm Hàn Quốc"}], "prices": {"price": "1150000", "currency_minor_unit": 0}})
    assert pg["brand"] == "Pocheon" and pg["category_code"] == "beverage_rtd" and pg["net_content_value"] == "2400" and pg["net_content_unit"] == "ml" and pg["origin_country"] == "KR"
    yn = adapter.to_raw_payload({"id": 13442, "name": "Lốc yến chưng đường phèn 10 lọ 70ml", "categories": [{"name": "Yến chưng"}], "prices": {"price": "300000", "currency_minor_unit": 0}})
    assert yn["category_code"] == "other_packaged" and yn["net_content_value"] == "700" and yn["net_content_unit"] == "ml"

    # Voucher discard
    assert is_tfruit_non_fnb("Voucher 500.000 đồng", ["voucher"]) is True
    assert is_tfruit_non_fnb("Táo Envy Mỹ", ["Trái cây nhập khẩu"]) is False

    # R2: legal entity + HCM address + secondary phones, desc origins/brands, carton multipliers, Da Lat strawberry override
    assert mr["supplier"]["address"] == "330/2 Phan Văn Trị, Phường 11, Quận Bình Thạnh, TP. Hồ Chí Minh"
    assert mr["supplier"]["secondary_phones"] == ["+84976148740", "+84936299048"]

    sw = adapter.to_raw_payload({
        "id": 14653,
        "name": "Chà là khô nguyên cành Sanwan thùng 12 hộp, 500gr/ hộp giá sỉ",
        "categories": [{"name": "Trái cây sỉ"}],
        "short_description": "Chà là khô Sanwan nhập khẩu từ Tunisia.",
        "prices": {"price": "1500000", "currency_minor_unit": 0},
    })
    assert sw["category_code"] == "other_packaged" and sw["brand"] == "Sanwan" and sw["origin_country"] == "TN" and sw["unit"] == "carton" and sw["net_content_value"] == "6" and sw["net_content_unit"] == "kg"

    hk = adapter.to_raw_payload({"id": 14649, "name": "Nấm linh chi nâu Hotko 125gram, thùng 30 gói giá sỉ", "categories": [{"name": "Trái cây sỉ"}], "prices": {"price": "500000", "currency_minor_unit": 0}})
    assert hk["category_code"] == "fresh_mushroom" and hk["unit"] == "carton" and hk["net_content_value"] == "3750" and hk["net_content_unit"] == "g"

    st = adapter.to_raw_payload({"id": 1285, "name": "Dâu tây Hàn Quốc", "categories": [{"name": "Trái cây nội địa"}], "short_description": "Xuất xứ: Đà Lạt", "prices": {"price": "350000", "currency_minor_unit": 0}})
    assert st["origin_country"] == "VN"

    td = adapter.to_raw_payload({"id": 4583, "name": "Táo đỏ sấy khô Hàn Quốc TDHQ", "categories": [{"name": "Sản phẩm khô"}], "description": "Thương hiệu : Samsung", "prices": {"price": "220000", "currency_minor_unit": 0}})
    assert td["brand"] == "Samsung" and td["origin_country"] == "KR"

    yb = adapter.to_raw_payload({"id": 14657, "name": "Yến chưng đường phèn 50 hủ", "categories": [{"name": "Trái cây sỉ"}], "short_description": "Tổ yến chưng đường phèn, lọ 70ml.", "prices": {"price": "1500000", "currency_minor_unit": 0}})
    assert yb["category_code"] == "other_packaged" and yb["net_content_value"] == "3500" and yb["net_content_unit"] == "ml"

    rg = adapter.to_raw_payload({"id": 14717, "name": "Dưa lưới 9-10kg", "categories": [{"name": "Trái cây sỉ"}], "prices": {"price": "500000", "currency_minor_unit": 0}})
    assert rg["net_content_value"] is None

    # R3: gift category wine hamper (GTCT1) & competitor-comparison Ecofarm guard (TFR-1874)
    gt = adapter.to_raw_payload({"id": 4209, "name": "GTCT1", "categories": [{"name": "Giỏ quà trái cây"}], "description": "Bao gồm rượu Vang Ý Ruffino", "prices": {"price": "2500000", "currency_minor_unit": 0}})
    assert gt["category_code"] == "other_packaged" and gt["is_packaged"] is True
    hc = adapter.to_raw_payload({"id": 1874, "name": "Hạt chia co", "categories": [{"name": "Sản phẩm khô"}], "description": "Hạt chia Co có chức năng tương tự như hạt chia Ecofarm của Úc", "prices": {"price": "80000", "currency_minor_unit": 0}})
    assert hc["brand"] is None and hc["brand_status"] == "unbranded"


def test_tfruit_client_pagination() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        assert "Chrome/" in req.headers.get("User-Agent", "")
        return httpx.Response(200, headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"}, content=json.dumps([{"id": 1, "type": "simple"}]))

    with TfruitClient(transport=httpx.MockTransport(handler), delay_sec=0.0) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1


def test_tfruit_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
