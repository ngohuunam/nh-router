# ATOM: L1_persistence/schema_chain_ddl

Status: APPROVED
Layer: L1_persistence
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L1_schema_chain_ddl.py
Verified At: 2026-11-25 18:20

## 1. Trách Nhiệm Nguyên Tử
Lưu trữ DDL cho bảng `template_items` (hỗ trợ leg, hook, và sub-template lồng nhau), 2 index trên `template_items`, 3 khai báo di trú cột `turn_limit_scope` (`providers`, `legs`, `leg_credentials`), và đặc tả tái tạo bảng `leg_credentials` để mở rộng `CHECK (status IN (..., 'disabled'))` cho `v0.4.8`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `CHAIN_TABLES: tuple[str, ...]` (`1` bảng: `template_items`)
  - `CHAIN_INDEXES: tuple[str, ...]` (`2` indexes: `idx_tpl_items_leg`, `idx_tpl_items_sub`)
  - `CHAIN_DDL_STATEMENTS: tuple[str, ...]` (`3` câu lệnh DDL)
  - `TURN_LIMIT_SCOPE_MIGRATIONS: tuple[tuple[str, str, str], ...]` (`3` mục di trú)
  - `LEG_CREDENTIALS_TARGET_COLS: tuple[str, ...]` (`21` cột chuẩn của `leg_credentials`)
  - `LEG_CREDENTIALS_REBUILD_SQL: str` (`CREATE TABLE leg_credentials__new ...`)

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: none`: chỉ chứa hằng số DDL và đặc tả di trú thuần túy; không import `schema_statements` để giữ DAG 1 chiều (`schema_statements -> schema_chain_ddl`).
- `template_items.item_type` chỉ nhận `('leg', 'hook', 'template')`; `leg_id` và `sub_template_id` đều dùng `ON DELETE RESTRICT`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_schema_chain_ddl.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `2/2` (`test_L1_schema_chain_ddl.py`)
