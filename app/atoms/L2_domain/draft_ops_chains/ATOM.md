# ATOM: L2_domain/draft_ops_chains

Status: APPROVED
Layer: L2_domain
Tx: owner
CLI: nhctl draft hook|subchain
Tool: add_leg, remove_leg, move_leg, set_attribute
Test File: tests/atoms/test_L2_draft_ops_chains.py
Verified At: 2026-11-26 23:45

## 1. Trách Nhiệm Nguyên Tử
Quản lý các thao tác bản nháp trên chuỗi có thứ tự `items` của template (`hook` node và `template` sub-chain) cùng đồng bộ hai chiều với `leg_ids` và `new_leg_ids`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `ensure_tpl_items`, `sync_tpl_items`, `mutate_leg_in_items`, `set_template_items`, `add_hook`, `update_hook`, `remove_hook`, `move_hook`, `add_subchain`, `remove_subchain`, `move_subchain`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Kiểm tra quyền `DRAFT_WRITE` thông qua các tên tool chuẩn `B7` (`add_leg`/`remove_leg`/`move_leg`/`set_attribute`).
- `add_subchain` chặn tham chiếu tới sub-template không tồn tại và chặn vòng lặp sub-chain ngay tại thao tác.
- `sync_tpl_items` luôn đồng bộ `leg_ids` và `new_leg_ids` theo các mục `type="leg"` trong `items`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_draft_ops_chains.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `4/4` (`test_L2_draft_ops_chains.py`) (`atom.py` `250` lines)
