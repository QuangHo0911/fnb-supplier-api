from __future__ import annotations

from datetime import UTC, datetime

from fnb_supplier_api.adapters.phanphoithucpham_adapter import PhanPhoiThucPhamAdapter
from fnb_supplier_api.connectors.phanphoithucpham_client import parse_category_cards
from fnb_supplier_api.scripts.refresh_phanphoithucpham import main as refresh_main


def test_phanphoithucpham_parser_and_adapter() -> None:
    sample = """
    <div class="pcard__body">
      <h3 class="pcard__name"><a href="https://phanphoithucpham.com.vn/khoai-mo-huu-co-500g.html">Khoai Mỡ Hữu Cơ - 500g</a></h3>
      <div class="pcard__price"><b>42.000₫</b> <del>47.000₫</del></div>
      <div class="pcard__actions"><a>Đặt hàng</a></div>
    </div></div>
    """
    cards = parse_category_cards(sample, "rau-cu-qua")
    assert len(cards) == 1
    adapter = PhanPhoiThucPhamAdapter(fetched_at=datetime(2027, 1, 2, tzinfo=UTC))
    p = adapter.to_raw_payload(cards[0])
    assert p["category_code"] == "fresh_vegetable" and p["source"]["raw_price"] == 42000 and p["net_content_value"] == "500"


def test_phanphoithucpham_cli_rejects_limit_zero() -> None:
    assert refresh_main(["--limit", "0"]) == 2
