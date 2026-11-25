# ATOM: L3_protocol_bridge/log_event_codec

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_log_event_codec.py
Verified At: 2026-11-25 14:30

## 1. Trách Nhiệm Nguyên Tử
Phân loại mã chẩn đoán `protocol-bridge` & `nh-router` (`classify_bridge_code`, gồm nhóm `NH_TURN_LIMIT_*` thuộc `routing_gate`), ẩn danh đệ quy cả key lẫn value bảo vệ chống tham chiếu vòng (`redact_nested_secrets`), cắt ngưỡng kích thước JSON wire shape `<= 4096B` (`cap_json_bytes`), và tuần tự hóa `DiagnosticWarning` / `AttemptTrace` sang bản ghi DB (`serialize_warning_dict`, `serialize_attempt_for_db`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Constants: `REQUEST_COERCION_CODES`, `SIDECAR_LIFECYCLE_CODES`, `SIDECAR_SECURITY_CODES`
- Functions: `classify_bridge_code`, `clean_secret_list`, `redact_nested_secrets`, `cap_json_bytes`, `serialize_warning_dict`, `serialize_attempt_for_db`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Chỉ phụ thuộc `L0_foundation` (`crypto_aead`, `log_correlation`), không import bất kỳ atom nào khác trong `L3`.
- Khóa nhạy cảm thay giá trị thành `"[REDACTED]"`; bản thân tên khóa lộ secret thay thành `"[REDACTED_KEY]"`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_log_event_codec.py tests/atoms/test_arch_guard.py`
- Passed: `2/2` (`test_L3_log_event_codec.py`) PASS (`2026-11-24 23:00`, `atom.py` `185` lines)
