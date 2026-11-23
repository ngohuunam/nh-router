# ATOM: L2_domain/draft_ops_templates

Status: APPROVED
Layer: L2_domain
Tx: owner
CLI: nhctl draft template*|assign|client
Tool: create_template, clone_template, rename_template, reorder_templates, delete_template, assign_template, stage_client_changes
Test File: tests/atoms/test_L2_draft_ops_templates.py
Verified At: 2026-11-23 09:15

## 1. Trách Nhiệm Nguyên Tử
Thực thi 7 công cụ nháp ở cấp template & client (`create_template`, `clone_template`, `rename_template`, `reorder_templates`, `delete_template`, `assign_template`, `stage_client_changes`) với chuẩn hóa alias tham số FE/Agent.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `_insert_tpl`, `create_template`, `clone_template`, `rename_template`, `reorder_templates`, `delete_template`, `assign_template`, `stage_client_changes`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: owner`: kiểm tra quyền tool và quyền sở hữu draft qua `draft_ops_read._load_draft`.
- Chặn xóa template đang được gán, chặn gỡ `TEXT_TOOL`, chặn sửa/xóa client nội bộ hoặc client đang bật.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_draft_ops_templates.py`
- Passed: `2/2` (`test_L2_draft_ops_templates.py`) (`atom.py` 217` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi Worker 2B/2C hoàn tất.
