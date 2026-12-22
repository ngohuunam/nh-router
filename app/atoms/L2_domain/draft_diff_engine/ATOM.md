# ATOM: L2_domain/draft_diff_engine

Status: IMPLEMENTED
Layer: L2_domain
Tx: owner
CLI: nhctl draft diff
Tool: diff
Test File: tests/atoms/test_L2_draft_diff_engine.py
Verified At: 2026-11-26 23:45

## 1. Trách Nhiệm Nguyên Tử
Tính toán sai khác ngữ nghĩa (`DiffResult`: danh sách dòng tóm tắt tiếng Việt, cờ `is_destructive`, template và client bị ảnh hưởng) giữa bản nháp và cấu hình định tuyến đang chạy (`_compute_diff`, `diff_draft`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `DiffResult`, `_compute_diff`, `diff_draft`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: owner`: đọc qua `read_transaction` và kiểm tra quyền `require_draft_access(..., mutate=False)`.
- Đánh dấu `is_destructive=True` khi xóa template, làm rỗng chuỗi leg của template cũ, tắt leg/block capability đang allow, xóa client, hoặc gỡ gán client đang bật.

## 4. Kết Quả Kiểm Chứng
- Command: `python.exe -m pytest -v tests/atoms/test_L2_draft_diff_engine.py`
- Passed: `5/5` (`test_L2_draft_diff_engine.py`) (`atom.py` `209` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi M2/M3/M4 hoàn tất.

## Bản vá model draft 0.9.15 (2026-12-22)
- Diff nhận thay đổi `model_id`, tóm tắt model cũ → mới và xác định template/client bị ảnh hưởng.
- Regression: `tests/integration/test_studio_model_change.py` kiểm diff/preview và payload fake upstream trước/sau commit.
- Cụm integration + draft ops/diff/overlay/validator/commit + design/version và B1–B9: 76 passed, 1 deselected (2026-12-22). B10 loại vì đồng bộ UI/version theo yêu cầu; giữ IMPLEMENTED chờ B10 trên cây sạch.
