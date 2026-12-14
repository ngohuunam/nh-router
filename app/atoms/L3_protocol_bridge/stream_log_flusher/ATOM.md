# ATOM: L3_protocol_bridge/stream_log_flusher

Status: APPROVED
Layer: L3_protocol_bridge
Tx: owner
CLI: none | Tool: none
Test File: tests/atoms/test_L3_stream_log_flusher.py
Verified At: 2026-12-14 Asia/Saigon
Passed: `5/5` (P08, ngoại tuyến)

## 1. Trách Nhiệm Nguyên Tử
Lấy AttemptTrace trực tiếp từ upstream_exec_types để không phụ thuộc executor khi ghi lỗi trước commit.
Cung cấp `StreamBridgeError`, `StreamPreByteFailure` (kèm `error_wire_shape` & `wire_trace`), `BridgedResponse` (kèm `serialized_warnings()`), format SSE error frame cho 4 giao thức, tổng hợp log/billing `_build_log_bundle` (`RC12`), ghi log đồng bộ `flush_proxy_log_sync`, và `ShieldedLogFlusher` (`asyncio.shield`, `Tx: owner`) dùng `done_fut` group-commit trên `AsyncSqliteLogWriter` (fallback về `flush_proxy_log_sync` & luôn kích hoạt `on_request_logged` khi `await fut` trả `None`, ném lỗi trên non-200 khi `not _best_effort`) để ghi log đúng 1 lần trước khi phát SSE `"request_logged"`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `StreamBridgeError`, `StreamPreByteFailure`, `BridgedResponse`, `ShieldedLogFlusher`
- `format_sse_error_event`, `build_request_logged_sse_event`, `flush_proxy_log_sync`, `_build_log_bundle`

## 3. Bất Biến & Các Trường Hợp Lỗi
- P08: chế độ `metadata_only` loại thông báo lỗi tự do khỏi bản ghi request và mọi attempt, kể cả lần lỗi trước khi phục hồi thành công. Giữ status, lớp lỗi, mã cấu trúc và hành động. Không sửa dữ liệu trả client.
- `ShieldedLogFlusher.flush_once()` đảm bảo idempotent dù gọi nhiều lần; lỗi callback SSE không làm hỏng persistence DB.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_stream_log_flusher.py`
- Passed: `4/4` PASS (`2026-11-27`)
