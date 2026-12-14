# ATOM: L1_persistence/repo_template_chains

Status: APPROVED

Time-lock extension: normalize `time_lock` hooks using L0 policy, preserve canonical mode/windows through config_json persistence and hydration, discard incompatible UA/header fields.
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_template_chains.py
Verified At: 2026-12-14 00:22 +07:00
Passed: 6/6

## 1. Trách Nhiệm Nguyên Tử
Chuẩn hóa, lưu trữ 2 lượt (tránh lỗi khóa ngoại `sub_template_id`), đồng bộ ngược bảng `template_legs` cho các mục `leg` trực tiếp, và nạp danh sách phần tử có thứ tự (`leg`, `hook`, `template`) từ `template_items` (fallback về `template_legs` nếu là dữ liệu cũ).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `ITEM_TYPES`, `HOOK_TYPES`, `UA_MODES`, `normalize_template_items`, `hydrate_template_items`, `replace_template_chains`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `cache_hit_guard` chỉ giữ `type`, `hook_type`, `id` và `label` tùy chọn. Lưu vào `template_items.config_json` như các hook hiện có. Loại bỏ UA, header, lịch và mọi tham số riêng trước khi lưu.
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- `_norm_hook_headers` khử trùng tên header không phân biệt hoa-thường và loại bỏ auth/hop-by-hop headers; `hydrate_template_items` đặt `"type": "hook"` sau `**cfg` để ngăn giả mạo từ `config_json`.
- `replace_template_chains` xóa theo thứ tự an toàn FK (`template_legs` -> `template_items` -> `templates`), chèn toàn bộ `templates` ở lượt 1 rồi chèn `template_items` + `INSERT OR IGNORE INTO template_legs` ở lượt 2.
- Mọi `sqlite3.IntegrityError` được chuyển thành `RoutingConflictError`; sai cấu trúc mục ném `RoutingRepoError`.

## 4. Kết Quả Kiểm Chứng
- `cache_hit_guard` từng bị từ chối với `Invalid hook_type`. Sau sửa, 6/6 ca đạt, gồm chuẩn hóa, từ chối nhãn sai kiểu và ghi/đọc SQLite tạm. Chưa thử trên DB đang phục vụ.

### Lịch sử `time_lock`
- RED: new persistence regression failed with `Invalid hook_type: 'time_lock'` before implementation.
- GREEN: focused five-file configuration suite `59 passed` in `34.97s`, including `5/5` repo cases; `atom.py` 227 lines.
- Covers normalized config JSON round-trip, defaults, stale UA/header cleanup and invalid empty windows. Final architecture integration is owned by the lead; no live DB verification.
