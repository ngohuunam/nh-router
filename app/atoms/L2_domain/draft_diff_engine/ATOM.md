# ATOM: L2_domain/draft_diff_engine

Status: APPROVED
Layer: L2_domain
Tx: owner
CLI: nhctl draft diff
Tool: diff
Test File: tests/atoms/test_L2_draft_diff_engine.py
Verified At: 2026-11-25 23:59

## 1. Trách Nhiệm Nguyên Tử
Tính toán sai khác ngữ nghĩa (`DiffResult`: danh sách dòng tóm tắt tiếng Việt, cờ `is_destructive`, template và client bị ảnh hưởng) giữa bản nháp và cấu hình định tuyến đang chạy (`_compute_diff`, `diff_draft`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `DiffResult`, `_compute_diff`, `diff_draft`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: owner`: đọc qua `read_transaction` và kiểm tra quyền `require_draft_access(..., mutate=False)`.
- Đánh dấu `is_destructive=True` khi xóa template, làm rỗng chuỗi leg của template cũ, tắt leg/block capability đang allow, xóa client, hoặc gỡ gán client đang bật.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_draft_diff_engine.py`
- Passed: `3/3` (`test_L2_draft_diff_engine.py`) (`atom.py` `176` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi Worker 2B/2C hoàn tất.
