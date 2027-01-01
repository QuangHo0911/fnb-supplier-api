# Checker 1 Report (Archived Verbatim Summary) — API & Data Integrity (`run_webapp_20261231`, Round 1)

- Subagent ID: `d25e21b0-5231-4a2a-b5b0-3b0231ed7e9a`
- Verdict: **FAIL** (`C1.1` FAIL MED, `C1.2` PASS bounded, `C1.3` FAIL MED, `C1.4` PASS bounded)
- Findings:
  - **D1 [MED]:** Missing UTC `Z` suffix on `/v1/offers/{id}` (`price_updated_at`) and `/v1/offers/{id}/history` (`fetched_at`, `recorded_at`) causes -7h shift in `Asia/Saigon` GMT+7 inside `OfferDetailDrawer.tsx:353`.
  - **D2 [MED]:** Intermediate quantization in `services/lookup.py` causes `-0.0001` VND drift in `menu-match` (`60999.9999` vs exact `61000` for `1,000,000 / 3 kg` vs `1,565,000 / 5 kg`).
  - **D3 [MED]:** `no_price` (`comparable_only`, rank 2) outranks priced `ambiguous_vat` (rank 3) in `match_menu_items` when `menu_vat_basis="unknown"`.
  - **D4 [LOW]:** CSV export mixes `unit_price` alongside `total_price`-based saving without `vat_rate`/compared-basis columns.
  - **D5 [LOW]:** Latent ternary mislabeling of derived `excluded_vat` base price as `đã gồm VAT` in `OfferDetailDrawer.tsx` and `OfferTable.tsx`.
  - **D6 [LOW]:** Latent >4dp truncation in `format.ts` (`parseDecimalScaled`, `sumDecimalStrings`).
  - **D7 [LOW]:** Hardcoded port `8000` in `web/src/lib/api.ts`.
- Verified Exact: DB counts (`35,993` offers, `43` suppliers, `47` categories, `27` domains), `43/43` suppliers byte-for-byte, `17/17` stratified offers, `11/11` full-DB anti-truncation sort checks, `Dầu Ăn Simply 1L` (`KM002`, `30,500` excl VAT faithful to `master.db`).
