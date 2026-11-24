# ATOM: L2_domain/routing_candidate_picker

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_routing_candidate_picker.py
Verified At: 2026-11-24 11:12

## 1. Trách Nhiệm Nguyên Tử
Chọn chuỗi leg ứng viên (`select_candidate_legs`, `select_client_route`) theo `(client, request_type)` hoặc `template`, ưu tiên ổn định `requested_model`, và đánh giá cổng AND 7 bước trên từng leg.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `select_candidate_legs`, `select_client_route`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Client tắt trả `403` (`client_disabled`); thiếu assignment trả `422` (`unassigned_type`); mọi leg bị chặn trả `503` (`gate_blocked_all`).
- Phân vùng ổn định: các leg khớp `requested_model` được đẩy lên đầu giữ nguyên thứ tự tương đối.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_routing_candidate_picker.py`
- Passed: `3/3` (`test_L2_routing_candidate_picker.py`) (`atom.py` `139` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi Worker 2B/2C hoàn tất.
