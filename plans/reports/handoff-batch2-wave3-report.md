# Báo cáo Batch 2 — Wave 3: Rượu chai & Đồ Âu HoReCa (`thucphamvietnam`, `redapron`, `lsplace`, `qkawine`, `winecellar`, `ruouvn`)

- **Ngày chốt:** 2026-12-30
- **Baseline pushed (`origin/main`):** `a0f0f39` (`21` NCC, `96 passed`)
- **HEAD local (CHƯA `git push`):** `d94ea3d` (`+6` commit NCC Wave 3; `+1` commit docs báo cáo này)
- **Tổng danh mục hiện tại (`27` DB active):** **`46,414` raw** = **`35,993` offers** + **`8,726` pending** + **`1,695` discarded**, `0` lỗi FK, `0` xung đột `brand_slug` xuyên 27 DB
- **Đóng góp riêng Wave 3 (`+6` NCC):** **`34,028` raw** = **`25,147` offers** + **`7,260` pending** + **`1,621` discarded**
- **Phễu tổng (`discovery_funnel_master.json`, SHA-256 `0fb32872f786332cad6928059dae28376a9f7642588756144e260766d2b688a5`):** `144` domain = `27` hoàn tất + `30` skipped + `25` `eligible_fast` + `62` `needs_api_discovery`

---

## 1. Chưa kiểm chứng / Blocker / Rủi ro (Ưu tiên đầu báo cáo)

- **UNKNOWN — Giỏ hàng/checkout & phí ship theo vùng:** Cả 3 checker đều chạy chế độ read-only nên chưa đặt đơn thử/tính phí ship hoặc chiết khấu thùng thực tế ở bước checkout trên `winecellar.vn`, `ruouvn.com`, `redapron.vn`, `qkawine.com`, `lsplace.com.vn`, `thucphamvietnam.vn`.
- **UNKNOWN — Thuế suất VAT `%` cụ thể:** `redapron` & `winecellar` công bố rõ `"đã bao gồm VAT"`, `qkawine` công bố rõ `"chưa bao gồm thuế GTGT (VAT)"`, còn `thucphamvietnam`, `lsplace`, `ruouvn` không công bố đã/chưa gồm VAT; **không** NCC nào trong 6 site ghi `%` VAT theo từng dòng hàng nên hệ thống giữ `vat_rate=NULL` (không tự bịa `8%`/`10%`).
- **FACT — Cổng 18+ khi duyệt visual `redapron`:** `Browser Checker` bị popup xác nhận 18+ che giao diện khi chụp màn hình; nội dung `DOM` / `ld+json` và giá `"Giá sản phẩm đã bao gồm VAT"` đã được xác thực đầy đủ.
- **FACT — Lỗi dữ liệu nguồn (`SP-04`) tại `ruouvn.com`:**
  - `130` sản phẩm live hiển thị giá cắt số `< 100,000 ₫` (ví dụ `Macallan 30 Double Cask` = `127 ₫`, `Glenfiddich 12 Sherry Cask` = `1 ₫`, `Giỏ Quà Tết MS14` = `88 ₫`). Adapter giữ trung thực `source_raw_price=NULL` (không tự nhân 1.000/1.000.000) và ghi nguyên văn toàn bộ `131` cảnh báo (gồm `5324 The Glenlivet 12` `114,000 ₫` gắn cờ `flag_only_kept_raw`) vào [ruouvn_price_anomalies.json](file:///Users/apple/Artifacts/fnb-supplier-api/ruouvn/ruouvn_price_anomalies.json).
  - `36` URL slug lệch tên sản phẩm trên nguồn (vd `Craggy Range` nằm ở URL `cloudy-bay`) và `2` chai tên Pháp bị nguồn gắn danh mục `Rượu Vang Ý` (`RV098830646 Patriarche Nuits Saint-Georges`, `RV098830043 Château Olivie Blanc`).
- **FACT — Lỗi dữ liệu nguồn (`SP-04`) tại `winecellar.vn`:**
  - `4` chai magnum (`VD/0905-3L-21`, `VD/0905-3L-20`, `VD/0904-3L-2018`, `VD/0865-1.5L-17`) bị dán sai thuộc tính `pa_dung-tich` (`1500ml`/`750ml`) — đã sửa ở vòng 2 ưu tiên tên+SKU khớp (`3000 ml` / `1500 ml`).
  - `Jules Destrooper` bánh Bỉ có `pa_quoc-gia = 'Bia Bỉ'` trên nguồn (đã giữ nguyên `origin_region` trung thực, `origin_country='BE'`).
  - `WCL-53348` (`Hộp quà Bách Lộc`, pending `BRAND_REQUIRED`) còn `raw_payload.category_code='alcohol_spirits'` dù là bộ ly (không hardcode PID để vá).
- **FACT — Kiểm chứng live theo mẫu phân tầng:** Live API Checker xác thực 30–43 SP/NCC trực tiếp qua HTTP/API; phần còn lại được kiểm chứng 100% trên SQLite `?mode=ro` và đối chiếu JSON/MD.
- **FACT — Ổ cứng (`df -h`):** `/System/Volumes/Data` còn **`15Gi`** trống (`93%` used), an toàn trên ngưỡng circuit breaker `5 GB`.

---

## 2. Kết quả Wave 3 — Bảng 6 NCC hoàn tất & Bằng chứng `A2`

| # | Slug | Vai trò & Vùng | Nền tảng API | VAT Basis | Raw (`offers` / `pend` / `disc`) | Brands | Checkers (1/2/3) | Commit local | Screenshot `A2` (SHA-256) |
|---|---|---|---|---|---|---:|---|---|---|
| 1 | `thucphamvietnam` | `distributor` · `HAN` | Sapo JSON | `unknown` | `418` (`382` / `31` / `5`) | `46` | R2 `PWF` / `PWF` / `PWF` | `6503e87` | [thucphamvietnam_api_table.png](file:///Users/apple/Artifacts/fnb-supplier-api/thucphamvietnam/thucphamvietnam_api_table.png) (`725d9db8...cdea`) |
| 2 | `redapron` | `distributor` · `HAN,HCM,DAD` | Haravan JSON | `included_vat` (no `%`) | `10,464` (`10,164` / `207` / `93`) | `461` | R2 `PWF` / `PWF` / `DOM_18+` | `633198f` | [redapron_api_table.png](file:///Users/apple/Artifacts/fnb-supplier-api/redapron/redapron_api_table.png) (`6c43fb56...c33b`) |
| 3 | `lsplace` | `retailer` · `HAN` | Haravan JSON | `unknown` | `8,716` (`5,195` / `1,998` / `1,523`) | `676` | R3 `PWF` / `PWF` / `PWF` | `d7ed1ae` | [lsplace_api_table.png](file:///Users/apple/Artifacts/fnb-supplier-api/lsplace/lsplace_api_table.png) (`5484552c...623`) |
| 4 | `qkawine` | `distributor` · `HAN` | Woo Store v1 | `excluded_vat` (no `%`) | `2,757` (`2,737` / `20` / `0`) | `880` | R2 `PWF` / `PWF` / `PWF` | `618fe35` | [qkawine_api_table.png](file:///Users/apple/Artifacts/fnb-supplier-api/qkawine/qkawine_api_table.png) (`997bd250...350`) |
| 5 | `winecellar` | `distributor` · `HAN,HCM,DAD` | Woo Store v1 | `included_vat` (no `%`) | `5,556` (`4,794` / `762` / `0`) | `267` | R2 `PWF` / `PWF` / `PWF` | `8eb2cae` | [winecellar_api_table.png](file:///Users/apple/Artifacts/fnb-supplier-api/winecellar/winecellar_api_table.png) (`c3a5f771...5e01`) |
| 6 | `ruouvn` | `retailer` · `HAN,HCM,DAD` | Woo Store v1 | `unknown` | `6,117` (`1,875` / `4,242` / `0`) | `248` | R2 `PWF` / `PWF` / `PWF` | `d94ea3d` | [ruouvn_api_table.png](file:///Users/apple/Artifacts/fnb-supplier-api/ruouvn/ruouvn_api_table.png) (`d369190b...67a7`) |

*(Ghi chú: `PWF` = `PASS_WITH_FLAGS`, `DOM_18+` = popup 18+ che chụp màn hình nhưng đã xác thực DOM/`ld+json`. Ảnh tổng hợp xuyên 6 DB Wave 3: [wave3_spirits_euro_review.png](file:///Users/apple/Artifacts/fnb-supplier-api/wave3_spirits_euro_review.png), SHA-256 `ca2a9b1e6ce653ed3c6b46b1c947b87f324abaf95a983092bde10ef459be2348`.)*

### Độ phủ trước → sau Wave 3 (đếm theo SKU duy nhất/NCC)

| Nhóm sản phẩm | Trước Wave 3 (21 DB) | Sau Wave 3 (27 DB) | Tăng thêm |
|---|---:|---:|---:|
| Danh mục `alcohol_spirits` | 136 | **8,523** | **+8,387** |
| Whisky / Single Malt / Scotch | 41 | **304** | **+263** |
| Tequila & Mezcal | 0 | **86** | **+86** |
| Vodka | 6 | **100** | **+94** |
| Gin | 1 | **123** | **+122** |
| Rum | 0 | **80** | **+80** |
| Cognac & Brandy | 0 | **85** | **+85** |
| Liqueur / Rượu mùi | 1 | **92** | **+91** |
| Pizza | 52 | **78** | **+26** |
| Pasta / Gnocchi / Mì Ý | 51 | **164** | **+113** |
| Phô mai (Cheese) | 128 | **235** | **+107** |

---

## 3. Tóm tắt kiểm chứng & SHA-256 Artifacts

- `uv run --no-sync pytest -v`: **`115 passed, 1 warning in 77.31s`** (`0` failed, `0` skipped)
- `public_firewall.py`: **`AGENT_OK`** (không lộ secret/từ khóa cấm)
- `artifact_seal.py seal /Users/apple/Artifacts`: **`AGENT_OK: Đã niêm phong 412 file vào Artifacts/manifest.json`**
- `CROSS_DB_BRAND_CONFLICTS` (27 DB active): **`0` xung đột**, **`0` lỗi FK**
- SHA-256 DB chính Wave 3:
  - `thucphamvietnam_preview.db`: `9e1ae854cbd34d15c9ca22fa09385bae8bdc0f45dd608690cd13f8e755ea1ac3`
  - `redapron_preview.db`: `5d92f9e2c3bd9c05f3fc324723bbaa8728ad10f80d649997cca9b49203b01a33`
  - `lsplace_preview.db`: `90a2d380eebe3ad29fc6d3baf335fedfe1708fc9d4e73c26910c8b60ed985109`
  - `qkawine_preview.db`: `83bf93444298090fdb8e18d89234cbb3e15ce419339fb41cff0025b07d372b5d`
  - `winecellar_preview.db`: `3da02ca7c61b2857b7a60d8d0cb963c19a4e12d5b536b08bc22b9b572551c48a`
  - `ruouvn_preview.db`: `8e67fcc18c90853c8da857ae6147a1a2ea462caaae7b53bacb68322fe759d851`
  - `ruouvn_price_anomalies.json`: `b8fbcc6b32a31dcc89f68b27ed81ab8fa91ee5d11570a6f492dbe33b969975b1`

---

## 4. Điểm Pending cần Quang duyệt sau

1. **`ALIAS_CANDIDATE` xuyên DB (chưa sửa `hard_gates.py` theo strict read-only core):**
   - `Bouchard Père & Fils` (`winecellar`) vs `Bouchard Père et Fils` (`redapron`)
   - `Château De Camensac` (`winecellar`) vs `Château Camensac` (`redapron`)
   - `Champagne Charles Heidsieck` (`winecellar`) vs `Charles Heidsieck` (`qkawine`)
   - `Champagne Dom Perignon` (`winecellar`) vs `Dom Perignon` (`qkawine`)
2. **Lỗi nhỏ `verify_supplier_gate.py` (`BLOCKED_CORE_BUG` nhẹ, ghi chú để sửa riêng nếu muốn):** khi dùng `--raw-json` cho NCC đa vùng có `pending > 0`, CLI chưa tự nhân `× len(suppliers)` nên cần truyền `--expected-raw`.
3. **Các mục conservative/edge giữ an toàn:** `qkawine` `W42467` (`carton/None`), `lsplace` `Lavazza 00316943` (`57g→None`), `redapron` Franken-record `0902083.01` (`pending`), `thucphamvietnam` bulk cheese `Lactalis 10kg` / `Emborg 9.2kg` (`pcs/None`), `winecellar` `249` `Hộp Quà Tặng` + `ruouvn` `4` branded gift sets (`giỏ/hộp`).
4. **Hàng đợi còn lại (`87` NCC):** `25` `eligible_fast` (trong đó `ptphucthinh` đã có raw snapshot sẵn) + `62` `needs_api_discovery`.
5. **Chưa `git push`:** 7 commit local Wave 3 đang chờ Quang duyệt `git push`.
