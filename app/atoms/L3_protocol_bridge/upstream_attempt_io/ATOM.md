# ATOM: L3_protocol_bridge/upstream_attempt_io

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_upstream_attempt_io.py
Verified At: 2026-11-25

## 1. Trách Nhiệm Nguyên Tử
Chuẩn bị ngữ cảnh correlation kèm `active_secrets` đã giải mã (`bind_attempt_log_context`), đồng bộ lại `attempt_no` / `attempt_uid` sau khi `ExitStack` của `send_upstream_attempt` thoát (`sync_attempt_log_context`), chuẩn bị wire request cho từng attempt (`prepare_attempt_wire` cho cả chat 4x4 và media passthrough), và phân tích phản hồi JSON non-stream (`handle_non_stream_response`), sử dụng `redact_nested_secrets` & `summarize_upstream_error` để ẩn danh `wire_shape` khi gặp HTTP 200 non-JSON / HTML / JSON-array hoặc thiếu container (`InvalidProtocolPayloadError`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `bind_attempt_log_context(attempt_no, leg_id, provider_id, cred, aead_key, secrets) -> Iterator[LogCorrelationContext]`
- `sync_attempt_log_context(attempt_no) -> Iterator[LogCorrelationContext | None]`
- `prepare_attempt_wire(...) -> tuple[OutboundTranslation | None, str, dict, dict, bool, str, dict, str]`
- `handle_non_stream_response(...) -> tuple[bool, dict | None, StreamConsumerResult | None, int, str, BaseException | None, dict | None]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- JSON lỗi, non-object, hoặc thiếu container (`InvalidProtocolPayloadError`) trả `502` cùng `wire_shape` để failover.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_upstream_attempt_io.py`
- Passed: `6/6` PASS (`2026-11-25`, `atom.py`: `177` lines)
