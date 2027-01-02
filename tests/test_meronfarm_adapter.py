from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.meronfarm_adapter import MeronFarmAdapter
from fnb_supplier_api.scripts.refresh_meronfarm import main as refresh_main


def test_meronfarm_adapter() -> None:
    adapter = MeronFarmAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    fruit = adapter.to_raw_payload({"category": "trai-cay-tuoi", "name": "Dưa lưới Đài Loan", "url": "https://www.meronfarm.vn/trai-cay-tuoi/dua-luoi-dai-loan", "unit_raw": "trái 2 kg", "price": 130000})
    assert fruit["category_code"] == "fresh_fruit" and fruit["origin_country"] is None and fruit["net_content_value"] == "2"
    sate = adapter.to_raw_payload({"category": "gia-vi-khac", "name": "Sa tế ớt tỏi Spico - Hũ 130gr", "url": "https://www.meronfarm.vn/gia-vi-khac/sa-te", "unit_raw": "hũ 100 gr", "price": 64000})
    assert sate["brand"] == "Spico" and sate["net_content_value"] == "130" and sate["unit"] == "jar"


def test_meronfarm_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
