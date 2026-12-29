# CHECKER-3 Report — Audit Provenance, Security, Schema Parity & Pipeline + Hard Gate Test Matrix

> **Attempt ID:** `step1-checker-3-a1` · **Conversation ID:** `aaec4717-df47-4241-94d9-a603672defa1` · **Model:** `inherit` · **Role:** VERIFY (read-only)

### Could NOT Be Verified (Read-Only Scope)
- **Runtime execution NOT verified:** Did NOT run `pytest`, `uvicorn`, `alembic upgrade/downgrade`, or import/execute `fnb_supplier_api` code against SQLite or PostgreSQL.
- **Specific runtime unknowns:** (a) SQLite + `pysqlite` + SQLAlchemy `2.1.10` `SAVEPOINT`/`ROLLBACK TO SAVEPOINT` behavior without `isolation_level = None` + explicit `BEGIN` hook; (b) FastAPI/Starlette JSON parser handling of `Infinity`; (c) PostgreSQL DDL/runtime errors (`DataError`, `Integer` overflow, B-tree index size limit on `Text`).
- **Weakest link:** Static-only audit without dynamic fuzzing of `sanitize_and_validate_url` or live PostgreSQL/SQLite transaction tests.

## 1. Acceptance IDs Addressed
- **A1**, **A2**, **C1.1**, **C1.2**

## 2. Summary
- **Defects found:** **16** (2 Critical · 5 High · 6 Medium · 3 Low) + 8 Risks (`R-01..R-08`).
- **Test matrix scenarios:** **52** (`11 COVERED`, `27 GAP/NEW`, `14 DEFECT`).
- **ORM ↔ Alembic `0001_initial.py` parity:** **EXACT parity** across all 6 tables, columns, 19 indexes, FKs/ondelete, unique constraints, and 14 named `CheckConstraint`s.

### Defect Register (16 Concrete Defects)
| ID | Severity | Area | Location | Defect & Repro |
|---|---|---|---|---|
| **D-01** | **CRITICAL** | Security / `HG-SRC-01` | `services/ingestion.py:609,639,741`, `routes/ingestion.py:29-48`, `schemas.py:367-382` | Unsanitized `raw_payload` persisted & exposed verbatim in `ingestion_quarantine` even after `HG-SRC-01` rejects secret URLs (`?api_key=SECRET`, `headers.Authorization`, `#access_token=SECRET`). |
| **D-02** | **CRITICAL** | Fail-closed / `HG-BRAND-01..02` | `services/ingestion.py:242-247,269-274` | `_resolve_category` hardcodes `ReviewStatus.APPROVED` and ignores `Category.review_status`. |
| **D-03** | **HIGH** | Security / `HG-SRC-01` | `normalize.py:14-42,208-215` | Missing secret keys (`auth`, `authorization`, `x-api-key`, `api-key`, `sid`, `phpsessid`, `jsessionid`, `session_token`, `auth[token]`...); no `k.strip()` (`%20token`, `+token`); double encoding (`%2574oken`); semicolon matrix params (`;api_key=`); fragment tokens silently stripped; nested redirect URLs unchecked. |
| **D-04** | **HIGH** | DB Parity (Postgres) | `services/ingestion.py:578-579` vs `models.py:249` / `0001_initial.py:198` | Unbounded `source_key` in `_extract_best_effort_source_meta` (`sku` len 200 → 204 chars > `String(160)` → Postgres `DataError`). |
| **D-05** | **HIGH** | Supplier / API 500 | `routes/suppliers.py:81-86`, `services/ingestion.py:140-168` | Unhandled `IntegrityError` (500) on `dedupe_key` collision; multi-source `dedupe_key` match overwrites `source_platform`/`source_supplier_id`. |
| **D-06** | **HIGH** | Pipeline / `reprocess` | `services/ingestion.py:783-784` | `if quarantine_ids:` drops empty list `[]`, reprocessing ALL pending rows. |
| **D-07** | **HIGH** | Idempotency / `HG-SRC-03` | `normalize.py:215-221,225-231` | Non-canonical URL normalization (unsorted query params, default ports `:80/:443`, `""` vs `"/"` vs `"///"`, double slashes, dot segments, IDN punycode, SKU NFC/NFD) → duplicate `url:<sha256>` offers. |
| **D-08** | **MEDIUM** | Security / URL | `normalize.py:197-206` | Empty credentials `:@`/`@`, missing hostname `http://:8080/p`, invalid port `:99999`, backslash `good.vn\@evil.vn`, no SSRF/private-IP/localhost/metadata filter, plain `http://` allowed for `api_endpoint`. |
| **D-09** | **MEDIUM** | Freshness | `services/ingestion.py:482-531` | No `fetched_at` monotonicity guard on upsert/reprocess. |
| **D-10** | **MEDIUM** | Price History | `services/ingestion.py:482-521` | Shrinkflation invisible (`prev_sig`/`new_sig` omits `net_content`/`unit`/`price_per_base_unit`). |
| **D-11** | **MEDIUM** | SQL `LIKE` | `routes/offers.py:58-60`, `routes/suppliers.py:28-30` | Unescaped SQL `LIKE` wildcards (`%`, `_`) in `?q=`. |
| **D-12** | **MEDIUM** | Pagination | `routes/offers.py:62,98`, `suppliers.py:31`, `ingestion.py:48`, `categories.py:91` | Missing deterministic `id` tie-breaker on `ORDER BY`. |
| **D-13** | **MEDIUM** | Category Mappings | `routes/categories.py:109-128` | Asymmetric `PATCH /v1/category-mappings/{id}` and `PATCH /v1/categories/{code}` leave previously `approved` offers stale. |
| **D-14** | **LOW** | Doc Drift | `README.md:44-45`, `models.py:156` vs `hard_gates.py` | `HG-SRC-05` & `HG-BRAND-05` cited in docs/comments, absent from code. |
| **D-15** | **LOW** | API Hygiene | `suppliers.py:76-78`, `services/ingestion.py:541-546,732-737,846` | Missing `reason_code`/`field` on PATCH `website_url` error; `ingest_single_strict` flushes phantom mapping before raising; `reprocess` reason_code mismatch; `QuarantineOut.suggested_brand_policy` type; `CategoryMappingUpdate` skips `_SLUG_RE`; `POST` returns `201` on update. |
| **D-16** | **LOW** | Suggestions | `normalize.py:298-306` | Typo `"dau chieu"` + substring false positives (`"qua"`, `"rau"`, `"cu"`, `"cai"`, `"so"`). |

- **Risks:** `R-01` (pysqlite `isolation_level=None` savepoint hook), `R-02` (no discard/edit quarantine endpoint, stuck `SCHEMA_VALIDATION_ERROR` loop), `R-03` (`GET /v1/quarantine?status=` can't fetch all), `R-04` (PG `Integer` 32-bit overflow, `Text` B-tree index limit, `%40` URL in `env.py`), `R-05` (TOCTOU races), `R-06` (no auth/rate-limit, no URL `max_length`), `R-07` (naive `datetime`, `Infinity`), `R-08` (`BaseSourceAdapter` attrs not enforced, direct Python non-dict batch item).

### Test Scenario Matrix (52 rows: T-01..T-52)
- `COVERED` (11): `T-01, T-03 (partial), T-06 (partial), T-07 (partial), T-17 (partial), T-26, T-29 (partial), T-31 (partial), T-33, T-36, T-40 (partial), T-51 (partial)` — full row-by-row transcript in `aaec4717-df47-4241-94d9-a603672defa1`.

## 3. Confidence
`uncertain because` all findings verified statically (`FACT`), runtime `pytest`/savepoint/Postgres NOT executed (read-only).

## 4. Status
```text
Status: DONE_WITH_CONCERNS
Summary: Completed read-only audit of provenance/security Hard Gates, ingestion/quarantine pipeline, and Pydantic/ORM/Alembic schema parity with a 52-scenario test matrix (11 COVERED, 27 GAP/NEW, 14 DEFECT) and 16 concrete defects (2 Critical, 5 High, 6 Medium, 3 Low).
Concerns/Blockers: D-01 (unsanitized secrets persisted & returned via ingestion_quarantine.raw_payload), D-02 (_resolve_category ignores Category.review_status, breaking fail-closed), D-03 (HG-SRC-01 param/matrix/fragment bypasses), D-04 (source_key >160 chars crashes Postgres), D-05 (unhandled IntegrityError 500 & multi-source supplier overwrite), D-06 (quarantine_ids: [] reprocesses all rows), and D-07 (non-canonical URL hash duplicates) should be resolved before Step 2/3 live Kamereo ingestion; runtime pytest/savepoint/Postgres behavior was not executed (read-only).
```
