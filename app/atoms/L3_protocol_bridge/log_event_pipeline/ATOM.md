# ATOM: L3_protocol_bridge/log_event_pipeline

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_log_event_pipeline.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Hợp nhất phân loại mã cảnh báo/lỗi `protocol-bridge` (`classify_bridge_code`), xuất khẩu khóa dedupe 4-tuple (`bridge_warning_dedupe_key`), ẩn danh lồng nhau cả key lẫn value (`redact_nested_secrets`) và cắt JSON wire shape `<= 4096B` (`cap_json_bytes`), tuần tự hóa `AttemptTrace` sang dict DB (`serialize_attempt_for_db`), định dạng JSONL + capture log `protocol_bridge.*` (`BridgeJsonFormatter`, `BridgeRecordCaptureHandler` lọc trùng `pb_drift`, tách `sidecar_lru_evicted`/`sidecar_ttl_expired`, và dedupe bằng `bridge_warning_dedupe_key` từ `wire_shape`), quản lý rotating file handlers (`nh-router.jsonl` / `nh-router-error.jsonl`) kèm đặt/khôi phục `_BASE_APP_LEVEL` trên logger `"app"` (an toàn khi `h_err` lỗi, không dùng `setattr`), và cung cấp các helper ghi sự kiện hệ thống / HTTP security / audit (`emit_system_event`, `record_http_rejection`, `audit_control_mutation`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Constants: `REQUEST_COERCION_CODES`, `SIDECAR_LIFECYCLE_CODES`, `SIDECAR_SECURITY_CODES`
- Functions: `bridge_warning_dedupe_key`, `classify_bridge_code`, `redact_nested_secrets`, `cap_json_bytes`, `serialize_warning_dict`, `serialize_attempt_for_db`, `attach_runtime_file_handlers`, `detach_runtime_file_handlers`, `emit_system_event`, `record_http_rejection`, `audit_control_mutation`
- Classes: `BridgeJsonFormatter`, `BridgeRecordCaptureHandler`

## 3. Bất Biến & Các Trường Hợp Lỗi
- DAG một chiều `L3/bridge_diagnostics -> L3/log_event_pipeline` (`log_event_pipeline` chỉ phụ thuộc `L3/log_event_codec`, `L0`, `L1`).
- `BridgeRecordCaptureHandler` bỏ qua log có `pb_drift` để không ghi trùng và bỏ qua `sidecar_lru_evicted`/`sidecar_ttl_expired` khỏi collector từng request.
- Mọi helper ghi log (`emit_system_event`, `record_http_rejection`, `audit_control_mutation`) ưu tiên `AsyncSqliteLogWriter` đang chạy trên event loop và fallback không gây crash.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_log_event_pipeline.py tests/atoms/test_arch_guard.py`
- Passed: `6/6` (`test_L3_log_event_pipeline.py`) PASS (`2026-11-27`, `atom.py` `238` lines)
