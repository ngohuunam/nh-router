# ATOM: L3_protocol_bridge/upstream_attempt_io

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_upstream_attempt_io.py
Verified At: 2026-11-24 11:38

## 1. Trách Nhiệm Nguyên Tử
Chuẩn bị wire request cho từng attempt (`prepare_attempt_wire` cho cả chat 4x4 và media passthrough) và phân tích phản hồi JSON non-stream (`handle_non_stream_response`), sử dụng `redact_nested_secrets` & `summarize_upstream_error` để ẩn danh `wire_shape` khi gặp HTTP 200 non-JSON / HTML / JSON-array hoặc thiếu container (`InvalidProtocolPayloadError`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `prepare_attempt_wire(...) -> tuple[OutboundTranslation | None, str, dict, dict, bool, str, dict, str]`
- `handle_non_stream_response(...) -> tuple[bool, dict | None, StreamConsumerResult | None, int, str, BaseException | None, dict | None]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- JSON lỗi, non-object, hoặc thiếu container (`InvalidProtocolPayloadError`) trả `502` cùng `wire_shape` để failover.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_upstream_attempt_io.py`
- Passed: `4/4` PASS (`2026-11-24 11:38`, `atom.py`: `145` lines)
