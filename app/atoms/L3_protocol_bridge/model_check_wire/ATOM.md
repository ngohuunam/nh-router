# L3_protocol_bridge/model_check_wire
Status: IMPLEMENTED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_upstream_model_probe.py

## Trách nhiệm
Tạo payload probe hữu hạn và trích xuất text từ JSON/SSE của các protocol model-check.

## Bất biến
- Pure helper, không network, database hoặc thay đổi credential.
- OpenAI-compatible payload đặt trần 16 output tokens; Codex wire adaptation do caller thực hiện.
