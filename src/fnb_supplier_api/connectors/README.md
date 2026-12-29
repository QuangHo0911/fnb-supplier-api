# Connectors (`reverse-api-engineer`)

Đặt các typed Python HTTP client do `rae` (`kalil0321/reverse-api-engineer`) sinh ra tại đây, đặt tên `<platform>_client.py`.

## Quy tắc an toàn
- Luôn chạy `rae` với `--isolated` để loại bỏ cookie, token và PII trước khi sinh code.
- **Không commit** file `.har`, cookie, token, API key, hay raw snapshot vào Git.
- Lưu `.har` / raw snapshot cần giữ tại `/Users/apple/Artifacts/fnb-supplier-api/` rồi chạy `python3 /Users/apple/opc/spine/artifact_seal.py seal /Users/apple/Artifacts`.
- Mọi connector phải đi qua adapter tương ứng trong `src/fnb_supplier_api/adapters/` trước khi gọi `POST /v1/ingest/offers`.
