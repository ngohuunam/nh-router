# ATOM: L4b_http/http_client_continuity

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_client_continuity.py
Verified At: 2026-12-14 08:04 Asia/Saigon

## 1. Trách nhiệm
Xuất `router: APIRouter` quản trị Session Continuity tại `/api/clients/{client_id}/session-continuity`. `L2_domain/client_continuity` dùng chung với CLI sở hữu validation, transaction ghi và nạp lại snapshot.

## 2. Hợp đồng
- P10 thêm `effective_streams` theo snapshot và `stream_preview` theo danh mục DB khi xem trước. POST preview và PUT nhận thêm hai dạng loại trừ nhau `migrate_stream: true` hoặc `restore: <rollback>`. Ghi chuyển đổi cần cả `revision` và `catalog_revision`. Ghi thật trả `rollback`, `persisted=true`. Không thay đổi khi chuyển đổi lại thì không audit hay phát SSE.
- `GET` trả `client_id`, `mode`, `configured_policy`, `revision`, `effective_policy`, `effective_enabled`, `policy_source`, `derived_deadlines`, `validation_warnings`, `runtime_synced` và `effective_revision`.
- `PUT` nhận JSON object `{mode, configured_policy?, revision}`. `DELETE ?revision=<rev>` chuyển về `inherit`. Cả hai trả trạng thái sau khi lưu.
- `POST /preview` nhận cùng object với `PUT`, cho phép bỏ `revision`. Chỉ xem trước kết quả giả định.

## 3. Bất biến và lỗi
- `require_control_ctx` xác thực UI admin và kiểm tra CSRF. Đọc bằng `run_ro`, trả `Cache-Control: no-store` và không đụng đến token client.
- Ghi thành công tạo audit không chứa nội dung policy và phát `snapshot_reloaded` nếu RAM đã đồng bộ. Lỗi reload sau commit trả `runtime_synced=false` cùng policy cũ đang chạy.
- JSON và policy sai trả `400`, quyền `403`, client không tồn tại `404`, revision cũ `409`.

## 4. Kiểm chứng
- Command: `C:\Python314\python.exe -m pytest -q tests/atoms/test_L4b_http_client_continuity.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `7/7` (P10), gồm từ chối quy tắc quản trị sai trước commit, kiểm tra revision, hoàn tác và không phát SSE khi chuyển đổi không đổi dữ liệu.
- Chưa kiểm chứng dịch vụ live.
