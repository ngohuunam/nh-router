# ATOM: L2_domain/draft_ops_read

Status: APPROVED
Layer: L2_domain
Tx: owner
CLI: nhctl state|catalog|leg|draft create
Tool: get_route_state, list_catalog, get_leg_stats, create_draft
Test File: tests/atoms/test_L2_draft_ops_read.py
Verified At: 2026-11-25 19:50

## 1. Trách Nhiệm Nguyên Tử
Cung cấp 3 công cụ đọc (`get_route_state`, `list_catalog`, `get_leg_stats`), tạo bản nháp (`create_draft`), và các helper tải/lưu draft dùng chung cho `draft_ops_templates` và `draft_ops_legs`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `DraftOpsError`, `_UNSET`, `_parse_bool`, `_parse_int`, `_find_tpl`, `_next_tpl_id`, `_resolve_client`, `_load_draft`, `_save_op`, `_reidx`, `_load_leg_ov`, `get_route_state`, `list_catalog`, `get_leg_stats`, `create_draft`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: owner`: dùng `read_transaction` / `transaction`.
- `list_catalog` xóa sạch `secret_ciphertext` và `oauth_refresh_ciphertext` trước khi trả kết quả.
- `get_route_state` giữ trường `clients[].unused_capabilities` cho UI/CLI đọc cùng assignments.

## 4. Kết Quả Kiểm Chứng
- Command: `python.exe -m pytest -v tests/atoms/test_L2_draft_ops_read.py`
- Passed: `2/2` (`test_L2_draft_ops_read.py`) (`atom.py` `247` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi M2/M3/M4 hoàn tất.
