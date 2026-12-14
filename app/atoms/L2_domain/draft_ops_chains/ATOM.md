# ATOM: L2_domain/draft_ops_chains

Status: APPROVED

Time-lock extension: hook add/update accepts `mode`, `time_windows`, `time_windows_json`; omitted fields preserve current values. Type switching removes incompatible fields via draft_hook_config. Commit/undo preserve windows.
Layer: L2_domain
Tx: owner
CLI: nhctl draft hook|subchain
Tool: add_leg, remove_leg, move_leg, set_attribute
Test File: tests/atoms/test_L2_draft_ops_chains.py
Verified At: 2026-12-14 00:22 +07:00
Passed: 6/6

## 1. Trách Nhiệm Nguyên Tử
Quản lý các thao tác bản nháp trên chuỗi có thứ tự `items` của template (`hook` node và `template` sub-chain) cùng đồng bộ hai chiều với `leg_ids` và `new_leg_ids`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `ensure_tpl_items`, `sync_tpl_items`, `mutate_leg_in_items`, `set_template_items`, `add_hook`, `update_hook`, `remove_hook`, `move_hook`, `add_subchain`, `remove_subchain`, `move_subchain`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `set_template_items`, `add_hook` và `update_hook` nhận `cache_hit_guard` không tham số. Validate, commit, mở lại và undo giữ đúng vị trí hook và danh sách `leg_ids`.
- Kiểm tra quyền `DRAFT_WRITE` thông qua các tên tool chuẩn `B7` (`add_leg`/`remove_leg`/`move_leg`/`set_attribute`).
- `add_subchain` chặn tham chiếu tới sub-template không tồn tại và chặn vòng lặp sub-chain ngay tại thao tác.
- `sync_tpl_items` luôn đồng bộ `leg_ids` và `new_leg_ids` theo các mục `type="leg"` trong `items`.

## 4. Kết Quả Kiểm Chứng
- `cache_hit_guard` từng bị từ chối với `Invalid hook_type`. Sau sửa, 6/6 ca đạt, gồm kiểm tra JSON, validate, commit, xóa và undo với SQLite tạm. Chưa thử trên DB đang phục vụ.

### Lịch sử `time_lock`
- RED: new lifecycle regression failed with `add_hook() got an unexpected keyword argument 'time_windows'` before implementation.
- GREEN: focused five-file configuration suite `59 passed` in `34.97s`, including `5/5` chain CRUD cases; `atom.py` 238 lines.
- Covers partial mode/windows updates, commit/undo persistence and both directions of type-switch cleanup. Final architecture integration is owned by the lead; no live verification.
