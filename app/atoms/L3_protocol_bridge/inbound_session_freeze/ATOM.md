# ATOM: L3_protocol_bridge/inbound_session_freeze

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_inbound_session_freeze.py
Verified At: 2026-11-24 21:23

## 1. Trách Nhiệm Nguyên Tử
Đóng băng sâu `original_payload` chỉ đọc (`_ReadOnlyDict` / `_ReadOnlyList`, `RC03` tương thích `copy.deepcopy`), phân giải `session_id` + `prefix_hash` (`RC01`), `turn_id` (header/metadata hoặc `payload:user_turn` qua `turn_<ordinal>_<sha256_8>` gom vòng lặp tool-call cùng prompt), và trích xuất `user_prompt` preview.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `SESSION_HEADER_PRIORITY`, `TURN_HEADER_PRIORITY`, `_ReadOnlyDict`, `_ReadOnlyList`
- `freeze_payload`, `resolve_session_id`, `resolve_turn_id`, `extract_user_prompt_preview`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Mọi nỗ lực gán/sửa sâu vào `original_payload` ném `TypeError`; payload không phải object ném `InvalidProtocolPayloadError` (`400`).
- `payload:user_turn` chuẩn hóa văn bản/strip `cache_control`, bỏ qua `tool_result`/`functionResponse` và các `role: "user"` tổng hợp từ harness (`<system-reminder>`, `Time sampled while preparing turn `, `Current runtime context...`, `Background subagent ...`, `Agent ... sent a message:`, `background job ...`), chỉ băm SHA-256 rút gọn (`turn_<N>_<hex8>`) bảo toàn Zero-Content `G01`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_inbound_session_freeze.py`
- Passed: `4/4` PASS (`atom.py` ≤ 250 lines)
