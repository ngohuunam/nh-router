# ATOM: L3_protocol_bridge/log_event_codec

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_log_event_codec.py
Verified At: 2026-11-27 22:48

## 1. Trách Nhiệm Nguyên Tử
Phân loại mã chẩn đoán `protocol-bridge` & `nh-router` (`classify_bridge_code`, gồm nhóm `NH_TURN_LIMIT_*` thuộc `routing_gate`), tạo khóa cross-dedupe 4-tuple chuẩn hóa từ `wire_shape` (`bridge_warning_dedupe_key`), ẩn danh đệ quy cả key lẫn value bảo vệ chống tham chiếu vòng (`redact_nested_secrets`), cắt ngưỡng kích thước JSON wire shape `<= 4096B` (`cap_json_bytes`), và tuần tự hóa `DiagnosticWarning` / `AttemptTrace` sang bản ghi DB (`serialize_warning_dict`, `serialize_attempt_for_db`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Constants: `REQUEST_COERCION_CODES`, `SIDECAR_LIFECYCLE_CODES`, `SIDECAR_SECURITY_CODES`
- Functions: `bridge_warning_dedupe_key`, `classify_bridge_code`, `clean_secret_list`, `extract_sse_error_status`, `redact_nested_secrets`, `cap_json_bytes`, `serialize_warning_dict`, `serialize_attempt_for_db`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Chỉ phụ thuộc `L0_foundation` (`crypto_aead`, `log_correlation`), không import bất kỳ atom nào khác trong `L3`.
- Khóa nhạy cảm thay giá trị thành `"[REDACTED]"`; bản thân tên khóa lộ secret thay thành `"[REDACTED_KEY]"`.
- `bridge_warning_dedupe_key` dùng chung khóa trích từ `wire_shape` (`event_type` / `event` / `content_type` / `anomaly` / `unknown_keys`) để bảo toàn các cảnh báo khác loại trên cùng `attempt_no` và giữ nguyên cross-dedupe giữa `BridgeRecordCaptureHandler` và `emit_bridge_warnings`.

- `0.7.14`: giữ nguyên năm key số VISION qua redaction: `routing_estimated_context_tokens`, `routing_image_tokens_each`, `image_tokens_reference_low`, `image_tokens_reference_high`, `image_tokens_reference_unknown`. Đây là allowlist tường minh, không mở cho mọi key chứa `token`; các giá trị vẫn qua redaction đệ quy. [Hợp đồng](../../../../docs/backend/VISION-REQUEST-TELEMETRY.md).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_log_event_codec.py tests/atoms/test_arch_guard.py`
- Passed: `2/2` (`test_L3_log_event_codec.py`) PASS (`2026-11-27`, `atom.py` `234` lines)
