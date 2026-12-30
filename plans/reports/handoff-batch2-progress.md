# Batch 2 Discovery & Ingest Progress Ledger

- **Baseline commit:** `9861be7` (`origin/main`)
- **Master funnel:** `/Users/apple/Artifacts/fnb-supplier-api/discovery_funnel_master.json`
- **Tổng domain duy nhất đã kiểm tra:** **144** (Batch 1: 24 + Batch 2: 94 + Wave 3 Niche Spirits/Euro HoReCa: 26; trùng loại: 0)
- **Phân loại sau Wave 3 niche discovery:** `completed_baseline=6` + `batch2_wave1_done=6` + `batch2_wave2_done=9` + `wave3_done=6` (`thucphamvietnam`, `redapron`, `lsplace`, `qkawine`, `winecellar`, `ruouvn`) = **`27` NCC hoàn tất** | `skipped=30` (`22` funnel gốc + `hikarifoods` demo + `4` no-price [`trusthoreca`, `ruoungocthanh`, `thucphamchauau`, `ndafood`] + `3` `robots.txt` blocked [`winevn`, `newviet`, `ruoungoaihaigiacat`]) | **`87` NCC chưa xong** (`25` `eligible_fast` + `62` `needs_api_discovery`). Tổng: `144` domain (`27 + 30 + 25 + 62 = 144`).
- **Tổng 27 DB (hoàn tất Wave 3):** `46,414` raw (`40,297` + `6,117`) = `35,993` offers (`34,118` + `1,875`) + `8,726` pending (`4,484` + `4,242`) + `1,695` discarded (`1,695` + `0`), `0` lỗi FK, `0` xung đột `brand_slug`.
- **Báo cáo Wave 1:** `plans/reports/handoff-batch2-report.md`
- **Báo cáo Wave 2:** `plans/reports/handoff-batch2-wave2-report.md`
- **Báo cáo Wave 3:** `plans/reports/handoff-batch2-wave3-report.md`
- **Ghi chú sửa lỗi đo Crawl-delay từ Batch 1:** Đã đọc verbatim `robots.txt` theo từng block `User-agent`. `Crawl-delay: 10` tại `thucphamplaza`, `farmersmarket`, `homefarm`, `phacheviet`, `beemart` nằm ở block `AhrefsBot`/`SemrushBot`/`PerplexityBot`/`meta-externalagent`, **không** áp dụng cho `User-agent: *`. Các rule `Disallow: /collections/*+*` / `*sort_by*` cũng không cấm `/collections/all/products.json` hay `/products.json`. Ngược lại `mmpro`, `gopimart`, `nguyenlieuantoan`, `mylanmart`, `thanhtieneco`, `gyomujapan`, `khonguyenlieu` có `Disallow` thật và đã bị loại (`skipped`).

## Ma trận độ phủ 7 ngành × 3 thành phố

| Ngành | HCM (base / fast / spa / skip) | HAN (base / fast / spa / skip) | DAD (base / fast / spa / skip) |
|---|---|---|---|
| Rau củ quả tươi, nấm, rau thơm | 15 (1 / 6 / 7 / 1) | 13 (1 / 3 / 7 / 2) | 11 (0 / 3 / 6 / 2) |
| Thịt tươi/đông lạnh & hải sản | 24 (1 / 5 / 14 / 4) | 21 (2 / 4 / 12 / 3) | 14 (2 / 3 / 6 / 3) |
| Đồ khô (gạo, mì/nui, đậu/hạt, bột, đồ hộp, rong biển) | 22 (1 / 7 / 12 / 2) | 18 (2 / 4 / 10 / 2) | 19 (1 / 3 / 10 / 5) |
| Gia vị, sốt, dầu ăn, muối/đường/nước mắm | 24 (1 / 5 / 15 / 3) | 16 (2 / 3 / 9 / 2) | 16 (1 / 4 / 7 / 4) |
| Đồ uống & sữa/bơ/phô mai | 33 (3 / 12 / 15 / 3) | 19 (2 / 7 / 8 / 2) | 20 (2 / 6 / 9 / 3) |
| Nguyên liệu pha chế & làm bánh | 13 (2 / 9 / 1 / 1) | 9 (0 / 6 / 2 / 1) | 5 (1 / 2 / 1 / 1) |
| Vật tư, dụng cụ & bao bì F&B | 27 (3 / 12 / 6 / 6) | 18 (1 / 8 / 3 / 6) | 12 (1 / 3 / 3 / 5) |

## Tiến độ Pha 2 (`eligible_fast` theo thứ tự ưu tiên cân bằng 3 TP & ngành mỏng)

| # | Slug | Vùng dự kiến | Ngành | API | Est SP | Trạng thái | Offers / Pend / Disc | Commit |
|---|---|---|---|---|---:|---|---|---|
| 1 | `phuocvihoian` | `DAD` | `4_seasonings_oil` | `woo_store_v1` | 12 | `done` | 12 / 0 / 0 | `033dcdc` |
| 2 | `hikarifoods` | `DAD` | `3_dry_goods,4_seasonings_oil` | `woo_store_v1` | 17 | `skipped` | - | demo/placeholder WooCommerce data (Vitamins/Bodycare/Honey demo) |
| 3 | `tamvietsupply` | `HCM` | `7_supplies_packaging` | `woo_store_v1` | 27 parents / 35 SKUs | `done` | 25 / 10 / 0 | `eefeb3d` |
| 4 | `hlfoods` | `DAD` | `1_fresh_produce` | `woo_store_v1` | 36 | `done` | 15 / 21 / 0 | `e804fcf` |
| 5 | `haisan24h` | `HAN` | `2_meat_seafood` | `woo_store_v1` | 52 parents / 54 SKUs | `done` | 51 / 3 / 0 | `99f83cf` |
| 6 | `tongkhonuockhoang` | `HAN` | `5_beverage_dairy` | `woo_store_v1` | 63 | `done` | 59 / 4 / 0 | `a4da773` |
| 7 | `hutrapack` | `HCM,HAN,DAD` | `7_supplies_packaging` | `woo_store_v1` | 73 × 3 = 219 | `done` | 219 / 0 / 0 | `9060a0b` |
| 8 | `anbinhphat` | `HCM` | `5_beverage_dairy` | `woo_store_v1` | 115 | `done` | 109 / 6 / 0 | `6451ae4` |
| 9 | `biogreen` | `HCM,DAD` | `7_supplies_packaging` | `woo_store_v1` | 128 parents / 242 × 2 = 484 | `done` | 470 / 0 / 14 | `6f24bba` |
| 10 | `bactom` | `HAN` | `1_fresh_produce,2_meat_seafood,3_dry_goods` | `woo_store_v1` | 162 | `done` | 138 / 24 / 0 | `9d47454` |
| 11 | `labanfood` | `DAD,HAN,HCM` | `2_meat_seafood` | `woo_store_v1` | 184 parents / 185 × 3 = 555 | `done` | 411 / 144 / 0 | `7c0e140` |
| 12 | `ptphucthinh` | `HAN,HCM` | `7_supplies_packaging` | `woo_store_v1` | 418 | `chua_toi_luot` | - | - |
| 13 | `queenpack` | `HAN,HCM` | `7_supplies_packaging` | `woo_store_v1` | 471 × 2 = 942 | `done` | 942 / 0 / 0 | `b8d6e81` |
| 14 | `kotavn` | `HCM` | `6_barista_baking,7_supplies_packaging` | `woo_store_v1` | 520 parents / 521 SKUs | `done` | 376 / 145 / 0 | `1098a71` |
| 15 | `mrrocoffee` | `DAD` | `5_beverage_dairy` | `haravan_collections_json` | 16 parents / 164 SKUs | `done` | 164 / 0 / 0 | `b838f59` |
| 16 | `zinfood` | `HAN,DAD,HCM` | `2_meat_seafood` | `haravan_collections_json` | 118 parents / 119 × 3 = 357 | `done` | 318 / 39 / 0 | `94bfc29` |
| 17 | `danavimart` | `DAD` | `1_fresh_produce,2_meat_seafood,3_dry_goods,4_seasonings_oil,5_beverage_dairy` | `haravan_collections_json` | ? | `chua_toi_luot` | - | - |
| 18 | `organica` | `HCM` (chỉ còn HCM; không còn store HN/DAD) | `1_fresh_produce,3_dry_goods,4_seasonings_oil,5_beverage_dairy` | `haravan_collections_json` | 191 parents / 242 SKUs | `done` | 227 / 3 / 12 | `5495fe1` |
| 19 | `khonguyenlieuhanoi` | `HAN` | `6_barista_baking,7_supplies_packaging` | `collections_products_json` | ? | `chua_toi_luot` | - | - |
| 20 | `lambanhanny` | `DAD` | `6_barista_baking` | `woo_store_v1` | 813 | `chua_toi_luot` | - | - |
| 21 | `kenbar` | `HCM` | `6_barista_baking,7_supplies_packaging` | `woo_store_v1` | 999 | `chua_toi_luot` | - | - |
| 22 | `bianhapdanang` | `DAD` | `5_beverage_dairy` | `woo_store_v1` | 1058 | `chua_toi_luot` | - | - |
| 23 | `topdrinks` | `HAN,DAD` | `5_beverage_dairy` | `woo_store_v1` | 1601 | `chua_toi_luot` | - | - |
| 24 | `nongsandungha` | `HAN,HCM` | `1_fresh_produce,3_dry_goods,4_seasonings_oil` | `woo_store_v1` | 1791 | `chua_toi_luot` | - | - |
| 25 | `thucphamplaza` | `HAN,HCM` | `3_dry_goods,4_seasonings_oil,5_beverage_dairy,6_barista_baking` | `woo_store_v1` | 2343 | `chua_toi_luot` | - | - |
| 26 | `homefarm` | `HCM,HAN` | `2_meat_seafood` | `haravan_collections_json` | ? | `chua_toi_luot` | - | - |
| 27 | `dalatgapstore` | `HCM` | `1_fresh_produce` | `collections_products_json` | ? | `chua_toi_luot` | - | - |
| 28 | `daohaisan` | `HCM` | `2_meat_seafood` | `haravan_collections_json` | ? | `chua_toi_luot` | - | - |
| 29 | `haisanhoanggia` | `HCM` | `2_meat_seafood` | `haravan_collections_json` | ? | `chua_toi_luot` | - | - |
| 30 | `farmersmarket` | `HCM` | `1_fresh_produce,2_meat_seafood,3_dry_goods,5_beverage_dairy` | `haravan_collections_json` | ? | `chua_toi_luot` | - | - |
| 31 | `namanmarket` | `HCM` | `1_fresh_produce,3_dry_goods,4_seasonings_oil,5_beverage_dairy` | `haravan_collections_json` | ? | `chua_toi_luot` | - | - |
| 32 | `organicfood` | `HCM` | `1_fresh_produce,3_dry_goods,4_seasonings_oil,5_beverage_dairy` | `haravan_collections_json` | ? | `chua_toi_luot` | - | - |
| 33 | `phacheviet` | `HCM` | `5_beverage_dairy,6_barista_baking,7_supplies_packaging` | `haravan_collections_json` | ? | `chua_toi_luot` | - | - |
| 34 | `vitaminhouse` | `HCM` | `3_dry_goods,5_beverage_dairy` | `shopify_collections_json` | ? | `chua_toi_luot` | - | - |
| 35 | `dvpmarket` | `HCM` | `5_beverage_dairy,6_barista_baking,7_supplies_packaging` | `collections_products_json` | ? | `chua_toi_luot` | - | - |
| 36 | `beemart` | `HAN,HCM` | `5_beverage_dairy,6_barista_baking,7_supplies_packaging` | `collections_products_json` | ? | `chua_toi_luot` | - | - |
| 37 | `dolambanhdanang` | `DAD` | `6_barista_baking,7_supplies_packaging` | `woo_store_v1` | 2415 | `chua_toi_luot` | - | - |
| 38 | `dungcubarcafe` | `HCM,HAN` | `6_barista_baking,7_supplies_packaging` | `woo_store_v1` | 2433 | `chua_toi_luot` | - | - |
| 39 | `dungculambanh` | `HCM,HAN` | `6_barista_baking,7_supplies_packaging` | `woo_store_v1` | 2734 | `chua_toi_luot` | - | - |
| 40 | `abby` | `HAN,HCM` | `5_beverage_dairy,6_barista_baking,7_supplies_packaging` | `woo_store_v1` | 4711 | `chua_toi_luot` | - | - |
| 41 | `thtruemart` | `HAN,HCM,DAD` | `5_beverage_dairy` | `haravan_collections_json` | ? | `chua_toi_luot` | - | - |

## Tiến độ Wave 3 (Rượu chai & Đồ Âu HoReCa — commit local, KHÔNG push)

| # | Slug | Vùng | Ngành | API | Est SP | Trạng thái | Offers / Pend / Disc | Checkers (1/2/3) & A2 PNG | Commit |
|---|---|---|---|---|---:|---|---|---|---|
| W3-1 | `thucphamvietnam` | `HAN` | `2_meat_seafood,3_dry_goods,4_seasonings_oil,5_beverage_dairy` | `sapo_collections_json` | 418 | `done` | 382 / 31 / 5 | R2 `PASS_WITH_FLAGS` / `PASS_WITH_FLAGS` / `PASS_WITH_FLAGS` · `thucphamvietnam_api_table.png` | `6503e87` |
| W3-2 | `redapron` | `HAN,HCM,DAD` | `5_beverage_dairy` (Fine Wines & Spirits) | `haravan_collections_json` | 3,488 × 3 | `done` | 10,164 / 207 / 93 | R2 `PASS_WITH_FLAGS` / `PASS_WITH_FLAGS` / `BLOCKED_18+_DOM_VERIFIED` · `redapron_api_table.png` | `633198f` |
| W3-3 | `lsplace` | `HAN` | `3_dry_goods,5_beverage_dairy` (Euro/whisky/vang/pizza/pasta) | `haravan_collections_json` | 8,716 | `done` | 5,195 / 1,998 / 1,523 | R3 `PASS_WITH_FLAGS` / `PASS_WITH_FLAGS` / `PASS_WITH_FLAGS` · `lsplace_api_table.png` | `d7ed1ae` |
| W3-4 | `qkawine` | `HAN` | `5_beverage_dairy` (Whisky/Tequila/Vodka) | `woo_store_v1` | 2,757 | `done` | 2,737 / 20 / 0 | R2 `PASS_WITH_FLAGS` / `PASS_WITH_FLAGS` / `PASS_WITH_FLAGS` · `qkawine_api_table.png` | `618fe35` |
| W3-5 | `winecellar` | `HCM,HAN,DAD` | `5_beverage_dairy` (Wine & Spirits + Riedel) | `woo_store_v1` | 1,852 × 3 | `done` | 4,794 / 762 / 0 | R2 `PASS_WITH_FLAGS` / `PASS_WITH_FLAGS` / `PASS_WITH_FLAGS` · `winecellar_api_table.png` | `8eb2cae` |
| W3-6 | `ruouvn` | `HCM,HAN,DAD` | `5_beverage_dairy` (Wine & Spirits, SP-04 130 low-price guard) | `woo_store_v1` | 2,039 × 3 | `done` | 1,875 / 4,242 / 0 | R2 `PASS_WITH_FLAGS` / `PASS_WITH_FLAGS` / `PASS_WITH_FLAGS` · `ruouvn_api_table.png` | `d94ea3d` |
