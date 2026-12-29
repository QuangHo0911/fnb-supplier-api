# Step 2 Summary — Reverse API Engineer `https://kamereo.vn/` (GATE-2)

## Kết quả thu thập 100% sản phẩm công khai (không cần login/CAPTCHA)
- **API nguồn:** `https://buyer-graphql.prod.kamereo.vn` (`productSearch` + `product` multi-alias + **bắt buộc HTTP header `X-CustomHeader: HCM|HN`** để lấy đúng giá & tồn kho từng vùng!).
- **Độ phủ theo 3 thành phố yêu cầu:**
  - **`HCM`:** **2.493 / 2.493** SP (100%)
  - **`HAN` (`HN`):** **1.662 / 1.662** SP (100% — **đã sửa 1.278 giá HN và 380 trạng thái kho HN** bị lệch khi thiếu `X-CustomHeader: HN`!)
  - **`DAD` (Đà Nẵng):** **0** (`productSearch` trả `null` — Kamereo hiện không phục vụ Đà Nẵng)
  - **Tổng bản ghi đưa qua API:** **4.155** (**2.798** sản phẩm duy nhất; giao nhau HCM ∩ HN = **1.357**)
  - **Khớp `netUomPrice`:** `3.412 / 3.412` (0 lệch)
  - **Khớp `VAT`:** `4.155 / 4.155` (0 lệch)
  - **Giá ảo `0 ₫` / `1 ₫`:** **0** *(giảm từ 207 → 0 sau khi sửa `X-CustomHeader`!)*
  - **Số dòng `total_price` thập phân (do luật "không làm tròn"):** **1** (`kamereo_hn` `K208`, `Ớt Chuông Đỏ Đà Lạt 200g`: `14.286 × 1,05 = 15.000,3`).
- **Phân loại qua Hard Gate:**
  - **Qua Hard Gate (`offers` chính):** **3.968** (`2.386` HCM + `1.582` HN) — trong đó `2.947` `approved` + `1.021` `pending_review` *(100% nhóm `pending_review` đều có thương hiệu hợp lệ, 0 `unbranded`!)*.
  - **Tạm giữ (`ingestion_quarantine`):** **187** (`107` HCM + `80` HN):
    - `BRAND_REQUIRED`: **76** (mì/nui, hải sản chế biến, gạo, gia vị, xốt, giấm, bia, sữa, xúc xích... thiếu thương hiệu thật trên chính Kamereo)
    - `SCHEMA_VALIDATION_ERROR`: **81** (100% do 4 đơn vị đóng gói chưa có trong `UnitCode`: `PAIL: 63`, `BLOCK: 6`, `ROLL: 6`, `SET: 6`)
    - `UNKNOWN_CATEGORY_MISSING_BRAND`: **30** (danh mục chưa ánh xạ + thiếu thương hiệu)
- **Nguồn URL (0 URL bịa):** `3.932` URL từ `sitemap.xml` + `27` URL từ `detailsV2` + `196` URL tìm kiếm chính thức `https://kamereo.vn/market?q=<SKU>` *(đều trả HTTP 200)*.
- **Thông tin `distributor` thật (`KAMEREO` — 0 NCC gốc bị bịa):**
  - **HCM:** `Tầng 1 - Tòa nhà The Manor Officetel, Số 89 đường Nguyễn Hữu Cảnh, Phường Thạnh Mỹ Tây, Thành phố Hồ Chí Minh` · `+84812463727` · `https://kamereo.vn`
  - **HN:** `Tầng 13 - Tòa nhà Detech Tower II, 107 Nguyễn Phong Sắc, Phường Dịch Vọng Hậu, Quận Cầu Giấy, Hà Nội` · `+84902163816` (phụ: `+84812463727`) · `https://kamereo.vn`
  - *(Lưu ý trung thực: trang `/lien-he-kamereo` & `main.0b1613a7.js` xác nhận `0812 46 37 27`, `info@kamereo.vn` và địa chỉ 2 tòa nhà; riêng số `0902 163 816` và chi tiết `Tầng 1` / `Tầng 13` / `Phường Dịch Vọng Hậu` lấy trực tiếp từ `detailsV2` trong GraphQL sản phẩm như `GRO289`.)*

## Tệp đầu ra (ngoài Git, đã niêm phong `Artifacts/manifest.json`)
- **Bảng Markdown toàn bộ 4.155 dòng để duyệt:** `/Users/apple/Artifacts/fnb-supplier-api/kamereo_products_table.md` (`3.968` offer + `187` quarantine)
- **Canonical JSON:** `/Users/apple/Artifacts/fnb-supplier-api/kamereo_canonical_offers.json`
- **Quarantine JSON:** `/Users/apple/Artifacts/fnb-supplier-api/kamereo_quarantine.json`
- **Preview SQLite DB:** `/Users/apple/Artifacts/fnb-supplier-api/kamereo_step2_preview.db`

## Kết quả 3 checker độc lập (model `flash`)
- **Checker 1 (`66d6516d-4a2a-45c5-9b72-9abe49f8456b`, GraphQL live):** [step2-flash-checker-1.md](step2-flash-checker-1.md) — lượt 2: **`30/30` khớp tuyệt đối** (20 HN + 10 HCM).
- **Checker 2 (`561bf46d-c77c-44ce-beba-50239a5faa6b`, kiểm tra 100% 4.155 dòng):** [step2-flash-checker-2.md](step2-flash-checker-2.md) — lượt 2: **`PASS` 100%** (0 lỗi schema, 0 lỗi toán, 0 lỗi Hard Gate, 0 lệch DB↔JSON↔MD, 0 rò secret).
- **Checker 3 (`e611c72d-ef1e-471c-8d2c-2a813799ebe7`, trình duyệt live `kamereo.vn`):** [step2-flash-checker-3.md](step2-flash-checker-3.md) — **chính là checker đã bắt được bug `X-CustomHeader: HN`** (`A389` HN `91.000 ₫` vs HCM `95.000 ₫`), 5/5 trang HCM + `/lien-he-kamereo` khớp tuyệt đối!

## Quyết định cần Quang duyệt tại GATE-2 trước khi sang Bước 3
1. **Duyệt bảng sản phẩm Kamereo** (đã kiểm tra đủ HCM/HN, DAD không có dữ liệu, không bịa NCC)?
2. **4 đơn vị bị quarantine (`81` SP):** có thêm **`pail` (xô), `block` (khối), `roll` (cuộn), `set` (bộ)** vào `UnitCode` ở Bước 3 không?
3. **Danh mục chưa ánh xạ (`1.021` offer có brand đang `pending_review` + `30` thiếu brand):** trong Bước 3 giữ nguyên mapping này (đồ ăn vặt/đồ hộp/rau củ chế biến/nguyên liệu xay nhuyễn/phi thực phẩm tách chờ duyệt) hay bổ sung luôn mapping `Gạo, Mì, Đồ Khô > Đồ Hộp`, `Trái Cây, Rau Củ > Rau Củ Chế Biến`, `Tiện Ích Nhà Bếp`...?
4. **Hàng `K208` HN (`14.286 × 1,05 = 15.000,3`):** giữ đúng `15000.3` (luật không làm tròn) nhé?
