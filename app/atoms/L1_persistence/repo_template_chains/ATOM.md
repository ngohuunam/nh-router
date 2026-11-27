# ATOM: L1_persistence/repo_template_chains

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_template_chains.py
Verified At: 2026-11-26 23:45

## 1. Trách Nhiệm Nguyên Tử
Chuẩn hóa, lưu trữ 2 lượt (tránh lỗi khóa ngoại `sub_template_id`), đồng bộ ngược bảng `template_legs` cho các mục `leg` trực tiếp, và nạp danh sách phần tử có thứ tự (`leg`, `hook`, `template`) từ `template_items` (fallback về `template_legs` nếu là dữ liệu cũ).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `ITEM_TYPES`, `HOOK_TYPES`, `UA_MODES`, `normalize_template_items`, `hydrate_template_items`, `replace_template_chains`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- `_norm_hook_headers` khử trùng tên header không phân biệt hoa-thường và loại bỏ auth/hop-by-hop headers; `hydrate_template_items` đặt `"type": "hook"` sau `**cfg` để ngăn giả mạo từ `config_json`.
- `replace_template_chains` xóa theo thứ tự an toàn FK (`template_legs` -> `template_items` -> `templates`), chèn toàn bộ `templates` ở lượt 1 rồi chèn `template_items` + `INSERT OR IGNORE INTO template_legs` ở lượt 2.
- Mọi `sqlite3.IntegrityError` được chuyển thành `RoutingConflictError`; sai cấu trúc mục ném `RoutingRepoError`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_template_chains.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `4/4` (`test_L1_repo_template_chains.py`)
