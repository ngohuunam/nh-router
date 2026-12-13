# ATOM: L1_persistence/repo_client_continuity

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_client_continuity.py
Verified At: 2026-12-13 18:27

## 1. Trách nhiệm
Lưu cấu hình continuity riêng trong vòng đời một hàng `clients`. Cấu hình và revision đi cùng client qua lần khởi động lại, đổi tên hoặc xoay token. Xóa client xóa cả cấu hình, kể cả qua draft.

## 2. Hợp đồng
- `get_client_continuity(conn, client_id) -> dict` trả đúng `client_id`, `revision`, `override`.
- `list_client_continuity(conn) -> list[dict]` trả cùng kiểu cho tất cả client theo ID, kể cả client nội bộ và client đã tắt.
- `set_client_continuity(conn, client_id, override, *, expected_revision) -> dict` thay toàn bộ override với điều kiện revision còn khớp. `None` tương ứng SQL `NULL`, khôi phục kế thừa. Mọi lần ghi thành công đều cấp revision mới.
- `decode_client_continuity(client_id, revision, raw) -> dict` kiểm tra revision và JSON lưu trữ dùng chung cho truy vấn và snapshot RAM. Override tường minh cần `enabled` kiểu boolean, không được có khóa trùng.

## 3. Bất biến và lỗi
- Dùng transaction của caller. Không đọc token, thay đổi `routing_state_meta` hoặc đưa cấu hình vào draft. Chỉ chấp nhận các trường profile với giá trị scalar đúng kiểu. L2 kiểm tra quan hệ thời gian và áp dụng cấu hình môi trường.
- `CatalogNotFoundError` khi client không tồn tại, `CatalogConflictError` khi revision cũ và `CatalogValidationError` khi giá trị sai. Lỗi không in dữ liệu gốc.
- Revision ngẫu nhiên ngay khi tạo và khi nâng cấp từ DB cũ. Không tái dùng revision khi xóa rồi tạo lại cùng ID.

## 4. Kiểm chứng
- Command: `C:\Python314\python.exe -m pytest -q tests/atoms/test_L1_repo_client_continuity.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `23/23` kiểm thử atom và `9/9` guard kiến trúc. Loại B10 vì đợt phát hành có thay đổi UI.
- Đã kiểm tra với SQLite tạm, gồm nâng cấp DB cũ, ghi đồng thời, rollback, snapshot sau khi khởi động lại và xóa qua draft. Chưa triển khai hoặc kiểm tra trên DB live.
