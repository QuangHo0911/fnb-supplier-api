# Handoff Progress Ledger — 100 HCM Produce Suppliers

- **Baseline commit:** `3f4690f`
- **Source list:** `/Users/apple/Artifacts/fnb-supplier-api/hcm_100_produce_suppliers.json`
- **Total suppliers:** 100 (`2` already done: `kamereo`, `organica` · `98` queued)
- **Disk free at start:** `9.2Gi`

| # | Domain | Slug | Nhóm | Access | Status | Raw / Off / Pend / Disc | Checkers (C1/C2/C3) | Commit / Note |
|---|---|---|---|---|---|---|---|---|
| 1 | `kamereo.vn` | `kamereo` | Cung cấp sỉ rau củ quả (B2B / nhà hàng) | GraphQL (đã nạp master.db) | `done_baseline` | master.db (HCM: 2444) | baseline | `9861be7` |
| 2 | `thucphamtantai.com` | `thucphamtantai` | Cung cấp sỉ rau củ quả (B2B / nhà hàng) | WooCommerce Store API (JSON) | `done` | 1136 / 820 / 316 / 0 | C1 FAIL->R2 `PASS_WITH_FLAGS`->R3 / C2/C3 `PASS_WITH_FLAGS` | `6675a6e` |
| 3 | `hungthinhfood.com` | `hungthinhfood` | Cung cấp sỉ rau củ quả (B2B / nhà hàng) | HTML (SSR `/bang-gia` table) | `done` | 278 / 235 / 42 / 1 | C1 R1->R2 `PASS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (respects `Disallow: /api/`, `VAT=None`) | `a5f199e` |
| 4 | `phanphoithucpham.com.vn` | `phanphoithucpham` | Cung cấp sỉ rau củ quả (B2B / nhà hàng) | HTML (SSR category cards) | `done` | 143 / 117 / 26 / 0 | C1 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (`VAT=None`) | `eba4660` |
| 5 | `tdgmart.com` | `tdgmart` | Cung cấp sỉ rau củ quả (B2B / nhà hàng) | HTML (SSR category cards) | `done` | 26 / 25 / 1 / 0 | C1 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (`VAT=True`) | `98e15af` |
| 6 | `thucphamnhanh.com` | `thucphamnhanh` | Cung cấp sỉ rau củ quả (B2B / nhà hàng) | HTML (Flatsome WooCommerce SSR) | `done` | 318 / 274 / 44 / 0 | C1 R1->R2->R3 `PASS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (`VAT=True`) | `f997c76` |
| 7 | `chomienque.com` | `chomienque` | Rau củ & nông sản sạch / Đà Lạt | Haravan/Sapo JSON API | `done` | 304 / 229 / 74 / 1 | C1 FAIL->R2 `PASS_WITH_FLAGS` / C2 FAIL->fixed / C3 `PASS_WITH_FLAGS` | `6660a03` |
| 8 | `chosachaloha.vn` | `chosachaloha` | Rau củ & nông sản sạch / Đà Lạt | WooCommerce Store API (JSON) | `done` | 257 / 123 / 133 / 1 | C1 FAIL->R2 `PASS_WITH_FLAGS` / C2/C3 `PASS_WITH_FLAGS` | `6e9ca6a` |
| 9 | `dacsandalat.com.vn` | `dacsandalat` | Rau củ & nông sản sạch / Đà Lạt | WooCommerce Store API (JSON) | `done` | 134 / 99 / 34 / 1 | C1/C2/C3 `PASS_WITH_FLAGS` (fixed R2) | `0a09068` |
| 10 | `dalafood.vn` | `dalafood` | Rau củ & nông sản sạch / Đà Lạt | WooCommerce Store API (JSON) | `done` | 142 / 140 / 1 / 1 | C1/C2/C3 `PASS_WITH_FLAGS` (fixed R2) | `ad6134e` |
| 11 | `dalatgapstore.com` | `dalatgapstore` | Rau củ & nông sản sạch / Đà Lạt | Haravan/Sapo JSON API | `done` | 150 / 139 / 11 / 0 | C1 FAIL->fixed R2 / C2/C3 `PASS_WITH_FLAGS` | `c011b4b` |
| 12 | `fsf.com.vn` | `fsf` | Rau củ & nông sản sạch / Đà Lạt | Haravan/Sapo JSON API | `done` | 572 / 545 / 27 / 0 | C1/C2/C3 `PASS_WITH_FLAGS` (fixed R2) | `c1cf772` |
| 13 | `langbiangfarm.com.vn` | `langbiangfarm` | Rau củ & nông sản sạch / Đà Lạt | WooCommerce Store API (JSON) | `done` | 28 / 24 / 1 / 3 | C1/C2/C3 `PASS_WITH_FLAGS` (fixed R2) | `bf42f26` |
| 14 | `nongsandungha.com` | `nongsandungha` | Rau củ & nông sản sạch / Đà Lạt | WooCommerce Store API (JSON) | `done` | 3020 / 782 / 1749 / 489 | C1 R1->R2->R3->R4 `PASS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (HCM-only variations, `VAT=None`) | `fb7f7d3` |
| 15 | `organica.vn` | `organica` | Rau củ & nông sản sạch / Đà Lạt | Haravan/Sapo JSON API | `done_baseline` | 242 / 227 / 3 / 12 | baseline | `5495fe1` |
| 16 | `organicfood.vn` | `organicfood` | Rau củ & nông sản sạch / Đà Lạt | Haravan/Sapo JSON API | `done` | 1178 / 1081 / 33 / 64 | C1/C2 FAIL->R3 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` | `f4bf940` |
| 17 | `organicmart.com.vn` | `organicmart` | Rau củ & nông sản sạch / Đà Lạt | Haravan/Sapo JSON API | `done` | 571 / 424 / 113 / 34 | C1 FAIL->R2 FAIL->R3 `PASS_WITH_FLAGS` / C2 FAIL->fixed / C3 `PASS_WITH_FLAGS` | `ae6cfea` |
| 18 | `raucuqua24h.com` | `raucuqua24h` | Rau củ & nông sản sạch / Đà Lạt | Haravan/Sapo JSON API | `done` | 849 / 797 / 40 / 12 | C1 FAIL->R2 `PASS_WITH_FLAGS` / C2 FAIL->fixed / C3 `PASS_WITH_FLAGS` | `5d460df` |
| 19 | `rautuoi247.vn` | `rautuoi247` | Rau củ & nông sản sạch / Đà Lạt | Haravan/Sapo JSON API | `done` | 69 / 68 / 1 / 0 | C1 FAIL->fixed R2 / C2/C3 `PASS_WITH_FLAGS` | `f2ec399` |
| 20 | `thefarmhouse.vn` | `thefarmhouse` | Rau củ & nông sản sạch / Đà Lạt | Haravan/Sapo JSON API | `done` | 52 / 52 / 0 / 0 | C1 R1->R2 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` | `c2760b6` |
| 21 | `vuonnhatrinh.com` | `vuonnhatrinh` | Rau củ & nông sản sạch / Đà Lạt | WooCommerce Store API (JSON) | `done` | 7 / 3 / 4 / 0 | C1/C2/C3 `PASS_WITH_FLAGS` (fixed R2) | `5f72e91` |
| 22 | `chohuuco.vn` | `chohuuco` | Rau củ & nông sản sạch / Đà Lạt | HTML (SSR category cards) | `done` | 26 / 26 / 0 / 0 | C1 `PASS_WITH_FLAGS` (R2 fixed `carton` + `xoài úc`) / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (`VAT=None`) | `355ffba` |
| 23 | `dalatfarm.net` | `dalatfarm` | Rau củ & nông sản sạch / Đà Lạt | HTML (SSR category cards) | `done` | 204 / 143 / 61 / 0 | C1 R1->R2 `PASS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (`VAT=None`) | `b5329b9` |
| 24 | `docmofarm.com` | `docmofarm` | Rau củ & nông sản sạch / Đà Lạt | HTML (web công khai) | `skipped` | 0 / 0 / 0 / 0 | C3 `OUTSIDE_HCM` (`HỢP TÁC XÃ NÔNG TRẠI DỐC MƠ`, MST `3603554772`, trụ sở Gia Kiệm Đồng Nai ~75km từ TP.HCM, chỉ ship SG T3/T6) | `0eae809` |
| 25 | `nongsansachphuongnam.com` | `nongsansachphuongnam` | Rau củ & nông sản sạch / Đà Lạt | HTML (SSR category cards) | `done` | 89 / 77 / 12 / 0 | C1 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (`Ông Cua` canon, `VAT=None`) | `7436ccc` |
| 26 | `orfarm.com.vn` | `orfarm` | Rau củ & nông sản sạch / Đà Lạt | HTML (Schema.org microdata) | `done` | 62 / 51 / 11 / 0 | C1 R1->R2 `PASS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (HCM online warehouse, `VAT=None`) | `88dacc7` |
| 27 | `3sach.vn` | `3sach` | Siêu thị & chuỗi thực phẩm tươi sống | Haravan/Sapo JSON API | `done` | 2138 / 1373 / 666 / 99 | C1 R1->R2->R3 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` | `b1b6526` |
| 28 | `farmersmarket.vn` | `farmersmarket` | Siêu thị & chuỗi thực phẩm tươi sống | Haravan/Sapo JSON API | `done` | 5220 / 2044 / 2712 / 464 | C1 R1->R2->R3 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` | `30fa4bd` |
| 29 | `homefarm.vn` | `homefarm` | Siêu thị & chuỗi thực phẩm tươi sống | Haravan/Sapo JSON API | `done` | 785 / 649 / 136 / 0 | C1 FAIL->R2 FAIL->R3 verified / C2 FAIL->fixed / C3 `PASS_WITH_FLAGS` | `39607b9` |
| 30 | `mekonggourmet.com` | `mekonggourmet` | Siêu thị & chuỗi thực phẩm tươi sống | Haravan/Sapo JSON API | `done` | 787 / 710 / 48 / 29 | C1/C2 FAIL->R3 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` | `3fd7e3b` |
| 31 | `namanmarket.com` | `namanmarket` | Siêu thị & chuỗi thực phẩm tươi sống | Haravan/Sapo JSON API | `done` | 10001 / 1160 / 8136 / 705 | C1 R1->R2->R3 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (`VAT=None`) | `70b1c2f` |
| 32 | `sibamart.vn` | `sibamart` | Siêu thị & chuỗi thực phẩm tươi sống | Haravan/Sapo JSON API | `done` | 3007 / 1259 / 1502 / 246 | C1 R1->R2 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` | `b8537a8` |
| 33 | `bachhoaxanh.com` | `bachhoaxanh` | Siêu thị & chuỗi thực phẩm tươi sống | HTML (web công khai) | `skipped` | 0 / 0 / 0 / 0 | C3 `BLOCKED` (`net::ERR_HTTP2_PROTOCOL_ERROR` trên `/robots.txt`, `net::ERR_TIMED_OUT` trên `/`; không bypass) | `9db8f69` |
| 34 | `cooponline.vn` | `cooponline` | Siêu thị & chuỗi thực phẩm tươi sống | HTML (Next.js SSR category pages) | `done` | 265 / 250 / 14 / 1 | C1 R1->R2 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (`VAT=None`) | `0557aa5` |
| 35 | `emartmall.com.vn` | `emartmall` | Siêu thị & chuỗi thực phẩm tươi sống | HTML (OpenCart SSR) | `done` | 388 / 357 / 31 / 0 | C1 R1->R2 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (`VAT=None`) | `5b4a5b7` |
| 36 | `foodmap.asia` | `foodmap` | Siêu thị & chuỗi thực phẩm tươi sống | HTML (SSR product cards) | `done` | 7 / 7 / 0 / 0 | C1 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (`VAT=None`) | `feacd89` |
| 37 | `kingfoodmart.com` | `kingfoodmart` | Siêu thị & chuỗi thực phẩm tươi sống | HTML (Next.js `__NEXT_DATA__`) | `done` | 819 / 631 / 185 / 3 | C1 R1->R2->R3 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (`VAT=True`) | `0c5ea53` |
| 38 | `roots.vn` | `roots` | Siêu thị & chuỗi thực phẩm tươi sống | HTML (embedded JSON array) | `done` | 1862 / 1862 / 0 / 0 | C1 R1->R2->R3 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (0 brand collisions, `VAT=True`) | `PENDING_HASH` |
| 39 | `kieufarm.vn` | `kieufarm` | Nấm tươi & đặc sản chuyên biệt | Haravan/Sapo JSON API | `done` | 217 / 42 / 0 / 175 | C1 FAIL->R2 `PASS_WITH_FLAGS` / C2 FAIL->fixed / C3 `PASS_WITH_FLAGS` | `096f841` |
| 40 | `lysonfarm.com` | `lysonfarm` | Nấm tươi & đặc sản chuyên biệt | WooCommerce Store API (JSON) | `skipped` | 0 / 0 / 0 / 0 | C3 `OUTSIDE_HCM` (`CTCP XNK Lý Sơn Farm`, MST `4300881437`, chỉ có Lý Sơn & TP Quảng Ngãi, không có chi nhánh HCM) | `0c8ca08` |
| 41 | `nambonmua.com` | `nambonmua` | Nấm tươi & đặc sản chuyên biệt | Haravan/Sapo JSON API | `done` | 135 / 100 / 10 / 25 | C1/C2/C3 `PASS_WITH_FLAGS` | `943770a` |
| 42 | `namphugia.vn` | `namphugia` | Nấm tươi & đặc sản chuyên biệt | Haravan/Sapo JSON API | `skipped` | 0 / 0 / 0 / 0 | C3 `OUTSIDE_HCM` (`CT TNHH Công Nghệ Sinh Học Phú Gia`, MST `4600908030`, nông trại Thái Nguyên + showroom Hà Nội, không có chi nhánh HCM) | `e7d5a9d` |
| 43 | `namxanh.vn` | `namxanh` | Nấm tươi & đặc sản chuyên biệt | WooCommerce Store API (JSON) | `done` | 250 / 240 / 0 / 10 | C1 FAIL->fixed R2 / C2/C3 `PASS_WITH_FLAGS` | `e773bf5` |
| 44 | `traicaydonglanh.com` | `traicaydonglanh` | Nấm tươi & đặc sản chuyên biệt | WooCommerce Store API (JSON) | `done` | 12 / 12 / 0 / 0 | C1/C2/C3 `PASS_WITH_FLAGS` (fixed R2) | `79e4177` |
| 45 | `yuthfarmandfoods.com` | `yuthfarmandfoods` | Nấm tươi & đặc sản chuyên biệt | Haravan/Sapo JSON API | `done` | 567 / 538 / 0 / 29 | C1/C2/C3 `PASS_WITH_FLAGS` (fixed R2) | `e1e7838` |
| 46 | `lysonfoods.com` | `lysonfoods` | Nấm tươi & đặc sản chuyên biệt | HTML (web công khai) | `skipped` | 0 / 0 / 0 / 0 | C3 `OUTSIDE_HCM` (`LÝ SƠN FOODS - BGG VIỆT NAM`, MST `0313642076`, trụ sở chỉ Lý Sơn & Quảng Ngãi, chi nhánh `(đang cập nhật)`, TP.HCM ship máy bay/nhà xe) | `cd40bcd` |
| 47 | `meronfarm.vn` | `meronfarm` | Nấm tươi & đặc sản chuyên biệt | HTML (SSR non-query category pages) | `done` | 363 / 306 / 57 / 0 | C1 R1->R2 `PASS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (respects `Disallow: /*?*page=`, `VAT=None`) | `87afbf8` |
| 48 | `nongsanbaolam.vn` | `nongsanbaolam` | Nấm tươi & đặc sản chuyên biệt | WooCommerce Store API (JSON, hidden in Tier B) | `done` | 305 / 234 / 70 / 1 | C1 R1->R2 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (`Crawl-delay: 10`, `VAT=None`) | `2e5551f` |
| 49 | `anfruits.vn` | `anfruits` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | WooCommerce Store API (JSON) | `done` | 416 / 416 / 0 / 0 | C1/C2/C3 `PASS_WITH_FLAGS` | `07ef5ca` |
| 50 | `casana.vn` | `casana` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | WooCommerce Store API (JSON) | `done` | 12 / 12 / 0 / 0 | C1/C2/C3 `PASS_WITH_FLAGS` | `4a50623` |
| 51 | `giotraicayquatang.com` | `giotraicayquatang` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | WooCommerce Store API (JSON) | `skipped` | 0 / 0 / 0 / 0 | C3 `SKIP_SEO_SPAM` (site vệ tinh SEO, logo `LUXE FRUITS`, rò rỉ nội dung copy từ `dienhoa.net.vn`, `/lien-he/` `Số 123 Đường ABC, Quận 1`, không MST/pháp nhân, thiếu mô tả quy cách) | `0cc6594` |
| 52 | `giotraicaytphcm.com` | `giotraicaytphcm` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | WooCommerce Store API (JSON) | `done` | 225 / 221 / 4 / 0 | C1 R1->R2 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` | `6346b0b` |
| 53 | `gofresh.vn` | `gofresh` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | WooCommerce Store API (JSON) | `done` | 296 / 254 / 1 / 41 | C1 FAIL->R2 `PASS_WITH_FLAGS` / C2/C3 `PASS_WITH_FLAGS` | `17c50c4` |
| 54 | `hoa88.com` | `hoa88` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | WooCommerce Store API (JSON) | `skipped` | 0 / 0 / 0 / 0 | C3 `SKIP_FLOWERS_ONLY` (91.25% hoa tươi 219/240 SP, 0 rau củ, 0 trái cây kg/sỉ F&B; không có MST/pháp nhân) | `73c352a` |
| 55 | `jodi.vn` | `jodi` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | Haravan/Sapo JSON API | `done` | 140 / 103 / 37 / 0 | C1 FAIL->R2->R3 verified / C2/C3 `PASS_WITH_FLAGS` | `f428a0a` |
| 56 | `kleverfruits.com.vn` | `kleverfruits` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | Haravan/Sapo JSON API | `done` | 1801 / 1745 / 29 / 27 | C1 FAIL->R2 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (HCM subdomain) | `0237674` |
| 57 | `lafruit.com.vn` | `lafruit` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | Haravan/Sapo JSON API | `done` | 131 / 123 / 8 / 0 | C1/C2/C3 `PASS_WITH_FLAGS` (fixed R2) | `92bad51` |
| 58 | `lesfruitmart.vn` | `lesfruitmart` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | WooCommerce Store API (JSON) | `done` | 315 / 296 / 17 / 2 | C1 FAIL->R2->R3 verified / C2/C3 `PASS_WITH_FLAGS` | `dbf0e4c` |
| 59 | `likefruit.com.vn` | `likefruit` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | Haravan/Sapo JSON API | `done` | 902 / 665 / 187 / 50 | C1 FAIL->R2->R3 verified / C2/C3 `PASS_WITH_FLAGS` | `70ffc07` |
| 60 | `morningfruit.com.vn` | `morningfruit` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | Haravan/Sapo JSON API | `done` | 939 / 904 / 18 / 17 | C1 FAIL->R2 `PASS_WITH_FLAGS` / C2/C3 `PASS_WITH_FLAGS` | `fab6572` |
| 61 | `phucfresh.vn` | `phucfresh` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | Haravan/Sapo JSON API | `done` | 459 / 449 / 9 / 1 | C1 FAIL->R2 `PASS_WITH_FLAGS` / C2/C3 `PASS_WITH_FLAGS` | `39eb707` |
| 62 | `phuclocphatfruits.com` | `phuclocphatfruits` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | WooCommerce Store API (JSON) | `done` | 66 / 66 / 0 / 0 | C1/C2/C3 `PASS_WITH_FLAGS` | `19703e6` |
| 63 | `sunrisefruits.vn` | `sunrisefruits` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | Haravan/Sapo JSON API | `done` | 947 / 924 / 12 / 11 | C1 FAIL->R2 `PASS_WITH_FLAGS` / C2/C3 `PASS_WITH_FLAGS` | `b6ebc1e` |
| 64 | `tamfruit.vn` | `tamfruit` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | WooCommerce Store API (JSON) | `done` | 417 / 400 / 17 / 0 | C1 FAIL->R2 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` | `579bfae` |
| 65 | `tfruit.com.vn` | `tfruit` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | WooCommerce Store API (JSON) | `done` | 333 / 297 / 31 / 5 | C1 FAIL->R2 FAIL->R3 verified / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` | `e3711a8` |
| 66 | `thegioitraicay.net` | `thegioitraicay` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | Haravan/Sapo JSON API | `done` | 640 / 601 / 39 / 0 | C1 FAIL->R2->R3 verified / C2/C3 `PASS_WITH_FLAGS` | `406f2dd` |
| 67 | `thflowers.vn` | `thflowers` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | WooCommerce Store API (JSON) | `skipped` | 0 / 0 / 0 / 0 | C3 `SKIP_FLOWERS_ONLY` (~84.2% hoa tươi & mâm quả cưới/tráp dạm ngõ, ~15.8% giỏ quà tặng/cúng lễ, 0% rau củ/trái cây kg F&B; không có MST/pháp nhân) | `629500c` |
| 68 | `traicay187.com` | `traicay187` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | Haravan/Sapo JSON API | `done` | 547 / 521 / 22 / 4 | C1 FAIL->R2 `PASS_WITH_FLAGS`->R3 / C2/C3 `PASS_WITH_FLAGS` | `ffccd51` |
| 69 | `traicayhaiminh.vn` | `traicayhaiminh` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | WooCommerce Store API (JSON) | `skipped` | 0 / 0 / 0 / 0 | C3 `PLACEHOLDER_SITE` (`0111.111.111`, `111 Đường số 1, Phường 1, TP. Hồ Chí Minh`, `11111111@traicayhaiminh.vn`, không có MST, `/cart/` mặc định EN) | `b883a34` |
| 70 | `traicaynhapkhausg.com` | `traicaynhapkhausg` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | WooCommerce Store API (JSON) | `done` | 183 / 175 / 7 / 1 | C1 FAIL->R2 verified / C2/C3 `PASS_WITH_FLAGS` | `45214cd` |
| 71 | `traicayxanh.vn` | `traicayxanh` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | WooCommerce Store API (JSON) | `done` | 298 / 246 / 52 / 0 | C1 FAIL->R2/R3->R4 verified / C2/C3 `PASS_WITH_FLAGS` | `a9a4e23` |
| 72 | `veemart.vn` | `veemart` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | Haravan/Sapo JSON API | `done` | 66 / 63 / 0 / 3 | C1 FAIL->R2 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` | `da5231a` |
| 73 | `vinfruits.com` | `vinfruits` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | WooCommerce Store API (JSON) | `done` | 524 / 497 / 27 / 0 | C1 FAIL->R2 `PASS_WITH_FLAGS` / C2/C3 `PASS_WITH_FLAGS` | `2380cf0` |
| 74 | `vitaminhouse.vn` | `vitaminhouse` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | Haravan/Sapo JSON API | `done` | 7284 / 3738 / 2841 / 705 | C1 R1->R2->R3 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (`VAT=True`) | `20445f5` |
| 75 | `vuatraicaynhapkhau.com` | `vuatraicaynhapkhau` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | WooCommerce Store API (JSON) | `done` | 19 / 19 / 0 / 0 | C1/C2/C3 `PASS_WITH_FLAGS` (fixed R2) | `f998313` |
| 76 | `360fruit.vn` | `360fruit` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (SSR category lists) | `done` | 119 / 0 / 119 / 0 | C1 `PASS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (119 pre-arranged gift baskets `BRAND_REQUIRED`, `VAT=None`) | `aaf589a` |
| 77 | `chuyensitraicay.com` | `chuyensitraicay` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (SSR `/san-pham`) | `done` | 8 / 8 / 0 / 0 | C1 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (Cherry `1500` typo kept raw per C2, `VAT=None`) | `4393241` |
| 78 | `dt-pro.vn` | `dtpro` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (SSR `/san-pham`) | `done` | 24 / 24 / 0 / 0 | C1 R1->R2 `PASS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (`VAT=False`, `5%`) | `16b1b5a` |
| 79 | `efruit.vn` | `efruit` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (AngularJS SSR `/vi/trai-cay-kg`) | `done` | 86 / 66 / 20 / 0 | C1 R1->R2 `PASS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (`VAT=False`, `8%`) | `060f55f` |
| 80 | `floli.vn` | `floli` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (web công khai) | `skipped` | 0 / 0 / 0 / 0 | C3 `SKIP_FLOWERS_ONLY` (`Công ty TNHH TOPAZ MEDIA`, GPKD `0314774533`, 157 Võ Thị Sáu Q.3 HCM; nền tảng điện hoa toàn quốc, chỉ có 38 giỏ quà trái cây kèm hoa tươi, 0 rau củ/trái cây kg) | `c983bd8` |
| 81 | `fruitstt.vn` | `fruitstt` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (web công khai) | `queued` | - | - | - |
| 82 | `gioquatraicaygiatot.com` | `gioquatraicaygiatot` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (web công khai) | `queued` | - | - | - |
| 83 | `gioquatraicayhcm.com` | `gioquatraicayhcm` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (SSR `/trai-cay-nhap-khau` + gift) | `done` | 226 / 17 / 209 / 0 | C1 `PASS_WITH_FLAGS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (`VAT=True`) | `162de53` |
| 84 | `giotraicaynhapkhau.vn` | `giotraicaynhapkhau` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (web công khai) | `queued` | - | - | - |
| 85 | `grandmarket.vn` | `grandmarket` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (web công khai) | `queued` | - | - | - |
| 86 | `greenspacepht.com` | `greenspacepht` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (web công khai) | `queued` | - | - | - |
| 87 | `happyfruits.vn` | `happyfruits` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (web công khai) | `queued` | - | - | - |
| 88 | `kingfruit.net` | `kingfruit` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (web công khai) | `queued` | - | - | - |
| 89 | `lovelyfruits.vn` | `lovelyfruits` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (web công khai) | `queued` | - | - | - |
| 90 | `minhphuongfruit.com` | `minhphuongfruit` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (web công khai) | `queued` | - | - | - |
| 91 | `phuongnhifruit.vn` | `phuongnhifruit` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (web công khai) | `queued` | - | - | - |
| 92 | `traicay130.vn` | `traicay130` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (web công khai) | `queued` | - | - | - |
| 93 | `traicay4u.vn` | `traicay4u` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (web công khai) | `queued` | - | - | - |
| 94 | `traicayhoabien.com` | `traicayhoabien` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | WooCommerce Store API (JSON, hidden in Tier B) | `done` | 5817 / 589 / 3662 / 1566 | C1 R1->R2 `PASS` / C2 `PASS_WITH_FLAGS` / C3 `PASS_WITH_FLAGS` (`VAT=None`) | `3f6ac60` |
| 95 | `traicayhuybao.com` | `traicayhuybao` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (web công khai) | `queued` | - | - | - |
| 96 | `traicaynhapkhauhcm.com` | `traicaynhapkhauhcm` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (web công khai) | `queued` | - | - | - |
| 97 | `traicaysach7fruit.com` | `traicaysach7fruit` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (web công khai) | `queued` | - | - | - |
| 98 | `traicaytonyteo.com` | `traicaytonyteo` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (web công khai) | `queued` | - | - | - |
| 99 | `tu-farm.com` | `tufarm` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (web công khai) | `queued` | - | - | - |
| 100 | `vuatraicaysi.com` | `vuatraicaysi` | Trái cây tươi, nhập khẩu & giỏ quà trái cây | HTML (web công khai) | `queued` | - | - | - |
