# fnb-supplier-api

> **Mục tiêu:** API tổng hợp thông tin nhà cung cấp F&B từ nguồn công khai tại **Hồ Chí Minh (`HCM`)**, **Hà Nội (`HAN`)** và **Đà Nẵng (`DAD`)**, kèm Hard Gate thương hiệu (fail-closed), provenance nguồn URL, vai trò đơn vị bán (`distributor`), và ánh xạ danh mục động.

## Tech stack
- **Python 3.12+ + `uv`** (đồng bộ trực tiếp với `kalil0321/reverse-api-engineer` / `rae`)
- **FastAPI + Pydantic v2** (1 nguồn sự thật cho validation & OpenAPI)
- **SQLAlchemy 2.0 + Alembic** (`SQLite` mặc định cho MVP; `ExactDecimal` lưu chính xác chuỗi số trên SQLite và `NUMERIC(20,4)` trên PostgreSQL)
- **`httpx` + `tenacity`** cho connector nguồn công khai (`kamereo.vn`)
- **`pytest`** kiểm thử unit + API + migration + adapter offline

## Chạy nhanh (local)

```bash
uv sync --python 3.12
uv run alembic upgrade head
uv run uvicorn fnb_supplier_api.main:app --reload
```

- Swagger UI: `http://127.0.0.1:8000/docs`
- OpenAPI JSON: `http://127.0.0.1:8000/openapi.json`
- Chạy test: `uv run pytest`

## Cập nhật dữ liệu tự động từ `kamereo.vn`

> **Lưu ý quan trọng:** Backend GraphQL của Kamereo đọc vùng tính giá/tồn kho từ HTTP header **`X-CustomHeader: HCM|HN`** (không chỉ `filter.regionCode`). `KamereoClient` luôn tự gắn header này cho mọi request. Hiện Kamereo phục vụ **`HCM`** và **`HN`** (`DAD` trả 0 sản phẩm).

```bash
# Chạy thử không ghi DB thật:
uv run fnb-refresh-kamereo --regions HCM,HN --limit 10 --dry-run

# Cập nhật toàn bộ vào DB mặc định (lưu raw snapshot ngoài Git):
uv run fnb-refresh-kamereo --regions HCM,HN --raw-out ~/Artifacts/fnb-supplier-api/kamereo_latest_raw.json

# Hoặc đẩy qua HTTP API đang chạy:
uv run fnb-refresh-kamereo --regions HCM,HN --api-url http://127.0.0.1:8000
```

## Cập nhật dữ liệu từ các nguồn Batch 1 (`fnb-refresh-<slug>`)

```bash
# Food Life (Đà Nẵng — WooCommerce Store API; giá chưa/đã gồm VAT không đồng nhất theo SP, không bịa VAT):
uv run fnb-refresh-foodlife --regions DAD --limit 10 --dry-run
uv run fnb-refresh-foodlife --regions DAD --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/foodlife/foodlife_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/foodlife/foodlife_latest_raw.json"

# TopVietFood (Đà Nẵng — WooCommerce Store API; ~50 SP ghi đã gồm VAT nhưng không ghi %, không bịa VAT %):
uv run fnb-refresh-topvietfood --regions DAD --limit 10 --dry-run
uv run fnb-refresh-topvietfood --regions DAD --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/topvietfood/topvietfood_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/topvietfood/topvietfood_latest_raw.json"

# Cloud Mart (Đà Nẵng & TP.HCM — WooCommerce Store API; /giao-dich-chung/ ghi đã gồm VAT nhưng giỏ hàng giữ nguyên số lẻ giống giá chưa VAT 8% từ KiotViet -> giữ price_includes_vat=None):
uv run fnb-refresh-cloudmart --regions DAD,HCM --limit 10 --dry-run
uv run fnb-refresh-cloudmart --regions DAD,HCM --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/cloudmart/cloudmart_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/cloudmart/cloudmart_latest_raw.json"

# HiFood (Hà Nội — Sapo /products.json; 0 thông báo VAT trên web/chính sách -> giữ price_includes_vat=None):
uv run fnb-refresh-hifood --regions HAN --limit 10 --dry-run
uv run fnb-refresh-hifood --regions HAN --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/hifood/hifood_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/hifood/hifood_latest_raw.json"

# Vinbar (TP.HCM — Haravan /collections/all/products.json; /pages/chinh-sach-ban-hang ghi đã gồm VAT nhưng không ghi %, không bịa VAT %):
uv run fnb-refresh-vinbar --regions HCM --limit 10 --dry-run
uv run fnb-refresh-vinbar --regions HCM --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/vinbar/vinbar_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/vinbar/vinbar_latest_raw.json"
```

## Cập nhật dữ liệu từ các nguồn Batch 2 (`fnb-refresh-<slug>`)

```bash
# Phước Vị Hội An (Đà Nẵng — WooCommerce Store API, producer; 0 công bố VAT -> price_includes_vat=None):
uv run fnb-refresh-phuocvihoian --regions DAD --limit 10 --dry-run
uv run fnb-refresh-phuocvihoian --regions DAD --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/phuocvihoian/phuocvihoian_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/phuocvihoian/phuocvihoian_latest_raw.json"

# Tâm Việt Supply (TP.HCM — WooCommerce Store API, simple + variations; chỉ ghi "đầy đủ hóa đơn VAT", không rõ đã/chưa gồm VAT -> price_includes_vat=None):
uv run fnb-refresh-tamvietsupply --regions HCM --limit 10 --dry-run
uv run fnb-refresh-tamvietsupply --regions HCM --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/tamvietsupply/tamvietsupply_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/tamvietsupply/tamvietsupply_latest_raw.json"

# Hoàng Linh Foods / HLFoods (Đà Nẵng — WooCommerce Store API, retailer trái cây nhập khẩu/đông lạnh; 0 công bố VAT -> price_includes_vat=None):
uv run fnb-refresh-hlfoods --regions DAD --limit 10 --dry-run
uv run fnb-refresh-hlfoods --regions DAD --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/hlfoods/hlfoods_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/hlfoods/hlfoods_latest_raw.json"

# Hải Sản 24H (Hà Nội — WooCommerce Store API, retailer hải sản tươi sống/đông lạnh; 0 công bố VAT -> price_includes_vat=None):
uv run fnb-refresh-haisan24h --regions HAN --limit 10 --dry-run
uv run fnb-refresh-haisan24h --regions HAN --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/haisan24h/haisan24h_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/haisan24h/haisan24h_latest_raw.json"

# Tổng Kho Nước Khoáng Sơn Hùng Phát (Hà Nội — WooCommerce Store API, wholesaler nước khoáng/bia/cây nước; chỉ 2 SP Revive ghi đã gồm thuế, còn lại price_includes_vat=None):
uv run fnb-refresh-tongkhonuockhoang --regions HAN --limit 10 --dry-run
uv run fnb-refresh-tongkhonuockhoang --regions HAN --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/tongkhonuockhoang/tongkhonuockhoang_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/tongkhonuockhoang/tongkhonuockhoang_latest_raw.json"

# Hutrapack (TP.HCM, Hà Nội & Đà Nẵng — WooCommerce Store API, manufacturer ly/tô giấy-nhựa/ống hút/khăn lạnh; chỉ ghi "hỗ trợ xuất hóa đơn VAT" -> price_includes_vat=None):
uv run fnb-refresh-hutrapack --regions HCM,HAN,DAD --limit 10 --dry-run
uv run fnb-refresh-hutrapack --regions HCM,HAN,DAD --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/hutrapack/hutrapack_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/hutrapack/hutrapack_latest_raw.json"

# An Bình Phát (TP.HCM — WooCommerce Store API, distributor gạo & nước uống; trang SP ghi "Giá đã bao gồm thuế GTGT theo quy định" nhưng không ghi % -> price_includes_vat=True, vat_rate=None):
uv run fnb-refresh-anbinhphat --regions HCM --limit 10 --dry-run
uv run fnb-refresh-anbinhphat --regions HCM --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/anbinhphat/anbinhphat_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/anbinhphat/anbinhphat_latest_raw.json"

# Biogreen (TP.HCM & Đà Nẵng — WooCommerce Store API, manufacturer ly/tô/hộp/ống hút sinh học; simple + variations, tách HG-SCOPE-01 in logo):
uv run fnb-refresh-biogreen --regions HCM,DAD --limit 10 --dry-run
uv run fnb-refresh-biogreen --regions HCM,DAD --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/biogreen/biogreen_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/biogreen/biogreen_latest_raw.json"

# Bác Tôm & Farms (Hà Nội — WooCommerce Store API, retailer rau củ hữu cơ/thịt/hải sản/hàng khô; 0 công bố VAT -> price_includes_vat=None):
uv run fnb-refresh-bactom --regions HAN --limit 10 --dry-run
uv run fnb-refresh-bactom --regions HAN --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/bactom/bactom_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/bactom/bactom_latest_raw.json"

# La Bàn Food (Đà Nẵng, Hà Nội & TP.HCM — WooCommerce Store API, wholesaler thịt/hải sản đông lạnh/Merci; 0 công bố VAT -> price_includes_vat=None):
uv run fnb-refresh-labanfood --regions DAD,HAN,HCM --limit 10 --dry-run
uv run fnb-refresh-labanfood --regions DAD,HAN,HCM --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/labanfood/labanfood_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/labanfood/labanfood_latest_raw.json"

# Queen Pack (Hà Nội & TP.HCM — WooCommerce Store API, manufacturer bao bì/hộp/tô/ly/túi F&B; 0 công bố VAT -> price_includes_vat=None):
uv run fnb-refresh-queenpack --regions HAN,HCM --limit 10 --dry-run
uv run fnb-refresh-queenpack --regions HAN,HCM --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/queenpack/queenpack_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/queenpack/queenpack_latest_raw.json"

# KOTA / ANN (TP.HCM — WooCommerce Store API, distributor nguyên liệu & dụng cụ pha chế/làm bánh; /quy-dinh-gia-ban-va-hinh-thuc-thanh-toan/ ghi "chưa bao gồm VAT" không rõ % -> price_includes_vat=False, vat_rate=None):
uv run fnb-refresh-kotavn --regions HCM --limit 10 --dry-run
uv run fnb-refresh-kotavn --regions HCM --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/kotavn/kotavn_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/kotavn/kotavn_latest_raw.json"

# Mr.Ro Coffee / Vitali (Đà Nẵng — Haravan /collections/all/products.json, producer cà phê rang mộc; 0 công bố VAT -> price_includes_vat=None):
uv run fnb-refresh-mrrocoffee --regions DAD --limit 10 --dry-run
uv run fnb-refresh-mrrocoffee --regions DAD --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/mrrocoffee/mrrocoffee_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/mrrocoffee/mrrocoffee_latest_raw.json"

# Zin Food (HCM, Hà Nội & Đà Nẵng — Haravan /collections/all/products.json, wholesaler thịt/hải sản đông lạnh; 0 công bố VAT -> price_includes_vat=None, SP-01 không gắn vendor làm brand):
uv run fnb-refresh-zinfood --regions HCM,HAN,DAD --limit 10 --dry-run
uv run fnb-refresh-zinfood --regions HCM,HAN,DAD --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/zinfood/zinfood_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/zinfood/zinfood_latest_raw.json"

# Organica (TP.HCM — Haravan /collections/all/products.json, retailer rau củ hữu cơ/thịt/hải sản/đồ khô; tách 12 SP chăm sóc cá nhân NON_FNB_DISCARDED, 0 công bố VAT -> price_includes_vat=None):
uv run fnb-refresh-organica --regions HCM --limit 10 --dry-run
uv run fnb-refresh-organica --regions HCM --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/organica/organica_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/organica/organica_latest_raw.json"

# Thực Phẩm Sạch Việt Nam (Hà Nội — Sapo /collections/all/products.json, distributor đồ Âu/phô mai/bơ/pasta/gnocchi; tách TPCN NON_FNB_DISCARDED, 0 công bố VAT -> price_includes_vat=None):
uv run fnb-refresh-thucphamvietnam --regions HAN --limit 10 --dry-run
uv run fnb-refresh-thucphamvietnam --regions HAN --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/thucphamvietnam/thucphamvietnam_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/thucphamvietnam/thucphamvietnam_latest_raw.json"

# Red Apron Fine Wines & Spirits (Hà Nội, TP.HCM & Đà Nẵng — Haravan /collections/all/products.json, distributor rượu vang/Champagne/whisky/cognac/liqueur; tách hộp quà/voucher NON_FNB_DISCARDED, trang SP ghi "đã bao gồm VAT" không rõ % -> price_includes_vat=True, vat_rate=None):
uv run fnb-refresh-redapron --regions HAN,HCM,DAD --limit 10 --dry-run
uv run fnb-refresh-redapron --regions HAN,HCM,DAD --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/redapron/redapron_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/redapron/redapron_latest_raw.json"

# L's Place Foodmart (Hà Nội — Haravan /collections/all/products.json, retailer siêu thị thực phẩm nhập khẩu/rượu mạnh/pizza/pasta/phô mai; tách hóa mỹ phẩm/TPCN/pet NON_FNB_DISCARDED, 0 công bố VAT -> price_includes_vat=None):
uv run fnb-refresh-lsplace --regions HAN --limit 10 --dry-run
uv run fnb-refresh-lsplace --regions HAN --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/lsplace/lsplace_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/lsplace/lsplace_latest_raw.json"

# QKAWine (Hà Nội — WooCommerce Store API, distributor whisky/tequila/vodka/gin/rum/cognac/liqueur/vang; /dieu-khoan-dieu-kien/ ghi "chưa bao gồm thuế GTGT (VAT)" không rõ % -> price_includes_vat=False, vat_rate=None):
uv run fnb-refresh-qkawine --regions HAN --limit 10 --dry-run
uv run fnb-refresh-qkawine --regions HAN --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/qkawine/qkawine_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/qkawine/qkawine_latest_raw.json"

# WINECELLAR.vn (Hà Nội, TP.HCM & Đà Nẵng — WooCommerce Store API, distributor rượu vang/whisky/cognac/ly pha lê Riedel; trang SP ghi "Giá sản phẩm đã bao gồm VAT" không rõ % -> price_includes_vat=True, vat_rate=None):
uv run fnb-refresh-winecellar --regions HAN,HCM,DAD --limit 10 --dry-run
uv run fnb-refresh-winecellar --regions HAN,HCM,DAD --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/winecellar/winecellar_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/winecellar/winecellar_latest_raw.json"

# Rượu VN (Hà Nội, TP.HCM & Đà Nẵng — WooCommerce Store API, retailer rượu vang/Champagne/whisky/cognac/vang không cồn; không công bố đã/chưa gồm VAT -> price_includes_vat=None; lọc giá cắt số lỗi nguồn 0 < p < 100,000 ₫ -> raw_price=None):
uv run fnb-refresh-ruouvn --regions HAN,HCM,DAD --limit 10 --dry-run
uv run fnb-refresh-ruouvn --regions HAN,HCM,DAD --db-url "sqlite:///$HOME/Artifacts/fnb-supplier-api/ruouvn/ruouvn_preview.db" --raw-out "$HOME/Artifacts/fnb-supplier-api/ruouvn/ruouvn_latest_raw.json"
```

## Gộp `master.db` & mở API local cho tool khác

> `fnb-build-master` tự quét toàn bộ DB active trong `~/Artifacts/fnb-supplier-api/` (bỏ qua file backup `*.r[0-9]*.db`, `*step2_preview*`, `master*.db`), áp dụng `BRAND_CANONICAL_ALIASES`, kiểm tra FK/trùng khóa/xung đột `brand_slug`, rồi ghi nguyên tử sang `master.db` + `master_manifest.json`. Mỗi khi thêm hoặc refresh xong NCC mới, chạy lại lệnh này để `master.db` luôn cập nhật theo.

```bash
# Gộp toàn bộ NCC active vào ~/Artifacts/fnb-supplier-api/master.db:
uv run fnb-build-master

# Kiểm tra master.db có đang lệch so với các *_preview.db không (exit 2 nếu thiếu/lệch):
uv run fnb-build-master --check-stale

# Kiểm tra toàn vẹn master.db (read-only):
uv run fnb-build-master --verify-only

# Mở HTTP API local (chỉ dùng nội bộ máy Mac, chưa có auth):
DATABASE_URL="sqlite:///$HOME/Artifacts/fnb-supplier-api/master.db" \
AUTO_CREATE_SCHEMA=false AUTO_SEED_CATEGORIES=false \
uv run uvicorn fnb_supplier_api.main:app --host 127.0.0.1 --port 8000
```

## Thiết kế dữ liệu cốt lõi

- **`suppliers`**: `supplier_id`, `name`, `supplier_role` (`distributor | manufacturer | wholesaler | retailer | producer`), `city_code` (`HCM | HAN | DAD`), `address` *(nullable khi nguồn công khai không cung cấp — không bịa)*, `phone` *(nullable)*, `secondary_phones[]`, `website_url`, `external_refs`, `dedupe_key`.
- **`offers`**: mặt hàng báo giá gắn qua `supplier_id` (và `distributor_id` tùy chọn).
  - `unit`: `ml`, `l`, `g`, `kg`, `can`, `bottle`, `jar`, `pack`, `box`, `carton`, `bag`, `bunch`, `tray`, `pail`, `block`, `roll`, `set`, `pcs`.
  - `unit_price`: **chưa VAT** (nếu biết VAT % hoặc giá nguồn đã xác định chưa gồm VAT), **`Decimal` chính xác (không làm tròn về số nguyên VND; giữ tối đa 4 chữ số thập phân với phép chia vô hạn)**, xuất JSON dạng chuỗi để tránh sai số float.
  - `vat_status` (`taxable | exempt | no_declaration | null`) + `vat_rate` (`0 | 5 | 8 | 10 | null`): **tùy chọn (good-to-have, không bắt buộc)**.
  - `price_vat_basis`: **`included_vat`** (giá nguồn/giá cuối `total_price` đã gồm VAT, `vat_rate` có thể `null`), **`excluded_vat`** (giá nguồn/đơn giá `unit_price` chưa gồm VAT), **`unknown`** (có `source.raw_price` nhưng chưa biết đã gồm VAT hay chưa; giữ `unit_price` và `total_price` là `null`), **`no_price`** (chưa có giá công khai).
  - `total_price`, `price_per_base_unit` (`₫/kg` hoặc `₫/l`): **server tự tính** khi đủ dữ liệu VAT/quy cách.
  - `source`: `platform`, `source_type`, `source_sku`, `raw_category`, `url`, `api_endpoint`, `price_includes_vat`, `raw_price`, `fetched_at` (UTC), `http_status`.
- **`offer_price_history`**: tự động chụp lịch sử giá + quy cách (`unit`, `net_content`) + provenance khi tạo mới hoặc khi có thay đổi.
- **`categories` + `source_category_mappings` + `ingestion_quarantine`**: danh mục động (**47 mã khởi đầu** gồm thực phẩm + `frozen_meat_bulk`/`frozen_seafood_bulk` (`OPTIONAL` cho hàng đông lạnh cắt lẻ/nguyên cây không nhãn hãng) + `topping_bubble_tea`, `frozen_prepared_food`, `alcohol_spirits`, `dried_seaweed`, `cleaning_supplies`, `kitchen_consumable`, `kitchen_equipment`, `office_household`, **không khóa cứng enum**). `raw_category_norm` giữ nguyên dấu tiếng Việt (`Bơ ≠ Bò`, `Đậu ≠ Dầu`).

## Hard Gates (`HG-BRAND-01..05` & `HG-SRC-01..05`)

- **`HG-BRAND-01..05`:** tôn trọng `Category.review_status` (fail-closed); cưỡng chế `brand_policy` (`REQUIRED` / `OPTIONAL` / `CONDITIONAL`); chống lách blocklist (Unicode `Cf`/`Cc`, `NFKC`, homoglyph Cyrillic, ngoặc/dấu phân tách, slang VN); nhất quán `brand_status × brand`; dọn sạch `brand` & tạo `brand_slug` không rỗng kể cả hãng phi Latinh.
- **`HG-SRC-01..05`:** làm sạch URL (sort query, bỏ port mặc định, chống SSRF/host rỗng/token kép/matrix/fragment) + che secret trong `raw_payload` quarantine; bắt buộc `url` cho nguồn web/PDF; khóa upsert idempotent `(platform, sku:<sku>)` / `(platform, url:<sha256>)`; `vat_status`/`vat_rate` tùy chọn (giữ audit `raw_price` & `SOURCE_PRICE_MISMATCH` khi caller chủ động truyền `unit_price` tách VAT); bắt buộc `fetched_at` có múi giờ (chuẩn UTC), chặn ghi đè ngược và chặn response lỗi `http_status >= 400`.

## Endpoints chính

| Nhóm | Endpoint | Ghi chú |
|---|---|---|
| Health | `GET /health` | Kiểm tra trạng thái service |
| Danh mục | `GET / POST /v1/categories`, `PATCH /v1/categories/{code}` | Thêm/sửa `brand_policy` động & tự rà lại offer cũ |
| Ánh xạ | `GET /v1/category-mappings`, `PATCH /v1/category-mappings/{id}` | Duyệt `raw_category` giữ dấu tiếng Việt |
| NCC | `GET / POST /v1/suppliers`, `GET / PATCH /v1/suppliers/{id}` | `409` khi đụng `dedupe_key`, giữ `external_refs` đa sàn |
| Mặt hàng | `GET / POST /v1/offers`, `GET /v1/offers/{id}`, `GET /v1/offers/{id}/history` | Lọc `city_code`, `distributor_id`, tìm kiếm `LIKE` escaped |
| Pipeline `rae` | `POST /v1/ingest/offers` | Nạp batch idempotent, không sập batch |
| Quarantine | `GET /v1/quarantine`, `PATCH /v1/quarantine/{id}`, `GET /v1/quarantine/summary`, `POST /v1/quarantine/reprocess` | Dedupe pending, gom theo `mapping_id`, đánh dấu `discarded` |

## Trạng thái
- Hoàn tất khung API, 2 migration Alembic (`0001_initial` → `0002_hard_gate_fixes`), sửa toàn bộ `M-01..M-22`, connector/adapter/CLI `fnb-refresh-kamereo` đã kiểm chứng với dữ liệu thật `kamereo.vn` (`HCM` + `HN`).
- Chưa cấu hình auth/rate-limit cho môi trường deploy.
