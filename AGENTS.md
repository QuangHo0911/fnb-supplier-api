# AGENTS.md — fnb-supplier-api

- Trước khi làm việc lớn hoặc lưu file nặng, đọc `/Users/apple/opc/ROUTER.md` và `/Users/apple/opc/PRINCIPLES.md`.
- **Ranh giới dữ liệu:** Không commit API key, `.env`, thông tin liên hệ nội bộ hay hợp đồng/bảng giá mật khi chưa xác nhận phạm vi bảo mật (`public_firewall.py`).
- **Không tự bịa:** Thiếu spec về tech stack, schema nhà cung cấp hoặc nguồn dữ liệu thật thì gắn `OPEN[blocking]` và hỏi lại.
- **File nặng** (catalog PDF, bảng giá thô lớn, hình ảnh) lưu tại `/Users/apple/Artifacts/fnb-supplier-api/` và niêm phong bằng `python3 /Users/apple/opc/spine/artifact_seal.py seal /Users/apple/Artifacts`.
