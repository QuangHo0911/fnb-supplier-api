from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from fnb_supplier_api.config import Settings
from fnb_supplier_api.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    db_path = tmp_path / "test.db"
    settings = Settings(
        database_url=f"sqlite:///{db_path}",
        auto_create_schema=True,
        auto_seed_categories=True,
    )
    return TestClient(create_app(settings))


def _sample_supplier(
    city: str = "TP.HCM",
    name: str = "NCC Mẫu Sài Gòn",
    phone: str | None = "0901 234 567",
    address: str | None = "123 Đường Mẫu, Quận 1",
    role: str | None = None,
) -> dict:
    payload: dict = {"name": name, "city_code": city, "address": address, "phone": phone}
    if role is not None:
        payload["supplier_role"] = role
    return payload


def test_exact_decimal_distributor_and_strict_gates(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        assert len(client.get("/v1/categories").json()) == 45

        # Distributor role + nullable original supplier contact (zero fabrication!)
        dist = client.post(
            "/v1/suppliers",
            json=_sample_supplier(
                name="Kamereo Demo Distributor",
                phone="1900 1234",
                address="TP. HCM",
                role="distributor",
            ),
        ).json()
        assert dist["supplier_role"] == "distributor"
        assert dist["city_code"] == "HCM"

        orig_sup = client.post(
            "/v1/suppliers",
            json=_sample_supplier(name="Brand Farm X", phone=None, address=None, role="producer"),
        )
        assert orig_sup.status_code == 201
        sup = orig_sup.json()
        assert sup["phone"] is None
        assert sup["address"] is None

        # HG-CONTACT-01: reject MST / tax code mistakenly placed into supplier.phone
        bad_mst = client.post(
            "/v1/suppliers",
            json=_sample_supplier(name="Cloud Mart Bad", phone="0106805607"),
        )
        assert bad_mst.status_code == 422

        # Exact decimal math (NO integer rounding): 10010 * 1.05 = 10510.5
        resp = client.post(
            "/v1/offers",
            json={
                "supplier_id": sup["supplier_id"],
                "distributor_id": dist["supplier_id"],
                "category_code": "cooking_oil",
                "product_name": "Dầu đậu nành Simply 1L",
                "is_packaged": True,
                "brand_status": "branded",
                "brand": "Simply",
                "unit": "chai",
                "net_content_value": 1000,
                "net_content_unit": "ml",
                "vat_status": "taxable",
                "vat_rate": 5,
                "origin_country": "VN",
                "source": {
                    "platform": "site_a",
                    "source_type": "public_web_api",
                    "source_sku": "OIL-1001",
                    "url": "https://example-supplier.vn/dau-an-simply-1l?utm_source=zalo",
                    "price_includes_vat": False,
                    "raw_price": 10010,
                    "fetched_at": "2026-12-30T00:30:00Z",
                    "http_status": 200,
                },
            },
        )
        assert resp.status_code == 201, resp.text
        offer = resp.json()
        assert offer["unit_price"] == "10010"
        assert offer["total_price"] == "10510.5"
        assert offer["distributor_id"] == dist["supplier_id"]

        # M-01: Category with review_status=pending_review MUST fail closed even if brand_policy=OPTIONAL!
        client.post(
            "/v1/categories",
            json={
                "category_code": "unreviewed_fresh",
                "category_group": "test",
                "display_name_vi": "Chưa duyệt",
                "brand_policy": "OPTIONAL",
                "review_status": "pending_review",
            },
        )
        fail_pending = client.post(
            "/v1/offers",
            json={
                "supplier_id": sup["supplier_id"],
                "category_code": "unreviewed_fresh",
                "product_name": "Món chưa rõ",
                "is_packaged": False,
                "brand_status": "unbranded",
                "brand": None,
                "unit": "kg",
                "source": {
                    "platform": "site_a",
                    "source_type": "public_web_page",
                    "source_sku": "X-1",
                    "url": "https://example-supplier.vn/x-1",
                    "fetched_at": "2026-12-30T00:30:00Z",
                },
            },
        )
        assert fail_pending.status_code == 422

        # M-17: unit="kg" contradicting net_content="500 g" rejected with 422
        contradict = client.post(
            "/v1/offers",
            json={
                "supplier_id": sup["supplier_id"],
                "category_code": "fresh_vegetable",
                "product_name": "Cải thìa",
                "is_packaged": False,
                "brand_status": "unbranded",
                "brand": None,
                "unit": "kg",
                "net_content_value": 500,
                "net_content_unit": "g",
                "source": {
                    "platform": "site_a",
                    "source_type": "public_web_page",
                    "source_sku": "VEG-BAD",
                    "url": "https://example-supplier.vn/veg-bad",
                    "fetched_at": "2026-12-30T00:30:00Z",
                },
            },
        )
        assert contradict.status_code == 422

        # M-08: net_content_value=5e-324 rejected (no ZeroDivisionError 500!)
        tiny_bad = client.post(
            "/v1/offers",
            json={
                "supplier_id": sup["supplier_id"],
                "category_code": "cooking_oil",
                "product_name": "Oil",
                "brand_status": "branded",
                "brand": "Simply",
                "unit": "bottle",
                "net_content_value": 5e-324,
                "net_content_unit": "g",
                "source": {
                    "platform": "site_a",
                    "source_type": "public_web_page",
                    "source_sku": "TINY-1",
                    "url": "https://example-supplier.vn/tiny-1",
                    "fetched_at": "2026-12-30T00:30:00Z",
                },
            },
        )
        assert tiny_bad.status_code == 422


def test_supplier_conflict_409_and_external_refs_preserved(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        a = client.post(
            "/v1/suppliers",
            json={
                **_sample_supplier(name="Kho A", phone="0901111111"),
                "source_platform": "site_a",
                "source_supplier_id": "A1",
            },
        ).json()
        b = client.post(
            "/v1/suppliers",
            json={
                **_sample_supplier(name="Kho B", phone="0902222222"),
                "source_platform": "site_b",
                "source_supplier_id": "B2",
            },
        ).json()
        # M-05: PATCH colliding dedupe_key returns 409, NOT 500!
        collide = client.patch(
            f"/v1/suppliers/{b['supplier_id']}",
            json={"name": "Kho A", "phone": "0901111111"},
        )
        assert collide.status_code == 409

        # Same supplier ingested from site_b keeps site_a binding AND adds site_b to external_refs
        merged = client.post(
            "/v1/suppliers",
            json={
                **_sample_supplier(name="Kho A", phone="0901111111"),
                "source_platform": "site_b",
                "source_supplier_id": "B99",
            },
        )
        assert merged.status_code == 200
        assert merged.json()["source_platform"] == "site_a"
        assert merged.json()["source_supplier_id"] == "A1"
        assert merged.json()["external_refs"] == {"site_a": "A1", "site_b": "B99"}

        # Clearing website_url works
        assert client.patch(f"/v1/suppliers/{a['supplier_id']}", json={"website_url": "https://ex.vn"}).json()["website_url"] == "https://ex.vn/"
        assert client.patch(f"/v1/suppliers/{a['supplier_id']}", json={"website_url": None}).json()["website_url"] is None


def test_tone_safe_mapping_quarantine_redaction_dedupe_and_empty_reprocess(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        sup = _sample_supplier("Hà Nội", "NCC HN", "0912345678")
        # M-02 (secret redacted), M-03 ("Bơ" != "Bò"), M-20 (dedupe + discard + summary)
        batch = client.post(
            "/v1/ingest/offers",
            json={
                "items": [
                    {
                        "supplier": sup,
                        "product_name": "Thịt bò tươi",
                        "is_packaged": False,
                        "brand_status": "unbranded",
                        "brand": None,
                        "unit": "kg",
                        "source": {
                            "platform": "site_c",
                            "source_type": "public_web_api",
                            "source_sku": "BO-1",
                            "raw_category": "Bò",
                            "url": "https://ex-c.vn/bo-1",
                            "fetched_at": "2026-12-30T01:00:00Z",
                        },
                    },
                    {
                        "supplier": sup,
                        "product_name": "Bơ lạt Pháp",
                        "is_packaged": True,
                        "brand_status": "unbranded",
                        "brand": None,
                        "unit": "pack",
                        "source": {
                            "platform": "site_c",
                            "source_type": "public_web_api",
                            "source_sku": "BO-2",
                            "raw_category": "Bơ",
                            "url": "https://ex-c.vn/bo-2",
                            "fetched_at": "2026-12-30T01:00:00Z",
                        },
                    },
                    {
                        "supplier": sup,
                        "product_name": "Muối bí mật",
                        "is_packaged": True,
                        "brand_status": "unbranded",
                        "brand": None,
                        "unit": "pack",
                        "source": {
                            "platform": "site_c",
                            "source_type": "public_web_api",
                            "source_sku": "SEC-1",
                            "raw_category": "Gia vị",
                            "url": "https://ex-c.vn/sec?api_key=TOPSECRET",
                            "fetched_at": "2026-12-30T01:00:00Z",
                        },
                    },
                ]
            },
        ).json()
        assert batch["quarantined_count"] == 3

        # M-03: "Bò" and "Bơ" created TWO DISTINCT mappings!
        mappings = client.get("/v1/category-mappings", params={"source_platform": "site_c"}).json()
        raw_cats = {m["raw_category_path"] for m in mappings}
        assert {"Bò", "Bơ", "Gia vị"}.issubset(raw_cats)

        # Approve "Bò" -> fresh_meat (OPTIONAL); "Bơ" stays pending!
        bo_map = next(m for m in mappings if m["raw_category_path"] == "Bò")
        assert (
            client.patch(
                f"/v1/category-mappings/{bo_map['id']}",
                json={"category_code": "fresh_meat", "review_status": "approved"},
            ).status_code
            == 200
        )

        # M-02: secret redacted in quarantine raw_payload
        q_items = client.get("/v1/quarantine", params={"source_platform": "site_c"}).json()
        assert "TOPSECRET" not in str(q_items)

        # M-20: re-ingesting same failing item updates existing pending row (no duplicate!)
        client.post(
            "/v1/ingest/offers",
            json={
                "items": [
                    {
                        "supplier": sup,
                        "product_name": "Bơ lạt Pháp",
                        "is_packaged": True,
                        "brand_status": "unbranded",
                        "brand": None,
                        "unit": "pack",
                        "source": {
                            "platform": "site_c",
                            "source_type": "public_web_api",
                            "source_sku": "BO-2",
                            "raw_category": "Bơ",
                            "url": "https://ex-c.vn/bo-2",
                            "fetched_at": "2026-12-30T01:05:00Z",
                        },
                    }
                ]
            },
        )
        assert len(client.get("/v1/quarantine", params={"source_platform": "site_c"}).json()) == 3

        # M-11: empty quarantine_ids=[] processes ZERO items!
        empty_reproc = client.post("/v1/quarantine/reprocess", json={"quarantine_ids": []}).json()
        assert empty_reproc["processed_count"] == 0

        # Reprocess resolves "Bò" ONLY — "Bơ" stays blocked!
        reproc = client.post("/v1/quarantine/reprocess", json={}).json()
        assert reproc["resolved_count"] == 1
        assert reproc["still_blocked_count"] == 2

        # Discard one quarantine item via PATCH
        sec_q = next(q for q in client.get("/v1/quarantine").json() if q["source_key"] == "sku:SEC-1")
        assert client.patch(f"/v1/quarantine/{sec_q['id']}", json={"status": "discarded"}).status_code == 200
        assert len(client.get("/v1/quarantine").json()) == 1


def test_monotonicity_shrinkflation_and_sql_like_escaping(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        sup = _sample_supplier("HCM", "Kho Thực Phẩm A", "0909888777")

        def mk(price: int | None, net_ml: int, fetched_at: str, url: str = "https://a.ex.vn/o1") -> dict:
            item: dict = {
                "supplier": sup,
                "category_code": "cooking_oil",
                "product_name": "Dầu ăn 100%",
                "is_packaged": True,
                "brand_status": "branded",
                "brand": "Simply",
                "unit": "bottle",
                "net_content_value": net_ml,
                "net_content_unit": "ml",
                "vat_status": "taxable",
                "vat_rate": 8,
                "source": {
                    "platform": "site_a",
                    "source_type": "public_web_api",
                    "source_sku": "O-1",
                    "url": url,
                    "fetched_at": fetched_at,
                },
            }
            if price is not None:
                item["source"]["price_includes_vat"] = False
                item["source"]["raw_price"] = price
            return item

        r1 = client.post("/v1/ingest/offers", json={"items": [mk(55000, 1000, "2026-12-30T10:00:00+07:00")]}).json()
        oid = r1["results"][0]["offer_id"]
        # 10:00+07:00 == 03:00Z -> ingesting 02:00Z is STALE and MUST NOT overwrite live price!
        r_stale = client.post("/v1/ingest/offers", json={"items": [mk(40000, 1000, "2026-12-30T02:00:00Z")]}).json()
        assert r_stale["ignored_stale_count"] == 1
        assert client.get(f"/v1/offers/{oid}").json()["unit_price"] == "55000"

        # M-16: shrinkflation (1000ml -> 900ml same 55000 price) records history & updates price_per_base_unit
        client.post("/v1/ingest/offers", json={"items": [mk(55000, 900, "2026-12-30T04:00:00Z")]})
        offer_after = client.get(f"/v1/offers/{oid}").json()
        assert offer_after["price_per_base_unit"] == "61111.1111"
        assert len(client.get(f"/v1/offers/{oid}/history").json()) == 3

        # M-16: priced -> null clears price_updated_at
        client.post("/v1/ingest/offers", json={"items": [mk(None, 900, "2026-12-30T05:00:00Z")]})
        assert client.get(f"/v1/offers/{oid}").json()["price_updated_at"] is None

        # M-22: LIKE escaping — "%" matches literal "%" only, not arbitrary text
        assert len(client.get("/v1/offers", params={"q": "100%"}).json()) == 1
        assert len(client.get("/v1/offers", params={"q": "99%"}).json()) == 0


def test_optional_vat_and_price_vat_basis_states(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        sup = _sample_supplier("DAD", "NCC VAT Test", "0905123456")

        def make_item(
            sku: str,
            raw_price: int | None,
            price_includes_vat: bool | None,
            vat_status: str | None = None,
            vat_rate: int | None = None,
        ) -> dict:
            return {
                "supplier": sup,
                "category_code": "cooking_oil",
                "product_name": f"Dầu đậu nành {sku}",
                "is_packaged": True,
                "brand_status": "branded",
                "brand": "Simply",
                "unit": "bottle",
                "net_content_value": 1000,
                "net_content_unit": "ml",
                "vat_status": vat_status,
                "vat_rate": vat_rate,
                "source": {
                    "platform": "vat_demo",
                    "source_type": "public_web_api",
                    "source_sku": sku,
                    "url": f"https://vat-demo.vn/{sku}",
                    "price_includes_vat": price_includes_vat,
                    "raw_price": raw_price,
                    "fetched_at": "2026-12-30T06:00:00Z",
                    "http_status": 200,
                },
            }

        batch = client.post(
            "/v1/ingest/offers",
            json={
                "items": [
                    make_item("INC-NO-RATE", 185000, True),
                    make_item("INC-WITH-RATE", 108000, True, "taxable", 8),
                    make_item("EXC-NO-RATE", 100000, False),
                    make_item("EXC-WITH-RATE", 100000, False, "taxable", 8),
                    make_item("UNKNOWN-FLAG", 265200, None),
                    make_item("NO-PRICE", None, None),
                ]
            },
        ).json()
        assert batch["accepted_count"] == 6
        assert batch["quarantined_count"] == 0

        by_sku = {
            o["source"]["source_sku"]: o
            for o in client.get("/v1/offers", params={"source_platform": "vat_demo"}).json()
        }

        inc_no_rate = by_sku["INC-NO-RATE"]
        assert inc_no_rate["price_vat_basis"] == "included_vat"
        assert inc_no_rate["total_price"] == "185000"
        assert inc_no_rate["unit_price"] is None
        assert inc_no_rate["vat_rate"] is None
        assert inc_no_rate["price_per_base_unit"] is None

        inc_with_rate = by_sku["INC-WITH-RATE"]
        assert inc_with_rate["price_vat_basis"] == "included_vat"
        assert inc_with_rate["total_price"] == "108000"
        assert inc_with_rate["unit_price"] == "100000"
        assert inc_with_rate["vat_rate"] == 8

        exc_no_rate = by_sku["EXC-NO-RATE"]
        assert exc_no_rate["price_vat_basis"] == "excluded_vat"
        assert exc_no_rate["unit_price"] == "100000"
        assert exc_no_rate["total_price"] is None
        assert exc_no_rate["vat_rate"] is None

        exc_with_rate = by_sku["EXC-WITH-RATE"]
        assert exc_with_rate["price_vat_basis"] == "excluded_vat"
        assert exc_with_rate["unit_price"] == "100000"
        assert exc_with_rate["total_price"] == "108000"

        unk = by_sku["UNKNOWN-FLAG"]
        assert unk["price_vat_basis"] == "unknown"
        assert unk["unit_price"] is None
        assert unk["total_price"] is None
        assert unk["source"]["raw_price"] == "265200"
        assert unk["price_updated_at"] is not None

        no_p = by_sku["NO-PRICE"]
        assert no_p["price_vat_basis"] == "no_price"
        assert no_p["unit_price"] is None
        assert no_p["total_price"] is None
        assert no_p["price_updated_at"] is None

        # Verify has_price filter includes included_vat (no rate) & unknown-VAT raw_price offers
        assert len(client.get("/v1/offers", params={"source_platform": "vat_demo", "has_price": "true"}).json()) == 5
        assert len(client.get("/v1/offers", params={"source_platform": "vat_demo", "has_price": "false"}).json()) == 1

        # Verify GET /v1/offers/{id}/history serializes price_vat_basis cleanly via ORM property
        for sku, expected_basis in (
            ("INC-NO-RATE", "included_vat"),
            ("EXC-NO-RATE", "excluded_vat"),
            ("UNKNOWN-FLAG", "unknown"),
            ("NO-PRICE", "no_price"),
        ):
            hist = client.get(f"/v1/offers/{by_sku[sku]['offer_id']}/history").json()
            assert len(hist) == 1
            assert hist[0]["price_vat_basis"] == expected_basis
