# ATOM: L2_domain/assistant_nl_matchers

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_assistant_nl_matchers.py
Verified At: 2026-11-23 06:46

## 1. Trách Nhiệm Nguyên Tử
Cung cấp các kiểu phản hồi trợ lý (`AssistantAskError`, `AssistantValidationError`, `AskResult`), bộ lọc từ khóa bị cấm (`_FORBIDDEN_RE`), bộ nhận diện thực thể/số token/loại request (`_match_items`, `_parse_num_token`, `_extract_limit_num`, `_extract_pos`, `_extract_rt`), và trình trả lời truy vấn đọc (`_answer_query`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `AssistantAskError`, `AssistantValidationError`, `AskResult`, `_FORBIDDEN_RE`, `_CAP_SYN`, `_EDIT_HINT_RE`, `_QUESTION_HINT_RE`, `_summary`, `_safe_opts`, `_clarify`, `_match_items`, `_parse_num_token`, `_strip_leg`, `_extract_limit_num`, `_extract_pos`, `_extract_rt`, `_answer_query`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `_FORBIDDEN_RE` chặn các động từ nguy hiểm (`commit`, `undo`, `reveal`, `rotate token`, xóa/tạo provider/key/client).
- `_clarify` chỉ tạo gợi ý dựa trên các template/leg/client thật hiện có trong DB.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_assistant_nl_matchers.py`
- Passed: `2/2` (`test_L2_assistant_nl_matchers.py`) (`atom.py` 216` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi Worker 2B/2C hoàn tất.
