from __future__ import annotations

from datetime import UTC, datetime
import json

import httpx

from fnb_supplier_api.adapters.nongsandungha_adapter import NongSanDungHaAdapter, is_nongsandungha_non_fnb
from fnb_supplier_api.connectors.nongsandungha_client import NongSanDungHaClient
from fnb_supplier_api.scripts.refresh_nongsandungha import main as refresh_main


def test_nongsandungha_adapter_rules() -> None:
    adapter = NongSanDungHaAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))

    tea = adapter.to_raw_payload({"id": 119769, "parent": 48703, "name": "Trà Sâm Dứa Dũng Hà", "variation": "Giao hàng từ: Hồ Chí Minh, Trọng lượng: Túi 1kg", "prices": {"price": "190000", "currency_minor_unit": 0}, "_parent_categories": [{"name": "Trà các loại"}]})
    assert tea["category_code"] == "coffee_tea" and tea["brand"] == "Nông Sản Dũng Hà" and tea["unit"] == "pack" and tea["net_content_value"] == "1" and tea["net_content_unit"] == "kg"

    veg = adapter.to_raw_payload({"id": 120001, "parent": 500, "name": "Măng Tây Xanh Loại 1", "variation": "Giao hàng từ: Hồ Chí Minh, Trọng lượng: Bó 500g", "prices": {"price": "55000", "currency_minor_unit": 0}, "_parent_categories": [{"name": "Rau củ sạch"}]})
    assert veg["category_code"] == "fresh_vegetable" and veg["brand"] is None and veg["unit"] == "bunch" and veg["net_content_value"] == "500" and veg["source"]["raw_price"] == 55000

    assert is_nongsandungha_non_fnb("Hạt giống cải ngọt", "Hạt giống rau sạch") is True
    assert is_nongsandungha_non_fnb("Cây xạ đen khô", "Thuốc nam") is True
    assert is_nongsandungha_non_fnb("Nụ Hương Thảo Dũng Hà - 100g", "Tinh dầu tự nhiên") is True
    assert is_nongsandungha_non_fnb("Hydrosol Lá Trầu Không Dũng Hà - 100ml", "Tinh dầu tự nhiên") is True
    assert is_nongsandungha_non_fnb("Diệp Hạ Châu Khô", "Đồ khô") is True

    # Bí ngòi must be fresh_vegetable (NOT fresh_herb via substring "ngò")
    zucchini = adapter.to_raw_payload({"id": 120002, "parent": 501, "name": "Bí Ngòi Xanh – Bí Ngòi Vàng", "variation": "Giao hàng từ: Hồ Chí Minh, Trọng lượng: 500g", "prices": {"price": "25000", "currency_minor_unit": 0}, "_parent_categories": [{"name": "Rau củ sạch"}]})
    assert zucchini["category_code"] == "fresh_vegetable"

    # Combo rau tươi nấu lẩu nấm stays fresh_vegetable
    combo = adapter.to_raw_payload({"id": 120003, "parent": 502, "name": "Combo Rau Tươi Nấu Lẩu Nấm Khay 400gr", "variation": "Giao hàng từ: Hồ Chí Minh", "prices": {"price": "45000", "currency_minor_unit": 0}, "_parent_categories": [{"name": "Rau củ sạch"}]})
    assert combo["category_code"] == "fresh_vegetable"

    # Pickled / canned / variation-level pickled
    pickled = adapter.to_raw_payload({"id": 120004, "parent": 503, "name": "Rau Cải Bẹ Xanh Đà Lạt Dũng Hà", "variation": "Giao hàng từ: Hồ Chí Minh, Trọng lượng: 1 kg cải bẹ muối dưa", "prices": {"price": "30000", "currency_minor_unit": 0}, "_parent_categories": [{"name": "Rau củ sạch"}]})
    assert pickled["category_code"] == "pickled_preserved" and pickled["is_packaged"] is True
    canned = adapter.to_raw_payload({"id": 120005, "parent": 504, "name": "Thịt Gà Đóng Hộp Nguyên Vị", "variation": "Giao hàng từ: Hồ Chí Minh, Trọng lượng: 340gr", "prices": {"price": "45000", "currency_minor_unit": 0}, "_parent_categories": [{"name": "Thịt gà"}]})
    assert canned["category_code"] == "pickled_preserved"

    # Fresh egg & fresh produce in Đặc sản vùng miền stay unbranded
    egg = adapter.to_raw_payload({"id": 120006, "parent": 505, "name": "Trứng Gà Ta Dũng Hà", "variation": "Giao hàng từ: Hồ Chí Minh, Trọng lượng: 10 quả", "prices": {"price": "40000", "currency_minor_unit": 0}, "_parent_categories": [{"name": "Thịt gà"}]})
    assert egg["category_code"] == "fresh_egg" and egg["brand"] is None
    lalom = adapter.to_raw_payload({"id": 120007, "parent": 506, "name": "Lá Lồm Tươi Dũng Hà", "variation": "Giao hàng từ: Hồ Chí Minh, Trọng lượng: 500g", "prices": {"price": "50000", "currency_minor_unit": 0}, "_parent_categories": [{"name": "Đặc sản vùng miền"}]})
    assert lalom["category_code"] == "fresh_vegetable" and lalom["brand"] is None

    # Dual origin "Thịt Bò Bắp Mỹ – Úc" must stay None; range weight with spaces must stay None; promo gift ignored
    beef = adapter.to_raw_payload({"id": 120008, "parent": 507, "name": "Thịt Bò Bắp Mỹ – Úc", "variation": "Giao hàng từ: Hồ Chí Minh, Phân loại: 500g", "prices": {"price": "150000", "currency_minor_unit": 0}, "_parent_categories": [{"name": "Thịt bò"}]})
    assert beef["origin_country"] is None
    rng = adapter.to_raw_payload({"id": 120009, "parent": 508, "name": "Dưa Lưới", "variation": "Giao hàng từ: Hồ Chí Minh, Trọng lượng: 400 – 700g/trái", "prices": {"price": "60000", "currency_minor_unit": 0}, "_parent_categories": [{"name": "Hoa quả"}]})
    assert rng["net_content_value"] is None and rng["net_content_unit"] is None
    gift = adapter.to_raw_payload({"id": 120010, "parent": 509, "name": "Hạt mắc ca", "variation": "Giao hàng từ: Hồ Chí Minh, Tặng 50g hạnh nhân khi mua từ 1kg mắc ca vỡ trở lên", "prices": {"price": "200000", "currency_minor_unit": 0}, "_parent_categories": [{"name": "Hạt dinh dưỡng"}]})
    assert gift["net_content_value"] is None
    mp = adapter.to_raw_payload({"id": 120011, "parent": 510, "name": "Rong Biển Ăn Liền Olive Hàn Quốc", "variation": "Giao hàng từ: Hồ Chí Minh, Trọng lượng: 5g x 9 gói", "prices": {"price": "65000", "currency_minor_unit": 0}, "_parent_categories": [{"name": "Đồ khô"}]})
    assert mp["net_content_value"] == "45" and mp["net_content_unit"] == "g"
    # R3 regressions: bồ kết discard, B1 – 1kg grade label, An Việt/CP brand, tim lợn/lườn gà fresh_meat, lá giang unit=pack
    assert is_nongsandungha_non_fnb("Quả Bồ Kết Khô - 1kg", "Đồ khô") is True
    grade = adapter.to_raw_payload({"id": 96411, "parent": 511, "name": "Chân Gà Tươi", "variation": "Giao hàng từ: Hồ Chí Minh, Chân gà loại B1 – 1kg", "prices": {"price": "95000", "currency_minor_unit": 0}, "_parent_categories": [{"name": "Thịt gà"}]})
    assert grade["net_content_value"] == "1" and grade["net_content_unit"] == "kg"
    mg = adapter.to_raw_payload({"id": 47222, "parent": 512, "name": "Móng giò lợn Dũng Hà", "variation": "Giao hàng từ: Hồ Chí Minh, móng giò An Việt kg", "prices": {"price": "85000", "currency_minor_unit": 0}, "_parent_categories": [{"name": "Thịt lợn"}]})
    assert mg["category_code"] == "frozen_meat" and mg["brand"] == "An Việt"
    tim = adapter.to_raw_payload({"id": 112197, "parent": 513, "name": "Tim Lợn (Heo) Dũng Hà", "variation": "Giao hàng từ: Hồ Chí Minh, 1 kg", "prices": {"price": "150000", "currency_minor_unit": 0}, "_parent_categories": [{"name": "Thực phẩm đông lạnh"}]})
    assert tim["category_code"] == "fresh_meat" and tim["brand"] is None
    lg = adapter.to_raw_payload({"id": 46369, "parent": 514, "name": "Lá Giang", "variation": "Giao hàng từ: Hồ Chí Minh, 500g", "prices": {"price": "30000", "currency_minor_unit": 0}, "_parent_categories": [{"name": "Rau củ sạch"}]})
    assert lg["unit"] == "pack" and lg["net_content_value"] == "500"
    basa = adapter.to_raw_payload({"id": 46953, "parent": 515, "name": "Cá Basa", "variation": "Giao hàng từ: Hồ Chí Minh, cá basa nauy – khay 500g", "prices": {"price": "75000", "currency_minor_unit": 0}, "_parent_categories": [{"name": "Cá biển"}]})
    assert basa["origin_country"] == "NO" and basa["category_code"] == "fresh_seafood"
    che = adapter.to_raw_payload({"id": 49204, "parent": 516, "name": "Chè xanh ướp hoa nhài", "variation": "Giao hàng từ: Hồ Chí Minh, Chè xanh Tân cương 200gr", "prices": {"price": "90000", "currency_minor_unit": 0}, "_parent_categories": [{"name": "Trà các loại"}]})
    assert che["origin_country"] is None


def test_nongsandungha_client_filters_hcm() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.params.get("type") == "variation":
            return httpx.Response(200, headers={"X-WP-Total": "2", "X-WP-TotalPages": "1"}, content=json.dumps([
                {"id": 1, "parent": 10, "variation": "Giao hàng từ: Hà Nội, Trọng lượng: 1kg"},
                {"id": 2, "parent": 10, "variation": "Giao hàng từ: Hồ Chí Minh, Trọng lượng: 1kg"},
            ]))
        return httpx.Response(200, headers={"X-WP-Total": "1", "X-WP-TotalPages": "1"}, content=json.dumps([{"id": 10, "categories": [{"name": "Rau củ sạch"}]}]))

    with NongSanDungHaClient(transport=httpx.MockTransport(handler), delay_sec=0.0, per_page=100) as client:
        total, items = client.fetch_region_products("HCM")
    assert total == 1 and len(items) == 1 and items[0]["id"] == 2


def test_nongsandungha_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
