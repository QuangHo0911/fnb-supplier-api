# Acceptance Criteria — fnb-supplier-api (Supervised Run `run_kamereo_20261230`)

Operating mode: **Supervised** (STOP and wait for Quang's explicit approval after **each** step).
Control plane: Antigravity (`invoke_subagent`).

## Step 1 — 3 Independent Checkers for API Structure Test Scenarios (ACTIVE)
- **A1:** Launch 3 independent read-only checkers in 3 separate fresh sessions (`invoke_subagent`, TypeName `research`, Model `inherit`), with zero shared context between checkers and zero conversation history from builder turn.
- **A2:** Deliver a **complete Hard Gate test scenario matrix** covering `HG-BRAND-01..05`, `HG-SRC-01..05`, dynamic `categories` / `source_category_mappings` / `ingestion_quarantine` / `reprocess`, supplier fields (`name`, `city_code`, `address`, `phone`), pricing/VAT/units (`unit`, `net_content`, `unit_price`, `vat_status`, `vat_rate`, `total_price`, `price_per_base_unit`, `price_updated_at`, `offer_price_history`), security/URL hygiene, and DB/Alembic constraints.
- **C1.1:** Checkers are strictly read-only — zero modifications to `src/`, `tests/`, `pyproject.toml`, `alembic.ini`, `README.md`, or `.gitignore` (verified against `plans/pin/step1-pin.sha256`).
- **C1.2:** Every test scenario cites exact Gate ID, Input condition, Expected outcome (Pass / 422 / Quarantine + `reason_code`), and whether it is **already covered by current `tests/`** vs **GAP / NEW** (plus any defect found in current implementation).
- **V1.1:** Controller verifies all 3 checker completion messages match dispatch contract §4 (5 fields + `Status:`), checks pinned file hashes unchanged, archives verbatim outputs to `plans/reports/step1-checker-{1,2,3}.md`, and synthesizes `plans/reports/step1-hard-gate-test-matrix.md`.
- **GATE-1:** **STOP** and present Step 1 matrix + any discovered defects/gaps for Quang's approval before proceeding to Step 2.

## Step 2 — Reverse API Engineer 100% Products from `https://kamereo.vn/` (GATED — wait for GATE-1)
- **A3:** Reverse engineer Kamereo public endpoints (`rae` / traffic capture / authorized public access) to collect **100% of publicly listed products** across available categories/cities on `https://kamereo.vn/`, without fabricating any field.
- **A4:** Produce a temporary Markdown table listing all captured product fields mapped to canonical API schema (`supplier`, `city_code`, `address`, `phone`, `category_code` / `raw_category`, `product_name`, `brand_status`, `brand`, `unit`, `net_content`, `unit_price`, `vat_status`, `vat_rate`, `total_price`, `origin`, `source.url`, `source.source_sku`, `source.price_includes_vat`, `source.raw_price`, etc.) for Quang to inspect.
- **C2.1 (C1 user):** Zero fabrication of supplier info (missing phone/address/brand/origin/VAT must be explicitly flagged as `null` / `UNKNOWN` / `OPEN[blocking]`, never invented).
- **C2.2 (C2 user):** Zero API format violations (every row validated through canonical Pydantic schemas + Hard Gates; quarantine failures clearly separated and counted).
- **C2.3 (C3 user):** Zero mismatch vs live Kamereo product information (names, prices, units, VAT flags, URLs, brands, availability match Kamereo).
- **C2.4:** Respect anti-bot/CAPTCHA boundaries — never bypass CAPTCHA or auth gates; store raw `.har`/snapshots under `/Users/apple/Artifacts/fnb-supplier-api/` and seal with `artifact_seal.py` (never commit secrets or heavy data to Git).
- **V2.1 (V user):** Independently verify API output against live `https://kamereo.vn/` using **3 separate checker sessions on `Model: "flash"`** (stratified sampling + boundary/edge items + count reconciliation).
- **GATE-2:** **STOP** and present Step 2 Markdown table + verification findings + coverage proof for Quang's approval before proceeding to Step 3.

## Step 3 — Reusable Refresh Script for Kamereo (GATED — wait for GATE-2)
- **A5:** Build a deterministic, idempotent refresh script (`connectors/` + `adapters/` + CLI runner) to re-fetch and update Kamereo data into the API/DB, updating `offer_price_history` only on changes and routing unknown categories/missing brands to `ingestion_quarantine`.
- **C3.1:** Never commit `.har`, cookies, tokens, or raw data snapshots; respect rate limits and fail loudly on upstream schema drift or non-200 errors (no swallowed exceptions).
- **V3.1:** Dry-run + real smoke run + uncached `pytest` + independent verifier check.
- **GATE-3:** Final report + STOP for Quang.
