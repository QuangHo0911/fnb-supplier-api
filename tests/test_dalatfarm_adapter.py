from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.dalatfarm_adapter import DalatFarmAdapter
from fnb_supplier_api.scripts.refresh_dalatfarm import main as refresh_main


def test_dalatfarm_adapter() -> None:
    adapter = DalatFarmAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    veg = adapter.to_raw_payload({"category": "rau-cu-qua-tuoi", "name": "KHOAI LANG ĐÀ LẠT", "url": "https://dalatfarm.net/san-pham/khoai-lang-da-lat/", "price": 62000})
    assert veg["category_code"] == "fresh_vegetable" and veg["origin_country"] == "VN" and veg["source"]["raw_price"] == 62000
    dried = adapter.to_raw_payload({"category": "rau-cu-qua-say", "name": "BỘT CẢI XOĂN SẤY LẠNH", "url": "https://dalatfarm.net/san-pham/bot-cai-xoan/", "price": 275000})
    assert dried["category_code"] == "flour_starch" and dried["is_packaged"] is True


def test_dalatfarm_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
