# ATOM: L4b_http/http_proxy

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_proxy.py
Verified At: 2026-12-13

## 1. Trách Nhiệm Nguyên Tử
Từ 0.8.1, dùng cùng snapshot cho xác thực Client và khởi tạo ngân sách, trước khi đọc body.
Cung cấp FastAPI `router` cho mặt phẳng dữ liệu (Data Plane) qua HTTP gồm 8 endpoints: `GET /v1/models` và 7 route `POST` (`4x4` LLM bridging: `/v1/chat/completions`, `/v1/messages`, `/v1/responses`, `/v1beta/models/{model}:generateContent`, `/v1beta/models/{model}:streamGenerateContent`, cùng media passthrough `/v1/images/generations`, `/v1/videos/generations`), xác thực token client qua SHA-256 trên `RoutingSnapshot`, bảo vệ kích thước body (`413`), ủy quyền dịch giao thức & failover cho `L3_protocol_bridge/stream_and_response_bridge`, và phát SSE `"request_logged"` qua `SseHub`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
Xuất khẩu trong `__init__.py` (`__all__`): `ProxyAuthError`, `router` (`APIRouter`):
1. `GET /v1/models` -> xác thực `proxy_client` / `internal_assistant` (`enabled=True`), trả `{"object": "list", "data": [...]}` lọc các leg `enabled=True` trên provider `status == "active"`, khử trùng theo `model_id`.
2. `POST /v1/chat/completions`, `/v1/messages`, `/v1/responses`, `/v1beta/models/{model:path}:generateContent`, `/v1beta/models/{model:path}:streamGenerateContent`, `/v1/images/generations`, `/v1/videos/generations`:
   - Hỗ trợ 4 cách truyền token: `Authorization: Bearer <tok>`, `x-api-key`, `x-goog-api-key`, query `?key=<tok>` (xóa query param khỏi `endpoint_path` trước khi gọi `bridge_proxy_request`).
   - Kiểm tra `Content-Length` và tổng byte đọc theo chunk (`413 payload_too_large`). `RequestBudget` tính từ đầu handler, dùng chung cho đọc body (`408 request_timeout`), đợi singleflight và bridge.
   - Parse JSON object (`400 invalid_json`), dùng `starlette.datastructures.Headers(raw=...)` để lọc bỏ `authorization`/`x-api-key`/`x-goog-api-key` nhưng vẫn bảo toàn header lặp đa giá trị (ví dụ `X-Mock-Org`, `X-Mock-Scenario`, `Anthropic-Beta`) khi chuyển tiếp vào L3.
   - Gọi `bridge_proxy_request(...)` kèm `on_request_logged` giải nén `ev["event"], ev["data"]` vào `hub.broadcast(...)`; chuyển `snapshot_store` tường minh khi HTTP dùng store runtime để OAuth refresh publish đúng snapshot.
   - Sau khi đọc hết body, giám sát `http.disconnect` cả live, buffered, JSON và media. Hủy bridge và chờ cleanup trước khi trả quyền đọc cho response. Header idempotency nội bộ được lọc trước L3. Chỉ được gửi heartbeat SSE cho streaming có opt-in tương thích, lỗi sau headers dùng terminal theo giao thức.
   - Trả `JSONResponse` cho non-stream hoặc lỗi (`!res.ok`), hoặc `ClosingStreamingResponse` (`media_type="text/event-stream"`) truyền trực tiếp `res.stream_iter` (hoặc `res.chunks` nếu `None`), đóng tất định iterator trong `anyio.CancelScope(shield=True)` ở `finally:` của `stream_response` để chống rò rỉ stream/ContextVar khi client ngắt kết nối giữa chừng.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 120` dòng (`Rule B1`), `Tx: none` (`Rule B6`), không import `sqlite3` / `L4a_cli` / `app.cli` / `app.main` (`Rule B4`).
- Thiếu hoặc sai token -> `401`; `GET /v1/models` với client tắt -> `403`; `POST` với client tắt đi qua `bridge_proxy_request` để ghi log `client_disabled` (`403`); mọi thông báo lỗi khử bí mật qua `redact_secrets`.
- Luôn gắn `x-request-id` trên response; SSE luôn có `cache-control: no-cache`, `x-accel-buffering: no`.

## 4. Kết Quả Kiểm Chứng (Cập nhật tại Bước 5)
- Passed: `18/18` (2026-12-13), `atom.py = 114` dòng. Kiểm thử disconnect trước headers trên OpenAI và Gemini cả khi cấu hình live mặc định. Giám sát sau khi đọc body cho mọi chế độ, thay thế điều kiện kích hoạt cũ của 0.7.15.
- Offline `tests/integration/test_continuity_http.py` PASS `9/9` với ASGI, MockTransport và SQLite tạm. Xác nhận heartbeat, retry giữ payload, 499 trong lúc chờ upstream hoặc retry, 408 cho chậm upload, không rò task/slot. Tổng 4 atom + integration + guard B1–B9 `63 passed, 1 deselected` trong `125.81s`. B10 loại riêng do đồng bộ phiên bản UI. Chưa kiểm tra mạng live.

### Kết quả lịch sử
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_proxy.py tests/atoms/test_arch_guard.py`
- Passed: `13/13` (2026-12-06) (`test_L4b_http_proxy.py`) PASS (`atom.py = 120` lines), gồm buffered disconnect trước headers: không emit, một upstream call, socket đóng và slot về 0. Wait + proxy + architecture B1–B9: `28 passed, 1 deselected` (B10 do bump version/build UI được phép).
- Đã verify cùng toàn bộ `tests/integration/` (`test_L3_conformance_harness.py`, `test_app_main.py`, `test_mock_lab_external.py`).

## Provider opt-in verification (0.7.15, 2026-12-11)
Passed: `16/16` (2026-12-11), `atom.py = 120` lines. `test_buffered_proxy_disconnect_before_headers_closes_upstream` now runs × {env policy, provider toggle only} × {OpenAI `stream: true`, Gemini `:streamGenerateContent`}: no bytes emitted, one upstream call, upstream stream closed, stream slot back to 0. RED before the monitor change: **1 failed** (provider-only activation did not cancel). The monitor is enabled for streaming requests when any provider has strict `extra.buffered_stream_recovery is True`; with no activation the direct await path is unchanged.
