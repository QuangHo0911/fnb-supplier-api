# CHECKER-2 Report — Audit Pricing, VAT, Units, Supplier & History + Hard Gate Test Matrix

> **Attempt ID:** `step1-checker-2-a1` · **Conversation ID:** `123fa7fa-fc4d-4fc4-bc39-c1e5908163a7` · **Model:** `inherit` · **Role:** VERIFY (read-only)

> **What could NOT be verified (listed first per protocol):**
> - **Runtime execution NOT verified:** Strictly read-only audit; `pytest`, `uvicorn`, Alembic migrations, Python REPL, and PostgreSQL were **NOT** executed. Exact runtime behaviors of installed `pydantic>=2.9` (e.g., lax `bool`→`int` coercion, `Infinity`/`NaN` parsing in FastAPI/Starlette), Python IEEE-754 float boundary results on exact `.5` midpoints, and SQLAlchemy SQLite `DateTime(timezone=True)` string-sorting are labeled `INFERENCE` and must be verified when executing the test matrix.
> - **Upstream Kamereo semantics (`UNKNOWN`):** Live Kamereo fields (VAT flags, rounding policy, packaging/carton weight representation, missing public supplier phone/address, non-HCM/HAN/DAD fulfillment cities) were not inspected (out of Step 1 scope).

## 1. Acceptance IDs Addressed
- **A1:** Independent clean-context read-only audit (`step1-checker-2-a1`, zero shared context with sibling checkers, zero builder history).
- **A2:** Complete Hard Gate & Pricing/VAT/Units/Supplier/History test scenario matrix (**84 scenarios**).
- **C1.1:** Strictly read-only — zero file writes, edits, installs, or state mutations.
- **C1.2:** Every row cites exact Gate/Area ID, scenario, exact input, expected outcome, and `COVERED in <file>::<test>` vs `GAP/NEW` vs `DEFECT (D-xx)`.

## 2. Summary

- **Defects found:** **24** (8 HIGH · 9 MEDIUM · 7 LOW)
- **Test matrix rows:** **84** (**17** `COVERED` · **40** `GAP/NEW` · **27** `DEFECT`)
- **Weakest link:** `upsert_supplier()` / `PATCH /v1/suppliers/{id}` and `_upsert_offer()` lack collision/ordering guards (`dedupe_key` 500s, cross-site overwrite, out-of-order `fetched_at` rollback, and unnormalized timezones), while `_UNIT_ALIASES` silently corrupts Vietnamese `"cân"`, `"lô"`, and `"hộp"`.

### Defect Register (24 Concrete Defects)

| ID | Sev | Area | Location | Defect & Repro Input |
|---|---|---|---|---|
| **D-01** | HIGH | Supplier / 500 | `src/fnb_supplier_api/routes/suppliers.py:81-85`, `db/models.py:104` | `PATCH /v1/suppliers/{id}` recomputes `dedupe_key` and calls `db.commit()` with no collision check or `try/except IntegrityError` → **500 `UNIQUE constraint failed: suppliers.dedupe_key`** instead of `409`. |
| **D-02** | HIGH | Supplier / 500 | `src/fnb_supplier_api/services/ingestion.py:144-165,712` | `upsert_supplier()` matches `existing` by `(source_platform, source_supplier_id)` then overwrites `existing.dedupe_key` and flushes → **500 `IntegrityError`**; `ingest_batch` only catches `HardGateError`, crashing whole batch. |
| **D-03** | HIGH | Supplier / Dedupe | `src/fnb_supplier_api/services/ingestion.py:151-164` | When fallback matches `dedupe_key`, `upsert_supplier()` overwrites `existing.source_platform` & `source_supplier_id`, losing previous site binding. |
| **D-04** | HIGH | History / Temporal | `src/fnb_supplier_api/services/ingestion.py:482-538,786` | No monotonicity guard on `source.fetched_at`; late/replayed older crawl overwrites newer live price & history. `reprocess_quarantine` orders by `created_at.asc()`, compounding stale overwrites. |
| **D-05** | HIGH | History / TZ | `src/fnb_supplier_api/schemas.py:210`, `routes/offers.py:98`, `db/models.py:151,165,238` | `fetched_at: datetime` accepts timezone-naive strings and does not normalize offsets to UTC; SQLite ISO string sorting misorders `+07:00` vs `Z`. |
| **D-06** | HIGH | Units / Aliases | `src/fnb_supplier_api/normalize.py:84-91,136-141,177-182` | `"cân"` (1 kg) strips to `"can"` → `UnitCode.CAN`; `"lô"` (lot) strips to `"lo"` → `UnitCode.JAR`; `"hộp"` maps unconditionally to `UnitCode.CAN` (zero VN alias for `UnitCode.BOX`). |
| **D-07** | HIGH | `net_content` / Crash | `src/fnb_supplier_api/schemas.py:253`, `normalize.py:274-292`, `db/models.py:141,149` | `net_content_value: float` omits `allow_inf_nan=False` and min/max bounds (`Infinity` passes `gt=0`, `5e-324` with `g`/`ml` underflows to `0.0` → `ZeroDivisionError` 500, `1e-20 kg` overflows SQLite int). |
| **D-08** | HIGH | Category Gate | `src/fnb_supplier_api/services/ingestion.py:245,272`, `routes/categories.py:113-124` | `_resolve_category()` hardcodes `review_status=ReviewStatus.APPROVED` instead of reading `cat.review_status`; `PATCH /v1/category-mappings/{id}` backfills to `approved` without checking target `cat.review_status`. |
| **D-09** | MEDIUM | Rounding / VAT | `src/fnb_supplier_api/normalize.py:239-292` | Binary `float` + Python `round()` (banker's rounding) instead of `Decimal` + `ROUND_HALF_UP`. Midpoints at 5% (`10010`→`10510.5`), 10% (`10015`→`11016.5`), and `10001 / 2 l = 5000.5`. |
| **D-10** | MEDIUM | `HG-SRC-04` | `src/fnb_supplier_api/hard_gates.py:277`, `services/ingestion.py:299-320` | If `unit_price=55000`, `price_includes_vat=True`, `raw_price=None` (even with `vat_status=None`), reconciliation is skipped silently. |
| **D-11** | MEDIUM | History / Shrinkflation | `src/fnb_supplier_api/services/ingestion.py:482-499` | `prev_sig`/`new_sig` omit `unit`, `net_content_value`, `net_content_unit`, `price_per_base_unit`, `base_unit`, `supplier_id` — shrinkflation skips history row. |
| **D-12** | MEDIUM | `price_updated_at` | `src/fnb_supplier_api/services/ingestion.py:462,520-521` | `priced → null` leaves stale `price_updated_at`; `source_url`-only change bumps `price_updated_at`. |
| **D-13** | MEDIUM | Units / `net_content` | `src/fnb_supplier_api/schemas.py:290-298`, `normalize.py:274-292` | Zero consistency check between `unit` and `(net_content_value, net_content_unit)` (`unit="kg"` accepts `500 g`/`1000 ml`). `unit="kg"` with omitted `net_content` returns `(None, None)`. |
| **D-14** | MEDIUM | DB Portability | `db/models.py:145,148,149,164,229,232,233,236`, `0001_initial.py:110-126,174-181`, `schemas.py:209,255` | `sa.Integer` is 32-bit signed on PostgreSQL; missing Pydantic `le` bound; bulk totals > 2.147B VND overflow PG `Integer`. |
| **D-15** | MEDIUM | DB Constraints | `db/models.py:98-115,195-218,222-241`, `0001_initial.py:58-60,150-189` | Missing DB `CheckConstraint`s for `vat_status`×`vat_rate`, `net_content` pair, `source_raw_price >= 0`, `price_per_base_unit >= 0`, enum checks, `offer_price_history`, and `UniqueConstraint(source_platform, source_supplier_id)`. |
| **D-16** | MEDIUM | Phone / Dedupe | `normalize.py:162-174`, `schemas.py:136-138,174-177` | Rejects `0084...`, `+840...`, extensions (`ext 101`), slash-separated dual numbers; `secondary_phones` keeps duplicates. |
| **D-17** | MEDIUM | City Aliases | `normalize.py:44-70,154-158` | Rejects `"TP. HCM"`, `"TP. Hà Nội"`, `"Saigon"`, `"TP-HCM"`, `"Ho Chi Minh City"`, `"HCM,"`. |
| **D-18** | LOW | Direct Helper | `normalize.py:239-271` | Helpers don't validate `vat_rate in ALLOWED_VAT_RATES` (`-100` → `ZeroDivisionError`). |
| **D-19** | LOW | Pydantic Coercion | `schemas.py:33-34,209,255-257` | `StrictModel` omits `strict=True` (lax `float`/`str`/`bool` → `int` coercion). |
| **D-20** | LOW | Missing VN Units | `enums.py:10-22`, `normalize.py:71-119` | Missing `"bó"`, `"mớ"`, `"khay"`, `"vỉ"`, `"bịch"`, `"lốc"`, `"bình"`, `"xô"`, `"két"`, `"ổ"`, `"cây"`, `"củ"`, `"nải"`, `"gam"`, `"kí"`, `"lạng"`, `"tấn"`, `"case"`, `"tray"`, `"bunch"`, `"piece"`, `"dozen"`; `"milliliter"`/`"ky"` missing in `_NET_UNIT_ALIASES`. |
| **D-21** | LOW | Supplier PATCH/POST | `routes/suppliers.py:34-43,72-79`, `services/ingestion.py:159-160` | Cannot clear `website_url` to `null`; PATCH error dict omits `reason_code`/`field`; POST returns `201` on upsert update. |
| **D-22** | LOW | Zero Price & Required Supplier | `schemas.py:117-120,209,255`, `db/models.py:98-99` | `unit_price=0` ambiguous vs missing price; `supplier.address` & `phone` NOT NULL block honest Step 2 Kamereo ingestion if omitted publicly; no junk blocklist on `supplier.name`/`address`. |
| **D-23** | LOW | History Ordering | `routes/offers.py:98` | Missing deterministic tie-breaker `id.desc()`. |
| **D-24** | LOW | README vs Code Drift | `README.md:44-45`, `db/models.py:156`, `hard_gates.py` | Docs advertise `HG-BRAND-01..05` and `HG-SRC-01..05`, only `01..04` exist. |

### Full Hard Gate & Domain Test Scenario Matrix (84 Scenarios)

*(See raw subagent report archived verbatim: 17 COVERED, 40 GAP/NEW, 27 DEFECT across P-01..P-10, V-01..V-16, R-01..R-09, U-01..U-20, S-01..S-14, H-01..H-09, BG-01..BG-04, SG-01..SG-03, DYN-01, DB-01..DB-02.)*

| Test ID | Gate/Area | Scenario | Exact Input | Expected Outcome | Coverage |
|---|---|---|---|---|---|
| P-01 | Pricing | Free sample / 0 VND excl-VAT | `unit_price=0, raw_price=0, price_includes_vat=False, vat_status="taxable", vat_rate=8` | Pass; ambiguous vs missing price | GAP/NEW · DEFECT (D-22) |
| P-02 | Pricing | Negative `unit_price` | `unit_price=-1000` | 422 / Quarantine `SCHEMA_VALIDATION_ERROR` | GAP/NEW |
| P-03 | Pricing | Negative `source.raw_price` | `source.raw_price=-1000, unit_price=None` | 422 / Quarantine `SCHEMA_VALIDATION_ERROR` | GAP/NEW |
| P-04 | Pricing | Float whole number coerced | `unit_price=55000.0` | Should reject strict int | DEFECT (D-19) |
| P-05 | Pricing | Fractional float rejected | `unit_price=55000.5` | 422 `SCHEMA_VALIDATION_ERROR` | GAP/NEW |
| P-06 | Pricing | Numeric string coerced | `unit_price="55000"` | Should reject strict int | DEFECT (D-19) |
| P-07 | Pricing | Boolean coerced as int | `unit_price=False` / `vat_rate=False` | Should reject | DEFECT (D-19) |
| P-08 | Pricing | Null price | `unit_price=None, raw_price=None, price_includes_vat=None, vat_status=None` | Pass; `price_updated_at=None` | GAP/NEW |
| P-09 | Pricing | Huge price > PG 32-bit int | `unit_price=2_000_000_000, vat_rate=10` | Overflows PG `Integer` | DEFECT (D-14) |
| P-10 | Pricing | Huge price > SQLite 64-bit int | `unit_price=10**20, price_includes_vat=False` | SQLite `OverflowError` (500) | DEFECT (D-14) |
| V-01..V-16 | VAT Matrix | All `vat_status` × `vat_rate` combos | See D-18 & V-01..V-16 | V-03, V-04, V-07, V-12 covered; V-16 `ZeroDivisionError` | 4 COVERED · 11 GAP · 1 DEFECT (D-18) |
| R-01..R-09 | Rounding / `HG-SRC-04` | Banker's vs half-up, ±1 VND, ±2 VND, missing flag, missing `raw_price` | `10010@5%`, `10015@10%`, `55001` vs `55002`, `raw_price=None` | R-03 & R-08 covered; R-01/R-02/R-09 defects | 2 COVERED · 4 GAP · 3 DEFECT (D-09, D-10) |
| U-01..U-20 | Units / `net_content` | `cân`, `lô`, `hộp`, `Infinity`, `5e-324`, `unit="kg"` vs `500 g`, carton×24, missing units | `normalize_unit`, `net_content_value` | U-01 & U-11 covered; D-06/D-07/D-13/D-14/D-20 | 2 COVERED · 6 GAP · 12 DEFECT |
| S-01..S-14 | Supplier | City aliases, phone formats, `dedupe_key` 500s, cross-site overwrite, `website_url` clear | PATCH/upsert collisions, `0084`, `ext`, `TP. HCM` | S-01 & S-05 covered; D-01/D-02/D-03/D-16/D-17/D-21/D-22 | 2 COVERED · 3 GAP · 9 DEFECT |
| H-01..H-09 | History | `null→priced`, `priced→null`, shrinkflation, out-of-order `fetched_at`, TZ naive vs `+07:00`, tie-breaker | Replay older crawl, change `400g→350g` | H-01 covered; D-04/D-05/D-11/D-12/D-23 | 1 COVERED · 1 GAP · 7 DEFECT |
| BG-01..BG-04 | `HG-BRAND-01..05` | Unknown explicit code, `pending_review` bypass, blocklist, missing `05` | `cat.review_status="pending_review"` | BG-03 covered; D-08/D-24 | 1 COVERED · 1 GAP · 2 DEFECT |
| SG-01..SG-03 | `HG-SRC-01..05` | URL hygiene, `manual_public` no key, missing `05` | `url=None, sku=None` | SG-01 covered; D-24 | 1 COVERED · 1 GAP · 1 DEFECT |
| DYN-01 | Dynamic Cat / Quarantine | Unknown `raw_category`, keyword trap, backfill, reprocess | `Rau ăn lá Đà Lạt`, `Muối rau củ hữu cơ` | Passes | COVERED |
| DB-01..DB-02 | DB / Alembic | Upgrade head, idempotent seed, missing CHECKs | Raw SQL invalid rows | DB-01 covered; D-15 | 1 COVERED · 1 DEFECT |

## 3. Confidence
`uncertain because runtime execution was not executed under read-only constraints; static code line-by-line findings and defect locations are high-confidence FACTs.`

## 4. Status
```text
Status: DONE_WITH_CONCERNS
Summary: Completed independent read-only audit of pricing, VAT, units, suppliers, and price history with an 84-row Hard Gate test matrix (17 covered, 67 gap/defect) and 24 concrete code defects (8 HIGH, 9 MEDIUM, 7 LOW).
Concerns/Blockers: 8 HIGH defects identified (two unhandled 500 IntegrityErrors on dedupe_key, cross-site supplier hijack, out-of-order crawl overwrite, timezone-naive fetched_at, VN unit collisions cân/lô/hộp, Infinity/ZeroDivisionError in net_content_value, and fail-closed category review_status bypass); runtime execution not verified (read-only).
```
