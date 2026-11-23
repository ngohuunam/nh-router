# ATOM: L3_protocol_bridge/bridge_capability_resolver

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_bridge_capability_resolver.py
Verified At: 2026-11-23 06:32

## 1. Trách Nhiệm Nguyên Tử
Chuẩn hóa tên giao thức provider (`"gemini" -> "gemini_v1beta"`, `"other" -> "openai"` hoặc theo `origin_protocol`), kiểm chứng chặt `protocol_capabilities_json` (`RC05`), kiểm tra snapshot startup (`audit_snapshot_capabilities`), và phân giải N-tầng `resolve_capabilities()`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `VALID_BRIDGE_PROTOCOLS`, `PROVIDER_PROTOCOL_ALIASES`, `UI_GATE_CAPABILITY_KEYS`, `ResolvedLegBridge`
- `parse_protocol_capabilities_layer`, `normalize_provider_protocol`, `validate_protocol_capabilities`, `make_catalog_caps_validator`, `resolve_leg_capabilities`, `audit_snapshot_capabilities`, `resolve_client_capabilities`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Tách biệt hoàn toàn `protocol_capabilities_json` khỏi `legs.capabilities_json` (`UI_GATE_CAPABILITY_KEYS`).
- Khóa lạ hoặc JSON lỗi với `strict_config=True` ném `CapabilityViolationError`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_bridge_capability_resolver.py`
- Passed: `2/2` PASS (`atom.py`: `216` lines)
