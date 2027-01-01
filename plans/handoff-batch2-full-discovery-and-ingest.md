# FULL HANDOFF — Quét mở rộng phễu toàn diện & Nạp toàn bộ NCC công khai `fnb-supplier-api` (Batch 2+)

> **Cách dùng:** Dán toàn bộ nội dung file này vào **1 session mới sạch** để chạy chế độ **Full Handoff** (tự chạy từ Pha 1 → Pha 2, không dừng hỏi giữa chừng; mỗi NCC xong = 1 `git commit` local riêng, **KHÔNG `git push`**). Nếu bị đầy context hoặc chạm ngưỡng ổ cứng `< 5 GB`, session sau đọc lại `discovery_funnel_master.json` + `plans/reports/handoff-batch2-progress.md` và chạy tiếp đúng từ NCC `chua_toi_luot` đầu tiên.

---

## 1. Chế độ, Điểm xuất phát & Hard Stops

- **Operating mode:** **Full Handoff** (tự chạy trọn vẹn Pha 1 → Pha 2 theo vòng lặp khép kín tuần tự; mọi điểm mơ hồ, lệch giá nguồn hoặc pending ghi rõ vào báo cáo cuối để Quang duyệt sau).
- **Trước khi thực thi hoặc spawn bất kỳ subagent nào**, đọc và tuân thủ đầy đủ:
  - `/Users/apple/Products/fnb-supplier-api/AGENTS.md`
  - `/Users/apple/Products/fnb-supplier-api/README.md`
  - `/Users/apple/Products/fnb-supplier-api/docs/mapping-and-hard-gates.md` *(hợp đồng 10 nhóm Hard Gate chống lặp lỗi Gói 1–3 & Round 2–4)*
  - `/Users/apple/opc/ROUTER.md`, `/Users/apple/opc/PRINCIPLES.md`
  - `/Users/apple/.gemini/orchestration-system-by-jang/SKILL.md`, `orchestration-config.md`, `references/dispatch-contract.md`, `references/worker-preamble.md`
- **Baseline:** commit **`9861be7`** trên `main` (`origin/main` = `9861be7`, repo `/Users/apple/Products/fnb-supplier-api`).
  - Đã có **47** starter categories (`db/seed.py`) và **6 NCC hoàn tất** (`8,425` raw = `7,310` offers + `1,067` pending + `48` discarded, `0` lỗi FK, `0` trùng `brand_slug`, `0` lỗi `HG-CONTACT-01`):
    1. `kamereo` (`HCM` + `HN`, `DAD=0`, `4,086` offers) — mẫu API GraphQL vùng (`X-CustomHeader`)
    2. `foodlife` (`DAD`, `421` offers) — mẫu WooCommerce Store API
    3. `topvietfood` (`DAD`, `145` offers) — mẫu WooCommerce Store API (sỉ thịt/hải sản đông lạnh)
    4. `cloudmart` (`DAD` + `HCM`, `1,510` offers) — mẫu WooCommerce Store API (đa vùng/chi nhánh)
    5. `hifood` (`HAN`, `465` offers) — mẫu Sapo `/products.json` (per-variant)
    6. `vinbar` (`HCM`, `683` offers) — mẫu Haravan `/collections/all/products.json` (per-variant)
  - **KHÔNG làm lại** 6 NCC trên. Dùng `connectors/<slug>_client.py`, `adapters/<slug>_adapter.py`, `scripts/refresh_<slug>.py`, `tests/test_<slug>_adapter.py` làm mẫu chuẩn.
  - Phễu cũ để kế thừa (không quét mất dữ liệu cũ): `/Users/apple/Artifacts/fnb-supplier-api/discovery_funnel_batch1.json` (đã có `24` web: `6` đã xong, `3` bỏ qua/deferred `khonguyenlieu.net`, `xuanhafood.com.vn`, `mmpro.vn`, và **`15` web `chua_toi_luot`**).
- **Hard Stops (CẤM TUYỆT ĐỐI):**
  - Không vượt/giải/né CAPTCHA, Cloudflare, Turnstile, anti-bot gate, proof-of-work hay login barrier → đánh dấu `skipped` kèm lý do và chuyển sang site khác.
  - **KHÔNG `git push`**, **KHÔNG `rm`** xóa file cũ, **KHÔNG sửa repo ngoài `fnb-supplier-api`**, **KHÔNG chi tiền / API trả phí**.
  - **KHÔNG commit** `.env`, `.har`, cookie, token, `*.db`, hay raw snapshot / bảng lớn vào Git. Toàn bộ file nặng lưu tại `/Users/apple/Artifacts/fnb-supplier-api/<slug>/` và niêm phong bằng `artifact_seal.py`.
  - **KHÔNG bịa dữ liệu:** không bịa SĐT, địa chỉ, MST thay SĐT, `brand`, `origin_country`, `vat_rate`, `price_includes_vat`, `raw_price`, hay URL giả.
  - **CẤM sửa code lõi (strict read-only core):** không sửa `hard_gates.py`, `services/ingestion.py`, `routes/*`, `scripts/_scope_guard.py`, `tests/test_mapping_guards.py` cũ (chỉ được thêm test mới hoặc file test mới), hay bất kỳ file nào của 6 NCC đã xong (`kamereo_*`, `foodlife_*`, `topvietfood_*`, `cloudmart_*`, `hifood_*`, `vinbar_*`).
    - Nếu gặp alias thương hiệu xuyên DB cần chuẩn hóa (cho `BRAND_CANONICAL_ALIASES` trong `hard_gates.py`) hoặc bug thật ở code lõi / cần migration DB → **không tự sửa**, ghi vào `plans/reports/handoff-batch2-pending.md` (`BLOCKED_CORE_BUG` hoặc `ALIAS_CANDIDATE`) rồi xử lý ở adapter riêng hoặc bỏ qua NCC đó.
    - Được phép bổ sung `UnitCode` / danh mục mới rõ nghĩa vào `enums.py` / `normalize.py` / `db/seed.py` nếu bắt buộc (phải chạy lại **100%** `uv run pytest -v` cũ + mới, và ghi hết vào báo cáo Pending).

---

## 2. Quy tắc vận hành bắt buộc

1. **Xử lý TUẦN TỰ `1 NCC = 1 vòng khép kín = 1 commit local`:**
   - Khám phá API → crawl 100% SP → nạp `<slug>_preview.db` (tách riêng, **KHÔNG đổ vào DB tổng**) → chạy **3 checker độc lập** → sửa tận gốc → chạy lại checker → build `fnb-refresh-<slug>` (bắt buộc nối `scripts/_scope_guard.py`) → `pytest` + idempotency live + `public_firewall.py` + `artifact_seal.py` → cập nhật `README.md` + ledger `plans/reports/handoff-batch2-progress.md` → **`git commit` local `feat(source): add <slug>`** (**KHÔNG `git push`**) → xong hẳn mới sang NCC kế tiếp.
   - `source_platform` tách vùng: `<slug>_hcm`, `<slug>_hn`, `<slug>_dad`.
   - **Cấm làm song song nhiều NCC rồi sửa trộn.**
2. **Phanh tự động (`circuit breaker`) & Ổ cứng (`20Gi` trống hiện tại, ngưỡng dừng `< 5 GB`):**
   - Trước mỗi NCC chạy `df -h /Users/apple/Products/fnb-supplier-api`.
   - Nếu dung lượng trống **`< 5 GB`**: nén `gzip` các raw snapshot/HTML của NCC đã commit & pass 3 checker (giữ nguyên code + file `.gz` + manifest; không `rm` file chưa nén trừ khi chỉ `gzip` in-place thay thế raw tạm theo đúng quy định — **tốt nhất dùng `gzip -k`? KHÔNG, `gzip -k` tốn thêm dung lượng! Nếu cần giải phóng đĩa mà không mất dữ liệu, `gzip` nén 1-file-thay-1-file cho snapshot JSON thô đã seal trước, sau đó chạy lại `artifact_seal.py`, ghi rõ vào báo cáo; còn nếu vẫn `< 5 GB` thì DỪNG nhận NCC mới và xuất báo cáo đầy đủ**).
   - Tối đa **3 vòng sửa → kiểm chứng** cho mỗi NCC. Quá 3 vòng vẫn fail → gắn **`BLOCKED`**, ghi nguyên nhân + ledger `FACT/INFERENCE/UNKNOWN`, giữ workspace sạch (`git status` không kéo file dở dang sang NCC sau), rồi chuyển sang NCC kế tiếp.
3. **Tôn trọng `robots.txt` và `Crawl-delay` thật (Rút kinh nghiệm Batch 1!):**
   - Đọc **live `robots.txt`** của từng website trước khi probe catalog (Batch 1 có lệch ghi chú `Crawl-delay: 10` giữa JSON và báo cáo ở `thucphamplaza`, `farmersmarket`, `phacheviet`, `beemart` — phải đo lại thật!).
   - Đặt `delay_sec >= max(0.5, crawl_delay)`.
   - Nếu `Crawl-delay` lớn (vd `>= 10s`) khiến `số trang API × delay_sec > 25 phút` → gắn **`slow_crawl_queued`** (ghi rõ ước tính trang & thời gian, không bỏ qua `robots.txt` và không làm treo toàn bộ phiên chạy!). Các site có `delay_sec <= 2s` chạy trước; nhóm `slow_crawl_queued` xử lý riêng sau cùng hoặc báo Quang chốt.
   - Gặp HTTP `403`/`429` kéo dài hoặc anti-bot → gắn **`blocked`**, dừng site đó ngay.
4. **Hợp đồng chất lượng `docs/mapping-and-hard-gates.md` (BẮT BUỘC kế thừa mọi guard đã build ở Batch 1):**
   - Dùng trực tiếp helper trong `adapters/base.py`:
     - `is_non_fnb_discard` (`HG-SCOPE-01`) — gọi qua `scripts/_scope_guard.py` (`split_non_fnb_payloads`, `record_non_fnb_discards`) trong **mọi** `refresh_<slug>.py` để ghi **`source_key` thật (`sku:{source_sku}`)**, idempotent, không để `source_key=NULL`.
     - `is_empty_container_or_machine` (`HG-PACK-01`) — chặn dung tích hộp nhựa/lon rỗng/bình/máy/vòi bơm `pump` lọt vào `net_content`.
     - `resolve_frozen_protein_category` (`HG-CAT-01`) — chặn phô mai/đồ chay/đồ hấp-luộc-xông khói-surimi/tươi/hàng có hãng lọt vào `frozen_*_bulk`.
     - `resolve_manufacturing_origin_iso2` (`HG-ORIGIN-01`) — chuẩn NFC, ưu tiên **nước sản xuất/đóng gói/đóng chai** (đã fix dấu phẩy tên công ty và ưu tiên `_MFG_CLAUSE_RE` trước `công nghệ`), giữ nguyên chuỗi đầy đủ ở `origin_region`.
   - `HG-BRAND-06/07`: hãng xác thực in trong tiêu đề luôn thắng `vendor` / category WP; tránh biến thể hoa-thường/khoảng trắng.
   - `HG-PACK-02`: chặn nhân đôi hộp trà (`30g*20 túi` → `30g`, trừ trà sữa/3in1/hòa tan) và bẫy `NET_GRAM × số trái >= 5000g`, cũng như `x 40 TH` / `GÓI 10GR 800 GÓI` / khoảng cân (`400-500g`) / cỡ tôm sushi `4L`.
   - `HG-CONTACT-01`: chỉ lưu **số điện thoại liên hệ thật**, không nhập nhầm MST 10/13 số.
   - **Chính sách VAT trung thực:** `vat_status`/`vat_rate` là optional (`good-to-have`). Không tự suy diễn `% VAT` hay `price_includes_vat` nếu website không công bố rõ; lưu qua `price_vat_basis` (`included_vat` / `excluded_vat` / `unknown` / `no_price`). Khi API nguồn trả `vat=0` (như muối Kamereo), giữ nguyên `taxable, vat_rate=0` nếu không có hóa đơn đỏ xác thực miễn thuế.
   - **Unicode & Hygiene:** chuẩn hóa NFC cho `product_name` / `brand` / `origin_region`, loại bỏ `NBSP` (`\xa0`), HTML entity (`&amp;`, `&#...`), khoảng trắng kép; `raw_category_norm` giữ dấu tiếng Việt.
   - **Toán `Decimal` chính xác:** không làm tròn số nguyên VND; `price_per_base_unit` = `unit_price / normalized_qty` HALF_UP tối đa 4 chữ số thập phân.
   - **Không tin mù gợi ý từ khóa core (`suggested_category_code`):** cấm hạ `REQUIRED` → `OPTIONAL`; ca mơ hồ hoặc thiếu `brand` ở nhóm `REQUIRED` giữ nguyên ở `pending_review` / `ingestion_quarantine`.
5. **Chế độ bền vững xuyên session (khi danh sách NCC lớn):**
   - Duy trì file trạng thái sống `plans/reports/handoff-batch2-progress.md` và cập nhật **sau MỖI NCC hoàn tất / bị chặn**.
   - Nếu context sắp đầy hoặc đã chạy xong 1 đợt `4–6` NCC lớn trong phiên, commit sạch NCC hiện tại, niêm phong Artifacts, cập nhật progress ledger ghi rõ NCC `chua_toi_luot` tiếp theo, và xuất báo cáo cuối session để nối mạch liền (hoặc tiếp tục nếu runtime vẫn còn headroom tốt).

---

## 3. Pha 1 — Quét mở rộng phễu toàn diện (`discovery_funnel_master.json`)

Lưu tại `/Users/apple/Artifacts/fnb-supplier-api/discovery_funnel_master.json` (kèm bản tóm tắt trong báo cáo).

### 3.1 Ma trận tìm kiếm bắt buộc: **7 ngành hàng × 3 thành phố (`HCM`, `HAN`, `DAD`)**
Phải tìm kiếm có hệ thống (dùng `search_web` — **không** bỏ sót vai trò `distributor`, `wholesaler`, `retailer`, `manufacturer`, `producer`):
1. **Rau củ quả tươi & nấm / rau thơm** (HCM, HAN, DAD)
2. **Thịt tươi, thịt đông lạnh & hải sản** (HCM, HAN, DAD)
3. **Đồ khô** (gạo, mì/nui, bún/phở khô, đậu/hạt, bột, đồ hộp, rong biển khô) (HCM, HAN, DAD)
4. **Gia vị, sốt, dầu ăn, muối/đường/nước mắm** (HCM, HAN, DAD)
5. **Đồ uống & sữa / bơ / phô mai** (RTD, nước suối, nước ngọt, cà phê, trà, sữa tươi/kem béo, rượu/bia nếu công khai giá) (HCM, HAN, DAD)
6. **Nguyên liệu pha chế & làm bánh** (siro, puree, trân châu/topping, bột pha chế, chocolate, bơ/kem làm bánh) (HCM, HAN, DAD)
7. **Vật tư, dụng cụ & bao bì F&B** (ly/ống hút/màng ép/hộp mang đi, giấy ăn/giấy in nhiệt, găng tay, hóa chất tẩy rửa, bình gas soda/kem, thiết bị bếp) (HCM, HAN, DAD)

### 3.2 Quy trình gộp & kiểm tra ứng viên
1. **Nạp trước 24 ứng viên cũ** từ `discovery_funnel_batch1.json` (cập nhật lại trạng thái thật: `6` đã xong gồm `hifood` đã thay `khonguyenlieu`; `3` bỏ qua/deferred; **`15` `chua_toi_luot`** cần probe lại `robots.txt` thật).
2. **Tìm thêm tối thiểu 30–60 ứng viên mới** phủ đều 7 ngành × 3 thành phố (phần nào thiếu nguồn thì tìm thêm cho tới khi mỗi ô `(ngành × TP)` có ít nhất 2–3 ứng viên đã kiểm tra hoặc ghi nhận rõ thiếu nguồn công khai).
3. **Loại trùng domain** (`www.` vs bare domain, chi nhánh cùng hệ thống), sau đó **probe thực tế từng ứng viên mới + 15 ứng viên `chua_toi_luot`**:
   - Đọc `robots.txt` (ghi verbatim `Disallow` ảnh hưởng catalog/API và `Crawl-delay`).
   - Dò public API theo thứ tự rẻ nhất: WooCommerce Store API (`/wp-json/wc/store/v1/products?per_page=10&page=1`), Haravan (`/collections/all/products.json?limit=10`), Sapo (`/products.json?limit=10`), Shopify (`/products.json?limit=10`), Sitemap XML / public GraphQL/JSON từ JS bundle (chỉ chế độ công khai không tốn phí).
   - Lấy mẫu giá 10 SP đầu để đo **tỉ lệ có giá công khai > 0** (loại `no public price` nếu toàn `'0'`/`"Liên hệ"`).
   - Xác minh địa chỉ / SĐT công khai phục vụ ít nhất 1 trong `HCM`, `HAN`, `DAD` (không ghi MST vào SĐT!).
4. **Phân loại trạng thái rõ ràng cho MỌI URL:**
   - `completed_baseline` (6 NCC đã xong)
   - `eligible_fast` (`delay_sec <= 2s`, ước tính thời gian ≤ 25 phút — chạy trước, ưu tiên site phủ nhiều TP hoặc bù ngành còn thiếu ở `HAN`/`DAD`/`HCM`!)
   - `slow_crawl_queued` (`Crawl-delay` hợp lệ nhưng tổng thời gian crawl > 25 phút — ghi rõ `pages × delay_sec`)
   - `needs_api_discovery` (SPA/custom storefront cần dò API công khai)
   - `skipped` kèm lý do chính xác: `robots.txt` / `CAPTCHA` / `Cloudflare` / `bot_block` / `login_required` / `no_public_price` / `outside_HCM_HAN_DAD` / `dead_domain` / `duplicate`

**Chốt kiểm chứng Pha 1 trước khi vào Pha 2:** xuất bảng tổng hợp độ phủ `(7 ngành × 3 TP)` + danh sách đầy đủ `eligible_fast` vào `discovery_funnel_master.json` và `plans/reports/handoff-batch2-progress.md`.

---

## 4. Pha 2 — Vòng lặp tuần tự cho TẤT CẢ NCC đủ điều kiện (`eligible_fast` → `needs_api_discovery` có API công khai → `slow_crawl_queued`)

Thứ tự ưu tiên trong từng nhóm: **cân bằng 3 thành phố (`HAN`, `DAD`, `HCM`) và ngành còn mỏng** (đặc biệt rau củ tươi, thịt/hải sản `HAN`/`DAD`, gia vị/đồ khô `DAD`, vật tư/bao bì cả 3 TP).

Với **mỗi** NCC `<slug>`:
1. **Reverse API Engineer 100% sản phẩm công khai:**
   - Lưu raw snapshot + canonical JSON + quarantine JSON + bảng Markdown đầy đủ + `<slug>_preview.db` tại `/Users/apple/Artifacts/fnb-supplier-api/<slug>/`.
   - Kiểm tra xem web có chuyển đổi vùng/chi nhánh (`HCM`/`HAN`/`DAD`) hay không (header/cookie/branch ID/domain con).
2. **Tuân thủ cứng C1 / C2 / C3 + 10 nhóm Hard Gate:**
   - Kế thừa toàn bộ guard trong `adapters/base.py` và quy tắc trong `docs/mapping-and-hard-gates.md`.
   - Phân loại `NON_FNB_DISCARDED` qua `scripts/_scope_guard.py` (`source_key` thật, idempotent).
   - **C1 (Không bịa):** không có → `null`, đúng `supplier_role`.
   - **C2 (Chuẩn API & Hard Gate):** qua `ingest_batch`, `OfferOut`, `HG-BRAND-01..07`, `HG-CONTACT-01`, `HG-SRC-01..05`, `HG-CAT-01`, `HG-PACK-01..02`, `HG-ORIGIN-01`, `HG-SCOPE-01`.
   - **C3 (Khớp web nguồn):** tên, hãng, đơn vị/quy cách, giá chưa VAT/đã VAT/`price_vat_basis`, `% VAT` (nếu có công bố), xuất xứ, URL khớp chính website nguồn.
3. **Kiểm chứng độc lập (`V`) — 3 checker riêng biệt cho MỖI NCC** (dán `references/worker-preamble.md` verbatim vào prompt từng checker!):
   - **Checker 1 (`self`, `Model: "flash"` — read-only):** đối chiếu live API/HTML nguồn trên mẫu phân tầng **30 SP** phủ vùng & danh mục (cả canonical lẫn quarantine) + xác nhận tổng count live + kiểm tra C1 không bịa.
   - **Checker 2 (`self`, `Model: "flash"` — read-only):** kiểm tra **100% dòng** trong `<slug>_preview.db` (`?mode=ro`): `raw == accepted + pending + discarded`, `0` trùng `(source_platform, source_key)` (cả `offers` và `discarded`), `0` `NULL` `source_key` trên `discarded`, `0` lỗi FK, `1:1` `offer_price_history`, `0` `NBSP`/HTML entity/double-space, chuẩn NFC, toán `Decimal` chính xác (≤4dp), `0` lỗi `HG-CONTACT-01`/Hard Gate, `0` lọt `HG-CAT-01`/`HG-SCOPE-01`/`HG-PACK-01`/`HG-ORIGIN-01`, kiểm tra chéo **DB ↔ JSON ↔ Markdown**, kiểm tra **không lộ secret/token**, kiểm tra **`0` xung đột `brand_slug`** với 6 DB baseline.
   - **Checker 3 (`browser`, `Model: "flash"`):** mở trực quan trang liên hệ/chính sách bán hàng (để lấy chứng cứ SĐT, địa chỉ, điều khoản VAT) + **tối thiểu 6 trang SP thật** phủ các danh mục và lưu screenshot bằng chứng (bắt buộc xác minh lại với `BROWSER_HOST_FACTS`). Kiểm tra đủ **4 bẫy giá:**
     - **(a) Vùng/chi nhánh (`HCM`/`HAN`/`DAD`)**
     - **(b) Thuế VAT (`đã gồm` vs `chưa gồm` vs `mâu thuẫn` vs `không công bố` vs `%`)**
     - **(c) Quy cách vs đơn vị bán (1 lẻ vs 1 thùng/kg/khay)**
     - **(d) Giá gốc vs giá KM / bậc sỉ / MOQ**
   - Lệch thật → sửa tận gốc trong adapter/client, rebuild, chạy lại checker liên quan (tối đa **3 vòng** `circuit breaker`; quá 3 vòng → `BLOCKED`, giữ sạch repo, chuyển NCC tiếp!).
4. **Build CLI cập nhật tái sử dụng `fnb-refresh-<slug>`:**
   - `connectors/<slug>_client.py`: retry mạng, `delay_sec >= max(0.5, crawl_delay)`, header/cookie vùng đúng, fail-loud khi HTTP ≠ 200 / API lỗi / thiếu `totalResults` / `null` bất thường.
   - `adapters/<slug>_adapter.py`: kế thừa `BaseSourceAdapter`, dùng lại helper `adapters/base.py`, khai báo rõ `source_price_includes_vat` (và per-record `None` nếu nguồn không đồng nhất/không công bố).
   - `scripts/refresh_<slug>.py`: hỗ trợ `--regions`, `--db-url`, `--api-url`, `--dry-run`, `--limit >= 1`, `--delay-sec >= 0`, `--raw-out`, **bắt buộc dùng `split_non_fnb_payloads` & `record_non_fnb_discards` từ `scripts/_scope_guard.py`**.
   - Entrypoint `fnb-refresh-<slug>` trong `pyproject.toml` + test offline `tests/test_<slug>_adapter.py` (mock transport, không gọi mạng thật trong `pytest`).
5. **Bằng chứng bắt buộc TRƯỚC mỗi `git commit` local:**
   - `uv run pytest -v` (toàn bộ suite cũ + mới) pass **100%** (uncached, không `|| true`, không skip).
   - `uv run fnb-refresh-<slug> --dry-run` pass & không tạo file DB đích; `--limit 0` trả exit code **`2`**.
   - Chạy live lần 2 (`--limit 25`) vào `<slug>_preview.db` chứng minh **idempotent** (`accepted=0`, số `offers`, `offer_price_history`, và `discarded` không tăng khi dữ liệu không đổi).
   - `python3 /Users/apple/opc/spine/public_firewall.py /Users/apple/Products/fnb-supplier-api` → `AGENT_OK`.
   - `python3 /Users/apple/opc/spine/artifact_seal.py seal /Users/apple/Artifacts` → `AGENT_OK`.
   - Cập nhật `README.md` (thêm dòng lệnh `fnb-refresh-<slug>`) + cập nhật `plans/reports/handoff-batch2-progress.md`.
   - **`git commit` local: `feat(source): add <slug>`** (**KHÔNG `git push`**).

---

## 5. Đầu ra bắt buộc cuối đợt (`A`)

Ghi báo cáo tổng hợp duy nhất tại `plans/reports/handoff-batch2-report.md` (kèm đường dẫn + SHA-256 tới từng artifact trong `/Users/apple/Artifacts/fnb-supplier-api/<slug>/` và link tới `discovery_funnel_master.json`), đủ **5 mục**:
1. **Phễu mở rộng & Ma trận độ phủ (`7 ngành × 3 TP`) + Bảng NCC hoàn tất:** tổng ứng viên cũ + mới → trùng/loại → bị bỏ qua → đủ điều kiện → hoàn tất / `BLOCKED` / `slow_crawl_queued`. Với mỗi NCC hoàn tất: slug, tên, vai trò, vùng `HCM/HAN/DAD`, live total, `accepted`, `pending`, `discarded`, kết quả 3 checker + 4 bẫy giá `(a)(b)(c)(d)`, lệnh `fnb-refresh-<slug>`, mã **commit local**.
2. **Chưa làm gì & Website bị bỏ qua:** liệt kê mọi URL không crawl được + lý do chính xác (`robots.txt` / `CAPTCHA` / `Cloudflare` / `bot_block` / `login_required` / `no_public_price` / `outside_HCM_HAN_DAD` / `dead_domain` / `slow_crawl_queued` / `needs_api_discovery` / `chua_toi_luot`).
3. **Chưa kiểm chứng / Blocker / Rủi ro (đưa lên ĐẦU mục 3):** gắn nhãn `FACT / INFERENCE / ASSUMPTION / UNKNOWN` cho mọi NCC `BLOCKED`, `BLOCKED_CORE_BUG` (file:dòng + input tái hiện), mâu thuẫn giá/VAT trên web nguồn, và phần chưa kiểm chứng live.
4. **Danh sách Pending cần Quang duyệt sau:** `UnitCode`/danh mục mới (nếu có), `ALIAS_CANDIDATE` xuyên DB cần thêm vào `hard_gates.py`, danh mục mơ hồ còn `pending_review`, bảng tóm tắt `ingestion_quarantine` theo `reason_code`, NCC thiếu SĐT/địa chỉ công khai, đề xuất xử lý `slow_crawl_queued`, và đề xuất dọn dung lượng ổ cứng (nếu đã nén `gzip` hoặc chạm `< 5 GB`).
5. **Bằng chứng kiểm tra cuối:** output thật của `df -h`, `uv run pytest -v`, `public_firewall.py`, `artifact_seal.py`, `git log --oneline -n 25`, và `git status -s` (xác nhận **chưa `git push`**).
