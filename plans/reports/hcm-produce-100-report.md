# Báo cáo Hoàn tất Handoff — 100 Nhà Cung Cấp Rau, Củ, Trái Cây TP.HCM

- **Ngày hoàn tất:** 2027-01-02
- **Repository:** `/Users/apple/Products/fnb-supplier-api` (`main`, commit local — **NO `git push`**)
- **Progress Ledger:** [hcm-produce-100-progress.md](file:///Users/apple/Products/fnb-supplier-api/plans/reports/hcm-produce-100-progress.md)
- **Ảnh tổng hợp (A1):** [hcm_produce_100_summary.png](file:///Users/apple/Artifacts/fnb-supplier-api/hcm_produce_100_summary.png) (`3,337,815 bytes`)
  - SHA-256: `0a1b0494ed2ecb21ccf580fed8523a467e13722203c8b8998547f40df0c01181`
  - HTML nguồn: [hcm_produce_100_summary.html](file:///Users/apple/Artifacts/fnb-supplier-api/hcm_produce_100_summary.html)
- **Master DB:** [master.db](file:///Users/apple/Artifacts/fnb-supplier-api/master.db)
  - SHA-256: `2302bca1c1e68648f58518de1dc9ef7944637c01d52d6342dea999857a608a2c`
- **Artifacts Manifest Seal:** [manifest.json](file:///Users/apple/Artifacts/manifest.json) (`1,219` files sealed)
  - SHA-256: `34b82dc36403f146e9acb46b4e0f0b921b29134f3bcfdf79261dc68931e1fb3b`

---

## 1. Hạng mục Chưa nạp / Skipped / Flagged (Liệt kê trước)

### 1.1. `12 / 100` NCC bị bỏ qua (`skipped` — đã xác minh trực tiếp qua Checker 3 Browser)
Không bypass chống bot/TLS/robots, không bịa giá/địa chỉ:

| Lý do | Số lượng | Domain (Commit) | Bằng chứng xác minh |
|---|---:|---|---|
| `OUTSIDE_HCM` | 4 | `docmofarm.com` (`0eae809`), `lysonfarm.com` (`0c8ca08`), `namphugia.vn` (`e7d5a9d`), `lysonfoods.com` (`cd40bcd`) | Trụ sở ngoài TP.HCM (Đồng Nai, Quảng Ngãi, Thái Nguyên/Hà Nội), không có chi nhánh HCM |
| `SKIP_FLOWERS_ONLY` | 3 | `hoa88.com` (`73c352a`), `thflowers.vn` (`629500c`), `floli.vn` (`c983bd8`) | Chủ yếu bán hoa tươi / điện hoa / mâm quả cưới, không có rau củ / trái cây kg F&B |
| `SKIP_SEO_SPAM` | 2 | `giotraicayquatang.com` (`0cc6594`), `phuongnhifruit.vn` (`afedd8d`) | Site vệ tinh SEO, dữ liệu mẫu (`Lorem ipsum`, `123 Đường ABC`), copy nội dung site khác, không MST/pháp nhân |
| `BLOCKED` | 1 | `bachhoaxanh.com` (`9db8f69`) | `net::ERR_HTTP2_PROTOCOL_ERROR` trên `/robots.txt` và `net::ERR_TIMED_OUT` trên `/`; không bypass |
| `PLACEHOLDER_SITE` | 1 | `traicayhaiminh.vn` (`b883a34`) | Dữ liệu giả (`0111.111.111`, `111 Đường số 1`, `11111111@...`), không MST |
| `NO_PUBLIC_PRICE` | 1 | `traicaysach7fruit.com` (`fc3d6a7`) | Toàn bộ sản phẩm ghi `"Giá: Liên hệ"`, lỗi `"90 VNĐ"` |

### 1.2. Flags dữ liệu cần lưu ý (tuân thủ `C2` / `SP-01..SP-05`)
- **VAT chưa công bố (`price_includes_vat=None`):** `68 / 88` NCC nạp để nguyên `null` (`VAT_UNKNOWN_SP02`), tuyệt đối không bịa thuế suất.
- **Giỏ quà / sản phẩm đóng gói không thương hiệu (`BRAND_REQUIRED`):** giữ ở `ingestion_quarantine` (`status='pending'`) theo `HG-BRAND-02` (ví dụ `360fruit`, `happyfruits`, `kingfruit`, `lovelyfruits`, `gioquatraicaygiatot`, `giotraicaynhapkhau`).
- **Lỗi chính tả giá từ website gốc:** giữ nguyên raw (`chuyensitraicay.com` — Cherry Chile `1500`).
- **Brand `SUNVIEW` vs `Sunview Raisins`:** `master.db` hiện có riêng `SUNVIEW` (`sunview`, 3 dòng) và `Sunview Raisins` (`sunview-raisins`, 15 dòng gồm `greenspacepht`), không gây xung đột khóa.
- **HTTP fallback do lỗi chứng chỉ TLS trên server gốc:** `greenspacepht.com`, `traicay4u.vn`, `traicaynhapkhauhcm.com`.
- **Tôn trọng `robots.txt`:** `fruitstt.vn` (`Crawl-Delay: 10`), `nongsanbaolam.vn` (`Crawl-delay: 10`), `grandmarket.vn` (`Disallow: /?*`), `giotraicaynhapkhau.vn` (`Disallow: /*?page*`), `meronfarm.vn` (`Disallow: /*?*page=`).

---

## 2. Kết quả Tổng hợp

### 2.1. Nhóm 100 Nhà Cung Cấp TP.HCM
- **Tổng số:** **`100 / 100`** (`88` nạp = `2` baseline + `86` mới · `12` verified skips · `0` còn lại)
- **Tổng bản ghi (cohort 100 NCC):** `raw = 64,093` | `offers = 34,685` | `pending = 24,569` | `discarded = 4,839`
- **Chính sách VAT (`88` NCC nạp):** `VAT Included (True) = 12` · `VAT Excluded (False) = 8` · `VAT Undisclosed (None) = 68`
- **Nền tảng kỹ thuật:** `HTML SSR / Microdata = 35` · `Haravan / Sapo JSON API = 29` · `WooCommerce Store API = 23` · `Skipped = 12` · `GraphQL = 1`
- **Quy trình kiểm định:** mỗi 1 NCC đều trải qua 3 checker độc lập (C1 API · C2 Gate/Hygiene · C3 Browser host-verified) và 1 local `git commit` riêng (`C1`, `C2`, `C3`, `C4`).

### 2.2. Hợp nhất `master.db` (`build_master_db.py`)
- **Brand alias fix:** `d612e86` (`fix(master): canonicalize vifood brand alias` — xử lý xung đột duy nhất `'vifood': ['VIFOOD', 'Vifood']` trên toàn bộ 114 DB active).
- **Kết quả build:**
  - `sources = 114` active DBs
  - `suppliers = 124`
  - `offers = 69,866`
  - `pending = 33,376`
  - `discarded = 6,532`
  - `distinct_brands = 4,115` (`0` xung đột)
  - `aliases_updated = 7`
  - `fk_errors = 0` | `integrity_check = ok`
  - `--check-stale`: **`UP_TO_DATE`** (`added=0 removed=0 changed=0`)

### 2.3. Kiểm thử & An toàn
- **Full pytest:** `347 passed, 1 warning in 78.35s` (exit `0`).
- **Public firewall:** `AGENT_OK: Sạch — không thấy lộ mật khẩu/từ khóa cấm trong fnb-supplier-api`.
- **Artifact seal:** `AGENT_OK: Đã niêm phong 1219 file vào Artifacts/manifest.json`.
- **Visual QA (A1):** Đã kiểm tra trực tiếp bằng `read_file` ảnh `hcm_produce_100_summary_top.png`, `hcm_produce_100_summary_bottom.png` và toàn trang `hcm_produce_100_summary.png` (không cắt chữ, không chồng lấn, KPI 1 hàng gọn).
- **Dung lượng ổ đĩa (`df -h /`):** `7.6Gi` còn trống.

---

## 3. Câu hỏi Mở / Đề xuất dọn dẹp (Cần xác nhận trước khi xóa)
1. **File DB nháp gitignored tại root repo:** `fnb_suppliers.db` (`212 KB`, tạo nhầm khi quên `--db-url` trong lượt chạy đầu của `greenspacepht`/`fruitstt`, đã re-ingest chuẩn vào `~/Artifacts/fnb-supplier-api/<slug>/`). Bạn có muốn xóa file `fnb_suppliers.db` ở root repo không?
2. **File preview cũ `.r1.db` / `.r2.db` / `.r3.db` trong `~/Artifacts/fnb-supplier-api/`:** giữ nguyên làm lịch sử audit (đã bị loại khỏi `master.db`). Có muốn giữ lại hay dọn bớt để giải phóng ổ đĩa?
3. **File untracked sẵn có trước phiên:** `web/tsconfig.tsbuildinfo` — giữ nguyên không động tới, không commit.
4. **Đẩy lên remote (`git push`):** chưa thực hiện theo ràng buộc chỉ commit local.
