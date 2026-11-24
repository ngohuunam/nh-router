# ATOM: L3_protocol_bridge/inbound_session_freeze

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_inbound_session_freeze.py
Verified At: 2026-11-24 11:38

## 1. Trách Nhiệm Nguyên Tử
Đóng băng sâu `original_payload` chỉ đọc (`_ReadOnlyDict` / `_ReadOnlyList`, `RC03` tương thích `copy.deepcopy`), phân giải `session_id` + `prefix_hash` (`RC01`), `turn_id`, và trích xuất `user_prompt` preview.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `SESSION_HEADER_PRIORITY`, `TURN_HEADER_PRIORITY`, `_ReadOnlyDict`, `_ReadOnlyList`
- `freeze_payload`, `resolve_session_id`, `resolve_turn_id`, `extract_user_prompt_preview`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Mọi nỗ lực gán/sửa sâu vào `original_payload` ném `TypeError`; payload không phải object ném `InvalidProtocolPayloadError` (`400`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_inbound_session_freeze.py`
- Passed: `2/2` PASS (`atom.py`: `186` lines)
