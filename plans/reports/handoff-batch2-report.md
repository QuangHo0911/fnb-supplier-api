# Báo cáo Handoff Batch 2 — Wave 1 (fnb-supplier-api)

- **Ngày chốt:** 2026-12-30 (UTC+7)
- **Chế độ:** Full Handoff — dừng sạch sau **Wave 1 (6 NCC hoàn tất + 1 NCC skipped)** theo quy tắc bền vững xuyên phiên (`4–6 NCC/session`), sẵn sàng nối mạch Wave 2 từ `#8 anbinhphat`.
- **Baseline commit:** `9861be7` (`origin/main = 9861be7`, **chưa `git push`**).
- **HEAD trước commit báo cáo:** `9060a0b` (`feat(source): add hutrapack`).
- **Master funnel:** [`discovery_funnel_master.json`](file:///Users/apple/Artifacts/fnb-supplier-api/discovery_funnel_master.json) (194,046 bytes, SHA-256 `68a88e6a37618e13cb10c7e44092e91f672ae34b18939b36fe338683ace2d842`).
- **Progress ledger sống:** [`plans/reports/handoff-batch2-progress.md`](file:///Users/apple/Products/fnb-supplier-api/plans/reports/handoff-batch2-progress.md).
- **Bằng chứng screenshot Browser Checker 3:**
  - `phuocvihoian`: [`final_step_45.png`](file:///Users/apple/.gemini/antigravity/brain/48f86921-118c-4fe1-8ad9-69fef1b23773/browser_evidence/bdbed32c-4054-4c63-b3aa-26381e24f044/final_step_45.png)
  - `tamvietsupply`: [`final_step_20.png`](file:///Users/apple/.gemini/antigravity/brain/48f86921-118c-4fe1-8ad9-69fef1b23773/browser_evidence/e24f04fd-95f3-4a45-a4ba-6c281869805c/final_step_20.png)
  - `hlfoods`: [`final_step_16.png`](file:///Users/apple/.gemini/antigravity/brain/48f86921-118c-4fe1-8ad9-69fef1b23773/browser_evidence/c308544f-bcbb-4914-ba18-c9ad2bdf2227/final_step_16.png)
  - `haisan24h`: [`final_step_19.png`](file:///Users/apple/.gemini/antigravity/brain/48f86921-118c-4fe1-8ad9-69fef1b23773/browser_evidence/5633c6eb-fbcf-437b-8e12-69cfa4030831/final_step_19.png)
  - `tongkhonuockhoang`: [`final_step_27.png`](file:///Users/apple/.gemini/antigravity/brain/48f86921-118c-4fe1-8ad9-69fef1b23773/browser_evidence/9cb1bb2a-6604-4132-bb82-e49f28b770c0/final_step_27.png)
  - `hutrapack`: [`final_step_23.png`](file:///Users/apple/.gemini/antigravity/brain/48f86921-118c-4fe1-8ad9-69fef1b23773/browser_evidence/f1dcc216-f951-447c-8c2e-19b912eddff8/final_step_23.png)

---

## 1. Phễu mở rộng, Ma trận độ phủ (7 ngành × 3 TP) & Bảng NCC hoàn tất

### 1.1 Tổng quan phễu `discovery_funnel_master.json`

- **Tổng domain duy nhất đã kiểm tra:** **118** (kế thừa `24` từ `discovery_funnel_batch1.json` + `94` domain mới; trùng loại bỏ: **`0`**).
- **Phân loại gốc tại Pha 1:** `completed_baseline=6`, `eligible_fast=41`, `slow_crawl_queued=0`, `needs_api_discovery=49`, `skipped=22`.
- **Phân loại sau Pha 2 Wave 1:** `completed_baseline=6`, `batch2_wave1_done=6`, `skipped=23` (thêm `hikarifoods` do dữ liệu demo WooCommerce), `eligible_fast` còn `chua_toi_luot=34`, `slow_crawl_queued=0`, `needs_api_discovery=49`, `BLOCKED=0`.
- **Vai trò trên toàn phễu (118 domain):** `retailer=41`, `wholesaler=31`, `distributor=20`, `manufacturer=18`, `producer=8`.
- **Xác minh lại `robots.txt` / `Crawl-delay` theo RFC 9309 (sửa lệch Batch 1):** `Crawl-delay: 10` ở `thucphamplaza`, `farmersmarket`, `homefarm`, `phacheviet`, `beemart` nằm trong block bot SEO/AI (`AhrefsBot`, `SemrushBot`, `PerplexityBot`, `meta-externalagent`), **không** nằm ở `User-agent: *`. Các rule `Disallow: /collections/*+*` / `*sort_by*` không chặn `/collections/all/products.json` hay `/products.json`. Ngược lại, `mmpro`, `gopimart`, `nguyenlieuantoan`, `mylanmart`, `thanhtieneco`, `gyomujapan`, `khonguyenlieu` có `Disallow` thật nên bị `skipped`.

### 1.2 Ma trận độ phủ 7 ngành × 3 thành phố (`tổng (baseline / eligible_fast / needs_api_discovery / skipped)`)

| Ngành | HCM | HAN | DAD |
|---|---|---|---|
| Rau củ quả tươi, nấm, rau thơm | 15 (1 / 6 / 7 / 1) | 13 (1 / 3 / 7 / 2) | 11 (0 / 3 / 6 / 2) |
| Thịt tươi/đông lạnh & hải sản | 24 (1 / 5 / 14 / 4) | 21 (2 / 4 / 12 / 3) | 14 (2 / 3 / 6 / 3) |
| Đồ khô (gạo, mì/nui, đậu/hạt, bột, đồ hộp, rong biển) | 22 (1 / 7 / 12 / 2) | 18 (2 / 4 / 10 / 2) | 19 (1 / 3 / 10 / 5) |
| Gia vị, sốt, dầu ăn, muối/đường/nước mắm | 24 (1 / 5 / 15 / 3) | 16 (2 / 3 / 9 / 2) | 16 (1 / 4 / 7 / 4) |
| Đồ uống & sữa/bơ/phô mai | 33 (3 / 12 / 15 / 3) | 19 (2 / 7 / 8 / 2) | 20 (2 / 6 / 9 / 3) |
| Nguyên liệu pha chế & làm bánh | 13 (2 / 9 / 1 / 1) | 9 (0 / 6 / 2 / 1) | 5 (1 / 2 / 1 / 1) |
| Vật tư, dụng cụ & bao bì F&B | 27 (3 / 12 / 6 / 6) | 18 (1 / 8 / 3 / 6) | 12 (1 / 3 / 3 / 5) |

*(Ghi chú: Một NCC đa ngành/đa TP được tính vào tất cả các ô tương ứng; số lượng ở bảng phản ánh phân loại gốc của `discovery_funnel_master.json`, trước khi `hikarifoods` bị chuyển sang `skipped` ở Pha 2.)*

### 1.3 Bảng 12 NCC đã nạp (6 baseline cũ + 6 Batch 2 Wave 1)

**Tổng hợp 12 DB (kiểm trực tiếp `?mode=ro`):** **`8,844` raw = `7,691` offers (`1:1` `offer_price_history`) + `1,105` pending (`ingestion_quarantine`) + `48` discarded (`NON_FNB_DISCARDED`)**, **`0` lỗi FK**, **`685` `brand_slug` duy nhất**, **`0` xung đột alias/slug**.

| Nhóm | Slug | Tên nhà cung cấp | Vai trò | Vùng | Live / Raw | Accepted | Pending | Discarded | Lệnh CLI | Commit local |
|---|---|---|---|---|---:|---:|---:|---:|---|---|
| Baseline | `kamereo` | Kamereo | `distributor` | HCM, HAN | 4,155 | 4,086 | 69 | 0 | `fnb-refresh-kamereo` | `9861be7` (cũ) |
| Baseline | `foodlife` | Foodlife | `distributor` | DAD | 560 | 421 | 139 | 0 | `fnb-refresh-foodlife` | `9861be7` (cũ) |
| Baseline | `topvietfood` | TopVietFood | `wholesaler` | DAD | 156 | 145 | 11 | 0 | `fnb-refresh-topvietfood` | `9861be7` (cũ) |
| Baseline | `cloudmart` | CloudMart | `distributor` | DAD, HCM | 1,860 | 1,510 | 336 | 14 | `fnb-refresh-cloudmart` | `9861be7` (cũ) |
| Baseline | `hifood` | HiFood | `retailer` | HAN | 471 | 465 | 5 | 1 | `fnb-refresh-hifood` | `9861be7` (cũ) |
| Baseline | `vinbar` | Vinbar | `wholesaler` | HCM | 1,223 | 683 | 507 | 33 | `fnb-refresh-vinbar` | `9861be7` (cũ) |
| Wave 1 | `phuocvihoian` | Phước Vị Hội An | `producer` | DAD | 12 | 12 | 0 | 0 | `fnb-refresh-phuocvihoian` | `033dcdc` |
| Wave 1 | `tamvietsupply` | Công ty TNHH Thương Mại MITC (Tâm Việt Supply) | `distributor` | HCM | 35 | 25 | 10 | 0 | `fnb-refresh-tamvietsupply` | `eefeb3d` |
| Wave 1 | `hlfoods` | Hoàng Linh Foods (HLFoods) | `retailer` | DAD | 36 | 15 | 21 | 0 | `fnb-refresh-hlfoods` | `e804fcf` |
| Wave 1 | `haisan24h` | Công ty TNHH Hải Sản 24H | `retailer` | HAN | 54 | 51 | 3 | 0 | `fnb-refresh-haisan24h` | `99f83cf` |
| Wave 1 | `tongkhonuockhoang` | Công ty TNHH Thương Mại và Dịch Vụ Sơn Hùng Phát | `wholesaler` | HAN | 63 | 59 | 4 | 0 | `fnb-refresh-tongkhonuockhoang` | `a4da773` |
| Wave 1 | `hutrapack` | Công ty TNHH Sản Xuất & Thương Mại HUTRAPACK | `manufacturer` | HCM, HAN, DAD | 219 (73×3) | 219 | 0 | 0 | `fnb-refresh-hutrapack` | `9060a0b` |
| **Tổng** | **12 NCC** | — | **5 vai trò** | **HCM, HAN, DAD** | **8,844** | **7,691** | **1,105** | **48** | — | **6 commit mới** |

### 1.4 Kết quả 3 Checker độc lập & 4 bẫy giá `(a)(b)(c)(d)` cho 6 NCC Wave 1

| Slug | C1 (Live API) | C2 (DB 100%) | C3 (Browser) | (a) Vùng/chi nhánh | (b) Thuế VAT | (c) Quy cách vs đơn vị bán | (d) Giá gốc vs KM / MOQ / báo giá |
|---|---|---|---|---|---|---|---|
| `phuocvihoian` | PASS (re-verified) | PASS (sau re-export JSON/MD) | PASS (8 trang) | 1 cửa hàng online; `/lien-he/` ghi `Xã Đại Lộc, TP. Đà Nẵng` (sáp nhập 2025), footer còn `Quảng Nam` | Không công bố (`unknown`, `unit_price=None`, 12/12 có `source_raw_price`) | `bottle`/`pack`/`combo`; sửa lỗi ảnh vs mô tả ghi nhận ở mục 3 | `PVHA-2924` tính `235,000₫` vs slug/body `239k`; không có giá bậc sỉ |
| `tamvietsupply` | PASS (Round 2) | PASS (Round 2) | PASS (8 trang) | 1 vùng `HCM` (`/contact/`; `/lien-he/` 404) | Homepage ghi "đầy đủ hóa đơn VAT" nhưng không rõ incl/excl hay % (`unknown`, 25/25 `source_raw_price`) | Sửa `GOOEXSOF` `20.0 l`, tách brand khỏi origin ở 6 SKU; nhãn `Can 20kg (18.75L)` dùng lại cho cả bột 20kg | 2 simple + 25 variable = 33 biến thể (`35` SKU); 3 ngưỡng freeship mâu thuẫn |
| `hlfoods` | PASS (Round 2) | PASS (Round 2) | PASS (8 trang) | 2 chi nhánh DAD (`92 Trần Huy Liệu` làm primary; `33 Đỗ Đăng Tuyển` ghi ở mục 3) | Không công bố (`unknown`, 15/15 `source_raw_price`) | Sửa `HLF-1813` (`pack, 100.0 g, VN`), `01` (`VN`), `HLF-1991` (`origin=None`) | 6/6 SP kiểm tra trực quan đang `Hết hàng`; 13 SP nhãn retailer `Hoàng Linh Foods` giữ pending |
| `haisan24h` | PASS (Round 2) | PASS (Round 2) | PASS (8 trang) | 1 vùng `HAN` (`106 Khương Đình`) | Bán lẻ `unknown`; sỉ `>=10kg` hỗ trợ xuất hóa đơn VAT (`50` có giá, `1` `no_price`) | Sửa `HS24-1316` -> `frozen_seafood_bulk`, `HS24-2523` -> `processed_seafood` (pending), `HS24-2317` `origin=None` | Chế độ catalog báo giá Zalo; `HS24-2916` (`Cua tuyết`) `price=0` nhưng prose ghi `1.300.000đ/kg`; cua nguyên con tính theo cân |
| `tongkhonuockhoang` | PASS (Round 2) | PASS (Round 2) | PASS (13 trang) | 1 vùng `HAN` (`104 Nhà D7 Thành Công`) | Chỉ `TKNK-1033`/`1038` (`Revive`) ghi "đã bao gồm thuế" (`included_vat`, `vat_rate=None`); 61/63 `unknown` (`51` có giá, `8` `no_price`) | Sửa `1033`/`1038` (`12l`/`9.36l`), `385` (`12l`), `384` (`None`), `575` (`7.92l`), `596` (`18l`), `397` (`18l`, `VN`) | Nhiều copy-paste nguồn (mục 3); 4 SP `TKNK-694/696/702/731` pending `UNKNOWN_CATEGORY_MISSING_BRAND` |
| `hutrapack` | PASS (0/219 lệch) | PASS (10/10, 12 DB) | PASS (9 trang) | 3 chi nhánh `HCM` + `HAN` + `DAD` (cùng 73 SP × 3 = `219`, dùng chung hotline) | Hỗ trợ xuất VAT nhưng không công bố incl/excl hay % (`unknown`, `45` có giá, `174` `no_price`) | `HG-PACK-01`: `net_content=None` toàn bộ 219 dòng ly/tô/ống hút/khăn; loại GPKD `0319614685` khỏi phone | Quote-gated `1,000–5,000` SP; bảng giá sỉ `/to-giay-750ml/` có cột đôi `1.08×` không nhãn và lệch header (mục 3) |

*(Ghi chú kỹ thuật: mọi DB Wave 1 đều đã chạy kiểm chứng idempotency live `--limit 25`, `dry-run`, `--limit 0` trả exit code `2`, và `export_artifacts.py` sau lần chạy idempotency cuối để DB ↔ JSON ↔ MD khớp 0 sai lệch. Tất cả đều sử dụng `scripts/_scope_guard.py`, `adapters/base.py`, không sửa code lõi.)*

### 1.5 Đường dẫn & SHA-256 Artifact (`/Users/apple/Artifacts/fnb-supplier-api/`)

| Tệp artifact | Kích thước (bytes) | SHA-256 |
|---|---:|---|
| [`discovery_funnel_master.json`](file:///Users/apple/Artifacts/fnb-supplier-api/discovery_funnel_master.json) | 194,046 | `68a88e6a37618e13cb10c7e44092e91f672ae34b18939b36fe338683ace2d842` |
| [`phuocvihoian/phuocvihoian_canonical_offers.json`](file:///Users/apple/Artifacts/fnb-supplier-api/phuocvihoian/phuocvihoian_canonical_offers.json) | 22,997 | `a3ad82656e50f88678ad303256ee9b3844c3027595acc38004bd0007523a65ba` |
| [`phuocvihoian/phuocvihoian_latest_raw.json`](file:///Users/apple/Artifacts/fnb-supplier-api/phuocvihoian/phuocvihoian_latest_raw.json) | 163,598 | `47993c92eeb885e03f8367878f663ca34788479695b97bf5812f20d69e024d70` |
| [`phuocvihoian/phuocvihoian_preview.db`](file:///Users/apple/Artifacts/fnb-supplier-api/phuocvihoian/phuocvihoian_preview.db) | 196,608 | `3134806410bdab9925fa1c8024d85ee21b37ac4c065bc43883cd7b7dd2a78740` |
| [`phuocvihoian/phuocvihoian_products_table.md`](file:///Users/apple/Artifacts/fnb-supplier-api/phuocvihoian/phuocvihoian_products_table.md) | 4,114 | `92f2b2c599faa917879d4621127825382e399bff1866bd053b8dccba1905c95e` |
| [`phuocvihoian/phuocvihoian_quarantine.json`](file:///Users/apple/Artifacts/fnb-supplier-api/phuocvihoian/phuocvihoian_quarantine.json) | 2 | `4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945` |
| [`phuocvihoian/phuocvihoian_raw.json`](file:///Users/apple/Artifacts/fnb-supplier-api/phuocvihoian/phuocvihoian_raw.json) | 178,711 | `40c3cf47fcdcb07420be34c95cbc7a2c5e5e82b08d82adb16e441addd1941fc8` |
| [`tamvietsupply/tamvietsupply_canonical_offers.json`](file:///Users/apple/Artifacts/fnb-supplier-api/tamvietsupply/tamvietsupply_canonical_offers.json) | 50,284 | `b4c13c834c65148b9b17c3a896189fb9ff0461f56f29ee888bd80f81a2a6551b` |
| [`tamvietsupply/tamvietsupply_latest_raw.json`](file:///Users/apple/Artifacts/fnb-supplier-api/tamvietsupply/tamvietsupply_latest_raw.json) | 485,151 | `d8b04affb838f6f8c5af7225d0f57966fca918514adffe468d0d728cc520087f` |
| [`tamvietsupply/tamvietsupply_preview.db`](file:///Users/apple/Artifacts/fnb-supplier-api/tamvietsupply/tamvietsupply_preview.db) | 266,240 | `e040b840f5e64497a7ea764c51aa1f0a94aeed4dd91e96c8635b52e7994e9c4e` |
| [`tamvietsupply/tamvietsupply_products_table.md`](file:///Users/apple/Artifacts/fnb-supplier-api/tamvietsupply/tamvietsupply_products_table.md) | 8,636 | `9ca57bde0797655f13eec18a0dc8c5fce3270d83d44b4ddf8802b8ed5d5ff1b7` |
| [`tamvietsupply/tamvietsupply_quarantine.json`](file:///Users/apple/Artifacts/fnb-supplier-api/tamvietsupply/tamvietsupply_quarantine.json) | 28,827 | `6e9d9e7f3312d071f3fb559c7f7be203d9e3746036125fe9e74cdba8e76894bc` |
| [`tamvietsupply/tamvietsupply_raw.json`](file:///Users/apple/Artifacts/fnb-supplier-api/tamvietsupply/tamvietsupply_raw.json) | 570,189 | `5fb1a89c874be5b54ecefbb463b6213cbdc14ea2bebda1d6f313e6c8fe55bb5b` |
| [`hlfoods/hlfoods_canonical_offers.json`](file:///Users/apple/Artifacts/fnb-supplier-api/hlfoods/hlfoods_canonical_offers.json) | 24,969 | `0ea3ed65bbfaf33fe190dffc53d3c0f3cf69990e2e0b7e8e06a88fe7ec65f472` |
| [`hlfoods/hlfoods_latest_raw.json`](file:///Users/apple/Artifacts/fnb-supplier-api/hlfoods/hlfoods_latest_raw.json) | 332,475 | `6b652b88f5d970ee3d2d2977fd3929ec1433fb4a24814df64016d330571eeb75` |
| [`hlfoods/hlfoods_preview.db`](file:///Users/apple/Artifacts/fnb-supplier-api/hlfoods/hlfoods_preview.db) | 237,568 | `769335842bd3ad53af2fd06a9d1118a615f88b1bb3ec7a2f33a3b606f9bd9e6e` |
| [`hlfoods/hlfoods_products_table.md`](file:///Users/apple/Artifacts/fnb-supplier-api/hlfoods/hlfoods_products_table.md) | 2,728 | `5e155033286ab2b4fb987f377eb76a75d8a240a7a54b0352be9bd83eda89d0db` |
| [`hlfoods/hlfoods_quarantine.json`](file:///Users/apple/Artifacts/fnb-supplier-api/hlfoods/hlfoods_quarantine.json) | 54,523 | `15477d6caf703a4d21e0c4fea6189d70c0938473b8d0c5de1735d317166000ee` |
| [`hlfoods/hlfoods_raw.json`](file:///Users/apple/Artifacts/fnb-supplier-api/hlfoods/hlfoods_raw.json) | 371,796 | `f545545910b687ea938e91148641752cbfc37f0a9cfc768806aa8b000dd8be0e` |
| [`haisan24h/haisan24h_canonical_offers.json`](file:///Users/apple/Artifacts/fnb-supplier-api/haisan24h/haisan24h_canonical_offers.json) | 87,584 | `e87af0300f0fa0e2e87e3ed50e2b4d9cc1f79192fe5e20cf26a575ecc69e7b43` |
| [`haisan24h/haisan24h_latest_raw.json`](file:///Users/apple/Artifacts/fnb-supplier-api/haisan24h/haisan24h_latest_raw.json) | 1,632,899 | `0e9b74e6c74f3f2042cb2c6b68b842e080cd0820b00fd8c821d6dfee94b88ebc` |
| [`haisan24h/haisan24h_preview.db`](file:///Users/apple/Artifacts/fnb-supplier-api/haisan24h/haisan24h_preview.db) | 229,376 | `0173b35f1cde738f1e247cfc7aae478f85e659a958eae5c71694fa121e350dc8` |
| [`haisan24h/haisan24h_products_table.md`](file:///Users/apple/Artifacts/fnb-supplier-api/haisan24h/haisan24h_products_table.md) | 9,369 | `b81fc3131913e6a5aa83990d1fc5a3183ce06c1adfa29ce05bef0520eb00bae7` |
| [`haisan24h/haisan24h_quarantine.json`](file:///Users/apple/Artifacts/fnb-supplier-api/haisan24h/haisan24h_quarantine.json) | 7,699 | `ae53037214e055eeff81f1f52134143be5d47114a63dca3c7da5df068fe72ebf` |
| [`haisan24h/haisan24h_raw.json`](file:///Users/apple/Artifacts/fnb-supplier-api/haisan24h/haisan24h_raw.json) | 1,741,452 | `d5cadf357747dc2a8455556041d3b5bb6e8a70bd2a8529e45010d6dfdefe9ff8` |
| [`tongkhonuockhoang/tongkhonuockhoang_canonical_offers.json`](file:///Users/apple/Artifacts/fnb-supplier-api/tongkhonuockhoang/tongkhonuockhoang_canonical_offers.json) | 106,297 | `04fc756a62b1f295155bf93a2234bdd7fe879db88cd63539d333bd06fd61451d` |
| [`tongkhonuockhoang/tongkhonuockhoang_latest_raw.json`](file:///Users/apple/Artifacts/fnb-supplier-api/tongkhonuockhoang/tongkhonuockhoang_latest_raw.json) | 270,919 | `220a346da1cb41be07067dc4df0b92551df79b698dd25260b2f6af7a0b179639` |
| [`tongkhonuockhoang/tongkhonuockhoang_preview.db`](file:///Users/apple/Artifacts/fnb-supplier-api/tongkhonuockhoang/tongkhonuockhoang_preview.db) | 258,048 | `58357ab1ccc3e2b28592dda35563647925c487d57c7e5daa5d66e03c0a48a1c8` |
| [`tongkhonuockhoang/tongkhonuockhoang_products_table.md`](file:///Users/apple/Artifacts/fnb-supplier-api/tongkhonuockhoang/tongkhonuockhoang_products_table.md) | 12,895 | `12c27f1d8d14e4df413f678c811c1c7b83dbf6d78aa8676fef788211242404c6` |
| [`tongkhonuockhoang/tongkhonuockhoang_quarantine.json`](file:///Users/apple/Artifacts/fnb-supplier-api/tongkhonuockhoang/tongkhonuockhoang_quarantine.json) | 11,828 | `3b435f71fa70f8dd8be083bdeb123b59705665b633c5a7fffeb1e5438b293b93` |
| [`tongkhonuockhoang/tongkhonuockhoang_raw.json`](file:///Users/apple/Artifacts/fnb-supplier-api/tongkhonuockhoang/tongkhonuockhoang_raw.json) | 311,004 | `f20993887da01282efffab5faf5d7cb0bfe8a36eb4eb442b8872dc46f49c6c0a` |
| [`hutrapack/hutrapack_canonical_offers.json`](file:///Users/apple/Artifacts/fnb-supplier-api/hutrapack/hutrapack_canonical_offers.json) | 385,092 | `38348732bb6fa33b02b788bf43163d3fa480a244dde6984e0e6c049dc213aa02` |
| [`hutrapack/hutrapack_latest_raw.json`](file:///Users/apple/Artifacts/fnb-supplier-api/hutrapack/hutrapack_latest_raw.json) | 469,127 | `6c47b3d20946f16ebb325a739c3c8d24b925b7ecce570fa439127b937fab1931` |
| [`hutrapack/hutrapack_preview.db`](file:///Users/apple/Artifacts/fnb-supplier-api/hutrapack/hutrapack_preview.db) | 454,656 | `3c5d33c2148ce8f9605d9c245ef404f452a9060a50828b9c39642c077ae3862f` |
| [`hutrapack/hutrapack_products_table.md`](file:///Users/apple/Artifacts/fnb-supplier-api/hutrapack/hutrapack_products_table.md) | 41,260 | `d1bb24b36a45481d63bf252b023e18edbdce8388df8b964b50240f2c14620823` |
| [`hutrapack/hutrapack_quarantine.json`](file:///Users/apple/Artifacts/fnb-supplier-api/hutrapack/hutrapack_quarantine.json) | 2 | `4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945` |
| [`hutrapack/hutrapack_raw.json`](file:///Users/apple/Artifacts/fnb-supplier-api/hutrapack/hutrapack_raw.json) | 621,734 | `afb9658835f20d7d6815bd126fd67e5ec85da3763ca27afc7704a11050fa9ed6` |

---

## 2. Chưa làm gì & Website bị bỏ qua

### 2.1 `slow_crawl_queued` (`0` domain)

Không có domain nào rơi vào `slow_crawl_queued` sau khi sửa thuật toán đọc `robots.txt` theo RFC 9309.

### 2.2 Danh sách đầy đủ `skipped` (23 domain)

| Slug | URL | Thành phố | Lý do chính xác |
|---|---|---|---|
| `24hseafood` | https://24hseafood.com | HCM,HAN | no_public_price (0/10 > 0) |
| `bep36` | https://bep36.com | HCM,HAN,DAD | cloudflare_or_captcha |
| `cholimexfood` | https://cholimexfood.com.vn | HCM | no_public_price (0/10 > 0) |
| `cocgiayhanoi` | https://cocgiayhanoi.com.vn | HAN | no_public_price (0/10 > 0) |
| `cogigroup` | https://www.cogigroup.vn | HCM | no_public_price (0/10 > 0) |
| `f5fruitshop` | https://f5fruitshop.vn | HAN | no_public_price (0/10 > 0) |
| `foodandy` | https://foodandy.vn | HCM,HAN | no_public_price (0/10 > 0) |
| `giadamarket` | https://giadamarket.vn | DAD | no_public_price (0/10 > 0) |
| `giatruongphuc` | https://giatruongphuc.com.vn | DAD | no_public_price (0/10 > 0) |
| `gopimart` | https://gopimart.io.vn | DAD | robots.txt: User-agent * Disallow /api/ |
| `gyomujapan` | https://gyomujapan.vn | HAN,HCM,DAD | robots.txt: Disallow: / |
| `hikarifoods` | https://hikarifoods.vn | DAD | demo/placeholder WooCommerce data (phát hiện ở Pha 2: Chewable Vitamins, Bodycare Femigel, Manuca Honey, giá dạng USD 18–70, không phải catalog F&B VN) |
| `hoachatdanang` | https://hoachatdanang.vn | DAD | no_public_price (0/10 > 0) |
| `inlynhuagiare` | https://inlynhuagiare.vn | HCM,HAN,DAD | no_public_price (0/10 > 0) |
| `khonguyenlieu` | https://khonguyenlieu.net | HAN | robots.txt (Batch 1: Disallow: /wp-json/ & /?rest_route=) |
| `mmpro` | https://mmpro.vn | HCM,HAN,DAD | robots.txt: User-Agent * Disallow /catalog/, /api/, Crawl-delay: 10 |
| `mylanmart` | https://mylanmart.vn | HAN | robots.txt: User-agent * Disallow /catalog/ |
| `nguyenlieuantoan` | https://nguyenlieuantoan.com | HCM | robots.txt: User-agent * Disallow /api/ |
| `rauxanhdanang` | https://rauxanhdanang.com | DAD | no_public_price (0/10 > 0) |
| `thanhtieneco` | https://thanhtieneco.com | HCM | robots.txt: Disallow /wp-json/ |
| `thegioigiay` | https://thegioigiay.net | HCM,HAN,DAD | no_public_price (0/10 > 0) |
| `thucphamdanang` | https://thucphamdanang.vn | DAD | no_public_price (0/10 > 0) |
| `xuanhafood` | https://xuanhafood.com.vn | DAD | no_public_price (Batch 1: sampled WooCommerce prices are '0', total=35) |

### 2.3 Danh sách `eligible_fast` chưa tới lượt — `chua_toi_luot` (34 domain)

| # | Slug | URL | Thành phố | Ngành | API phát hiện | Trạng thái |
|---:|---|---|---|---|---|---|
| 8 | `anbinhphat` | https://anbinhphat.com | HCM | 5_beverage_dairy | `[{'type': 'woo_store_v1', 'endpoint': 'https://anbinhphat.com/wp-json/wc/store/v1/products', 'est_total': 115, 'est_pages_100': 2, 'sample_count': 10, 'sample_price_pos': 10, 'currency': 'VND', 'wp_total_pages_10': '12'}]` | `chua_toi_luot` |
| 9 | `biogreen` | https://biogreen.com.vn | HCM,DAD | 7_supplies_packaging | `[{'type': 'woo_store_v1', 'endpoint': 'https://biogreen.com.vn/wp-json/wc/store/v1/products', 'est_total': 128, 'est_pages_100': 2, 'sample_count': 10, 'sample_price_pos': 5, 'currency': 'VND', 'wp_total_pages_10': '13'}]` | `chua_toi_luot` |
| 10 | `bactom` | https://bactom.com | HAN | 1_fresh_produce,2_meat_seafood,3_dry_goods | `[{'type': 'woo_store_v1', 'endpoint': 'https://bactom.com/wp-json/wc/store/v1/products', 'est_total': 162, 'est_pages_100': 2, 'sample_count': 10, 'sample_price_pos': 6, 'currency': 'VND', 'wp_total_pages_10': '17'}]` | `chua_toi_luot` |
| 11 | `labanfood` | https://labanfood.com | DAD | 2_meat_seafood | `[{'type': 'woo_store_v1', 'endpoint': 'https://labanfood.com/wp-json/wc/store/v1/products', 'est_total': 184, 'est_pages_100': 2, 'sample_count': 10, 'sample_price_pos': 8, 'currency': 'VND', 'wp_total_pages_10': '19'}]` | `chua_toi_luot` |
| 12 | `ptphucthinh` | https://ptphucthinh.com | HAN,HCM | 7_supplies_packaging | `[{'type': 'woo_store_v1', 'endpoint': 'https://ptphucthinh.com/wp-json/wc/store/v1/products', 'est_total': 418, 'est_pages_100': 5, 'sample_count': 10, 'sample_price_pos': 10, 'currency': 'VND', 'wp_total_pages_10': '42'}]` | `chua_toi_luot` |
| 13 | `queenpack` | https://www.queenpack.com.vn | HAN | 7_supplies_packaging | `[{'type': 'woo_store_v1', 'endpoint': 'https://queenpack.com.vn/wp-json/wc/store/v1/products', 'est_total': 471, 'est_pages_100': 5, 'sample_count': 10, 'sample_price_pos': 9, 'currency': 'VND', 'wp_total_pages_10': '48'}]` | `chua_toi_luot` |
| 14 | `kotavn` | https://kotavn.com | HCM | 6_barista_baking,7_supplies_packaging | `[{'type': 'woo_store_v1', 'endpoint': 'https://kotavn.com/wp-json/wc/store/v1/products', 'est_total': 520, 'est_pages_100': 6, 'sample_count': 10, 'sample_price_pos': 10, 'currency': 'VND', 'wp_total_pages_10': '52'}]` | `chua_toi_luot` |
| 15 | `mrrocoffee` | https://mrrocoffee.vn | DAD | 5_beverage_dairy | `[{'type': 'haravan_collections_json', 'endpoint': 'https://mrrocoffee.vn/collections/all/products.json', 'est_total': None, 'sample_count': 10, 'sample_price_pos': 10}]` | `chua_toi_luot` |
| 16 | `zinfood` | https://zinfood.com | HAN,DAD,HCM | 2_meat_seafood | `[{'type': 'haravan_collections_json', 'endpoint': 'https://zinfood.com/collections/all/products.json', 'est_total': None, 'sample_count': 10, 'sample_price_pos': 5}]` | `chua_toi_luot` |
| 17 | `danavimart` | https://danavimart.vn | DAD | 1_fresh_produce,2_meat_seafood,3_dry_goods,4_seasonings_oil,5_beverage_dairy | `[{'type': 'haravan_collections_json', 'endpoint': 'https://danavimart.vn/collections/all/products.json', 'est_total': None, 'sample_count': 10, 'sample_price_pos': 7}]` | `chua_toi_luot` |
| 18 | `organica` | https://www.organica.vn | HCM,HAN,DAD | 1_fresh_produce,3_dry_goods,4_seasonings_oil,5_beverage_dairy | `[{'type': 'haravan_collections_json', 'endpoint': 'https://organica.vn/collections/all/products.json', 'est_total': None, 'sample_count': 10, 'sample_price_pos': 10}]` | `chua_toi_luot` |
| 19 | `khonguyenlieuhanoi` | https://khonguyenlieuhanoi.com | HAN | 6_barista_baking,7_supplies_packaging | `[{'type': 'collections_products_json', 'endpoint': 'https://khonguyenlieuhanoi.com/collections/all/products.json', 'est_total': None, 'sample_count': 10, 'sample_price_pos': 10}]` | `chua_toi_luot` |
| 20 | `lambanhanny` | https://lambanhanny.com | DAD | 6_barista_baking | `[{'type': 'woo_store_v1', 'endpoint': 'https://lambanhanny.com/wp-json/wc/store/v1/products', 'est_total': 813, 'est_pages_100': 9, 'sample_count': 10, 'sample_price_pos': 10, 'currency': 'VND', 'wp_total_pages_10': '82'}]` | `chua_toi_luot` |
| 21 | `kenbar` | https://kenbar.vn | HCM | 6_barista_baking,7_supplies_packaging | `[{'type': 'woo_store_v1', 'endpoint': 'https://kenbar.vn/wp-json/wc/store/v1/products', 'est_total': 999, 'est_pages_100': 10, 'sample_count': 10, 'sample_price_pos': 10, 'currency': 'VND', 'wp_total_pages_10': '100'}]` | `chua_toi_luot` |
| 22 | `bianhapdanang` | https://bianhapdanang.com | DAD | 5_beverage_dairy | `[{'type': 'woo_store_v1', 'endpoint': 'https://bianhapdanang.com/wp-json/wc/store/v1/products', 'est_total': 1058, 'est_pages_100': 11, 'sample_count': 10, 'sample_price_pos': 10, 'currency': 'VND', 'wp_total_pages_10': '106'}]` | `chua_toi_luot` |
| 23 | `topdrinks` | https://topdrinks.vn | HAN,DAD | 5_beverage_dairy | `[{'type': 'woo_store_v1', 'endpoint': 'https://topdrinks.vn/wp-json/wc/store/v1/products', 'est_total': 1601, 'est_pages_100': 17, 'sample_count': 10, 'sample_price_pos': 10, 'currency': 'VND', 'wp_total_pages_10': '161'}]` | `chua_toi_luot` |
| 24 | `nongsandungha` | https://nongsandungha.com | HAN,HCM | 1_fresh_produce,3_dry_goods,4_seasonings_oil | `[{'type': 'woo_store_v1', 'endpoint': 'https://nongsandungha.com/wp-json/wc/store/v1/products', 'est_total': 1791, 'est_pages_100': 18, 'sample_count': 10, 'sample_price_pos': 10, 'currency': 'VND', 'wp_total_pages_10': '180'}]` | `chua_toi_luot` |
| 25 | `thucphamplaza` | https://thucphamplaza.com | HAN,HCM | 3_dry_goods,4_seasonings_oil,5_beverage_dairy,6_barista_baking | `[{'type': 'woo_store_v1', 'endpoint': 'https://thucphamplaza.com/wp-json/wc/store/v1/products', 'est_total': 2343, 'est_pages_100': 24, 'sample_count': 10, 'sample_price_pos': 10, 'currency': 'VND', 'wp_total_pages_10': '235'}]` | `chua_toi_luot` |
| 26 | `homefarm` | https://homefarm.vn | HCM,HAN | 2_meat_seafood | `[{'type': 'haravan_collections_json', 'endpoint': 'https://homefarm.vn/collections/all/products.json', 'est_total': None, 'sample_count': 10, 'sample_price_pos': 10}]` | `chua_toi_luot` |
| 27 | `dalatgapstore` | https://dalatgapstore.com | HCM | 1_fresh_produce | `[{'type': 'collections_products_json', 'endpoint': 'https://dalatgapstore.com/collections/all/products.json', 'est_total': None, 'sample_count': 10, 'sample_price_pos': 10}]` | `chua_toi_luot` |
| 28 | `daohaisan` | https://daohaisan.vn | HCM | 2_meat_seafood | `[{'type': 'haravan_collections_json', 'endpoint': 'https://daohaisan.vn/collections/all/products.json', 'est_total': None, 'sample_count': 10, 'sample_price_pos': 10}]` | `chua_toi_luot` |
| 29 | `haisanhoanggia` | https://haisanhoanggia.com | HCM | 2_meat_seafood | `[{'type': 'haravan_collections_json', 'endpoint': 'https://haisanhoanggia.com/collections/all/products.json', 'est_total': None, 'sample_count': 10, 'sample_price_pos': 10}]` | `chua_toi_luot` |
| 30 | `farmersmarket` | https://farmersmarket.vn | HCM | 1_fresh_produce,2_meat_seafood,3_dry_goods,5_beverage_dairy | `[{'type': 'haravan_collections_json', 'endpoint': 'https://farmersmarket.vn/collections/all/products.json', 'est_total': None, 'sample_count': 10, 'sample_price_pos': 10}]` | `chua_toi_luot` |
| 31 | `namanmarket` | https://namanmarket.com | HCM | 1_fresh_produce,3_dry_goods,4_seasonings_oil,5_beverage_dairy | `[{'type': 'haravan_collections_json', 'endpoint': 'https://namanmarket.com/collections/all/products.json', 'est_total': None, 'sample_count': 10, 'sample_price_pos': 10}]` | `chua_toi_luot` |
| 32 | `organicfood` | https://organicfood.vn | HCM | 1_fresh_produce,3_dry_goods,4_seasonings_oil,5_beverage_dairy | `[{'type': 'haravan_collections_json', 'endpoint': 'https://organicfood.vn/collections/all/products.json', 'est_total': None, 'sample_count': 10, 'sample_price_pos': 10}]` | `chua_toi_luot` |
| 33 | `phacheviet` | https://phacheviet.com | HCM | 5_beverage_dairy,6_barista_baking,7_supplies_packaging | `[{'type': 'haravan_collections_json', 'endpoint': 'https://phacheviet.com/collections/all/products.json', 'est_total': None, 'sample_count': 10, 'sample_price_pos': 10}]` | `chua_toi_luot` |
| 34 | `vitaminhouse` | https://vitaminhouse.vn | HCM | 3_dry_goods,5_beverage_dairy | `[{'type': 'shopify_collections_json', 'endpoint': 'https://www.vitaminhouse.vn/collections/all/products.json', 'est_total': None, 'sample_count': 10, 'sample_price_pos': 10}]` | `chua_toi_luot` |
| 35 | `dvpmarket` | https://dvpmarket.com | HCM | 5_beverage_dairy,6_barista_baking,7_supplies_packaging | `[{'type': 'collections_products_json', 'endpoint': 'https://dvpmarket.com/collections/all/products.json', 'est_total': None, 'sample_count': 10, 'sample_price_pos': 10}]` | `chua_toi_luot` |
| 36 | `beemart` | https://beemart.vn | HAN,HCM | 5_beverage_dairy,6_barista_baking,7_supplies_packaging | `[{'type': 'collections_products_json', 'endpoint': 'https://www.beemart.vn/collections/all/products.json', 'est_total': None, 'sample_count': 10, 'sample_price_pos': 10}]` | `chua_toi_luot` |
| 37 | `dolambanhdanang` | https://dolambanhdanang.com | DAD | 6_barista_baking,7_supplies_packaging | `[{'type': 'woo_store_v1', 'endpoint': 'https://dolambanhdanang.com/wp-json/wc/store/v1/products', 'est_total': 2415, 'est_pages_100': 25, 'sample_count': 10, 'sample_price_pos': 7, 'currency': 'VND', 'wp_total_pages_10': '242'}]` | `chua_toi_luot` |
| 38 | `dungcubarcafe` | https://dungcubarcafe.com | HCM,HAN | 6_barista_baking,7_supplies_packaging | `[{'type': 'woo_store_v1', 'endpoint': 'https://dungcubarcafe.com/wp-json/wc/store/v1/products', 'est_total': 2433, 'est_pages_100': 25, 'sample_count': 10, 'sample_price_pos': 10, 'currency': 'VND', 'wp_total_pages_10': '244'}]` | `chua_toi_luot` |
| 39 | `dungculambanh` | https://dungculambanh.com.vn | HCM,HAN | 6_barista_baking,7_supplies_packaging | `[{'type': 'woo_store_v1', 'endpoint': 'https://dungculambanh.com.vn/wp-json/wc/store/v1/products', 'est_total': 2734, 'est_pages_100': 28, 'sample_count': 10, 'sample_price_pos': 10, 'currency': 'VND', 'wp_total_pages_10': '274'}]` | `chua_toi_luot` |
| 40 | `abby` | https://abby.vn | HAN,HCM | 5_beverage_dairy,6_barista_baking,7_supplies_packaging | `[{'type': 'woo_store_v1', 'endpoint': 'https://abby.vn/wp-json/wc/store/v1/products', 'est_total': 4711, 'est_pages_100': 48, 'sample_count': 10, 'sample_price_pos': 10, 'currency': 'VND', 'wp_total_pages_10': '472'}]` | `chua_toi_luot` |
| 41 | `thtruemart` | https://www.thtruemart.vn | HAN,HCM,DAD | 5_beverage_dairy | `[{'type': 'haravan_collections_json', 'endpoint': 'https://thtruemart.vn/collections/all/products.json', 'est_total': None, 'sample_count': 10, 'sample_price_pos': 10}]` | `chua_toi_luot` |

### 2.4 Danh sách `needs_api_discovery` (49 domain)

| Slug | URL | Thành phố | Ngành | Vai trò gợi ý | Ghi chú probe |
|---|---|---|---|---|---|
| `annam_gourmet` | https://annam-gourmet.com | HCM,HAN | 1_fresh_produce,2_meat_seafood,3_dry_goods,4_seasonings_oil,5_beverage_dairy | `retailer` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_han']) |
| `anphufarm` | https://www.anphufarm.com | DAD | 1_fresh_produce,3_dry_goods | `retailer` | no standard woo/haravan/sapo/shopify JSON (hints=['woo']) |
| `bachhoaxanh` | https://www.bachhoaxanh.com | HCM,DAD | 1_fresh_produce,2_meat_seafood,3_dry_goods,4_seasonings_oil,5_beverage_dairy | `retailer` | no standard woo/haravan/sapo/shopify JSON (hints=['nextjs', 'has_phone_like']) |
| `binhtayfood` | https://binhtayfood.com | HCM | 3_dry_goods,4_seasonings_oil | `manufacturer` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_hcm', 'has_phone_like']) |
| `cattuongphat` | https://cattuongphat.com.vn | DAD,HCM | 7_supplies_packaging | `manufacturer` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_dad', 'mentions_hcm', 'has_phone_like']) |
| `cleanhouse` | https://cleanhouse.com.vn | HAN,HCM | 7_supplies_packaging | `distributor` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_han', 'mentions_hcm', 'has_phone_like']) |
| `cleverfood` | https://cleverfood.com.vn | HAN | 1_fresh_produce,2_meat_seafood,3_dry_goods | `retailer` | no standard woo/haravan/sapo/shopify JSON (hints=['woo', 'sapo', 'mentions_han', 'has_phone_like']) |
| `cooponline` | https://cooponline.vn | HCM,HAN,DAD | 1_fresh_produce,2_meat_seafood,3_dry_goods,4_seasonings_oil,5_beverage_dairy | `retailer` | no standard woo/haravan/sapo/shopify JSON (hints=['nextjs', 'mentions_hcm', 'has_phone_like']) |
| `cungcaphangkho` | https://cungcaphangkho.com | HAN,HCM | 3_dry_goods,4_seasonings_oil,7_supplies_packaging | `wholesaler` | no standard woo/haravan/sapo/shopify JSON (hints=['woo', 'mentions_dad', 'mentions_han', 'mentions_hcm', 'has_phone_like']) |
| `dhfoods` | https://dhfoods.com.vn | HCM | 4_seasonings_oil | `manufacturer` | no standard woo/haravan/sapo/shopify JSON (hints=['has_phone_like']) |
| `donfood` | https://donfood.vn | HAN,HCM | 2_meat_seafood | `wholesaler` | no standard woo/haravan/sapo/shopify JSON (hints=['woo', 'mentions_han', 'has_phone_like']) |
| `fujimart` | https://fujimart.vn | HAN | 1_fresh_produce,2_meat_seafood,3_dry_goods,4_seasonings_oil,5_beverage_dairy | `retailer` | no standard woo/haravan/sapo/shopify JSON (hints=['woo', 'mentions_han', 'has_phone_like']) |
| `gaongonmaiphuong` | https://www.gaongonmaiphuong.vn | HAN | 3_dry_goods | `retailer` | no standard woo/haravan/sapo/shopify JSON (hints=[]) |
| `gaooi` | https://gaooi.net | DAD | 3_dry_goods | `wholesaler` | no standard woo/haravan/sapo/shopify JSON (hints=['woo', 'mentions_dad', 'has_phone_like']) |
| `giavigiasi` | https://giavigiasi.com.vn | HCM,DAD | 4_seasonings_oil | `wholesaler` | no standard woo/haravan/sapo/shopify JSON (hints=['has_phone_like']) |
| `giaviviet` | https://giaviviet.vn | HCM | 4_seasonings_oil,3_dry_goods | `manufacturer` | no standard woo/haravan/sapo/shopify JSON (hints=['has_phone_like']) |
| `gofood` | https://gofood.vn | HCM,HAN | 2_meat_seafood,4_seasonings_oil | `retailer` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_han', 'mentions_hcm']) |
| `haisanxomvang` | https://haisanxomvang.vn | HAN | 2_meat_seafood | `retailer` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_han', 'has_phone_like']) |
| `hanoibutcher` | https://hanoibutcher.com | HAN | 2_meat_seafood,4_seasonings_oil | `retailer` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_han', 'has_phone_like']) |
| `htsaigon` | https://htsaigon.com.vn | HCM | 5_beverage_dairy | `wholesaler` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_hcm', 'has_phone_like']) |
| `khonguyenlieuvn` | https://khonguyenlieu.vn | HCM | 6_barista_baking | `wholesaler` | no standard woo/haravan/sapo/shopify JSON (hints=['has_phone_like']) |
| `khophachedanang` | https://khophachedanang.com | DAD | 6_barista_baking | `wholesaler` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_dad', 'has_phone_like']) |
| `khosithucpham` | https://khosithucpham.com.vn | HCM,HAN,DAD | 3_dry_goods,4_seasonings_oil | `wholesaler` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_dad', 'mentions_han', 'mentions_hcm', 'has_phone_like']) |
| `kingfoodmart` | https://kingfoodmart.com | HCM | 1_fresh_produce,2_meat_seafood,3_dry_goods,4_seasonings_oil,5_beverage_dairy | `retailer` | no standard woo/haravan/sapo/shopify JSON (hints=['nextjs', 'has_phone_like']) |
| `kingmeat` | https://kingmeat.vn | HCM | 2_meat_seafood,5_beverage_dairy | `distributor` | no standard woo/haravan/sapo/shopify JSON (hints=['has_phone_like']) |
| `lamfoods` | https://lamfoods.vn | DAD | 2_meat_seafood | `retailer` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_dad', 'has_phone_like']) |
| `langfarm` | https://langfarm.com | HCM,DAD | 3_dry_goods,5_beverage_dairy | `manufacturer` | no standard woo/haravan/sapo/shopify JSON (hints=['nextjs', 'mentions_dad', 'mentions_han', 'mentions_hcm', 'has_phone_like']) |
| `lethanhgiasi` | https://lethanhgiasi.net | HCM | 7_supplies_packaging | `wholesaler` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_hcm', 'has_phone_like']) |
| `lottemart` | https://www.lottemart.vn | HCM,HAN,DAD | 1_fresh_produce,2_meat_seafood,3_dry_goods,4_seasonings_oil,5_beverage_dairy | `retailer` | no standard woo/haravan/sapo/shopify JSON (hints=['nextjs', 'mentions_hcm', 'has_phone_like']) |
| `lygiaydanang` | https://lygiaydanang.com | DAD | 7_supplies_packaging | `wholesaler` | no standard woo/haravan/sapo/shopify JSON (hints=['woo', 'mentions_dad', 'has_phone_like']) |
| `lygiayvietnam` | https://lygiayvietnam.vn | HCM | 7_supplies_packaging | `manufacturer` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_hcm', 'has_phone_like']) |
| `mayacacoffee` | https://mayacacoffee.com | DAD | 5_beverage_dairy | `producer` | no standard woo/haravan/sapo/shopify JSON (hints=['woo', 'mentions_dad', 'mentions_hcm', 'has_phone_like']) |
| `nguyenhafood` | https://nguyenhafood.vn | HCM | 2_meat_seafood,5_beverage_dairy,4_seasonings_oil | `distributor` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_hcm', 'has_phone_like']) |
| `nongpro` | https://www.nongpro.com | DAD | 1_fresh_produce,3_dry_goods,5_beverage_dairy | `retailer` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_dad', 'has_phone_like']) |
| `ongvangfood` | https://ongvangfood.com | HAN | 5_beverage_dairy,6_barista_baking | `distributor` | no standard woo/haravan/sapo/shopify JSON (hints=['woo', 'mentions_han', 'has_phone_like']) |
| `phukienphache` | https://phukienphache.com | HAN | 7_supplies_packaging,6_barista_baking | `retailer` | no standard woo/haravan/sapo/shopify JSON (hints=['woo', 'has_phone_like']) |
| `phuocngocbao` | https://phuocngocbao.com | DAD | 7_supplies_packaging | `distributor` | no standard woo/haravan/sapo/shopify JSON (hints=['woo', 'mentions_dad', 'has_phone_like']) |
| `rangxaycaphe` | https://rangxaycaphe.com.vn | HCM | 5_beverage_dairy | `producer` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_han', 'mentions_hcm', 'has_phone_like']) |
| `soibien` | https://soibien.vn | HAN | 1_fresh_produce,2_meat_seafood,3_dry_goods | `retailer` | no standard woo/haravan/sapo/shopify JSON (hints=['nextjs', 'mentions_han', 'has_phone_like']) |
| `sonvietcoffee` | https://sonvietcoffee.com | HAN,HCM | 5_beverage_dairy | `producer` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_hcm', 'has_phone_like']) |
| `tdgmart` | https://tdgmart.com | HCM | 1_fresh_produce | `wholesaler` | no standard woo/haravan/sapo/shopify JSON (hints=[]) |
| `thegioilynhua` | https://thegioilynhua.vn | HCM | 7_supplies_packaging | `wholesaler` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_han', 'mentions_hcm', 'has_phone_like']) |
| `thitbogiasi` | https://thitbogiasi.vn | HCM | 2_meat_seafood | `wholesaler` | no standard woo/haravan/sapo/shopify JSON (hints=['woo', 'mentions_hcm', 'has_phone_like']) |
| `thitnhapkhau` | https://thitnhapkhau.net.vn | HCM | 2_meat_seafood | `wholesaler` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_hcm', 'has_phone_like']) |
| `thucphamsachhd` | https://thucphamsachhd.com | HCM,HAN | 2_meat_seafood | `distributor` | no standard woo/haravan/sapo/shopify JSON (hints=[]) |
| `trungnguyenecoffee` | https://ecoffeetrungnguyen.com | HCM,HAN,DAD | 5_beverage_dairy | `manufacturer` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_han', 'mentions_hcm']) |
| `vietfood247` | https://vietfood247.com.vn | DAD,HCM | 2_meat_seafood,3_dry_goods,4_seasonings_oil,5_beverage_dairy | `wholesaler` | no standard woo/haravan/sapo/shopify JSON (hints=['mentions_hcm', 'has_phone_like']) |
| `winmart` | https://winmart.vn | HCM,HAN,DAD | 1_fresh_produce,2_meat_seafood,3_dry_goods,4_seasonings_oil,5_beverage_dairy | `retailer` | no standard woo/haravan/sapo/shopify JSON (hints=['nextjs', 'has_phone_like']) |
| `xuongcaphe` | https://xuongcaphe.com | HCM | 5_beverage_dairy | `producer` | robots allows catalog JSON paths but returned non-200/empty (hints=['nextjs']) |

---

## 3. Chưa kiểm chứng / Blocker / Rủi ro

### 3.1 Blocker & Code lõi

- **[FACT]** `BLOCKED` NCC: **`0`**. Mọi NCC Wave 1 đều qua đủ 3 vòng kiểm chứng (tối đa 2 vòng sửa/NCC).
- **[FACT]** `BLOCKED_CORE_BUG`: **`0`**. Không phát hiện bug ở `hard_gates.py`, `services/ingestion.py`, `routes/*`, `scripts/_scope_guard.py`, hay 6 NCC baseline; không có file lõi nào bị sửa.
- **[FACT]** `hikarifoods` bị loại (`skipped`) vì catalog live là dữ liệu demo WordPress tiếng Anh (`Chewable Vitamins`, `Bodycare Femigel`, `Manuca Honey`, giá dạng USD `18–70`), không phải hàng F&B Việt Nam.

### 3.2 Chưa kiểm chứng live

- **[UNKNOWN]** Giá tại bước checkout/giỏ hàng, phí vận chuyển thực tế, và thuế suất VAT xuất trên hóa đơn đỏ (`vat_rate` chính thức) của **6 NCC Wave 1** chưa được kiểm chứng qua đơn hàng thật (chỉ kiểm tra API công khai + trang SP/chính sách qua trình duyệt). Do đó `unit_price=None` và `vat_rate=None` được giữ nguyên trung thực, không tự suy diễn.
- **[UNKNOWN]** Toàn bộ `34` domain `eligible_fast` (`chua_toi_luot`) và `49` domain `needs_api_discovery` chưa được crawl full catalog hay kiểm chứng trình duyệt.
- **[FACT]** `pytest` xuất 1 cảnh báo `StarletteDeprecationWarning` từ `fastapi/testclient.py` (`httpx` vs `httpx2`, thư viện bên thứ ba, không ảnh hưởng logic test).
- **[FACT]** `hlfoods` và `haisan24h` ở Wave 1 được gửi bản tóm tắt preamble trong prompt checker; từ `tongkhonuockhoang` và `hutrapack` (C1/C2) đã dán `references/worker-preamble.md` nguyên văn. Đề xuất Wave 2 dán nguyên văn 100% cho cả 3 checker.
- **[FACT]** Khi chạy idempotency live `--limit 25` trực tiếp lên `<slug>_preview.db`, `source_fetched_at` của 25 SP đầu được cập nhật còn `offer_price_history` giữ nguyên 1:1. Đã xuất lại JSON/MD sau bước idempotency nên DB ↔ JSON ↔ MD khớp tuyệt đối.
- **[FACT]** Lớp adapter Wave 1 kế thừa quy ước Batch 1 đặt class attribute `source_price_includes_vat = False` trong khi phát giá trị per-record `None` (hoặc `True` cho 2 SKU Revive) khi website không công bố VAT.

### 3.3 Mâu thuẫn dữ liệu / giá / VAT trên chính website nguồn (Wave 1)

- **`phuocvihoian`:**
  - **[FACT]** `PVHA-2924` tính giá `235,000₫` (`145k+45k+45k`) nhưng slug/mô tả ghi `combo-239k`, ảnh nhãn ghi `NET: 250ML` trong khi text ghi `330 ml`.
  - **[FACT]** `PVHA-2877` ảnh hiển thị `1200ml × 3 = 3.6L` nhưng text không ghi; `PVHA-2967` ảnh hiển thị `330ml × 8 = 2.64L` nhưng text không ghi.
  - **[FACT]** `PVHA-70/73/96` có thuộc tính biến thể cũ; footer ghi `Quảng Nam` còn `/lien-he/` ghi `Xã Đại Lộc, TP. Đà Nẵng` (sáp nhập 2025) và hiển thị pin bản đồ HCM & DAD dù nói bán 100% online.
- **`tamvietsupply`:**
  - **[FACT]** `/lien-he/` trả HTTP 404 (trang liên hệ thật là `/contact/`). Trang chủ ghi "đầy đủ hóa đơn VAT" nhưng không ghi gồm/chưa gồm hay % (`unknown`).
  - **[FACT]** Nhãn biến thể Woo `Can 20kg (18.75L)` bị dùng lại cho cả dung dịch 18.75L, dung dịch 20L (`GOOEXSOF`), và bột 20kg (`UCLBLEA`/`UCLLIGH`). Có 3 ngưỡng freeship mâu thuẫn; `UCLSOF` gõ sai "Côn Nghiệp" (giữ nguyên verbatim).
- **`hlfoods`:**
  - **[FACT]** 6/6 SP kiểm tra trực quan đang `Hết hàng` (`Out of stock`). `HLF-1473` là `Nho Đỏ Nam Phi` nhưng slug còn `tao-do-nam-phi`; `HLF-1444` tiêu đề `Nam Phi` vs SEO `Australia`; `HLF-1338` tiêu đề `Bà Liễu` vs watermark `Bà Liễu Mẹ`.
  - **[FACT]** `01` (`Mực cấp đông`) và `HLF-1383` ghi nhiều mức giá theo size trong mô tả; chi nhánh 2 (`33 Đỗ Đăng Tuyển, Q. Cẩm Lệ`) chưa lưu được vào 1 trường địa chỉ đơn của `SupplierInput`.
- **`haisan24h`:**
  - **[FACT]** Chế độ catalog (không có giỏ hàng/checkout, báo giá Zalo hằng ngày). `HS24-2916` (`Cua tuyết`) trả Woo `price=0` / `Liên hệ` (`no_price`) nhưng prose ghi `1.300.000đ/kg`; cua nguyên con tính theo cân thực tế (ví dụ `Cua hoàng đế Alaska` ~3.5–7 triệu/con).
  - **[FACT]** Bán lẻ không công bố VAT; sỉ `>=10kg` hỗ trợ xuất VAT (5 mô tả nhắc đến VAT kiểu đối thủ). Chính sách ship nội thành HN mâu thuẫn với ship tỉnh; `HS24-1064`/`1062` (hàng ngộp) nằm ở danh mục đông lạnh dù mô tả ghi bảo quản mát.
- **`tongkhonuockhoang`:**
  - **[FACT]** 61/63 SP không công bố VAT và website không hiển thị MST; chỉ `TKNK-1033`/`1038` (`Revive`) ghi "đã bao gồm thuế theo luật hiện hành" (không nêu %).
  - **[FACT]** Nhiễm copy-paste nghiêm trọng trên nguồn: `TKNK-403` (`Vital 19L`) ghi spec `350ml × 24` (đã chặn -> `19.0 l`); `TKNK-318` (`Lavie 5L`, `48k`) ảnh 1 chai, spec `Thùng 4 chai`, desc `6L` (giữ `bottle 5.0 l`); `TKNK-351` (`Aquafina 5L`, `120k`) ảnh thùng `355ml`; `TKNK-312` (`88k`, `24 chai`) vs `TKNK-585` (`97k`, "không vòi") trùng `Lavie 500ml`; `TKNK-333` (`Miru 350ML`) slug `miru-1500ml`; `TKNK-579` (`Lavie 6L`, `85k`) chưa chắc 1 bình hay lốc; cây nước `487`/`488` dùng slug `kohn` và text nước uống; `/van-chuyen/` còn ghi `nuoctinhkhiet24h.com.vn`.
- **`hutrapack`:**
  - **[FACT]** Bảng giá `/to-giay-750ml/` có cặp cột nhân đúng `1.08×` (`1,500 | 1,620`…) không nhãn, và `600ml` ghi `2,581₫` (**[INFERENCE]** suy ra khả năng có cột đã gồm 8% VAT `2,390 × 1.08 = 2,581.2`, nhưng **không** tự ghi `vat_rate=8` vào DB do không có nhãn công bố rõ).
  - **[FACT]** Giá tiêu đề lệch bảng bậc sỉ (`1,750₫` vs `1,600đ`, `980₫` vs `970đ/870đ`). Không có hotline riêng Đà Nẵng (dùng chung hotline). Khối giao hàng thiếu DAD; còn sót JSON-LD `Vinalens` và SEO text `Thành Tiến`.

---

## 4. Danh sách Pending cần Quang duyệt sau

- **`UnitCode` / danh mục mới:** Không có (`0`). Toàn bộ 6 NCC Wave 1 dùng 47 starter categories hiện có.
- **`ALIAS_CANDIDATE` xuyên DB:** Không có (`0` xung đột trên **`685` `brand_slug`** duy nhất xuyên suốt 12 DB).
- **Tóm tắt `ingestion_quarantine` (`pending`) trên 12 DB — tổng `1,105` dòng:**

| Nguồn | `reason_code` | Số dòng |
|---|---|---:|
| `cloudmart` | `BRAND_REQUIRED` | 336 |
| `foodlife` | `BRAND_REQUIRED` | 139 |
| `haisan24h` | `BRAND_REQUIRED` | 3 |
| `hifood` | `BRAND_REQUIRED` | 3 |
| `hifood` | `UNKNOWN_CATEGORY_MISSING_BRAND` | 2 |
| `hlfoods` | `BRAND_REQUIRED` | 21 |
| `kamereo` | `BRAND_REQUIRED` | 54 |
| `kamereo` | `UNKNOWN_CATEGORY_MISSING_BRAND` | 15 |
| `tamvietsupply` | `BRAND_REQUIRED` | 10 |
| `tongkhonuockhoang` | `UNKNOWN_CATEGORY_MISSING_BRAND` | 4 |
| `topvietfood` | `BRAND_REQUIRED` | 11 |
| `vinbar` | `BRAND_REQUIRED` | 94 |
| `vinbar` | `UNKNOWN_CATEGORY_MISSING_BRAND` | 413 |

- **Quyết định nghiệp vụ/dữ liệu cần Quang chốt:**
  1. **`hlfoods` (13/21 dòng pending):** Các SP nhập khẩu (như ngỗng xông khói Nga) có thuộc tính `pa_thuong-hieu = "Hoàng Linh Foods"` (nhãn nhà bán lẻ). Hiện giữ `brand=None` (`BRAND_REQUIRED`). Quang xác nhận giữ pending hay coi là `house_brand`?
  2. **`hutrapack`:** Xác nhận cột `1.08×` không nhãn và giá `2,581₫` trên trang tô giấy — có gọi hỏi báo giá VAT `8%` để cập nhật sau hay giữ `unknown`?
  3. **`haisan24h`:** `HS24-2916` (`Cua tuyết`) đang `no_price` (`price=0` trên API) dù mô tả ghi `1.300.000đ/kg`; và chính sách giá sỉ theo Zalo cần quyết định có theo dõi riêng hay bỏ qua.
  4. **`tongkhonuockhoang`:** Xử lý trùng `Lavie 500ml` (`312` vs `585`) và dữ liệu copy-paste (`Lavie 5L`, `Lavie 6L`, `Aquafina 5L`, `Miru 350ML`); duyệt 4 SP `UNKNOWN_CATEGORY_MISSING_BRAND` (`TKNK-694/696/702/731`).
  5. **`phuocvihoian`:** Xác nhận giá `PVHA-2924` (`235k` thực thu vs `239k` mô tả) và ảnh thể tích `250ML` vs `330 ml`.
  6. **`tamvietsupply`:** 10 SKU thiếu thương hiệu trong text (`BRAND_REQUIRED`) — duyệt khi có thêm bảng spec từ NCC.
  7. **Thiếu SĐT/địa chỉ chi nhánh riêng:** `hutrapack` DAD không có hotline riêng (dùng chung `+84396095890`); `hlfoods` chi nhánh 2 (`33 Đỗ Đăng Tuyển`) cần cân nhắc schema đa địa chỉ nếu mở rộng; `tongkhonuockhoang` không công bố MST công khai.
  8. **`slow_crawl_queued`:** Hiện `0` site — không cần lịch crawl chậm riêng.
  9. **Ổ cứng & nén gzip:** Hiện còn **`19Gi` trống** (`91%` trên `/System/Volumes/Data`, cao hơn nhiều ngưỡng dừng `5 GB`) nên **chưa nén gzip** bất kỳ raw JSON nào. Nếu chạy Wave 2–4 tích tụ raw lớn sát `< 5 GB`, áp dụng gzip 1-thay-1 cho snapshot đã seal (hoặc dọn cache `.next` theo `~/opc/ROUTER.md` nếu Quang duyệt).
  10. **Đề xuất Wave 2:** Tiếp tục `eligible_fast` từ `#8 anbinhphat` (HCM), `#9 biogreen` (HCM,DAD), `#10 bactom` (HAN), `#11 labanfood` (DAD), sau đó chuyển sang nhóm Haravan/đa vùng (`#15 mrrocoffee`, `#16 zinfood`, `#17 danavimart`, `#18 organica`).

---

## 5. Bằng chứng kiểm tra cuối

### 5.1 `df -h /Users/apple/Products/fnb-supplier-api`

```text
Filesystem      Size    Used   Avail Capacity iused ifree %iused  Mounted on
/dev/disk3s5   228Gi   181Gi    18Gi    92%    3.6M  186M    2%   /System/Volumes/Data
```

### 5.2 `uv run pytest -v` (đã chạy mới sau cập nhật ledger, exit code `0`)

```text
tests/test_topvietfood_adapter.py::test_topvietfood_client_fails_loudly_and_checks_total PASSED [ 92%]
tests/test_topvietfood_adapter.py::test_topvietfood_adapter_zero_fabrication_and_idempotent PASSED [ 93%]
tests/test_topvietfood_adapter.py::test_topvietfood_cli_dry_run_and_limit_zero PASSED [ 95%]
tests/test_vinbar_adapter.py::test_vinbar_client_fails_loudly_and_regions PASSED [ 96%]
tests/test_vinbar_adapter.py::test_vinbar_adapter_vat_vendor_hygiene_and_idempotent PASSED [ 98%]
tests/test_vinbar_adapter.py::test_vinbar_cli_dry_run_and_limit_zero PASSED [100%]
=============================== warnings summary ===============================
.venv/lib/python3.12/site-packages/fastapi/testclient.py:1
  /Users/apple/Products/fnb-supplier-api/.venv/lib/python3.12/site-packages/fastapi/testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa
-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
======================== 66 passed, 1 warning in 26.63s ========================
```

### 5.3 `public_firewall.py`

```text
AGENT_OK: Sạch — không thấy lộ mật khẩu/từ khóa cấm trong fnb-supplier-api
```

### 5.4 `artifact_seal.py seal /Users/apple/Artifacts`

```text
AGENT_OK: Đã niêm phong 168 file vào Artifacts/manifest.json
```

### 5.5 `git log --oneline -n 25` (trước commit báo cáo)

```text
9060a0b feat(source): add hutrapack
a4da773 feat(source): add tongkhonuockhoang
99f83cf feat(source): add haisan24h
e804fcf feat(source): add hlfoods
eefeb3d feat(source): add tamvietsupply
033dcdc feat(source): add phuocvihoian
9861be7 feat(scope): wire HG-SCOPE-01 into refresh CLIs and finish TVF/CloudMart tail mapping
a03b6ac fix(mapping): enforce hard gates and resolve pkg 1-3 + r2-r3 audit findings
be48adc feat(categories): add frozen_meat_bulk/frozen_seafood_bulk and finish CloudMart Group B
9ca2b7b feat(categories): add 5 required categories and expand adapter brand/category mapping
01b6f4a feat(vat): make vat_rate optional and add price_vat_basis
d8a70fe fix(core): keep diacritics, balanced parens, and add HG-CONTACT-01
c576334 docs: add batch 1 handoff report
0f1bae1 feat(source): add vinbar
cb167d7 feat(source): add hifood
19abd60 feat(source): add cloudmart
3cc9213 feat(source): add topvietfood
a222333 feat(source): add foodlife
3630eb8 docs: remove opc location section from README
93a5b0a docs: mark repo public and generalize local paths
b471608 feat: build F&B supplier API, Hard Gates 01-05, and Kamereo sync pipeline
c817ce1 chore: initial repo scaffold
```

### 5.6 `git status -s` (trước commit báo cáo — xác nhận chưa `git push`, giữ nguyên file untracked có sẵn)

```text
M plans/reports/handoff-batch2-progress.md
?? plans/handoff-batch2-full-discovery-and-ingest.md
?? plans/reports/handoff-batch2-report.md
```
