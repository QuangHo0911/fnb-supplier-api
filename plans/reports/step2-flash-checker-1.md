# STEP2-FLASH-CHECKER-1 Report — Second Pass (Post-`X-CustomHeader: HCM|HN` Fix)

> **Attempt ID:** `step2-flash-checker-1-a2` · **Conversation ID:** `66d6516d-4a2a-45c5-9b72-9abe49f8456b` · **Model:** `flash` · **Role:** VERIFY (read-only)

- **Not verified:** Sampled 30 SKUs live (`20` HN + `10` HCM), not all `4,155`; `kamereo_hn` `K208` (`14286`, `5%`, `total_price="15000.3"`) was not queried live; `/lien-he-kamereo` lazy JS chunks still return HTTP 403 to `urllib.request` (HN phone `+84902163816` & floor/ward suffixes come from `product.detailsV2` in GraphQL, not `main.0b1613a7.js`).
- **Live counts (`X-CustomHeader`):** `HCM = 2,493`, `HN = 1,662`, `DAD = None`.
- **30-Product Live Cross-Check:** **`30/30` EXACT MATCH** (0 core mismatches, 0 `total_price` mismatches in sample).
  - Key HN SKUs: `A389` (`91000/5%/95550`), `NON060` (`605000/5%/635250`), `SL001` (`58000/5%/60900`), `GRO076` (`179000/5%/187950`), `NON044` (HN `61500` vs HCM `62000`!).
- **Full-file price hygiene:** `unit_price` `"0"`/`"1"` dropped **`207 → 0`**; fractional `total_price` dropped **`32 → 1`** (`kamereo_hn` `K208`: `15000.3`).

```text
Status: DONE_WITH_CONCERNS
Summary: Re-verification with X-CustomHeader: HCM|HN achieved 30/30 exact matches across 20 HN and 10 HCM items and eliminated all 207 zero/1-VND rows. Only 1 fractional total_price row (K208 HN: 15000.3) remains.
```
