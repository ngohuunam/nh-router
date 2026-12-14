# ATOM: L1_persistence/repo_client_continuity

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_client_continuity.py
Verified At: 2026-12-14 08:04 Asia/Saigon

## 1. Trách nhiệm
Lưu cấu hình continuity riêng trong vòng đời một hàng `clients`. Cấu hình và revision đi cùng client qua lần khởi động lại, đổi tên hoặc xoay token. Xóa client xóa cả cấu hình, kể cả qua draft.

## 2. Hợp đồng
- P10 `snapshot_stream_routes(snapshot)` chiếu danh mục RAM theo cùng thứ tự và giới hạn cũ như `stream_routes(conn)`, kể cả provider chưa có leg. Không đưa extra khác vào kết quả.
- `get_client_continuity(conn, client_id) -> dict` trả đúng `client_id`, `revision`, `override`.
- `list_client_continuity(conn) -> list[dict]` trả cùng kiểu cho tất cả client theo ID, kể cả client nội bộ và client đã tắt.
- `set_client_continuity(conn, client_id, override, *, expected_revision) -> dict` thay toàn bộ override với điều kiện revision còn khớp. `None` tương ứng SQL `NULL`, khôi phục kế thừa. Mọi lần ghi thành công đều cấp revision mới.
- `decode_client_continuity(client_id, revision, raw) -> dict` kiểm tra revision và JSON lưu trữ dùng chung cho truy vấn và snapshot RAM. Override tường minh cần `enabled` kiểu boolean, không được có khóa trùng.

## 3. Bất biến và lỗi
- P09 chấp nhận thêm `stream` theo schema L0 khi ghi và đọc. `stream_routes(conn)` chỉ trả ID provider, ID leg và thiết lập đệm cũ. Không đọc token, thay đổi `routing_state_meta` hoặc đưa cấu hình vào draft. L2 kiểm tra quan hệ thời gian và áp dụng cấu hình môi trường.
- `CatalogNotFoundError` khi client không tồn tại, `CatalogConflictError` khi revision cũ và `CatalogValidationError` khi giá trị sai. Lỗi không in dữ liệu gốc.
- Revision ngẫu nhiên ngay khi tạo và khi nâng cấp từ DB cũ. Không tái dùng revision khi xóa rồi tạo lại cùng ID.

## 4. Kiểm chứng
- Command: `C:\Python314\python.exe -m pytest -q tests/atoms/test_L1_repo_client_continuity.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `31/31` kiểm thử atom, gồm đối chiếu danh mục DB và snapshot trước khi đổi thời lượng đệm. B10 kiểm riêng theo kế hoạch P10.
- Đã kiểm tra với SQLite tạm, gồm nâng cấp DB cũ, ghi đồng thời, rollback, snapshot sau khi khởi động lại và xóa qua draft. Chưa triển khai hoặc kiểm tra trên DB live.
