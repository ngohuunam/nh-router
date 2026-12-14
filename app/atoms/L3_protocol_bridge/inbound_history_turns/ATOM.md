# ATOM: L3_protocol_bridge/inbound_history_turns

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_inbound_history_turns.py
Verified At: 2026-12-14 21:05 Asia/Saigon
Passed: `16/16` ngoại tuyến, gồm phân loại item dùng chung.

## 1. Trách Nhiệm Nguyên Tử
Đếm số lượt mô hình (`assistant` / `model`) đã hoàn tất trong lịch sử hội thoại của payload đầu vào trên cả 4 giao thức (`openai`, `openai_responses`, `anthropic`, `gemini_v1beta`) bằng một lượt quét chỉ đọc (`O(N)`, zero-copy, không gọi `deepcopy`, không sửa payload — tuân thủ tuyệt đối `RC03` và Prompt Cache Safety `AGENTS.md §0.1`). Giúp `L1_persistence/turn_session_tracker` bù chính xác các lượt trước khi phiên đi qua `nh-router` (mid-session resume).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `classify_responses_item(item: Any) -> str` dùng chung phân loại `assistant_msg`, `assistant_other` và `boundary` với phép đo lịch sử.
  - `count_history_model_turns(src_proto: str, payload: Mapping[str, Any] | None) -> int`

## 3. Bất Biến & Quy Tắc Theo Giao Thức
- Không bao giờ sửa `payload` (tương thích `_ReadOnlyDict` / `_ReadOnlyList`). Payload `None`, không phải `Mapping`, rỗng, chỉ có `system`/`developer`, giao thức lạ hoặc media trả về `0`.
- `openai` (`messages`): đếm số phần tử `role == "assistant"`; loại trừ phần tử cuối nếu là bare prefill (`role == "assistant"` không có `tool_calls` và không có `function_call`).
- `anthropic` (`messages`): đếm số phần tử `role == "assistant"`; loại trừ phần tử cuối nếu là bare prefill (`role == "assistant"` không chứa block `type == "tool_use"`).
- `gemini_v1beta` (`contents`): đếm số phần tử `role == "model"`; loại trừ phần tử cuối nếu là bare prefill (`role == "model"` không chứa part `functionCall`/`function_call`).
- `openai_responses` (`input`): `str`/rỗng/`None` trả `0`; với `list`, đếm số cụm liên tiếp (contiguous runs) các mục phía trợ lý (`message` có `role == "assistant"` kể cả thiếu `type`, `reasoning`, `function_call`, và các mục gọi công cụ Responses `*_call`/`mcp_approval_request`) ngăn cách bởi ranh giới không phải trợ lý (`user`/`system`/`developer`, `function_call_output`, `compaction`, `configuration_update`, `additional_tools`, `*_output`, `*_response`); loại trừ cụm cuối nếu chỉ gồm duy nhất 1 `message` `role == "assistant"` (bare prefill).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_inbound_history_turns.py tests/atoms/test_L3_inbound_adapter.py tests/atoms/test_arch_guard.py`
- Passed: `15/15` (`test_L3_inbound_history_turns.py`, `6` test functions incl. `10` parametrized cases) + `17/17` (`test_L3_inbound_adapter.py`) + `10/10` (`test_arch_guard.py`) PASS (`2026-11-28 16:38`, `atom.py` `141` dòng)
