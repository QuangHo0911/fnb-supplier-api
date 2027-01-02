from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.hungthinhfood_adapter import HungThinhFoodAdapter
from fnb_supplier_api.connectors.hungthinhfood_client import parse_bang_gia_html
from fnb_supplier_api.scripts.refresh_hungthinhfood import main as refresh_main


def test_hungthinhfood_parser_and_adapter() -> None:
    sample = """
    <table>
      <tr><th>Mặt hàng</th><th>Đơn vị</th><th>Đơn giá</th><th>Giá lẻ</th></tr>
      <tr><th colspan="4">Rau ăn lá &amp; bông</th></tr>
      <tr><th scope="row"><a href="/bang-gia/bap-cai-trang-2">Bắp cải trắng</a></th><td>kg</td><td>15.000</td><td>–</td></tr>
      <tr><th colspan="4">Trứng</th></tr>
      <tr><th scope="row"><a href="/bang-gia/trung-bach-thao">Trứng bách thảo</a></th><td>trái</td><td>5.800</td><td>–</td></tr>
    </table>
    """
    rows = parse_bang_gia_html(sample)
    assert len(rows) == 2
    adapter = HungThinhFoodAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    cab = adapter.to_raw_payload(rows[0])
    assert cab["category_code"] == "fresh_vegetable" and cab["unit"] == "kg" and cab["source"]["raw_price"] == 15000
    egg = adapter.to_raw_payload(rows[1])
    assert egg["category_code"] == "pickled_preserved" and egg["unit"] == "pcs" and egg["source"]["raw_price"] == 5800


def test_hungthinhfood_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
