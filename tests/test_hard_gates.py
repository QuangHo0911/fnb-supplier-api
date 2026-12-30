from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from fnb_supplier_api.enums import BrandPolicy, BrandStatus, ReviewStatus, SourceType, VatStatus
from fnb_supplier_api.hard_gates import evaluate_brand_gate, evaluate_contact_gate, evaluate_source_gate

NOW = datetime(2026, 12, 30, 0, 30, tzinfo=UTC)


def _ids(violations) -> set[str]:
    return {v.gate_id for v in violations}


def _reasons(violations) -> set[str]:
    return {v.reason_code for v in violations}


def test_required_category_rejects_unbranded_and_blocklist_bypasses() -> None:
    for bad_brand in (
        "",
        "N/A",
        "(N/A)",
        "N-A",
        "N / A",
        "no_brand",
        "no brand",
        "Không có",
        "k\u200bhông có",
        "\u200b\u200b",
        "\u3164\u3164",
        "\uff2e/\uff21",       # fullwidth NFKC
        "N/\u0410",            # Cyrillic А homoglyph
        "chưa cập nhật",
        "không nhãn hiệu",
        "no-name",
        "nhà làm",
        "oem",
        "house brand",
        "hàng chợ",
        "()",
        "a)",
        "-",
    ):
        _, _, v = evaluate_brand_gate(
            category_code="cooking_oil",
            category_policy=BrandPolicy.REQUIRED,
            category_review_status=ReviewStatus.APPROVED,
            is_packaged=True,
            brand_status=BrandStatus.BRANDED,
            brand=bad_brand,
        )
        assert v, f"Expected violation for {bad_brand!r}"
        assert _ids(v) & {"HG-BRAND-03", "HG-BRAND-04"}

    _, _, v_unbranded = evaluate_brand_gate(
        category_code="salt",
        category_policy=BrandPolicy.REQUIRED,
        category_review_status=ReviewStatus.APPROVED,
        is_packaged=True,
        brand_status=BrandStatus.UNBRANDED,
        brand=None,
    )
    assert "HG-BRAND-02" in _ids(v_unbranded)
    assert "BRAND_REQUIRED" in _reasons(v_unbranded)


def test_hg_brand_05_cleans_display_brand_and_non_latin_slug() -> None:
    cleaned, slug, v = evaluate_brand_gate(
        category_code="frozen_meat",
        category_policy=BrandPolicy.REQUIRED,
        category_review_status=ReviewStatus.APPROVED,
        is_packaged=True,
        brand_status=BrandStatus.BRANDED,
        brand="CP.",
    )
    assert v == []
    assert cleaned == "CP"
    assert slug == "cp"

    cleaned_jp, slug_jp, v_jp = evaluate_brand_gate(
        category_code="sauce_condiment",
        category_policy=BrandPolicy.REQUIRED,
        category_review_status=ReviewStatus.APPROVED,
        is_packaged=True,
        brand_status=BrandStatus.BRANDED,
        brand="味の素",
    )
    assert v_jp == []
    assert cleaned_jp == "味の素"
    assert slug_jp is not None and slug_jp.startswith("brand-")

    # Balanced closing paren inside brand name must be preserved!
    cleaned_paren, _, v_paren = evaluate_brand_gate(
        category_code="other_packaged",
        category_policy=BrandPolicy.REQUIRED,
        category_review_status=ReviewStatus.APPROVED,
        is_packaged=True,
        brand_status=BrandStatus.BRANDED,
        brand="Cá Ngựa (Morskoi Konek Vodka Osobaya)",
    )
    assert v_paren == []
    assert cleaned_paren == "Cá Ngựa (Morskoi Konek Vodka Osobaya)"


def test_hg_contact_01_rejects_mst_and_invalid_phone() -> None:
    assert evaluate_contact_gate(phone=None) == []
    assert evaluate_contact_gate(phone="0901 234 567", secondary_phones=["1900 1234", "028 3812 3456"]) == []

    for mst in ("0106805607", "0402261227", "0106805607-001", "MST: 0314247199"):
        v = evaluate_contact_gate(phone=mst)
        assert _ids(v) == {"HG-CONTACT-01"}
        assert _reasons(v) == {"TAX_CODE_NOT_PHONE"}

    v_bad = evaluate_contact_gate(phone="0901234567", secondary_phones=["abc-invalid"])
    assert _ids(v_bad) == {"HG-CONTACT-01"}
    assert _reasons(v_bad) == {"INVALID_CONTACT_PHONE"}


def test_optional_and_conditional_policies() -> None:
    # Approved R-01: OPTIONAL + is_packaged=None stays OPTIONAL
    for pack in (False, None):
        _, _, v = evaluate_brand_gate(
            category_code="fresh_vegetable",
            category_policy=BrandPolicy.OPTIONAL,
            category_review_status=ReviewStatus.APPROVED,
            is_packaged=pack,
            brand_status=BrandStatus.UNBRANDED,
            brand=None,
        )
        assert v == []

    _, _, v_opt_pack = evaluate_brand_gate(
        category_code="fresh_vegetable",
        category_policy=BrandPolicy.OPTIONAL,
        category_review_status=ReviewStatus.APPROVED,
        is_packaged=True,
        brand_status=BrandStatus.UNBRANDED,
        brand=None,
    )
    assert "HG-BRAND-02" in _ids(v_opt_pack)

    # CONDITIONAL: None fails closed to REQUIRED
    _, _, v_cond = evaluate_brand_gate(
        category_code="rice_grain",
        category_policy=BrandPolicy.CONDITIONAL,
        category_review_status=ReviewStatus.APPROVED,
        is_packaged=None,
        brand_status=BrandStatus.UNBRANDED,
        brand=None,
    )
    assert "HG-BRAND-02" in _ids(v_cond)


def test_source_gate_rules_including_hg_src_05() -> None:
    res_ok = evaluate_source_gate(
        source_type=SourceType.PUBLIC_WEB_API,
        source_sku="OIL-1",
        url="https://example-supplier.vn/p/oil-1/?utm_campaign=test",
        api_endpoint="https://example-supplier.vn/api/v1/oil-1",
        unit_price=Decimal("55000"),
        vat_status=VatStatus.TAXABLE,
        vat_rate=8,
        source_price_includes_vat=True,
        source_raw_price=Decimal("59400"),
        fetched_at=NOW,
        http_status=200,
    )
    assert res_ok.violations == []
    assert res_ok.normalized_url == "https://example-supplier.vn/p/oil-1"
    assert res_ok.fetched_at_utc == NOW

    # HG-SRC-04: optional good-to-have VAT — missing price_includes_vat / vat_status when unit_price=None is ALLOWED!
    res_unknown_vat = evaluate_source_gate(
        source_type=SourceType.PUBLIC_WEB_API,
        source_sku="OIL-2B",
        url="https://example-supplier.vn/p/oil-2b",
        api_endpoint=None,
        unit_price=None,
        vat_status=None,
        vat_rate=None,
        source_price_includes_vat=None,
        source_raw_price=Decimal("59400"),
        fetched_at=NOW,
        http_status=200,
    )
    assert res_unknown_vat.violations == []

    # HG-SRC-04: when caller explicitly supplies unit_price alongside VAT-inclusive raw_price, audit checks remain active.
    res_no_raw = evaluate_source_gate(
        source_type=SourceType.PUBLIC_WEB_API,
        source_sku="OIL-2",
        url="https://example-supplier.vn/p/oil-2",
        api_endpoint=None,
        unit_price=Decimal("55000"),
        vat_status=VatStatus.TAXABLE,
        vat_rate=8,
        source_price_includes_vat=True,
        source_raw_price=None,
        fetched_at=NOW,
        http_status=200,
    )
    assert "MISSING_SOURCE_RAW_PRICE" in _reasons(res_no_raw.violations)

    res_no_vat_rate = evaluate_source_gate(
        source_type=SourceType.PUBLIC_WEB_API,
        source_sku="OIL-2C",
        url="https://example-supplier.vn/p/oil-2c",
        api_endpoint=None,
        unit_price=Decimal("55000"),
        vat_status=None,
        vat_rate=None,
        source_price_includes_vat=True,
        source_raw_price=Decimal("59400"),
        fetched_at=NOW,
        http_status=200,
    )
    assert "VAT_RECONCILIATION_IMPOSSIBLE" in _reasons(res_no_vat_rate.violations)

    res_mismatch = evaluate_source_gate(
        source_type=SourceType.PUBLIC_WEB_API,
        source_sku="OIL-2D",
        url="https://example-supplier.vn/p/oil-2d",
        api_endpoint=None,
        unit_price=Decimal("50000"),
        vat_status=VatStatus.TAXABLE,
        vat_rate=8,
        source_price_includes_vat=True,
        source_raw_price=Decimal("59400"),
        fetched_at=NOW,
        http_status=200,
    )
    assert "SOURCE_PRICE_MISMATCH" in _reasons(res_mismatch.violations)

    # HG-SRC-05: reject naive fetched_at & HTTP >= 400 error responses
    res_bad_src = evaluate_source_gate(
        source_type=SourceType.PUBLIC_WEB_API,
        source_sku="OIL-3",
        url="https://example-supplier.vn/p/oil-3",
        api_endpoint=None,
        unit_price=None,
        vat_status=None,
        vat_rate=None,
        source_price_includes_vat=None,
        source_raw_price=None,
        fetched_at=datetime(2026, 12, 30, 8, 0),  # naive!
        http_status=404,
    )
    assert "HG-SRC-05" in _ids(res_bad_src.violations)
    assert {"NAIVE_FETCHED_AT", "SOURCE_HTTP_ERROR"}.issubset(_reasons(res_bad_src.violations))


@pytest.mark.parametrize("brand_status,brand", [(BrandStatus.UNBRANDED, "Simply"), (BrandStatus.BRANDED, None)])
def test_brand_status_consistency(brand_status: BrandStatus, brand: str | None) -> None:
    _, _, v = evaluate_brand_gate(
        category_code="fresh_vegetable",
        category_policy=BrandPolicy.OPTIONAL,
        category_review_status=ReviewStatus.APPROVED,
        is_packaged=False,
        brand_status=brand_status,
        brand=brand,
    )
    assert "HG-BRAND-04" in _ids(v)


@pytest.mark.parametrize(
    "raw_brand,expected_brand,expected_slug",
    [
        ("Bouchard Père et Fils", "Bouchard Père & Fils", "bouchard-pere-fils"),
        ("Bouchard Père & Fils", "Bouchard Père & Fils", "bouchard-pere-fils"),
        ("Château Camensac", "Château De Camensac", "chateau-de-camensac"),
        ("Château De Camensac", "Château De Camensac", "chateau-de-camensac"),
        ("Champagne Charles Heidsieck", "Charles Heidsieck", "charles-heidsieck"),
        ("Charles Heidsieck", "Charles Heidsieck", "charles-heidsieck"),
        ("Champagne Dom Perignon", "Dom Perignon", "dom-perignon"),
        ("Dom Pérignon", "Dom Perignon", "dom-perignon"),
    ],
)
def test_wave3_canonical_brand_aliases(raw_brand: str, expected_brand: str, expected_slug: str) -> None:
    cleaned, slug, v = evaluate_brand_gate(
        category_code="alcohol_spirits",
        category_policy=BrandPolicy.REQUIRED,
        category_review_status=ReviewStatus.APPROVED,
        is_packaged=True,
        brand_status=BrandStatus.BRANDED,
        brand=raw_brand,
    )
    assert v == []
    assert cleaned == expected_brand
    assert slug == expected_slug
