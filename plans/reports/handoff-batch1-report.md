# Báo cáo tổng hợp Full Handoff — Đợt 1 (`fnb-supplier-api`)

> **Ngày chạy:** 2026-12-30 | **Baseline trước đợt:** `3630eb8` (`origin/main`, nối tiếp `b471608` Kamereo) | **HEAD sau đợt (local, CHƯA `git push`):** `0f1bae1` (+ commit báo cáo này)
> **Mục tiêu phủ đều 3 thành phố:** Đã hoàn tất **5 NCC mới** phủ đủ **Đà Nẵng (`DAD`), Hà Nội (`HAN`), TP.HCM (`HCM`)** trên **3 giao thức API công khai khác nhau** (WooCommerce Store API, Sapo JSON, Haravan JSON), kèm **3 checker độc lập (`flash`)** mỗi NCC và **0 sửa đổi code lõi** (`hard_gates.py`, `services/ingestion.py`, `routes/*`, `kamereo_*`, `normalize.py`).

---

## 1. Phễu khám phá & Đã làm gì

### 1.1 Phễu khám phá (`discovery_funnel_batch1.json`)
- Tổng ứng viên trong phễu: **24 website** (`23` ứng viên mới đã rà soát `robots.txt`/API + `1` nguồn baseline `kamereo.vn`).
- Đã hoàn tất từ baseline (không làm lại): **1** (`kamereo.vn` — `HCM` + `HN`, `DAD=0`, commit `b471608`).
- Bị loại / bỏ qua rõ lý do: **3** (`xuanhafood.com.vn` — giá `'0'`, `khonguyenlieu.net` — `robots.txt` cấm `/wp-json/`, `mmpro.vn` — `robots.txt` cấm `/catalog/` & `/api/`).
- Đã chọn & hoàn tất **5 NCC trong Đợt 1** (thay `khonguyenlieu.net` bằng `hifood.com.vn` để giữ cân bằng `HAN`): `foodlife` (`DAD`), `topvietfood` (`DAD`), `cloudmart` (`DAD` + `HCM`), `hifood` (`HAN`), `vinbar` (`HCM`).
- Còn lại (`chưa tới lượt` — chuyển sang Đợt 2+): **15** website (xem Mục 2).

### 1.2 Bảng kết quả 5 NCC hoàn tất trong Đợt 1

| # | Slug & Tên công khai | Vai trò | Vùng | Giao thức | Raw (SP / dòng) | `offers` (`accepted`) | `quarantined` | `pending_review` maps | Checker `C1 / C2 / C3` (vòng sửa) | Lệnh CLI | Commit local |
|---|---|---|---|---|---:|---:|---:|---:|---|---|---|
| 1 | `foodlife` — Bách Phúc Phương (Food Life) | `distributor` | `DAD` | WooCommerce Store API | `560 / 560` | `2` | `558` | `4` | C1 PASS · C2 PASS (R2) · C3 PASS (2 vòng) | `fnb-refresh-foodlife` | `a222333` |
| 2 | `topvietfood` — Công ty TNHH Thực phẩm Top Việt | `wholesaler` | `DAD` | WooCommerce Store API | `156 / 156` | `58` | `98` | `4` | C1 PASS · C2 PASS (R3) · C3 PASS (3 vòng) | `fnb-refresh-topvietfood` | `3cc9213` |
| 3 | `cloudmart` — Công ty TNHH MTV CloudMart | `distributor` | `DAD`, `HCM` | WooCommerce Store API | `930 / 1,860` (`×2`) | `20` | `1,840` | `38` | C1 PASS · C2 PASS (R2) · C3 PASS (2 vòng) | `fnb-refresh-cloudmart` | `19abd60` |
| 4 | `hifood` — Công ty TNHH Thực Phẩm Cao Cấp (HiFood) | `retailer` | `HAN` | Sapo `/products.json` | `367 / 471` var | `136` | `335` | `7` | C1 PASS · C2 PASS (R2) · C3 PASS (2 vòng) | `fnb-refresh-hifood` | `cb167d7` |
| 5 | `vinbar` — Công ty Cổ phần Vinbar | `wholesaler` | `HCM` | Haravan `/collections/all/products.json` | `1,166 / 1,223` var | `5` | `1,218` | `399` | C1 PASS · C2 PASS (R3) · C3 PASS (3 vòng) | `fnb-refresh-vinbar` | `0f1bae1` |

*Lưu ý chung:* `suppliers` lần lượt là `1 / 1 / 2 / 1 / 1` (tổng **6 bản ghi chi nhánh NCC** trên 5 hệ thống). **Tất cả 5 NCC đều có `0` dữ liệu bịa VAT `%`**, `0` trùng `(source_platform, source_key)`, `0` lỗi rò rỉ secret, `offer_price_history` khớp 1-1 với `offers`, và idempotency live `--limit 25` đều đạt `accepted=0` (số `offers` & `offer_price_history` giữ nguyên).

### 1.3 Checklist 4 bẫy giá trên giao diện thật (`Browser Checker 3` — đã đối chiếu `BROWSER_HOST_FACTS`)

| Slug | (a) Chọn vùng / chi nhánh | (b) Thuế VAT (`đã gồm` vs `chưa gồm` vs `%`) | (c) Quy cách vs đơn vị bán | (d) Giá gốc / KM / sỉ / MOQ | Ảnh bằng chứng (host-verified) |
|---|---|---|---|---|---|
| `foodlife` | **Không có** nút chọn vùng (1 kho Đà Nẵng) | **Không có chính sách toàn site**; từng SP không đồng nhất (`Giá đã gồm VAT` không ghi `%`, `chưa bao gồm VAT 10%`, `chưa bao gồm VAT` không `%`, hoặc bỏ trống). *Lưu ý:* `FL-4444` UI ghi `"Giá đã gồm VAT"` nhưng JSON-LD ghi `"valueAddedTaxIncluded":"false"`. | Giá tiêu đề là **1 đơn vị lẻ** (`gói`/`hũ 720g`/`kg`/`hộp 500gr`), **không** phải 1 thùng | Không có giá gạch ngang; 1 số SP có bảng giá sỉ 3 mức (`Giá lẻ`, `1–2 thùng`, `Từ 3 thùng`); freeship từ `3kg` hoặc `499.000đ` (5–7km) | `.../cbba14f3-d60d-43b4-9de0-c8b559e6e6c7/final_step_26.png` (`sha256:ce22953ac04dd4c759f53a1e9e42ff772880049f2ad0e4f904b49f9bea7fbdc7`) |
| `topvietfood` | **Không có** nút chọn vùng (1 kho Đà Nẵng) | **Không có chính sách toàn site / không có `%` VAT**; ~50 SP ghi `(Giá đã bao gồm VAT)` không kèm `%`, các SP còn lại bỏ trống | Giá tiêu đề là **1 đơn vị** (`1kg`, `500gr`, `1 lạng = 100g`); riêng thịt nguyên cây (`TVF 9624`) cảnh báo `1 cây 4-5kg; đơn hàng cập nhật theo số cân thực tế` | Không có giá gạch ngang, không có bảng bậc sỉ; freeship từ `999k` (5km quanh Cầu Rồng) | `.../a665e370-1bb7-4652-9004-3ac9b5645965/final_step_16.png` (`sha256:51a1074d72118dacac745bea7f0fe389ace5e604cae6f128fa47dd979a0b0f61`) |
| `cloudmart` | **Không có** nút chọn chi nhánh (`DAD` 2 CH, `HCM` 1 CH, không có `HAN`) | **Mâu thuẫn thật:** `/giao-dich-chung/` Điều 3.1 ghi giá đã gồm GTGT (không `%`), nhưng `Kem béo Nhất Hương 500GR` hiển thị **`29.537₫`** (`≈ 31.900 / 1.08`) trên cả trang SP, giỏ hàng và thanh toán (không cộng 8% VAT). → Giữ `price_includes_vat=None`. | Giá tiêu đề là **1 đơn vị lẻ** (`chai`/`gói`/`hộp`/`bịch`), dù tiêu đề ghi `(24h/t)` hoặc `(12 chai/thùng)` | Có giá gạch ngang trên 1 số SP (vd Spatula `-20%`); không có bảng bậc sỉ hay MOQ | `.../49e62f5c-eec8-485a-b578-120b645a56d1/final_step_28.png` (`sha256:1b45cc325b4dd8823f5866f4c6a444d56e745c87674d4d4db337b6801c6260a7`) |
| `hifood` | **Không có** nút chọn vùng (chỉ Hà Nội; 2 CH + 2 kho sỉ) | **Không có thông báo VAT** ở header/footer/trang chính sách/SP; không có nút Thêm vào giỏ hàng (đặt qua hotline) nên không test được `/cart` | **Có bẫy thịt bò:** `Thăn vai Ribeye khay 400g–500g` giá `590.000₫` thực chất là **`590.000đ / kg`** (đã sửa adapter override `unit=kg, 1.0 kg`); SP đóng gói lẻ tính theo 1 gói/hũ/mớ | Có giảm giá rải rác (vd `Ruốc cá hồi H3Q Miki` `135.000₫` → `99.000₫`); không có bảng sỉ/MOQ online | `.../2f5220ef-91a3-4333-9344-03303e3326f6/final_step_32.png` (`sha256:840c6529e29f539b020927173b770d98908d71d420be0685b80773be54bb0a03`) |
| `vinbar` | **Không có** nút chọn vùng/CH (chỉ 2 CH TP.HCM, không có `HAN`/`DAD`) | `/pages/chinh-sach-ban-hang` ghi nguyên văn **`"Giá bán đã bao gồm thuế VAT."`** (**không `%`**); giỏ hàng không cộng thêm thuế | Giá tiêu đề là **1 đơn vị lẻ** (`chai`/`gói`/`túi`/`lon`), dù tiêu đề ghi `(12 CHAI/THÙNG)` / `(30 GÓI/THÙNG)` | Gần 1.100 SP có giá KM so với giá gốc gạch ngang (`compare_at_price`, vd `185.000₫` vs `210.000₫`); thử `qty=12` trong giỏ **chưa** tự trừ `2k/chai` | `.../b8d6445a-30e4-4958-9da3-2c6387a0ab3d/final_step_14.png` (`sha256:6c38c8352993570ec87e920b6ad4989b836f54e9464046b19b18c19c096d08d9`) |

*(Đường dẫn đầy đủ thư mục ảnh: `/Users/apple/.gemini/antigravity/brain/96040795-cd6b-47ef-b94a-561b0f261121/browser_evidence/<subagent-id>/final_step_*.png`.)*

### 1.4 Danh sách Artifact ngoài Git (`/Users/apple/Artifacts/fnb-supplier-api/<slug>/`) & SHA-256

**`foodlife`:**
- `foodlife_canonical_offers.json` (`1,872 B`) — `sha256:f50b0cd55889d6f06aed209fa07e5855d08132dea82d2b9de5eaf8747a3f2dc2`
- `foodlife_quarantine.json` (`1,263,493 B`) — `sha256:661e74e1ec69b7bb6e9263b6aef6649f0e0517625c13fb4a0e5b2a7a0738fd03`
- `foodlife_products_table.md` (`97,354 B`) — `sha256:89aa5d56d7a48e31656e13e84b2e934c988f12b7765378a4cce0ebdb60c46cbc`
- `foodlife_preview.db` (`2,560,000 B`) — `sha256:327d3ed547cb625fc51988d9b6859b1da2637aa60534fcb93925666327503d5e`
- `foodlife_latest_raw.json` (`4,052,205 B`) — `sha256:9747c2dc6d79ab2da1017943fade4ac484e618c3284b44d0860b6602a6cbfa82`
- `foodlife_raw.json` (`4,052,178 B`) — `sha256:56f0ed55832d7aad65968fc72ffb3d45046b5911813b6175f3fe4bb5c4be97f5`

**`topvietfood`:**
- `topvietfood_canonical_offers.json` (`48,285 B`) — `sha256:5aec0f5f2801e60cd6ee76fbe16593bdb99256ca563f692e05102aa4daf88015`
- `topvietfood_quarantine.json` (`240,227 B`) — `sha256:f147a2ec7c637a254da5f682d79165acb2bf7955b0c6d2b784b0a743fce8df7a`
- `topvietfood_products_table.md` (`22,245 B`) — `sha256:9acd1ee23a350041c4a5663f1c3beea8bc453c57456094e16b2b96602826ca7e`
- `topvietfood_preview.db` (`753,664 B`) — `sha256:7ddc95af0eb5cc1962196f90c927ae2c42d40e35460d26d4133fc61294c2c56b`
- `topvietfood_latest_raw.json` (`1,337,875 B`) — `sha256:6bb821ab6d41b21a1f824f74bc7871cd972eab32c9f76b2df9f967eb4f8760a0`
- `topvietfood_raw.json` (`1,337,789 B`) — `sha256:1d81b3a334f4075a9049571d7dbe7d7628915016ebed7350402dc9eca756e8f5`

**`cloudmart`:**
- `cloudmart_canonical_offers.json` (`17,306 B`) — `sha256:bed47c4791ef6edde249c5f807f3008dd2b54936522e45e83f84b3dae6944b88`
- `cloudmart_quarantine.json` (`4,070,208 B`) — `sha256:3679840cdcb09f1d61fdd1d8913c9c783c237fe8009b8aa31c4f58a6933031d2`
- `cloudmart_products_table.md` (`398,710 B`) — `sha256:f7669b94541250edf4982be3439cf53db47447cc411746d9858867728ce83b1e`
- `cloudmart_preview.db` (`7,245,824 B`) — `sha256:3b8156678e439d5c0213fbcd098bd09fb9bf6fa5b3b849b2f0ea89d330214834`
- `cloudmart_latest_raw.json` (`2,299,980 B`) — `sha256:d593ed7ecb0f122f918b653e0bf342665902a5f86bb2a93df58dca7016a937fa`
- `cloudmart_raw.json` (`2,299,868 B`) — `sha256:c82e5efe7ad4209e0377485b29004e15ffa2c7e17804ad5ece48ff72b2128c69`

**`hifood`:**
- `hifood_canonical_offers.json` (`118,695 B`) — `sha256:f3f0d7ebe1b742a8916c8e3c8bcdf9a4b00f1af117372c5b897a3ff8b0876b6a`
- `hifood_quarantine.json` (`807,190 B`) — `sha256:18ee7be27178af353fe71216e1e077b85ce14369608d2ee8aa69818d84495229`
- `hifood_products_table.md` (`111,446 B`) — `sha256:625a4dcc25d6743a0f2e05024b95acbff5b73f7980994e5dd8db07b4c530ec0c`
- `hifood_preview.db` (`1,785,856 B`) — `sha256:d84007c51578a8ae106cde637ba2899f30402851a984c08ef508e3e25f7c733f`
- `hifood_latest_raw.json` (`2,451,452 B`) — `sha256:4723d07ea12900a0332fedc56076cce49ab58795806ba18d6c0c4bace1936d8d`
- `hifood_raw.json` (`2,451,371 B`) — `sha256:73f8533ae78eab0721fd30695684e19892d5d23449468826bc0353ea043bfd7d`

**`vinbar`:**
- `vinbar_canonical_offers.json` (`4,078 B`) — `sha256:21d153153de846c0276717a7f977de55a5a78cd77066795c5c228de8fb1182fa`
- `vinbar_quarantine.json` (`2,891,203 B`) — `sha256:2d3954e9b5f5467bdb3e0b8244edc05692d385f219050684231322d5b79de378`
- `vinbar_products_table.md` (`305,902 B`) — `sha256:28e2d598b9672a5baada4b77b9336f7d8dcd6b8d97a4018c59e03934397a5890`
- `vinbar_preview.db` (`5,779,456 B`) — `sha256:0350ad9824ec75002742367cbbbad59df34c6759ad4754fb73c6d5742aee8960`
- `vinbar_latest_raw.json` (`11,199,912 B`) — `sha256:0911ffc07722da762656182a69b70d70bfd0d1a25babf6d36694f20c4be15fa5`
- `vinbar_raw.json` (`11,199,865 B`) — `sha256:7796316161a661a57f87ef0ddc5708b757c4b0475b9869f5a988ff423bbe8864`

---

## 2. Chưa làm gì & Website bị bỏ qua

| URL | Trạng thái | Lý do cụ thể |
|---|---|---|
| `https://kamereo.vn` | `completed_baseline` | Đã hoàn tất ở commit `b471608` (`HCM` + `HN`, `DAD=0`). Không làm lại. |
| `https://khonguyenlieu.net` | **`skipped` (`robots.txt`)** | Yoast block trong `robots.txt` ghi rõ `User-agent: *` → `Disallow: /wp-json/` & `Disallow: /?rest_route=`. Tôn trọng `robots.txt`, không crawl. |
| `https://xuanhafood.com.vn` | **`skipped` (`no public price`)** | Sản phẩm mẫu trên WooCommerce Store API có giá `'0'` (`total=35`). |
| `https://mmpro.vn` | **`deferred_check` (`robots.txt`)** | `robots.txt` cấm `/catalog/` và `/api/` (`Crawl-delay: 10`). |
| `https://thucphamplaza.com` | `chua_toi_luot` (Ưu tiên số 1 Đợt 2!) | **Rất tiềm năng:** đủ 3 chi nhánh **`HAN` + `DAD` + `HCM`**, WooCommerce Store API `total=2,343`, `User-agent: *` **không** có `Crawl-delay`. |
| `https://farmersmarket.vn` | `chua_toi_luot` | Haravan `/collections/all/products.json` (`User-agent: *` không `Crawl-delay`). |
| `https://phacheviet.com` | `chua_toi_luot` | Haravan `/collections/all/products.json` (`User-agent: *` không `Crawl-delay`). |
| `https://beemart.vn` | `chua_toi_luot` | Sapo `/products.json` (`User-agent: *` không `Crawl-delay`). |
| `https://lambanhanny.com` | `chua_toi_luot` | WooCommerce Store API (`total=813`, `User-agent: *` không `Crawl-delay`). |
| `https://dolambanhdanang.com` | `chua_toi_luot` | WooCommerce (`total=2,415`; cần đo tỉ lệ giá `'0'` ở Đợt 2). |
| `https://homefarm.vn`, `https://gofood.vn` | `chua_toi_luot` | `/products.json` trả `404` — cần dò endpoint thật ở Đợt 2. |
| `https://www.lottemart.vn`, `https://winmart.vn`, `https://cooponline.vn`, `https://www.bachhoaxanh.com`, `https://kingfoodmart.com`, `https://annam-gourmet.com`, `https://khophachedanang.com` | `chua_toi_luot` | Storefront SPA/tùy chỉnh; chuyển Đợt 2+. |

---

## 3. Blocker / Rủi ro & Chưa kiểm chứng (đặt lên đầu)

- **`UNKNOWN` (Chưa kiểm chứng trực tiếp ngoài mẫu):**
  - Toàn bộ `% VAT` thực tế (5% / 8% / 10% / KCT) trên hóa đơn của **tất cả 5 NCC Đợt 1** (559/560 SP Food Life, 156/156 TopVietFood, 930/930 Cloud Mart, 367/367 HiFood, 1.166/1.166 Vinbar) đều **không được công bố công khai** trên web → giữ `vat_rate=null`, `0` bịa.
  - Tài khoản đăng nhập B2B / báo giá sỉ qua Zalo/hotline của cả 5 NCC (giá chiết khấu theo thùng/tạ/tấn không hiển thị công khai).
  - `/cart` & `/checkout` của **HiFood** (không có nút Thêm vào giỏ hàng trên giao diện) và **Food Life** (giỏ hàng trống vì không có nút Thêm vào giỏ hàng).
  - Tồn kho/giá nội bộ theo từng chi nhánh KiotViet của **Cloud Mart** (`DAD` vs `HCM`) và **Vinbar** (`Quận 3` vs `Bình Thạnh`).
  - Các SP không nằm trong mẫu live 30 SP/NCC của Checker 1 (chỉ đối chiếu với raw snapshot đã lấy cùng phiên crawl).
- **`FACT` (Mâu thuẫn thật trên nguồn công khai):**
  - **Cloud Mart dual MST:** `/lien-he/` thân bài ghi `MST: 0106805607 (30/03/2015)`, chân trang & `/giao-dich-chung/` ghi `MST: 0402261227 (20/01/2025)`.
  - **Cloud Mart VAT mâu thuẫn:** `/giao-dich-chung/` Điều 3.1 ghi giá đã gồm GTGT, nhưng `Kem béo Nhất Hương 500GR` hiện **`29.537₫`** (`≈ 31.900 / 1.08`) trên cả trang SP, giỏ hàng và thanh toán (chưa xác nhận giá gốc đã VAT hay chưa VAT).
  - **Food Life `FL-4444` VAT mâu thuẫn:** Giao diện hiển thị `"Giá đã gồm VAT – cập nhật 26/12/2026."` trong khi JSON-LD phát `"valueAddedTaxIncluded":"false"`.
- **`FACT` (`BLOCKED_CORE_BUG` — không tự sửa code lõi):**
  1. `src/fnb_supplier_api/normalize.py:734` (`suggest_category_from_text`, dòng `743`): mẫu `r"\b(?:nam tuoi|...)\b"` không phân biệt dấu nên URL `https://hifood.com.vn/whisky-craft-3-nam-tuoi-thung-go-soi-my-700ml?variant=108571971` (`3-nam-tuoi` = 3 năm tuổi) bị gợi ý nhầm thành `fresh_mushroom` (`OPTIONAL`) cho danh mục `Whisky` (bản ghi `map_abe56ad2eb74` trong `hifood_preview.db`). Do `review_status='pending_review'` fail-closed `REQUIRED`, **không làm bẩn `offers`**.
  2. `src/fnb_supplier_api/hard_gates.py:110` (`clean_display_brand`): chuỗi raw `'Cá Ngựa (Morskoi Konek Vodka Osobaya)'` (HiFood `22856852`) bị cắt mất dấu `')'` cuối thành `'Cá Ngựa (Morskoi Konek Vodka Osobaya'`.
- **`INFERENCE`:** Các `offer` hợp lệ trong Đợt 1 phần lớn là hàng `unit_price=null` (`0₫` / `"Liên hệ"`) nhưng có `brand` rõ ràng (trừ `CASA-ANCHOVY-720` của Food Life có đủ giá `876.000₫` + `chưa VAT 10%` → `total_price=963.600₫`, `price_per_base_unit=1.216.666,6667 ₫/kg`). Tỉ lệ quarantine cao là hệ quả **đúng thiết kế** của cổng fail-closed chống bịa VAT/brand.
- **`ASSUMPTION`:** Chưa gộp 5 preview DB vào DB tổng `kamereo.vn` — giữ cô lập từng `<slug>_preview.db` chờ Quang duyệt chính sách VAT từng NCC.

---

## 4. Danh sách Pending cần Quang duyệt sau

1. **Đơn vị (`UnitCode`) & danh mục (`categories`) tự thêm trong Đợt 1:** **0** — giữ nguyên **40 danh mục** và **18 đơn vị** đã có từ Kamereo (`b471608`).
2. **Tóm tắt `ingestion_quarantine` theo `reason_code` & `pending_review`:**

| Slug | `MISSING_SOURCE_VAT_FLAG` | `VAT_RECONCILIATION_IMPOSSIBLE` | `UNKNOWN_CATEGORY_MISSING_BRAND` | `BRAND_REQUIRED` | Tổng quarantine | `pending_review` maps |
|---|---:|---:|---:|---:|---:|---:|
| `foodlife` | `502` | `9` | `24` | `23` | `558` | `4` |
| `topvietfood` | `18` | `29` | `47` | `4` | `98` | `4` |
| `cloudmart` | `1,366` | `0` | `472` | `2` | `1,840` | `38` |
| `hifood` | `310` | `0` | `4` | `21` | `335` | `7` |
| `vinbar` | `0` | `605` | `613` | `0` | `1,218` | `399` |
| **Tổng** | **`2,196`** | **`643`** | **`1,160`** | **`50`** | **`4,049`** | **`452`** |

3. **Các mục dữ liệu nhỏ cần Quang quyết định:**
   - **Chính sách VAT nguồn:** có hỏi xác nhận trực tiếp `% VAT` / `đã gồm VAT` cho `cloudmart`, `hifood`, `vinbar`, `topvietfood`, `foodlife` để mở khóa `2,839` dòng đang bị chặn vì thiếu VAT không?
   - **Cloud Mart `CM-16043`** (`Voucher Giảm 10% khi mua 01 sữa dừa Youcoco – Cái`): đang lọt vào `offers` (`unit_price=null`, `pending_review`, `brand='Youcoco'`) — đề xuất thêm bộ lọc bỏ `Khóa học`/`Voucher`/`Dịch vụ`.
   - **Cloud Mart `CM-13825`** (`Vải ngâm Rich 567g`): xác nhận có phải hãng `Rich's` hay hãng Việt khác.
   - **Cloud Mart MST kép:** xác nhận MST pháp lý đang hoạt động (`0106805607` vs `0402261227`).
   - **Food Life:** `CASA-ANCHOVY-720` (hũ cá cơm ngâm dầu) hiện map `frozen_seafood` theo danh mục `CÁ` — cân nhắc duyệt sang `processed_seafood`; `FL-4105` (`Chesdale` nằm trong danh mục `ANCHOR`); gộp chữ hoa/thường `Nissi`/`NISSI`, `Tasany`/`TASANY`; `2882` (`Nước Sun Quick 700ml` bị Food Life xếp nhầm vào `PHÔ MAI – BƠ SỮA`).
   - **TopVietFood:** `TVF-8786` (`Xương ống bò Úc`) có slug upstream lỗi `/sony-wh-1000xm5-strong-hearto-h-strong-hearto-h/`; `TVF-8763` (`Móng giò sau Russargo` viết sai chính tả của `Rusagro` nên giữ `brand=null`).
   - **2 `BLOCKED_CORE_BUG`:** sửa `src/fnb_supplier_api/normalize.py:734` (`nam tuoi` → phân biệt dấu hoặc chặn `3 nam tuoi`) và `src/fnb_supplier_api/hard_gates.py:110` (`clean_display_brand` không cắt mất `')'` cuối cặp ngoặc hợp lệ).
4. **Thông tin liên hệ thiếu:** Cả 5 NCC đều **đầy đủ địa chỉ & SĐT công khai** (xác minh trực tiếp trên trang liên hệ / footer / ĐKKD).
5. **Dung lượng ổ cứng:** Còn trống **`21Gi` / `228Gi` (`90%` used)** — **chưa chạm ngưỡng `< 5 GB`**, chưa cần nén `gzip`. (Các file `*_raw.json` ban đầu nằm cạnh `*_latest_raw.json` không chiếm nhiều dung lượng; nếu muốn dọn sau cần Quang duyệt.)

---

## 5. Bằng chứng kiểm tra cuối (output thật)

- **`df -h /Users/apple/Products/fnb-supplier-api`:**
```text
/dev/disk3s5   228Gi   180Gi    21Gi    90%    3.5M  220M    2%   /System/Volumes/Data
```
- **`uv run pytest`:**
```text
37 passed, 1 warning in 25.24s
```
*(1 cảnh báo `StarletteDeprecationWarning` sẵn có từ `httpx` + `starlette.testclient`.)*
- **`public_firewall.py`:**
```text
AGENT_OK: Sạch — không thấy lộ mật khẩu/từ khóa cấm trong fnb-supplier-api
```
- **`artifact_seal.py seal /Users/apple/Artifacts`:**
```text
AGENT_OK: Đã niêm phong 93 file vào Artifacts/manifest.json
```
- **`git log --oneline -n 10`:**
```text
0f1bae1 (HEAD -> main) feat(source): add vinbar
cb167d7 feat(source): add hifood
19abd60 feat(source): add cloudmart
3cc9213 feat(source): add topvietfood
a222333 feat(source): add foodlife
3630eb8 (origin/main) docs: remove opc location section from README
93a5b0a docs: mark repo public and generalize local paths
b471608 feat: build F&B supplier API, Hard Gates 01-05, and Kamereo sync pipeline
c817ce1 chore: initial repo scaffold
```
- **Trạng thái `git status -s`:** sạch trước khi ghi & commit báo cáo này; **CHƯA `git push`** (`origin/main` vẫn ở `3630eb8`).
