# Kế hoạch kiến trúc & sản phẩm — Web App Tra cứu Giá & Tối ưu COGS F&B (`run_webapp_20261231`)

> **Tài liệu chốt sau bước Brainstorm & Counsel** (Run: `run_webapp_20261231`, Mode: Supervised).
> Tiêu chí nghiệm thu tương ứng: [web-app-acceptance.md](file:///Users/apple/Products/fnb-supplier-api/plans/web-app-acceptance.md).

## 1. Concept & Product Framing (`design-os-designer` + `product-brainstorm`)

```text
Surface:        Operate — công cụ thu mua & đối chiếu COGS hằng ngày cho chủ quán, quản lý bếp và nhân viên thu mua F&B (HCM, Hà Nội, Đà Nẵng)
Primary action: Tra cứu giá rẻ nhất có minh bạch VAT để liên hệ NCC, hoặc đối chiếu bảng COGS menu để tìm sản phẩm thay thế rẻ hơn đã kiểm chứng
Shape:          3-view Operate Ledger (Top Rail trên desktop/tablet, Bottom Tab Bar trên mobile 375px) + Master-Detail Slide-over Drawer (440px desktop / full-height sheet mobile)
Mode:           variety (thiết kế token cục bộ riêng cho B2B F&B, không có design system sẵn trong repo)
Data:           Dữ liệu thật 100% từ ~/Artifacts/fnb-supplier-api/master.db (35.993 chào giá, 43 nhà cung cấp theo khu vực từ 27 tên miền NCC, 47 danh mục) qua FastAPI /v1/* & /v1/lookup/*
States:         loading, empty (chưa tìm / 0 kết quả), error (+ Thử lại), long_content (127/64/109 ký tự + 8 SĐT phụ), no_price, unknown_vat, pending_review, unit_mismatch, ambiguous_vat, higher_only, comparable_only, no_match, import_parse_error, zero_rows, partial_match
Widths:         375px (mobile-first), 768px (tablet), 1440px (desktop)
```

- **Customer:** Chủ quán / Quản lý bếp / Nhân viên thu mua F&B tại HCM, HAN, DAD.
- **1st Principle:** **Minh bạch Giá tuyệt đối (Zero Ambiguity Price Trust)** — Mọi con số giá và `% tiết kiệm` bắt buộc đi kèm đúng cơ sở VAT (`Chưa VAT` / `Đã gồm VAT` / `Chưa rõ VAT` / `Liên hệ`), quy cách (`unit` + `net_content`) và URL nguồn gốc. Thiếu căn cứ → giữ `saving = null`, ghi rõ lý do (`Cần đối chiếu VAT` / `Lệch quy cách` / `Chưa rõ dung tích`).

## 2. Dữ liệu thật & Quyết định khóa mặc định (từ Counsel & `master.db`)

| Thực tế `master.db` | Tác động thiết kế |
|---|---|
| `35.993` offers, `43` supplier khu vực (`HCM=15, HAN=15, DAD=13`) từ `27` tên miền web | Mặc định lọc 1 thành phố (`HCM`), có toggle rõ ràng `HCM \| HAN \| DAD \| Tất cả`. Ở chế độ `Tất cả`, mỗi thẻ gắn nhãn thành phố và gom/cảnh báo trùng SKUs liên vùng. |
| `DAD` chỉ có **`3`** chào giá `excluded_vat` (`4.983 included_vat`, `2.260 unknown`) | Không bao giờ lọc mặc định `excluded_vat`-only. Mặc định hiển thị đủ 3 cơ sở có giá và **tách riêng làn so sánh** (`by_basis_grouped`) để không trộn táo với cam. |
| `price_per_base_unit` = `NULL` với `15.628` `included_vat` + `11.688` `unknown` (nhưng `11.693` dòng có đủ quy cách) | API `/v1/lookup/*` trả thêm `derived_price_per_base` + `derived_base_vat_basis` tính lúc đọc (không sửa cột gốc `offer.price_per_base_unit`, không bịa VAT%). |
| `alcohol_spirits` chiếm `53,7%` (`19.337 / 35.993`) | Hiện pill rõ ràng **`Bếp & Pha chế (ẩn 19.337 SP rượu)`** ↔ **`Tất cả danh mục (35.993)`**. Tra cứu giá mặc định `Tất cả` (+ gợi ý ẩn rượu khi từ khóa dính >40% rượu); Menu COGS mặc định `Ẩn rượu` (có checkbox bật ngay). |
| SQLite lưu tiền dưới dạng `TEXT`, `lower()` chỉ xử lý ASCII | Toàn bộ sorting giá (`Decimal`) & lọc/chấm điểm tiếng Việt NFC có dấu (`bơ ≠ bò`, `đậu ≠ dầu`) thực hiện bằng Python ở backend trên **toàn bộ 35.993 dòng**, không dùng `LIMIT 200` của `/v1/offers` và không `ORDER BY` chuỗi. |
| `offer_price_history` hiện chỉ có `1` mốc/SP | Hiển thị trung thực trạng thái *"Mốc ghi nhận đầu tiên (1 bản chụp)"*, không vẽ biểu đồ xu hướng giả. |
| Đơn vị đếm (`bottle`, `pack`, `pcs`...) không có `net_content` | Trong Menu COGS, cùng đơn vị đếm nhưng thiếu dung tích/khối lượng → `comparable_only` (`saving = null`, ghi rõ cần xác nhận cùng quy cách). |
| `product_name` tối đa 127 ký tự, `supplier.name` 64 ký tự, `address` 109 ký tự, tối đa 8 `secondary_phones` | Thiết kế card wrap/clamp an toàn (`overflow-wrap: anywhere`), drawer chi tiết hiển thị đầy đủ 100% chuỗi và danh sách nút `tel:` + copy. |

## 3. Kiến trúc Thông tin & Luồng Người dùng

### 3.1 Điều hướng theo kích thước màn hình
- **`375px` Mobile:** Sticky top header (`52px`: logo + chọn vùng `HCM ▾`) + nội dung cuộn dọc + **Fixed bottom tab bar (`64px`, 3 tab tap target ≥ 48px)**: `Tra cứu` · `Menu COGS` · `NCC & DM`. Chi tiết SP & chọn NCC thay thế dùng full-height sheet.
- **`768px` Tablet:** Slim top bar (`56px`: 3 tab ngang + segmented vùng `HCM | HAN | DAD`), lưới card 2 cột / bảng rút gọn 5 cột, drawer chi tiết trượt phải.
- **`1440px` Desktop:** Top rail (`60px`, tối đa `1360px` container) gồm logo + 3 tab + segmented vùng + chip độ tươi dữ liệu (`35.993 chào giá · 43 NCC`); **bảng ledger dữ liệu mật độ vừa** (`sticky thead`, `tabular-nums`, cột số căn phải) + **side panel chi tiết `440px`**.

### 3.2 Ba luồng chính

1. **Tra cứu giá rẻ nhất (`/`):**
   - Nhập từ khóa tiếng Việt (giữ dấu `bơ` → chỉ khớp `bơ`; không dấu `bo` → hiện chip phân biệt `bơ` / `bò` / `bó`).
   - Chọn khu vực (`HCM | HAN | DAD | Tất cả`), phạm vi (`Tất cả | Bếp & Pha chế | Chỉ Rượu`), cơ sở sắp xếp (`Tách theo VAT` mặc định | `Chưa VAT` | `Đã gồm VAT` | `Giá niêm yết gốc — cảnh báo trộn VAT`), toggle `Chỉ danh mục đã duyệt`, `Chỉ SP có giá`, lọc danh mục/NCC.
   - Bấm sản phẩm → mở **Detail Drawer**: giá gốc + cơ sở VAT + quy cách + đơn giá cơ sở (phân biệt `Từ API` vs `Tự tính từ giá đã VAT / giá gốc chưa rõ VAT`) + nút `Mở trang nguồn` (external link an toàn) + **Thông tin liên hệ NCC** (`name`, `supplier_role`, `city_code`, `address`, `phone` + `tel:`, toàn bộ `secondary_phones`, `website_url`, nút `Sao chép SĐT` & `Sao chép tin nhắn hỏi giá` trung tính không bịa MOQ) + **Lịch sử giá** (gọi `GET /v1/offers/{id}/history`) + **So sánh NCC khác** (gọi `GET /v1/lookup/offers/{id}/alternatives`).

2. **Đối chiếu Menu & COGS (`/menu`):**
   - Wizard 4 bước:
     - **Bước 1 — Nhập dữ liệu:** 3 tab `(a) Nhập từng dòng`, `(b) Dán bảng Excel/CSV/TSV`, `(c) Tải tệp .csv/.tsv (≤ 2 MB)`. Nút phụ *"Nạp ví dụ định dạng (tự thay số liệu thật)"* gắn nhãn rõ là ví dụ thử nghiệm (`isSample: true`).
     - **Bước 2 — Ghép cột & Kiểm tra:** Tự nhận diện dấu phân cách (`,`, `;`, `\t`), mapping cột (`Tên món / nguyên liệu` [bắt buộc], `Giá COGS` [bắt buộc], `Số lượng` [tùy chọn], `Đơn vị` [khuyến nghị], `NCC hiện tại` [tùy chọn], `Danh mục` [tùy chọn]), toggle định dạng số (`VN: 1.000,5` / `QT: 1,000.5`), cờ cảnh báo dòng lỗi (`giá <= 0`, `mơ hồ thập phân`, `thiếu tên`) cho sửa trực tiếp hoặc bỏ qua dòng lỗi. Chọn bối cảnh so sánh: `Khu vực` (`HCM | HAN | DAD`), `Cơ sở VAT của COGS hiện tại` (`excluded_vat | included_vat | unknown`), `Chỉ danh mục đã duyệt`, `Bao gồm Rượu`.
     - **Bước 3 — Kết quả đối chiếu:** Dải tóm tắt chỉ cộng **`Tổng tiết kiệm đã kiểm chứng`** (dòng `cheaper_found` cùng VAT & cùng quy cách & độ tin cậy biến thể cao) + đếm riêng từng nhóm (`Rẻ hơn`, `Cần đối chiếu VAT`, `Lệch quy cách`, `Cần xác nhận biến thể`, `Chưa rẻ hơn`, `Chưa tìm thấy`). Lọc theo chip trạng thái. Mỗi dòng cho phép bấm **`Đổi NCC`** (mở Alternative Picker drawer → cập nhật tổng tức thì bằng `BigInt` scaled ×10.000, không lỗi float!) hoặc **`Tìm tay`** khi `no_match`.
     - **Bước 4 — Xuất CSV:** UTF-8 BOM (`\uFEFF`) mở đúng dấu trên Excel VN, chống CSV formula injection (`=`, `+`, `-`, `@`, `\t`, `\r` prepend `'`), giữ đủ cột VAT basis, đơn vị, URL nguồn, SĐT NCC và cột `Lưu ý kiểm chứng`.

3. **Danh bạ NCC & Danh mục (`/suppliers`):**
   - Sub-tab `Nhà cung cấp (43)` (gọi `GET /v1/suppliers`): lọc khu vực, vai trò (`distributor`, `wholesaler`, `manufacturer`, `retailer`, `producer`), tìm kiếm tên/địa chỉ; mỗi card hiển thị `address`, `phone` (`tel:` + copy), `secondary_phones`, `website_url`, nút `Xem SP của NCC này`.
   - Sub-tab `Danh mục (47)` (gọi `GET /v1/categories`): gom nhóm theo `category_group`, hiển thị số lượng chào giá thật (từ `/v1/lookup/summary`), trạng thái duyệt, bấm mở `Tra cứu giá` đã lọc đúng danh mục.

## 4. Hợp đồng Backend mới (read-only `/v1/lookup/*`, giữ nguyên 100% `/v1/*` cũ)

Tất cả endpoint mới trong `src/fnb_supplier_api/routes/lookup.py` + service `src/fnb_supplier_api/services/lookup.py`, dùng chung `Session` SQLAlchemy và `ExactDecimal`/`normalize.py`. **Không ghi/sửa DB.**

1. **`GET /v1/lookup/summary`**
   - Trả: `total_offers`, `approved_offers`, `pending_review_offers`, `total_suppliers`, `unique_supplier_domains`, `total_categories`, `total_source_platforms`, `alcohol_offers_count`, `vat_basis_counts`, `by_city`, `category_counts`, `latest_fetched_at`.
2. **`GET /v1/lookup/offers`**
   - Query params: `q`, `city_code` (`HCM|HAN|DAD|ALL`), `scope` (`all|kitchen|alcohol`), `category_code`, `category_group`, `supplier_id`, `brand_slug`, `vat_basis` (`excluded_vat|included_vat|unknown|no_price`), `has_price` (bool), `approved_only` (bool), `accent_mode` (`auto|exact|folded`), `sort` (`by_basis_grouped|price_asc|base_price_asc|updated_desc`), `price_basis_target` (`excluded_vat|included_vat|raw`), `limit` (`1..100`, default `30`), `offset` (`>=0`).
   - Trả: `{ items, grouped_lanes (when sort=by_basis_grouped), total, total_all_bases, hidden_alcohol_count, query_meta (accent_used, disambiguation_chips, alcohol_ratio), limit, offset }`.
   - Mỗi item bọc đầy đủ `offer` (khớp nguyên văn `OfferOut`), `supplier` (`SupplierOut`), `distributor` (if different from supplier), `category_display_name_vi`, `derived_price_per_base` (`{ value, base_unit, vat_basis, source_field, is_derived }`), `basis_sort_price`, `match_tier`.
3. **`GET /v1/lookup/offers/{offer_id}/alternatives`**
   - Tìm trên toàn DB (theo `city_code` mặc định là thành phố của offer, hoặc `ALL`): nhóm **`exact_or_strong`** (cùng `brand_slug` + `category_code` + token tên biến thể khớp chặt + quy cách so sánh được) và **`same_category_candidates`** (cùng `category_code`, có `derived_price_per_base` hoặc cùng quy cách). Dedupe trùng `(website_host, source_sku)` khi xem `ALL`.
4. **`POST /v1/lookup/menu-match`**
   - Input (max 200 items/batch): `{ city_code, menu_vat_basis, approved_only, include_alcohol, items: [{ row_id, item_name, current_cogs, current_qty, current_unit, current_supplier?, category_code? }] }`.
   - Output: `{ summary: { total_rows, cheaper_found, comparable_only, higher_only, ambiguous_vat, unit_mismatch, no_match, verified_total_saving, unverified_count }, results: [...] }`.
   - Luật **chặt chẽ** để trả `cheaper_found` + `saving_amount` / `saving_pct`:
     - `vat_compatible == True` (`menu=excl` & `offer=excl`, HOẶC `menu=incl` & `offer=incl`, HOẶC `menu=incl` & `offer=excl` có `vat_rate != None` dùng `offer.total_price`).
     - `unit_compatible == True` (cùng chiều khối lượng `kg↔g` hoặc thể tích `l↔ml`, với `net_content` hoặc `unit` chuẩn rõ ràng). *Lưu ý:* đơn vị đếm thiếu `net_content` → tối đa `comparable_only`.
     - `variant_confidence == "high"` (tất cả token nội dung/hương vị cốt lõi của `item_name` khớp có dấu với tên SP/brand; không bị xung đột hương vị/loại khác như `lạt` vs `mặn`, `bơ` vs `phô mai`, `dâu` vs `xoài`).
     - `offer_unit_cost < current_normalized_cost` (tính bằng `Decimal` chính xác; `0` nếu bằng).
     - Thiếu bất kỳ điều kiện nào → `saving_amount: null`, `saving_pct: null`, gắn đúng `match_status` + `reason_vi`.
5. **FastAPI static serving (`main.py`):** Nếu `web/dist` tồn tại, mount `/assets` và phục vụ SPA fallback cho các đường dẫn web (`/`, `/menu`, `/suppliers`) — **không chặn** `/v1/*`, `/health`, `/docs`, `/openapi.json`, `/redoc`. Thêm CORS cho `localhost`/`127.0.0.1` phục vụ dev Vite nếu cần (không wildcard `*`).

*Tối ưu hiệu năng:* In-memory read-only snapshot cache keyed by `(db_path, mtime_ns, size)` nạp 35.993 row lightweight tuple + pre-tokenized NFC text (~25–45MB RAM, nạp lần đầu ~0.5–1s, các truy vấn search/sort/menu-match chạy trong **< 80ms**!), kiểm tra mtime để tự reload nếu `master.db` cập nhật!

## 5. Design Tokens (`vn-design-system-ux` compliant)

- **Bảng màu (Light Operate Ledger):**
  - Background: `#F6F5F1` (warm stone paper) · Surface: `#FFFFFF` · Surface muted: `#EFEEE8` · Border: `#E2E0D8` · Border strong: `#C9C6BA`
  - Ink primary: `#181A19` · Ink secondary: `#4B504C` · Ink muted: `#666C67` (tương phản WCAG AA >= 4.5:1 trên nền trắng/stone)
  - Primary Accent (Verified / Action / Cheaper): `#0F6E4E` (hover `#0B563D`, tint `#EAF4EF`)
  - Info VAT-Included badge: `#1D4ED8` trên nền `#EFF6FF`
  - Caution (Unknown VAT / Pending review / Unit mismatch): `#92400E` trên nền `#FEF3C7` (border `#F5D08A`)
  - Higher-price / Error: `#B42318` trên nền `#FEF3F2`
- **Typography:** `@fontsource/be-vietnam-pro` (400/500/600/700, subsets `latin` + `vietnamese`, **local bundle — 0 CDN**).
  - Heading: `line-height: 1.25–1.30`, `text-wrap: balance`, Sentence case.
  - Body: `14px–15px`, `line-height: 1.55`.
  - Numeric/Price/Phone: `font-variant-numeric: tabular-nums`.
  - Microcopy caps: Button `<= 24` chars, Tab `<= 18` chars, Badge `<= 16` chars, Toast `<= 90` chars, NFC normalized.
- **Density & Rhythm:** Spacing scale 4px (`4, 8, 12, 16, 20, 24, 32`), radius (`6px` badges, `8px` controls, `12px` cards, `16px` sheets), hairline `1px` borders thay cho shadow nặng.

## 6. Cấu trúc thư mục & Sở hữu file

```text
src/fnb_supplier_api/
  main.py                     # thêm mount static web/dist (optional) + router lookup + localhost CORS
  services/lookup.py          # read-only snapshot index, Decimal sort, VI NFC search, derived base price, menu-match engine
  routes/lookup.py            # /v1/lookup/summary, /v1/lookup/offers, /v1/lookup/offers/{id}/alternatives, /v1/lookup/menu-match
tests/
  test_lookup_api.py          # unit + API tests (Decimal sort, VAT rules, VI accent, alcohol scope, menu-match edge cases)
web/
  package.json, vite.config.ts, tsconfig.json, index.html
  src/
    main.tsx, App.tsx
    styles/tokens.css, styles/app.css
    lib/api.ts, lib/format.ts, lib/csv.ts, lib/types.ts
    components/
      AppShell.tsx, OfferCard.tsx, OfferTable.tsx, OfferDetailDrawer.tsx,
      VatBadge.tsx, SupplierContactBlock.tsx, StateViews.tsx, Toast.tsx
    views/
      LookupView.tsx, MenuImportView.tsx, SuppliersView.tsx
```

## 7. Kế hoạch kiểm chứng (3 Checkers độc lập + Maker fix loop)

1. **Tự kiểm của Maker:** `uv run pytest` (toàn bộ 125 cũ + test mới `test_lookup_api.py`), `npm run build`, kiểm tra `web/dist` chạy thực tế với `master.db` qua FastAPI port `8000`, chụp bộ screenshot đầy đủ (`375px`, `768px`, `1440px` × tất cả screens & states) vào `/Users/apple/Artifacts/fnb-supplier-api/web-app-qa/` kèm `manifest.sha256` & `look_probe.json`, chạy `ui gate` nếu áp dụng.
2. **3 Independent Checkers (3 `invoke_subagent` mới hoàn toàn, read-only, `Model: inherit`):**
   - **Checker 1 — API & Data Integrity (`C1`, `V1.1`):** Đối chiếu API thật vs `master.db`, xác minh không cắt `limit=200`, đúng `Decimal`, đúng mẫu >= 15 SP + >= 5 NCC + >= 6 ca Menu Match (đủ mọi status).
   - **Checker 2 — Zero Fabrication & Copy/Hygiene Audit (`C2`, `V1.2`):** Soát source code + rendered DOM + CSV export bắt mọi dấu hiệu chế/bịa VAT, MOQ, số mẫu, tính tiết kiệm sai, CDN ngoài, lỗi `vi-VN`, rò secret/private path.
   - **Checker 3 — Visual, Responsive & States Proof (`A3`, `V1.3`):** Mở đọc trực tiếp các ảnh screenshot ở `375px`, `768px`, `1440px`, đối chiếu `L1..L5` và chấm `L6..L10` từng màn hình & state.
3. **Vòng sửa lỗi (tối đa 3 vòng):** Gom mọi lỗi `FAIL` → Maker sửa tận gốc → re-test/re-build/re-screenshot → re-verify → `public_firewall.py` → `artifact_seal.py seal /Users/apple/Artifacts` → báo cáo cuối cùng.
