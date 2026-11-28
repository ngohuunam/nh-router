# ATOM: L3_protocol_bridge/bridge_diagnostics

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_bridge_diagnostics.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Cung cấp hạ tầng quan sát chuẩn `protocol-bridge` (`19dd339`/`66f168f`): gắn/tháo opt-in handler JSON cấu trúc lên `logging.getLogger(LOGGER_NAME)` (không đụng `NullHandler`, không nhân bản handler, khôi phục `level`/`propagate` khi teardown), tuần tự hóa đầy đủ `DiagnosticWarning.to_dict()`, định tuyến `_REQUEST_COERCION_CODES` (khi `wire_shape is None`) ở mức `DEBUG` còn drift/sidecar/recovery ở mức `WARNING` kèm cross-dedupe 4-tuple `bridge_warning_dedupe_key` theo `wire_shape`, thu thập `sidecar.drain_warnings()`, tạo tóm tắt lỗi & payload ẩn danh bằng `redact_error_summary()` / `summarize_wire_shape()` (decode UTF-8 `bytes`/`bytearray` trước khi gọi `summarize_upstream_error` trong `build_non_sse_stream_warning`, kèm `redact_secrets` cho opaque secrets), và kiểm tra `Content-Type` không phải SSE trước khi đưa vào `StreamParser`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `BridgeJsonFormatter(logging.Formatter)`
  - `BridgeManagedLogHandler(logging.StreamHandler)`
  - `configure_bridge_observability(*, level=None, debug=None, handler=None) -> logging.Handler`
  - `teardown_bridge_observability() -> None`
  - `serialize_warning(warning) -> dict[str, Any]`
  - `serialize_warnings(warnings) -> list[dict[str, Any]]`
  - `emit_bridge_warnings(router_log, warnings, *, request_id="", leg_id="", up_proto="", model_id="", stage="response", known_secrets=(), attempt_no=None, attempt_uid="", provider_id="") -> list[dict[str, Any]]`
  - `emit_attempt_bridge_warnings(router_log, attempts, *, fallback_warnings=(), extra_last_warnings=(), request_id="", default_leg_id="", default_up_proto="", default_model_id="", default_stage="response", known_secrets=()) -> list[dict[str, Any]]`
  - `drain_sidecar_warnings(sidecar) -> tuple[DiagnosticWarning, ...]`
  - `poll_sidecar_diagnostics(router_log, sidecar) -> list[dict[str, Any]]`
  - `redact_nested_secrets(val, known_secrets=()) -> Any`
  - `summarize_upstream_error(status_code, raw_body, *, dst_proto="", known_secrets=()) -> dict[str, Any]`
  - `summarize_unexpected_payload(raw_body, *, known_secrets=()) -> Any`
  - `is_sse_content_type(headers) -> bool`
  - `has_explicit_non_sse_content_type(headers) -> bool`
  - `build_non_sse_stream_warning(status_code, content_type, raw_body, *, dst_proto="", known_secrets=()) -> tuple[DiagnosticWarning, dict[str, Any]]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Giữ nguyên `logging.NullHandler()` của SDK; gọi `configure_bridge_observability()` nhiều lần không làm tăng số lượng handler trên `logging.getLogger(LOGGER_NAME)`.
- `teardown_bridge_observability()` chỉ tháo các handler do atom quản lý và khôi phục nguyên trạng `level` + `propagate`.
- Không dùng `setattr()` (tuân thủ `Rule B8`); mọi `wire_shape` và tóm tắt lỗi tuyệt đối không rò rỉ prompt, text, arguments, thinking, signature hay `known_secrets`.
- `has_explicit_non_sse_content_type()` chỉ trả `True` khi header `Content-Type` có mặt và khác `text/event-stream` (bảo toàn tương thích với mock stream không gửi `Content-Type`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_bridge_diagnostics.py tests/atoms/test_arch_guard.py`
- Passed: `5/5` (`test_L3_bridge_diagnostics.py`) PASS (`2026-11-27`), `atom.py` = `247` lines
