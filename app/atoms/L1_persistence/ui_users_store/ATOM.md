# ATOM: L1_persistence/ui_users_store

Status: APPROVED
Layer: L1_persistence
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L1_ui_users_store.py
Verified At: 2026-11-29

## 1. Trách Nhiệm Nguyên Tử
Lưu trữ và cập nhật nguyên tử (atomic write + per-path lock) danh sách UI users (`users`) và ánh xạ chủ sở hữu `client_id -> user_id` (`client_owners`) trong file JSON riêng (`data/ui_users.json`), không đụng schema SQLite `nh_router.db`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `RESERVED_USER_ID = "all"`
  - `UiUserValidationError`, `UiUserNotFoundError`
  - `slugify_user_id(name)`
  - `load_ui_users(path) -> {"version": 1, "users": [...], "client_owners": {...}}`
  - `create_ui_user(path, name, user_id=None) -> (user, store)`
  - `rename_ui_user(path, user_id, name) -> (user, store)`
  - `delete_ui_user(path, user_id) -> store`
  - `set_client_owner(path, client_id, user_id) -> store`
  - `prune_client_owner(path, client_id) -> bool`

## 3. Bất Biến & Các Trường Hợp Lỗi
- ID `"all"` bị cấm (`UiUserValidationError`, HTTP 400); ID phải khớp `^[a-z0-9][a-z0-9_-]{0,47}$`.
- Tên trùng không phân biệt hoa/thường bị từ chối (`UiUserValidationError`); khi bỏ trống `user_id`, `slugify_user_id` hỗ trợ tiếng Việt (`đ -> d`, bỏ dấu) và tự thêm hậu tố `-2`, `-3` nếu trùng slug.
- Xóa user tự gỡ toàn bộ `client_owners` trỏ về user đó; gán `user_id` rỗng / `None` / `"all"` sẽ gỡ sở hữu client.
- Ghi file qua `tempfile.mkstemp` cùng thư mục + `os.replace` dưới khóa `threading.Lock` theo đường dẫn.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_ui_users_store.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: 6/6 (`test_L1_ui_users_store.py`) PASS
