# Checker 2 Report (Archived Verbatim Summary) — Zero Fabrication & Hygiene (`run_webapp_20261231`, Round 1)

- Subagent ID: `89f77090-dde7-4829-9451-0063efb407f7`
- Verdict: **FAIL** (`C2.1` PASS with latent `D2`, `C2.2` FAIL, `C2.3` PASS, `C2.4` PASS with minor `D4`/`D8`, `C2.5` PASS, `C2.6` FAIL)
- Findings:
  - **D1 [HIGH]:** Menu Import KPI summary double-counts `no_match` in `unverified_count` (Card 3 & Card 4) and omits it from Card 3 sub-label.
  - **D2 [MED]:** Latent derived `excluded_vat` mislabeled as `'đã gồm VAT'` in `OfferDetailDrawer.tsx` and `OfferTable.tsx`.
  - **D3 [MED]:** Raw API enums (`VAT: excluded_vat`), field names (`unit_price`, `total_price`, `source.raw_price`), `null`, `master.db`, and `GET /v1/offers/{id}/history` exposed in UI copy.
  - **D4 [LOW]:** Hardcoded category count `47` in `LookupView.tsx` and `SuppliersView.tsx`.
  - **D5 [LOW]:** Hardcoded wrong port `8000` in `web/src/lib/api.ts`.
  - **D6 [LOW]:** `(tách bạch 3 làn VAT)` contradicts up to 4 rendered lanes (3 VAT + `no_price`).
  - **D7 [LOW]:** `UX001` cap overflows (badges >16 chars, scope chip >24 chars, toast unbounded when `item_name` long), trailing space when `current_unit` empty, `formatIntVi` inconsistency.
  - **D8 [LOW]:** Pre-click demo buttons should state `"Ví dụ định dạng — tự nhập số liệu thật của quán"`.
  - **D9 [LOW]:** `csvEscapeCell` pipe `|` formula guard nuance.
  - **D10 [LOW]:** `menu_vat_basis="unknown"` ranks `no_price` ahead of `ambiguous_vat`.
- Verified Clean: `public_firewall.py` `AGENT_OK`, zero secrets/CDNs/XSS/private paths, `ALL_NFC_CLEAN`, `tokens.css` `validate_copy.py --strict` 0 errors, `Be Vietnam Pro` 325 glyphs `missing=[]` (incl. `Đ/đ`, `₫`, NBSP), zero VAT fabrication in `master.db` or code.
