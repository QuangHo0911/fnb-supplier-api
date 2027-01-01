# Acceptance Criteria — F&B Sourcing & COGS Web App (`run_webapp_20261231`)

Operating mode: **Supervised**
Control plane: Antigravity (`invoke_subagent`)
External evidence dir: `/Users/apple/Artifacts/fnb-supplier-api/web-app-qa/`
Max verify→fix rounds: `3`

## Requirements (A)
- **A1:** Brainstorm & plan hoàn chỉnh về feature, user flow, states, macrostructure, design system và API contract tại `plans/web-app-plan.md` (áp dụng framework `product-brainstorm` + `design-os-designer` + `vn-design-system-ux`).
- **A2:** Web app **mobile-first responsive** (`375px`, `768px`, `1440px`) kết nối trực tiếp API `fnb-supplier-api` (`master.db` gồm 35,993 offers, 43 suppliers khu vực từ 27 tên miền NCC, 47 categories), gồm đầy đủ:
  - **A2.1 Tra cứu giá rẻ nhất & NCC cần liên hệ:** tìm kiếm tiếng Việt (giữ dấu + không dấu), lọc khu vực (`HCM`, `HAN`, `DAD`), danh mục, nhóm danh mục, cơ sở VAT (`included_vat` / `excluded_vat` / `unknown` / `no_price`), chỉ lấy đã duyệt (`approved`) hoặc tất cả, lọc `has_price`, sắp xếp theo giá tăng dần (`unit_price`, `total_price`, `source.raw_price`, `price_per_base_unit` tách bạch rõ cơ sở VAT), xem danh sách offer rẻ nhất kèm so sánh các NCC khác cho cùng SP/quy cách/danh mục, drawer/màn chi tiết SP + lịch sử giá (`GET /v1/offers/{id}/history`) + link nguồn gốc + thông tin liên hệ NCC (`phone`, `secondary_phones`, `address`, `website_url`, `supplier_role`, copy SĐT, `tel:`).
  - **A2.2 Nhập / Import Menu (Item + COGS) -> Đề xuất rẻ hơn & NCC liên hệ:** hỗ trợ cả 3 cách nhập: (a) nhập/sửa tay từng dòng, (b) dán bảng/CSV/TSV nhiều dòng từ Excel/Sheets, (c) upload file `.csv`/`.tsv`; có bước xem trước & ánh xạ cột (preview/column mapping) trước khi chạy; chọn khu vực (`HCM`/`HAN`/`DAD`), cơ sở VAT giá COGS của quán (`excluded_vat` / `included_vat` / `unknown`), và bộ lọc `approved`-only. Kết quả trả về từng dòng món/nguyên liệu với trạng thái rõ ràng (`cheaper_found` / `comparable_only` / `higher_only` / `ambiguous_vat` / `unit_mismatch` / `no_match`), chênh lệch tiền & `%` tiết kiệm **chỉ khi cùng quy cách & cơ sở VAT tương thích**, danh sách NCC cần liên hệ, tổng hợp tiết kiệm đã kiểm chứng (không cộng dồn mơ hồ), chọn NCC thay thế, và xuất báo cáo CSV.
  - **A2.3 Danh bạ NCC & Danh mục:** duyệt toàn bộ 43 NCC thật (`GET /v1/suppliers`, lọc theo thành phố/vai trò/từ khóa) và 47 danh mục (`GET /v1/categories`), bấm vào NCC hoặc danh mục để tra cứu ngay các SP tương ứng.
  - **A2.4 Đầy đủ states:** Loading/skeleton, Empty (chưa có dữ liệu / không tìm thấy khớp bộ lọc), Error (API lỗi / mất kết nối kèm nút `Thử lại`), Long content (tên SP 127 ký tự, tên NCC 64 ký tự, địa chỉ dài, nhiều SĐT phụ), No-price (`Liên hệ`), Unknown VAT (`Chưa rõ VAT`), Pending review (`Chờ duyệt danh mục`), Import preview/parse error/zero rows/partial match.
- **A3:** Screenshot đầy đủ các screens & states ở `375px`, `768px`, `1440px` lưu ngoài Git tại `/Users/apple/Artifacts/fnb-supplier-api/web-app-qa/` kèm file SHA-256 manifest và niêm phong bằng `artifact_seal.py`, được mở xem trực tiếp bằng công cụ đọc ảnh.

## Constraints (C)
- **C1 (Data Fidelity — lấy đúng & đủ data API):**
  - **C1.1:** 100% dữ liệu SP, giá, đơn vị, quy cách, thương hiệu, VAT, URL nguồn, `fetched_at`, và thông tin NCC đến trực tiếp từ API thật đọc `master.db` (không hardcode catalog, không dùng mock data thay API).
  - **C1.2:** Tìm giá rẻ nhất và đối chiếu Menu phải quét trên **toàn bộ 35,993 bản ghi** ở server (không bị cắt cụt ở `limit=200`).
  - **C1.3:** Mọi số tiền chính xác `Decimal` (không lỗi làm tròn float), hiển thị đúng định dạng `vi-VN` kèm `₫`, giữ nguyên giá trị gốc API cho `unit_price`, `total_price`, `source.raw_price`, `price_per_base_unit`, `vat_status`, `vat_rate`, `price_vat_basis`.
  - **C1.4:** Giữ nguyên toàn vẹn các endpoint cũ (`/health`, `/v1/categories`, `/v1/suppliers`, `/v1/offers`, `/v1/category-mappings`, `/v1/ingest/offers`, `/v1/quarantine*`) và toàn bộ bộ test `pytest` hiện có.
- **C2 (Zero Fabrication — không chế, không bịa):**
  - **C2.1:** Không tự đoán/gắn `vat_rate` (8%/10%) cho SP có `vat_rate = null` hoặc `price_vat_basis = unknown`.
  - **C2.2:** Không tính `% tiết kiệm` hoặc khẳng định "rẻ hơn" nếu (a) cơ sở VAT không khớp (`excluded_vat` vs `included_vat` vs `unknown`), hoặc (b) quy cách/đơn vị không thể quy đổi chính xác (lệch đơn vị hoặc thiếu `net_content`). Trường hợp không khớp phải hiển thị rõ `saving = null` / nhãn `Cần đối chiếu VAT` hoặc `Lệch quy cách`.
  - **C2.3:** Không bịa thông tin NCC (không thêm MOQ, phí ship, lead time, đánh giá sao, Zalo/email nếu API không có, chiết khấu sỉ giả, người phụ trách giả). Trường nào `null` hiển thị `Chưa công bố`.
  - **C2.4:** Không bịa số liệu marketing, testimonials, logo wall. Nếu có nút nạp dòng ví dụ trong Import Menu để thử nghiệm UI, phải ghi nhãn rõ là `"Ví dụ định dạng — tự nhập số liệu thật của quán"`, không dùng giá bịa như sự thật.
  - **C2.5:** Ranh giới public repo: không commit secret, `.env`, private host path, dữ liệu khách hàng, hay file ảnh/DB nặng vào Git.
  - **C2.6:** Tiếng Việt chuẩn UX (`vn-design-system-ux`): NFC, `line-height` heading >= `1.20` và body >= `1.50`, font bundle cục bộ hỗ trợ đủ dấu + `₫`, không tải font/asset từ CDN ngoài, tap target >= `24px` (mục tiêu `44px` trên mobile), không tràn ngang (`scrollWidth <= clientWidth`) tại `375/768/1440px`.

## Independent Verification (V)
- **V1:** 3 checker độc lập chạy trong **3 context/session `invoke_subagent` mới hoàn toàn (read-only)** sau khi Maker hoàn tất:
  - **V1.1 (Checker 1 — API & Data Integrity `C1` + `V`):** Đối chiếu API thật vs `master.db` (tổng counts, lọc/sắp xếp toàn DB không mất bản ghi rẻ nhất, mẫu phân tầng >= 15 SP + >= 5 NCC + >= 6 kịch bản Menu Match cả `cheaper_found`, `ambiguous_vat`, `unit_mismatch`, `no_match`, `higher_only`).
  - **V1.2 (Checker 2 — Zero Fabrication & Spec/Copy Audit `C2`):** Quét toàn bộ code frontend/backend mới + HTML/DOM thật + CSV export để phát hiện mọi giả định VAT, tính tiết kiệm sai, thông tin bịa, secret/private path, hardcoded catalog, lỗi tiếng Việt/accessibility/remote CDN.
  - **V1.3 (Checker 3 — Visual/Responsive/States Proof `A3` + `V`):** Kiểm tra toàn bộ screenshot tại `375px`, `768px`, `1440px` và kết quả probe Playwright (`L1..L5`), chấm rubric thị giác (`L6..L10`) với bằng chứng cụ thể cho từng màn hình và từng state (empty, loading, error, long-content, detail, import/mapping/results, suppliers).
- **V2:** Sau khi Checker báo cáo lỗi, Maker sửa lỗi tận gốc (tối đa 3 vòng verify→fix), chạy lại test uncached + rebuild + re-capture screenshot + re-verify các mục liên quan.
- **V3:** Chạy `uv run pytest`, `npm run build` (hoặc tương đương), `public_firewall.py`, `artifact_seal.py seal /Users/apple/Artifacts`, và giữ nguyên các file không thuộc phạm vi (kiểm tra đối chiếu `plans/pin/`).
