# Quy tắc Mapping & Hard Gate (Chống lặp lỗi Gói 1, 2, 3)

Tài liệu này là **hợp đồng bắt buộc** khi thêm bất kỳ nhà cung cấp mới nào (Batch 2+) vào `fnb-supplier-api`. Mọi adapter mới phải kế thừa từ [base.py](file:///Users/apple/Products/fnb-supplier-api/src/fnb_supplier_api/adapters/base.py) và dùng lại các chốt chặn dưới đây — **không viết lại regex rời rạc dễ dính lỗi cũ**.

---

## 1. Bảng 10 Hard Gate đầy đủ

| Mã Gate | Nơi thực thi | Chặn lỗi gì (ví dụ thật đã gặp) | Hành vi khi vi phạm |
|---|---|---|---|
| `HG-BRAND-01..05` | [hard_gates.py](file:///Users/apple/Products/fnb-supplier-api/src/fnb_supplier_api/hard_gates.py) | Thiếu danh mục, thiếu `brand` trên nhóm `REQUIRED`, lách blocklist (`N/A`, `không có`, homoglyph, ký tự ẩn), lệch `brand_status × brand`, mất dấu `.` trên `Co.`/`Ltd.`/`Inc.` | `quarantine` (`BRAND_REQUIRED`, `BRAND_BLOCKLISTED`...) |
| `HG-BRAND-06` *(mới)* | `BRAND_CANONICAL_ALIASES` trong [hard_gates.py](file:///Users/apple/Products/fnb-supplier-api/src/fnb_supplier_api/hard_gates.py) | Trùng/tách `brand_slug` xuyên DB & trong cùng DB (`Nissi`/`NISSI`, `Osterberg`/`OSTERBERG`, `Lavie`/`La Vie`, `RedBull`/`Red Bull`, `Kun Han`/`KUNHAN`, `SunUp`/`SUN UP`, `Rich's`/`RICH'S`, `Midfiled`/`Midfield`, `Wondeful`/`Wonderful`, `Nesle`/`Nestlé`) | Tự chuẩn hóa về 1 tên hiển thị duy nhất |
| `HG-BRAND-07` *(mới)* | Adapter tầng Shopify/Haravan/WooCommerce | Trường `vendor` / category WP **sai lệch với tên sản phẩm** (`TRÌNH HUY` trên `DOUXIAN`, `LERMAO` trên `MAOMAO`, `Dilmah` trên `PHÁT GIA NGUYÊN`, `Golden Farm` trên `Mama Rosa`, `Chesdale` nằm trong category `'ANCHOR'`) | Tên hãng xác thực trong **tiêu đề sản phẩm** luôn thắng `vendor`/category |
| `HG-CONTACT-01` | [hard_gates.py](file:///Users/apple/Products/fnb-supplier-api/src/fnb_supplier_api/hard_gates.py) | Nhập nhầm Mã số thuế (MST 10/13 số) vào `suppliers.phone` hoặc số điện thoại sai định dạng | Reject `422` (`TAX_CODE_NOT_PHONE` / `INVALID_CONTACT_PHONE`) |
| `HG-SRC-01..05` | [hard_gates.py](file:///Users/apple/Products/fnb-supplier-api/src/fnb_supplier_api/hard_gates.py) | URL bẩn/SSRF/lộ token, thiếu URL, trùng khóa upsert, lệch số học tách VAT (`> 0.01₫`), `fetched_at` thiếu múi giờ, `http_status >= 400`. `vat_status`/`vat_rate` là **good-to-have** (tùy chọn); trạng thái VAT lưu qua `price_vat_basis` (`included_vat` / `excluded_vat` / `unknown` / `no_price`) | `quarantine` / `422` |
| `HG-CAT-01` *(mới)* | `resolve_frozen_protein_category` trong [base.py](file:///Users/apple/Products/fnb-supplier-api/src/fnb_supplier_api/adapters/base.py) | Phô mai (`Mozzarella`), cá chay, đồ hấp/xông khói/tẩm bột/surimi/ghẹ farci/cá trích ép trứng, cá hồi tươi, hoặc hàng có hãng bị lọt vào `frozen_meat_bulk` / `frozen_seafood_bulk` | Chặn chuyển sang `*_bulk`; giữ `REQUIRED` cho đồ chế biến/có hãng, route đúng `butter_cheese`/`frozen_prepared_food`/`fresh_*` |
| `HG-PACK-01` *(mới)* | `is_empty_container_or_machine` & regex biên Unicode trong [base.py](file:///Users/apple/Products/fnb-supplier-api/src/fnb_supplier_api/adapters/base.py) | `25 gói`→`25g`; tôm sushi `4L`→`4 l`; `TÀU HŨ`→`jar`; `TRÀ TÚI LỌC`→`bag`; nhân đôi hộp trà `30g*20 túi`→`600g`; dung tích hộp nhựa/lon rỗng/máy móc (`1.5L`, `700ML`, `150KG`)→`net_content` | Biên Unicode `(?=$|[\s).,;/|*×x+\-])`; `net_content = null` cho đồ đựng rỗng/máy móc/cỡ `4L`; chặn nhân đôi hộp trà |
| `HG-PACK-02` *(mới)* | Adapter tính `baseUnit × netUnit` (như [kamereo_adapter.py](file:///Users/apple/Products/fnb-supplier-api/src/fnb_supplier_api/adapters/kamereo_adapter.py)) | Hộp `Dâu Tây Đà Lạt 500g` × `36/49/64 Trái` → **`18kg / 24.5kg / 32kg`** | Khi `netUom == NET_GRAM` + tiêu đề dạng `N Trái/Hộp` + tích `>= 5000g`, chỉ lấy `netUnit` (không nhân số trái!) |
| `HG-ORIGIN-01` *(mới)* | `resolve_manufacturing_origin_iso2` trong [base.py](file:///Users/apple/Products/fnb-supplier-api/src/fnb_supplier_api/adapters/base.py) | Category/vendor đè ngược `Xuất xứ:` (`FL-3176` `Canada` bị ghi `AU`; `Eurodeli Đài Loan` bị ghi `VN`); bỏ sót nước sản xuất/đóng gói khi có 2 quốc gia (`Anh Quốc, đóng gói tại U.A.E` → `AE`, `Pháp – đóng chai tại Malaysia` → `MY`) | Văn bản `Xuất xứ:`/`nhập khẩu từ`/`sản xuất tại` luôn thắng category & vendor; ưu tiên **nước sản xuất/đóng gói**, giữ nguyên chuỗi đầy đủ ở `origin_region` |
| `HG-SCOPE-01` *(mới)* | `is_non_fnb_discard` trong [base.py](file:///Users/apple/Products/fnb-supplier-api/src/fnb_supplier_api/adapters/base.py) | Voucher, đồ decor chụp ảnh, khóa học, dịch vụ setup, chành xe, in logo/thẻ tích điểm, khẩu trang vải, que cắm/nến số/cánh thiên thần/vương miện bánh kem, sách công thức, mô hình ly lọt vào `offers` hoặc `pending` | Giữ trong `ingestion_quarantine` với `status='discarded'` (không xóa mất dấu vết kiểm toán). *Ngoại lệ đã chốt:* bình gas `ISI`/`Whip-it` → `kitchen_consumable`; loa `IPOS` & chân menu LED → `office_household` |

---

## 2. Thứ tự ưu tiên chuẩn khi viết Adapter cho nguồn mới

### A. Thứ tự chọn `category_code` (từ cụ thể → tổng quát, CẤM duyệt mù theo bảng chữ cái ABC!)
1. **Override cấp tiêu đề rõ nghĩa** (`milk_cream` trước `butter_cheese`, `processed_seafood` trước `CÁ`, `sauce_condiment` trước `MỲ Ý`, `processed_meat` trước `HÀNG CHẾ BIẾN SẴN`, `specialty_oil` trước `cooking_oil`/`OLIU`, `syrup_puree` trước `beverage_rtd` cho siro/mứt/nước cốt/Sunquick, `alcohol_spirits` trừ `0%` cồn).
2. **Mapping 1-to-1 `raw_category_path`** (kiểm tra kỹ ký tự Unicode `-` vs `–`, `...` vs `…`!).
3. **`resolve_frozen_protein_category(mapped_cat, name, brand)`** (`HG-CAT-01`).
4. Không rõ → để `category_code = None` (`pending_review`), **tuyệt đối không tin mù `suggested_category_code`**.

### B. Thứ tự chọn `brand`
1. **Chống xung đột `HG-BRAND-07`:** hãng thật xác thực trong tiêu đề thắng `vendor` / category WP.
2. Trường hãng chính thức của nhà sản xuất (bỏ qua tên nhà phân phối, tính từ, tên nước, giống bò `Black Angus`/`Wagyu`, placeholder).
3. Fallback tìm hãng in nguyên văn trong tiêu đề.
4. `clean_display_brand` (`HG-BRAND-05` + `HG-BRAND-06` chuẩn hóa alias/hoa-thường/dấu `.` của `Co.`/`Ltd.`/`Inc.`).

### C. Thứ tự chọn `unit` & `net_content`
1. **Đơn vị bán thực tế:** ưu tiên tag đầu tiêu đề (`[Thùng]`, `[Lốc]`, `[Bao]`) → khuyến mãi (`MUA N <UNIT> GIẢM`) → đơn vị cuối tên (`– Chai`, `(Gói)`, `/hộp`) → URL slug (`-goi`, `-chai`, `-hop`, `-lon`, `-tui`, `-xo`, `-vi`) → trường `uom` của API.
2. **Loại trừ bẫy chuỗi con trước khi match đơn vị:** xóa `tàu hũ`/`tàu hủ` (không match `jar`), xóa `trà túi lọc` (không match `bag`).
3. **Tính `net_content`:** chặn máy móc/đồ đựng rỗng (`EMPTY_CONTAINER_RE`), cỡ tôm sushi `[1-6]L`, khoảng cân (`1-1.5kg`, `400g-500g`), bẫy nhân đôi hộp trà (`30g*20 túi` → `30g`), và bẫy `NET_GRAM × fruit_count >= 5000g` (`HG-PACK-02`).

### D. Thứ tự chọn `origin_country`
1. Dòng `Xuất xứ:` / `nhập khẩu từ` / `sản xuất tại` trong mô tả gốc (`HG-ORIGIN-01`: ưu tiên nước đóng gói/sản xuất).
2. Quốc gia đơn lẻ rõ ràng trong tiêu đề (bỏ qua cụm `cắt kiểu`, `trà thái`).
3. Fallback từ category hoặc `vendor` chỉ khi bước 1 và 2 trả `None`.
4. Danh sách nhiều quốc gia (`Mỹ – Brazil`) hoặc chỉ nguyên liệu phụ (`Bỉ (socola)`) → `origin_country = None`, giữ nguyên chuỗi ở `origin_region`.

---

## 3. Quy trình bắt buộc sau mỗi lần thêm/sửa nguồn
1. Chạy `uv run pytest -v` (bao gồm [test_mapping_guards.py](file:///Users/apple/Products/fnb-supplier-api/tests/test_mapping_guards.py)).
2. Chạy đối soát `raw == offers + pending + discarded`, `0` trùng `(source_platform, source_key)`, `0` lỗi `HG-CONTACT-01`, `0` `NBSP`/HTML entity.
3. Dùng **3 checker độc lập (read-only)** kiểm tra chéo trước khi push: (1) Category/Bulk/Discard, (2) Unit/Net-Content/Origin, (3) Brand/VAT/Provenance/Quarantine.
4. Chạy `public_firewall.py` và `artifact_seal.py seal /Users/apple/Artifacts`.
