from __future__ import annotations

from decimal import Decimal

import pytest

from fnb_supplier_api.enums import CityCode, NetContentUnit, UnitCode, VatStatus
from fnb_supplier_api.normalize import (
    NormalizationError,
    UrlValidationError,
    compute_price_per_base_unit,
    compute_source_key,
    compute_total_price,
    derive_unit_price_excl_vat,
    format_decimal,
    normalize_brand_slug,
    normalize_city_code,
    normalize_net_content_unit,
    normalize_raw_category_key,
    normalize_unit,
    normalize_vietnamese_search_text,
    normalize_vn_phone,
    redact_sensitive_payload,
    sanitize_and_validate_url,
    suggest_category_from_text,
)


def test_city_aliases_expanded() -> None:
    assert normalize_city_code("TP.HCM") == CityCode.HCM
    assert normalize_city_code("TP. HCM") == CityCode.HCM
    assert normalize_city_code("TP-HCM") == CityCode.HCM
    assert normalize_city_code("Saigon") == CityCode.HCM
    assert normalize_city_code("Ho Chi Minh City") == CityCode.HCM
    assert normalize_city_code("TP. Hà Nội") == CityCode.HAN
    assert normalize_city_code("Đà Nẵng,") == CityCode.DAD
    with pytest.raises(NormalizationError):
        normalize_city_code("Cần Thơ")


def test_vn_phone_normalization_expanded() -> None:
    assert normalize_vn_phone("0901 234 567") == "+84901234567"
    assert normalize_vn_phone("0084901234567") == "+84901234567"
    assert normalize_vn_phone("+84 (0) 28 3812 3456") == "+842838123456"
    assert normalize_vn_phone("028-3812-3456 ext 101") == "+842838123456"
    assert normalize_vn_phone("1900 1234") == "19001234"
    assert normalize_vn_phone("1800123456") == "1800123456"
    with pytest.raises(NormalizationError):
        normalize_vn_phone("01234")


def test_units_tone_safe_and_non_latin_brand_slug() -> None:
    # M-04: tone-aware VN units
    assert normalize_unit("cân") == UnitCode.KG
    assert normalize_unit("can") == UnitCode.CAN
    assert normalize_unit("hộp") == UnitCode.BOX
    assert normalize_unit("lon") == UnitCode.CAN
    assert normalize_unit("bó") == UnitCode.BUNCH
    assert normalize_unit("khay") == UnitCode.TRAY
    assert normalize_unit("vỉ") == UnitCode.TRAY
    assert normalize_unit("bịch") == UnitCode.BAG
    assert normalize_unit("lốc") == UnitCode.PACK
    assert normalize_unit("case") == UnitCode.CARTON
    with pytest.raises(NormalizationError):
        normalize_unit("lô")

    assert normalize_net_content_unit("milliliter") == NetContentUnit.ML
    assert normalize_net_content_unit("ký") == NetContentUnit.KG
    assert normalize_brand_slug("Đỉnh Vàng") == "dinh-vang"
    # HG-BRAND-05: non-Latin brands get deterministic non-empty slug
    slug_ajinomoto = normalize_brand_slug("味の素")
    slug_nissin = normalize_brand_slug("日清")
    assert slug_ajinomoto.startswith("brand-") and len(slug_ajinomoto) == 14
    assert slug_ajinomoto != slug_nissin


def test_raw_category_key_preserves_vietnamese_tones() -> None:
    # M-03: critical F&B pairs must NEVER collide!
    assert normalize_raw_category_key("Bơ") != normalize_raw_category_key("Bò")
    assert normalize_raw_category_key("Đậu") != normalize_raw_category_key("Dầu")
    assert normalize_raw_category_key("Mỡ") != normalize_raw_category_key("Mơ")
    assert normalize_raw_category_key("Cá") != normalize_raw_category_key("Cà")
    assert normalize_raw_category_key("RAU  ĂN  LÁ") == normalize_raw_category_key("Rau ăn lá")


def test_url_hygiene_canonicalization_and_secret_blocking() -> None:
    # M-10: canonical query order, default port, double slash, dot segments
    u1 = sanitize_and_validate_url("HTTPS://Example-Supplier.VN:443//a/../san-pham/dau-an-1l/?b=2&utm_source=fb&a=1")
    u2 = sanitize_and_validate_url("https://example-supplier.vn/san-pham/dau-an-1l?a=1&b=2")
    assert u1 == u2 == "https://example-supplier.vn/san-pham/dau-an-1l?a=1&b=2"
    assert sanitize_and_validate_url("https://example.vn") == sanitize_and_validate_url("https://example.vn/")

    # M-09: reject schemes, secret keys, double encoding, matrix params, fragment secrets, SSRF, bad hosts
    for bad_url in (
        "javascript:alert(1)",
        "file:///etc/passwd",
        "http://:8080/p",
        "http://.",
        "https://:@example.vn/p",
        "https://good.vn\\@evil.vn/p",
        "https://example.vn:99999/p",
        "https://example.vn/api?access_token=secret",
        "https://example.vn/api?x-api-key=secret",
        "https://example.vn/api?%20token=secret",
        "https://example.vn/api?%2574oken=secret",
        "https://example.vn/api?redirect=https://evil.vn?api_key=secret",
        "https://example.vn/p/1;jsessionid=ABC",
        "https://example.vn/p#access_token=SECRET",
        "http://localhost/admin",
        "http://127.0.0.1/secret",
        "http://169.254.169.254/latest/meta-data",
        "http://[::1]/x",
        "http://2130706433/x",
    ):
        with pytest.raises(UrlValidationError):
            sanitize_and_validate_url(bad_url)


def test_redact_sensitive_payload() -> None:
    raw = {
        "product_name": "Oil",
        "headers": {"Authorization": "Bearer SUPERSECRET"},
        "source": {
            "url": "https://ex.vn/p?api_key=SECRET",
            "api_endpoint": "https://ex.vn/api?token=SECRET2",
        },
    }
    redacted = redact_sensitive_payload(raw)
    assert "SECRET" not in str(redacted)
    assert redacted["headers"] == "[REDACTED]"
    assert redacted["source"]["url"] == "[REDACTED_URL]"


def test_source_key_and_exact_decimal_4dp_math() -> None:
    assert compute_source_key("SKU-1", "https://example.vn/p/1") == "sku:SKU-1"
    assert compute_source_key("ĐÀ-1", None) == compute_source_key("ĐA\u0300-1", None)
    long_key = compute_source_key("X" * 200, None)
    assert long_key is not None and len(long_key) <= 160
    assert compute_source_key(None, None) is None

    # Exact Decimal — NO integer rounding!
    assert compute_total_price(Decimal("10010"), VatStatus.TAXABLE, 5) == Decimal("10510.50")
    assert format_decimal(compute_total_price(Decimal("10010"), VatStatus.TAXABLE, 5)) == "10510.5"
    assert compute_total_price(Decimal("55000"), VatStatus.TAXABLE, 8) == Decimal("59400")
    assert compute_total_price(Decimal("22000"), VatStatus.EXEMPT, None) == Decimal("22000")
    assert compute_total_price(Decimal("22000"), None, None) is None

    # Non-terminating division capped at 4 decimal places
    assert derive_unit_price_excl_vat(Decimal("59400"), True, VatStatus.TAXABLE, 8) == Decimal("55000")
    assert derive_unit_price_excl_vat(Decimal("10000"), True, VatStatus.TAXABLE, 8) == Decimal("9259.2593")
    assert compute_price_per_base_unit(Decimal("10000"), "pack", Decimal("0.3"), NetContentUnit.KG) == (
        Decimal("33333.3333"),
        "kg",
    )
    # Unit fallback when net_content omitted
    assert compute_price_per_base_unit(Decimal("120000"), "kg", None, None) == (Decimal("120000.0000"), "kg")
    # Invalid vat_rate rejected cleanly
    with pytest.raises(NormalizationError):
        derive_unit_price_excl_vat(Decimal("10000"), True, VatStatus.TAXABLE, -100)


def test_keyword_suggestion_word_boundaries() -> None:
    assert suggest_category_from_text("Dầu cải tinh luyện") == ("cooking_oil", "REQUIRED")
    assert suggest_category_from_text("Dầu chiên công nghiệp") == ("cooking_oil", "REQUIRED")
    assert suggest_category_from_text("Muối rau củ") == ("salt", "REQUIRED")
    assert suggest_category_from_text("Hạt nêm vị thịt") == ("seasoning_powder", "REQUIRED")
    assert suggest_category_from_text("Sốt Teriyaki") == ("sauce_condiment", "REQUIRED")
    assert suggest_category_from_text("Soda lon") == ("beverage_rtd", "REQUIRED")
    assert suggest_category_from_text("Cua biển tươi") == ("fresh_seafood", "OPTIONAL")
    assert suggest_category_from_text("Thịt cừu tươi") == ("fresh_meat", "OPTIONAL")
    assert suggest_category_from_text("Hoa quả nhập khẩu") == ("fresh_fruit", "OPTIONAL")
    assert suggest_category_from_text("Rau củ đông lạnh") == ("frozen_produce", "REQUIRED")
    assert suggest_category_from_text("Rau ăn lá Đà Lạt") == ("fresh_vegetable", "OPTIONAL")
    assert suggest_category_from_text("Rau câu dẻo") == ("other_packaged", "REQUIRED")
    # Tone-aware regression: "3 Năm Tuổi" / "3-nam-tuoi" must NOT collide with "nấm tươi"!
    assert suggest_category_from_text("Whisky", "Whisky Craft 3 Năm Tuổi Thùng Gỗ Sồi") == (None, None)
    assert suggest_category_from_text("Whisky", "whisky-craft-3-nam-tuoi") == (None, None)
    assert suggest_category_from_text("Nấm tươi Đà Lạt") == ("fresh_mushroom", "OPTIONAL")
