# Acceptance — Full Handoff 100 HCM Produce Suppliers (`fnb-supplier-api`)

- **Operating mode:** Full Handoff (sequential: 1 NCC = 1 closed loop = 3 independent checkers = 1 local `git commit`, NO `git push`).
- **Source list:** `/Users/apple/Artifacts/fnb-supplier-api/hcm_100_produce_suppliers.json` (100 unique HCM vegetable/root/fruit websites with public VND prices).
- **Baseline:** `HEAD = 3f4690f` (`kamereo.vn` and `organica.vn` already completed in `master.db`).
- **Disk headroom at start:** `9.2Gi` available (`< 5.0 GB` triggers circuit breaker / gzip compression).

## Requirements & Constraints

- **A1:** Screenshot tổng hợp API của toàn bộ 100 nhà cung cấp (HTML + Playwright PNG stored outside Git in `/Users/apple/Artifacts/fnb-supplier-api/hcm_produce_100_summary.png`, sealed with SHA-256).
- **C1:** Dữ liệu API (`name`, `brand`, `unit`, `net_content`, `price`, `vat`, `origin`, `url`, `phone`, `address`) khớp trực tiếp với website nguồn (được kiểm bởi 3 checker độc lập sau mỗi NCC).
- **C2:** Zero fabrication — không bịa SĐT, địa chỉ, MST thay SĐT, `brand`, `origin_country`, `vat_rate`, `price_includes_vat`, `raw_price`, hay URL giả. Áp dụng Standing Policy `SP-01..SP-05`.
- **C3:** Phải xử lý xuyên suốt hết **100** NCC (không dừng sớm vì hỏi duyệt vặt; site bị `robots.txt` / CAPTCHA / Cloudflare / anti-bot / 403 / 0 giá công khai / `BLOCKED` quá 3 vòng sửa được ghi rõ lý do bằng chứng thật).
- **C4:** `git commit` local sau **mỗi 1 NCC** (`feat(source): add <slug>`). Tuyệt đối **KHÔNG `git push`**.

## Independent Checks (sau MỖI 1 NCC)

- **V1 (Checker 1 — `self`, `Model: "flash"`, read-only):** Đối chiếu live API/HTML nguồn trên mẫu phân tầng tới 30 SP + tổng count live + xác nhận C1/C2.
- **V2 (Checker 2 — `self`, `Model: "flash"`, read-only):** Chạy `fnb-verify-gate` read-only đối soát `raw == offers + pending + discarded`, `0` trùng `source_key`, `0` FK error, `1:1` `offer_price_history`, `0` `NBSP`/non-NFC, `Decimal <= 4dp`, `0` `HG-CONTACT-01`/`HG-SCOPE-01`/`HG-PACK-01`/`HG-CAT-01`, `0` xung đột `brand_slug`, `0` lộ secret.
- **V3 (Checker 3 — `browser`, `Model: "flash"`):** Mở trực quan trang liên hệ/chính sách + ≥ 6 trang SP thật, kiểm tra 4 bẫy giá `(a) vùng/chi nhánh`, `(b) VAT`, `(c) quy cách vs đơn vị bán`, `(d) giá gốc vs KM/sỉ/MOQ`, xác minh với `BROWSER_HOST_FACTS`.

## Additional Repo Rules

- Core files read-only unless `BLOCKED_CORE_BUG` logged.
- `uv run pytest -v` (all tests) passes uncached before each commit.
- `fnb-refresh-<slug> --dry-run` passes; `--limit 0` returns exit code `2`; live idempotency verified.
- `public_firewall.py` and `artifact_seal.py seal /Users/apple/Artifacts` return `AGENT_OK`.
- Rebuild `master.db` (`python3 -m fnb_supplier_api.scripts.build_master_db`) at milestones and end (or after each batch as required by `AGENTS.md`).
