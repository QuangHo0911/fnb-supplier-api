# Báo cáo Batch 2 — Wave 2 Handoff (`6451ae4` → `5495fe1`)

- **Baseline origin/main:** `9861be7` (chưa `git push`; hiện đi trước `17` commit local tính tới commit báo cáo này)
- **Phễu gốc:** `/Users/apple/Artifacts/fnb-supplier-api/discovery_funnel_master.json` (`118` domain duy nhất)
- **Ledger tiến độ:** `plans/reports/handoff-batch2-progress.md`
- **Tổng hợp số lượng thật (sau commit `5495fe1`):**
  - Hoàn tất: **`21` NCC** (`6` baseline + `6` Wave 1 + `9` Wave 2)
  - Bỏ qua (`skipped`): **`23` NCC** (`22` ở phễu gốc + `hikarifoods` dữ liệu demo)
  - Còn lại chưa xử lý: **`74` NCC** (`25` `eligible_fast` + `49` `needs_api_discovery`) — `21 + 23 + 74 = 118` (trên tổng `95` NCC không skipped)
- **Cộng dồn 21 DB active:** **`12,386` raw = `10,846` offers + `1,466` pending + `74` discarded**, `810` `brand_slug` duy nhất, **`0` xung đột `brand_slug`**, `0` lỗi FK.
- **Ổ cứng trống:** `17Gi` / `228Gi` (trên ngưỡng dừng `< 5 GB`, chưa cần nén gzip).

---

## 1. Chưa kiểm chứng / Blocker / Rủi ro (Đưa lên đầu)

- **[UNKNOWN / NOT VERIFIED]** Tiến độ còn **`74/95` NCC chưa xử lý** (`25` `eligible_fast` + `49` `needs_api_discovery`, danh sách ở §4). Wave 2 đã dừng tại ranh giới sạch sau 9 NCC hoàn tất và commit đầy đủ để nối mạch sang Wave 3 (không bỏ sót, không đánh dấu giả).
- **[FACT — Follow-up tool]** `src/fnb_supplier_api/scripts/verify_supplier_gate.py` (`_load_expected_raw`) hiện đếm `len(data["items"])` (parent product) thay vì bung `items[].variants[]` cho snapshot Haravan (`mrrocoffee` `16 vs 164`, `organica` `191 vs 242`) và chưa nhân `len(sup_rows)` khi snapshot đa vùng có dòng `pending` (`zinfood` `118 vs 357`). Khi chạy kèm `--expected-raw <total>` đều `PASS_WITH_FLAGS rc=0`. Chưa tự sửa vì không chặn ingest; nên bổ sung ở lượt bảo trì tool riêng.
- **[FACT — Chưa gọi checkout/đặt hàng thật]** Toàn bộ checker chạy read-only; VAT hiển thị ở bước thanh toán cuối (nếu khác trang chính sách/SP) trên `biogreen`, `bactom`, `labanfood`, `mrrocoffee`, `zinfood`, `organica` được giữ `price_includes_vat=None` theo `SP-02`.
- **[FACT — Mâu thuẫn/lưu ý nguồn từ 3 checker Wave 2]:**
  - `anbinhphat`: `1868` (`Gạo Jasmine Thái`) chỉ ghi `túi 10kg` ở mô tả ngắn; `4343` (`Ion Life 1.25L`) tiêu đề `12 chai` vs mô tả `24 chai`; `7428` (`Ông Cua GI Thấp`) giá trên `163k` vs mô tả `155k`; cọc vỏ `50.000đ/vỏ`.
  - `biogreen`: `1769` biến thể rỗng (`price='0'`) đã loại; `SOURCE_DUPLICATE_TITLE_SP04=2`; tracking GTM `sdl` hiện `1.08×` (`[INFERENCE]`, không có chữ công bố VAT nên giữ `None` theo `SP-02`).
  - `bactom`: trùng SP `cà chua hà lan` (`1207` `52k` vs `188` `60k`); `BT-798` `US` vs slug `hang-vietgap`; chính sách đổi trả tự mâu thuẫn (`3 ngày` vs `24–72h`).
  - `labanfood`: `18567` (`Cá nục Nhật 500g`) ở `pending:BRAND_REQUIRED`; `18418..18421` Pizza `160g` giữ `unit='pcs', net=None` do hậu tố `/Cái`; MOQ `5kg` ở vài mã sỉ; mô tả `18567` dán nhầm `cá Basa`.
  - `queenpack`: `14` dòng `excl VAT` (7 SP) giữ `vat_rate=None` vì cụm `"chưa bao gồm vat"` đứng trước `"10%"`; `QP-M_HBT` lệch giá giữa header/spec/mô tả (`1,800`/`1,950`/`1,850₫`).
  - `kotavn`: trang `/quy-dinh-gia-ban-va-hinh-thuc-thanh-toan/` ghi `"Giá trên website chưa bao gồm VAT."` (không ghi `%` -> `price_includes_vat=False, vat_rate=None`); tồn tại địa chỉ cũ `53 Đường số 4 Chu Văn An` song song `152/15 Nguyễn Văn Thương`; catalog mode ẩn dropdown `parent=4331` (`100k–1.588k`); 3 SP pending biên (`OK` ×2, `Very Good`) giữ `brand=None` theo `SP-05`; `ANN 500gr` giữ `brand=None` theo `SP-01`; `KOTA-1657` (`Ghim Tre Trang Trí Cocktail`) đang ở `pending:kitchen_equipment`.
  - `mrrocoffee`: `0974266709` là mã Google Ads (`AW-10974266709`), **không** phải SĐT; `phin-inox-cao-cap` slug/ảnh ghi `Inox` nhưng spec ghi `Nhôm xử lý công nghệ Anode` và `origin_country=None` (mô tả có `Xuất xứ: Việt Nam`); giá sỉ MOQ `10 kg/tháng` báo qua hotline; `source_price_includes_vat = False` là biến class không dùng ở dòng 63 (payload phát `None`).
  - `zinfood`: **không** trang SP nào ghi `/kg`, `/hộp`, `/thùng` (`weight=0` trong JSON) nên giữ `unit='pcs'` trung thực (`C2/C3`); `Cá Chỉ Vàng` (`1,100,000₫`) tag `#cachivangkho` (chưa rõ giá thùng 10kg hay typo); blog bảng giá tháng 12/2026 mục 7 ghi `"0% VAT, Chưa bao gồm 5% cho HKD và cá nhân, vui lòng xác nhận lại"` và lệch giá với trang SP (`Cá Basa Filet` `48k` vs `54k/kg`, `Đuôi Trâu Ấn` `92k` vs `75k–76k/kg`); GPKD `031634189` chỉ có 9 số (nghi thiếu số); địa chỉ cũ `200/1 Bình Lợi`; chưa bóc `Allana` ở `Bắp Trâu Ấn` và 8 origin đơn nghĩa trong `body_html` (`IN`/`PL`/`KR`/`AU`); `/products/duoi-trau-an` trả 404 (thực tế `/products/duoi-trau-an-do`).
  - `organica`: chỉ còn 2 cửa hàng TP.HCM (+ 1 nhượng quyền Hạ Long; không còn HN/DAD dù trang cũ còn nhắc); `ngo-ri-6` (`300Gr = 31,500₫` vs `1Kg = 210,000₫`, khớp giá `150g` -> typo nguồn); `Trà xanh hữu cơ Mùa 120gr` ở URL cũ `/products/cha-ram-okitchent-350gr`; `Cocovie (450ml)` là dầu dừa thực phẩm (`COCOVIE FOOD`, xếp `specialty_oil`, tiêu đề `450ml` vs mô tả `260ml`).

---

## 2. Bảng 9 NCC hoàn tất trong Wave 2 (mỗi NCC = 1 commit local + 3 checker độc lập)

| # | Slug | Vai trò | Vùng | Raw | Offers | Pending | Disc | Kết quả 3 Checker | 4 bẫy giá `(a) vùng / (b) VAT / (c) đơn vị / (d) KM-MOQ` | CLI | Commit | SHA-256 DB (16 ký tự đầu) |
|---|---|---|---|---:|---:|---:|---:|---|---|---|---|---|
| 8 | `anbinhphat` | `distributor` | `HCM` | 115 | 109 | 6 | 0 | `PASS_WITH_FLAGS` (R2) | HCM / `incl` (không rõ %) / theo suffix / cọc vỏ 50k | `fnb-refresh-anbinhphat` | `6451ae4` | `d6487170f1052cde` |
| 9 | `biogreen` | `manufacturer` | `HCM,DAD` | 484 | 470 | 0 | 14 | `PASS_WITH_FLAGS` | HCM,DAD / `unknown` / simple+var / giá bậc thùng | `fnb-refresh-biogreen` | `6f24bba` | `3b37ca202e3d06b8` |
| 10 | `bactom` | `retailer` | `HAN` | 162 | 138 | 24 | 0 | `PASS_WITH_FLAGS` | HAN / `unknown` / theo gói/kg / trùng SP nguồn | `fnb-refresh-bactom` | `9d47454` | `96d1613be319da3b` |
| 11 | `labanfood` | `wholesaler` | `DAD,HAN,HCM` | 555 | 411 | 144 | 0 | `PASS_WITH_FLAGS` (R2b) | 3 kho chung giá / `unknown` / `devvn` suffix `/Kg` / MOQ 5kg | `fnb-refresh-labanfood` | `7c0e140` | `28c9ad1dc73e8ca8` |
| 13 | `queenpack` | `manufacturer` | `HAN,HCM` | 942 | 942 | 0 | 0 | `PASS_WITH_FLAGS` (R2) | HAN,HCM / 91 SP `excl` (10%/8%/None) còn lại `unknown` / 10 túi 1kg / - | `fnb-refresh-queenpack` | `b8d6e81` | `3c5540bf7ae6cc4d` |
| 14 | `kotavn` | `distributor` | `HCM` | 521 | 376 | 145 | 0 | `PASS_WITH_FLAGS` (R3) | HCM / `excl` (không rõ %) / `Lẻ` vs `Thùng` / sale -2%, `<500k` mua tại shop | `fnb-refresh-kotavn` | `1098a71` | `e039bf8c59a64e51` |
| 15 | `mrrocoffee` | `producer` | `DAD` | 164 | 164 | 0 | 0 | `PASS_WITH_FLAGS` | DAD / `unknown` / `8×10g=80g`, combo `1kg` / MOQ sỉ 10kg/tháng, sale -7% | `fnb-refresh-mrrocoffee` | `b838f59` | `48e5938297b10b1f` |
| 16 | `zinfood` | `wholesaler` | `HCM,HAN,DAD` | 357 | 318 | 39 | 0 | `PASS_WITH_FLAGS` | 3 chi nhánh chung giá / `unknown` (blog 0%/+5% HKD) / thiếu đơn vị trên SP / lệch bảng giá | `fnb-refresh-zinfood` | `94bfc29` | `c48441d009027a6d` |
| 18 | `organica` | `retailer` | `HCM` | 242 | 227 | 3 | 12 | `PASS_WITH_FLAGS` (R3) | HCM (+Hạ Long NH) / `unknown` / `1kg×5=5kg`, `ngo-ri-6` typo / `/collections/onsale` -10% | `fnb-refresh-organica` | `5495fe1` | `5f92ab28341780c4` |
| **Tổng Wave 2** | **9 NCC** | - | **HCM/HAN/DAD** | **3,542** | **3,155** | **361** | **26** | **9/9 PASS** | - | - | - | - |

---

## 3. Bằng chứng kiểm tra cuối Wave 2

- `uv run --no-sync pytest -v`: **`96 passed, 1 warning in 44.69s`** (uncached, không `|| true`, không skip).
- `python3 /Users/apple/opc/spine/public_firewall.py /Users/apple/Products/fnb-supplier-api`: **`AGENT_OK`**.
- `python3 /Users/apple/opc/spine/artifact_seal.py seal /Users/apple/Artifacts`: **`AGENT_OK: Đã niêm phong 267 file vào Artifacts/manifest.json`**.
- Quét 21 DB active: **`offers=10,846`, `pending=1,466`, `discarded=74`, `raw=12,386`, `unique_brand_slugs=810`, `conflicts={}`**.
- Strict read-only core: không sửa `hard_gates.py`, `services/ingestion.py`, `routes/*`, `scripts/_scope_guard.py`, `tests/test_mapping_guards.py`, hay 6 NCC baseline.

---

## 4. Hàng đợi Wave 3 (`74` NCC còn lại: `25` `eligible_fast` + `49` `needs_api_discovery`)

- **Đã prefetch sẵn raw JSON trên đĩa (chưa code):** `#12 ptphucthinh` (`HCM`, `418` parents = `334 variable + 84 simple`, ~44 mục F&B/HoReCa + VPP).
- **Sapo nhanh đã đo số lượng:** `#27 dalatgapstore` (`HCM`, `130` SP / `150` vars, `150/150` có giá), `#19 khonguyenlieuhanoi` (`HAN`, `602` SP / `737` vars, `732/737` có giá).
- **Haravan lớn đã đo số lượng:** `#17 danavimart` (`DAD`, `1,450` SP / `1,687` vars, `1,677` có giá).
- **Haravan/Shopify còn lại (`11`):** `homefarm`, `daohaisan`, `haisanhoanggia`, `farmersmarket`, `namanmarket`, `organicfood`, `phacheviet`, `vitaminhouse`, `dvpmarket`, `beemart`, `thtruemart`.
- **WooCommerce lớn còn lại (`10`):** `lambanhanny` (`DAD`, 813), `kenbar` (`HCM`, 999), `bianhapdanang` (`DAD`, 1058), `topdrinks` (`HAN,DAD`, 1601), `nongsandungha` (`HAN,HCM`, 1791), `thucphamplaza` (`HAN,HCM`, 2343), `dolambanhdanang` (`DAD`, 2415), `dungcubarcafe` (`HCM,HAN`, 2433), `dungculambanh` (`HCM,HAN`, 2734), `abby` (`HAN,HCM`, 4711).
- **`needs_api_discovery` (`49`):** nằm đầy đủ trong `/Users/apple/Artifacts/fnb-supplier-api/discovery_funnel_master.json`.
- *(Ghi chú: chưa `git push`; `plans/handoff-batch2-full-discovery-and-ingest.md` giữ nguyên untracked.)*
