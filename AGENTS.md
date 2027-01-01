# AGENTS.md — fnb-supplier-api

- Trước khi làm việc lớn hoặc lưu file nặng, đọc `~/opc/ROUTER.md` và `~/opc/PRINCIPLES.md`.
- **Ranh giới dữ liệu:** Không commit API key, `.env`, thông tin liên hệ nội bộ hay hợp đồng/bảng giá mật khi chưa xác nhận phạm vi bảo mật (`public_firewall.py`).
- **Không tự bịa:** Thiếu spec về tech stack, schema nhà cung cấp hoặc nguồn dữ liệu thật thì gắn `OPEN[blocking]` và hỏi lại.
- **File nặng** (catalog PDF, bảng giá thô lớn, hình ảnh) lưu tại `~/Artifacts/fnb-supplier-api/` và niêm phong bằng `python3 ~/opc/spine/artifact_seal.py seal ~/Artifacts`.
- **Đồng bộ `master.db` bắt buộc:** Sau mỗi lần thêm hoặc cập nhật xong `<slug>_preview.db` (đã pass `fnb-verify-gate` & kiểm tra), luôn chạy `uv run fnb-build-master` (tự quét toàn bộ DB active và gộp nguyên tử vào `~/Artifacts/fnb-supplier-api/master.db`, áp dụng `BRAND_CANONICAL_ALIASES`), rồi chạy lại `artifact_seal.py seal ~/Artifacts`. Kiểm tra lệch đồng bộ bằng `uv run fnb-build-master --check-stale`.
