# STEP2-FLASH-CHECKER-2 Report — Second Pass (Post-`X-CustomHeader: HCM|HN` Fix)

> **Attempt ID:** `step2-flash-checker-2-a2` · **Conversation ID:** `561bf46d-c77c-44ce-beba-50239a5faa6b` · **Model:** `flash` · **Role:** VERIFY (read-only)

- **Scope:** 100% of all **4,155** rebuilt rows (`3,968` offers + `187` quarantine) across JSON, SQLite preview DB, and `kamereo_products_table.md`.
- **Result:** **PASS** on all checks.
  - Count reconciliation: `HCM 2,493 + HN 1,662 = 4,155 == 3,968 + 187`, `0` missing, `0` duplicates.
  - `OfferOut` + exact `Decimal` math: `0` errors; `0` `raw_price != unit_price`; `0` `price_per_base_unit` mismatches.
  - **Impact of `X-CustomHeader: HCM|HN` fix:**
    - `unit_price` in `{"0", "1"}`: dropped `207 → 0`!
    - Fractional `total_price`: dropped `32 → 1` (`kamereo_hn` `K208`: `14,286 × 1.05 = 15,000.3`).
    - `A389` HN: `("91000", "95550")`; `NON060` HN: `("605000", "635250")`.
  - Hard Gates & SQLite DB parity: `0` violations, `0` DB↔JSON mismatches (`offers: 3968`, `suppliers: 2`, `ingestion_quarantine: 187`, `offer_price_history: 3968`, `categories: 37`, `source_category_mappings: 21`).
  - Quarantine breakdown (`187`): `BRAND_REQUIRED: 76`, `SCHEMA_VALIDATION_ERROR: 81` (`PAIL:63, BLOCK:6, ROLL:6, SET:6`), `UNKNOWN_CATEGORY_MISSING_BRAND: 30`.
  - Markdown parity & leak scan: Sec 1 = `3,968` rows, Sec 2 = `187` rows, `0` broken, `0` mismatches, `0` secret hits.

```text
Status: DONE
Summary: Re-verified 100% of all 4,155 rebuilt rows after the X-CustomHeader: HCM|HN fix; zero schema/math/Hard Gate/DB/Markdown/leak errors, 1 fractional total_price (K208 HN: 15000.3), 0 unit_price in {"0","1"}, and exact matches for A389 HN (91000, 95550) and NON060 HN (605000, 635250).
```
