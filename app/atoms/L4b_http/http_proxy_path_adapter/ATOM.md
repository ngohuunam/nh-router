# ATOM: L4b_http/http_proxy_path_adapter

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L4b_http_proxy_path_adapter.py
Verified At: 2026-11-28

## 1. Trách Nhiệm Nguyên Tử
Chuẩn hóa đường dẫn proxy đầu vào thích ứng (`normalize_proxy_path`) và Pure ASGI middleware (`AdaptiveProxyPathMiddleware`) cho phép các coding agent/SDK (như `dsh` / `pi-ai`, OpenAI/Anthropic/Gemini/Codex client) gửi các biến thể path phổ biến (thiếu `/v1` hoặc `/v1beta`, lặp tiền tố phiên bản, tiền tố vendor tương thích, dấu `/` cuối/lặp hoặc chữ hoa tiền tố) tự động về endpoint chuẩn `/v1/*` và `/v1beta/*` mà không đọc/đệm request body và không ảnh hưởng khóa Prompt Cache.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `normalize_proxy_path(path: str) -> tuple[str, str | None]`: trả về `(canonical_path, reason)` (`reason is None` nếu đã chuẩn hoặc không phải endpoint proxy hợp lệ).
- `AdaptiveProxyPathMiddleware`: Pure ASGI middleware chỉ xử lý `scope["type"] == "http"`, tạo shallow-copy `scope` mới với `path` và `raw_path` (bảo toàn percent-encoding của `{model}`), ghi `LOGGER.info(...)` và gắn response header `x-nh-adapted-path: <orig> -> <canonical>` (ASCII 1 dòng) chỉ khi có rewrite.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 120` dòng (`Rule B1`), `Tx: none` (`Rule B6`), Zero body buffering / SSE-safe.
- **Cache-Safe Priority #1:** Chỉ chuẩn hóa URL path; tuyệt đối không chạm body, request headers, `session_id`, `turn_id`, `prompt_cache_key`, hay logic định tuyến/failover.
- **Biên an toàn:** Không bao giờ rewrite `/`, `/health`, `/api`, `/api/*`, `/assets/*`, `/favicon*`, path chứa `.` / `..`, hoặc các đường dẫn không phải endpoint proxy hợp lệ (`/v1/unknown`, `/admin`, `/foo/bar`, `/v1/responses/extra`).
- Request vốn đã chuẩn không có thêm header `x-nh-adapted-path`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_proxy_path_adapter.py`
- Passed: `71/71` PASS (`atom.py`: `114` lines)
