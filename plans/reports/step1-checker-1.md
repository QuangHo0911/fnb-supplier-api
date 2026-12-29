# CHECKER-1 Report — Audit Brand, Taxonomy, Quarantine & Hard Gate Test Matrix

> **Attempt ID:** `step1-checker-1-a1` · **Conversation ID:** `36ee76a9-88e7-47ae-9f11-e3e2d52eb110` · **Model:** `inherit` · **Role:** VERIFY (read-only)

### What Could NOT Be Verified (Listed First)
- **Runtime test execution (`pytest`) NOT verified:** strictly read-only audit; no test runner or Python code was executed.
- **Database migration files (`src/fnb_supplier_api/db/migrations/`) NOT inspected:** outside ordered read list; DB constraints cited reflect `src/fnb_supplier_api/db/models.py` only.
- **PostgreSQL concurrency & collation behavior NOT executed:** race-condition findings are inferred from SQLAlchemy SELECT-then-INSERT code without `IntegrityError` handling.
- **Intended rule definition for `HG-BRAND-05` (and `HG-SRC-05`) UNKNOWN:** mentioned in `README.md:45` and `plans/acceptance.md:8`, but neither defined in specs nor implemented in code.
- **Weakest link:** `_resolve_category` hardcodes `review_status=ReviewStatus.APPROVED` (ignoring `Category.review_status`), `HG-BRAND-03` lacks `Cf`/`Cc`/`NFKC`/homoglyph/internal-punct folding, and `raw_category_norm` strips Vietnamese tones causing cross-category policy collisions (`Đậu`/`Dầu`, `Bơ`/`Bò`, `Mỡ`/`Mơ`).

## 1. Acceptance IDs Addressed
- **A1**, **A2**, **C1.1**, **C1.2**

## 2. Summary
- **Defects found:** **15** (`D-01`..`D-15`: 6 HIGH, 6 MEDIUM, 3 LOW/LOW-MED) + 2 design risks (`R-01`, `R-02`).
- **Hard Gate test matrix rows:** **58** (`HG-T01`..`HG-T58`: 13 COVERED, 23 GAP/NEW, 22 DEFECT).
- **Starter category seed count verified (`seed.py:9-59`):** **37** total — 26 `REQUIRED`, 7 `OPTIONAL`, 4 `CONDITIONAL`.

### Key Defect Ledger
| ID | Severity | Area | Root Cause (file:lines) | Repro Input / Trigger |
|---|---|---|---|---|
| **D-01** | HIGH | `HG-BRAND-05` | `hard_gates.py:1-305`, `services/ingestion.py:1-856` vs `README.md:45`, `plans/acceptance.md:8` | Only `HG-BRAND-01..04` exist; `HG-BRAND-05` never defined or emitted. |
| **D-02** | HIGH | `Category.review_status` | `services/ingestion.py:227-232, 257-262`; `routes/categories.py:100-108` | `_resolve_category` hardcodes `APPROVED`, ignoring `cat.review_status`; `PATCH /v1/category-mappings/{id}` doesn't verify target `cat.review_status == 'approved'`. |
| **D-03** | HIGH | `HG-BRAND-03/04/02` | `hard_gates.py:49, 69-73, 128-162`; `normalize.py:135-146` | No stripping of Unicode `Cf`/`Cc`/fillers (`\u200b`, `\u3164`, `\x00`), no `NFKC`, no confusable/homoglyph folding (`"\uff2e/\uff21"`, `"N/\u0410"`). |
| **D-04** | HIGH | `HG-BRAND-03` & `brand_slug` | `hard_gates.py:49, 69-73, 148-162`; `normalize.py:143-146` | `_TRIM_PUNCT_RE` omits `()[]{}<>"'*&...`; no internal separator norm (`"N-A"`, `"no_brand"`, `"(N/A)"` pass); non-Latin `"味の素"` and `"()"` produce `brand_slug=""`. |
| **D-05** | HIGH | `SourceCategoryMapping` | `services/ingestion.py:188-189, 249-253`; `normalize.py:135-140`; `db/models.py:72` | `raw_category_norm` strips Vietnamese diacritics (`đ→d`): `"Đậu"`/`"Dầu"`→`"dau"`, `"Bơ"`/`"Bò"`→`"bo"`, `"Mỡ"`/`"Mơ"`→`"mo"`, `"Cá"`/`"Cà"`→`"ca"`. |
| **D-06** | HIGH | Quarantine Security | `services/ingestion.py:592, 673`; `schemas.py:372` | `raw_payload` stores raw unsanitized JSON (including secret query params like `api_key=SECRET`) exposed via `GET /v1/quarantine`. |
| **D-07** | MEDIUM | Quarantine Idempotency | `db/models.py:242-276`; `services/ingestion.py:539-567, 570-690` | No `UniqueConstraint` / upsert on `ingestion_quarantine`; retrying failing batch duplicates rows. |
| **D-08** | MEDIUM | Policy / Mapping Drift | `routes/categories.py:60-76, 111-127` | Tightening `PATCH /v1/categories/{code}` or re-mapping/downgrading `PATCH /v1/category-mappings/{id}` leaves existing `approved` offers stale. |
| **D-09** | MEDIUM | `suggest_category_from_text` | `normalize.py:295-321` | Unbounded substring `in`, typo `"dau chieu"`, `"so"` matches `"Sốt Teriyaki"`/`"Soda"`/`"Sô-cô-la"`→`fresh_seafood`, `"cu"` matches `"Cua biển"`/`"Thịt cừu"`/`"Trứng cút"`→`fresh_vegetable`, `"hoa qua"` unreachable after `"qua"`, `"Rau củ đông lạnh"`→`frozen_meat`. |
| **D-10** | MEDIUM | `reprocess_quarantine` | `services/ingestion.py:778-784, 815, 842` | Falsy `if mapping_id:` / `if quarantine_ids:` drops filter (`[]` / `""` reprocesses ALL rows); `allow_create_mapping=False`; drops `UNKNOWN_CATEGORY_MISSING_BRAND` primary-reason preference. |
| **D-11** | MEDIUM | Quarantine Summary Grouping | `routes/ingestion.py:56-75`; `services/ingestion.py:554` | `GROUP BY` includes per-item `suggested_category_code`/`suggested_brand_policy`, splitting 1 `mapping_id` into multiple summary rows. |
| **D-12** | MEDIUM | Blocklist & `house_brand` | `hard_gates.py:17-46, 128-145` | Missing VN placeholders (`"chưa cập nhật"`, `"không nhãn hiệu"`, `"no-name"`, `"nhà làm"`, `"handmade"`, `"oem"`, `"house brand"`...); zero spoofing guardrails on `house_brand`. |
| **D-13** | LOW–MED | Quarantine Ops & Brand Norm | `routes/ingestion.py:1-98` vs `enums.py:64`; `services/ingestion.py:423` | No API endpoint to mark `DISCARDED`; `offers.brand` keeps raw `.strip()` only (`"CP."` vs `"CP"`). |
| **D-14** | LOW | Concurrency Race | `services/ingestion.py:144-179, 181-206, 415-456` | SELECT-then-INSERT without `IntegrityError` catch/retry. |
| **D-15** | LOW | Violation Masking & Dirty Flush | `services/ingestion.py:344-359, 241, 512`; `deps.py:9-15` | `UNKNOWN_CATEGORY` / `MISSING_CATEGORY` skips `evaluate_brand_gate`; `ingest_single_strict` flushes pending mapping before raising. |

- **Risks:** `R-01` (`OPTIONAL` + `is_packaged=None` fails open), `R-02` (`CategoryUpdate` ignores explicit `null` for `notes`, `CategoryMappingUpdate` lacks `_SLUG_RE` validation).

### Full Test Scenario Matrix (58 rows: HG-T01..HG-T58)
- `COVERED` (13): `HG-T09, T10, T13, T14, T16, T17, T20, T22, T33, T37, T39, T43, T49, T57` (14 rows incl. partial/overlap; Checker 1 counted 13 COVERED, 23 GAP/NEW, 22 DEFECT).
- `GAP/NEW` (23) & `DEFECT` (22): mapped 1-to-1 to `D-01..D-15` and `R-01..R-02` (full raw table preserved in subagent transcript `36ee76a9-88e7-47ae-9f11-e3e2d52eb110`).

## 3. Confidence
`confident` — static line-level inspection of 12+ source/test files. Runtime `pytest` NOT executed (read-only).

## 4. Status
```text
Status: DONE_WITH_CONCERNS
Summary: Completed independent read-only audit of Brand Hard Gates, dynamic taxonomy, quarantine, reprocess, and keyword suggestions, producing a 58-row Hard Gate test matrix (13 COVERED, 23 GAP/NEW, 22 DEFECT) and 15 concrete defects (6 HIGH, 6 MEDIUM, 3 LOW/LOW-MED).
Concerns/Blockers: 6 HIGH-severity issues found before Step 2 Kamereo ingestion (missing HG-BRAND-05, ignored Category.review_status fail-open bypass, Unicode/punct/homoglyph blocklist bypasses, empty brand_slug for non-Latin brands, Vietnamese accent-collapse collisions like Đậu/Dầu and Bơ/Bò, and secret URL leaks in quarantine raw_payload); runtime pytest execution was NOT verified (read-only).
```
