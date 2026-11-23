# ATOM: L2_domain/assistant_nl_ops_parser

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_assistant_nl_ops_parser.py
Verified At: 2026-11-23 06:46

## 1. Trách Nhiệm Nguyên Tử
Phân tích câu lệnh ngôn ngữ tự nhiên VI/EN thành chuỗi thao tác nháp (`_parse_template_ops`, `_parse_leg_assign_ops`, `_parse_ops`) hoặc trả về `AskResult(kind="clarification")` kèm gợi ý chọn nhanh khi thiếu ngữ cảnh.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `_parse_template_ops`, `_parse_leg_assign_ops`, `_parse_ops`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Không bao giờ tự bịa ID/tên; yêu cầu người dùng làm rõ khi thiếu template/leg/request_type.
- Chặn bật/tắt/xóa client trực tiếp từ trợ lý nháp.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_assistant_nl_ops_parser.py`
- Passed: `2/2` (`test_L2_assistant_nl_ops_parser.py`) (`atom.py` 184` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi Worker 2B/2C hoàn tất.
