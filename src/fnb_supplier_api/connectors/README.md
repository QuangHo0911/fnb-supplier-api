# Connectors (`reverse-api-engineer`)

Đặt các typed Python HTTP client do `rae` (`kalil0321/reverse-api-engineer`) sinh ra tại đây, đặt tên `<platform>_client.py`.

## Quy tắc an toàn
- Luôn chạy `rae` với `--isolated` để loại bỏ cookie, token và PII trước khi sinh code.
- **Không commit** file `.har`, cookie, token, API key, hay raw snapshot vào Git.
- Lưu `.har` / raw snapshot cần giữ tại `~/Artifacts/fnb-supplier-api/` rồi chạy `python3 ~/opc/spine/artifact_seal.py seal ~/Artifacts`.
- Mọi connector phải đi qua adapter tương ứng trong `src/fnb_supplier_api/adapters/` trước khi gọi `POST /v1/ingest/offers`.

## Optional fallback cho web cần render JavaScript (`obscura_fallback.py`)
- Dùng `ObscuraFetcher` ở tầng `connectors/` khi connector mới gặp trang trả HTML cần render JS (không dùng để bypass CAPTCHA / cổng chống bot).
- Cài dependency tùy chọn: `uv sync --extra browser` (chỉ thêm `playwright`, giữ core nhẹ).
- Chạy Obscura local/Docker expose CDP port (mặc định `OBSCURA_CDP_URL=http://127.0.0.1:9222`), ví dụ:
  `docker run --rm -p 9222:9222 h4ckf0r0day/obscura`
- Tắt lưu cookie/HAR/storage state xuống Git; mỗi lần `fetch()` mở một browser context mới và đóng trong `finally`.
