# ATOM: L2_domain/client_continuity

Status: APPROVED
Verified At: 2026-12-14 08:04 Asia/Saigon
Passed: 25/25 (P10, ngoại tuyến, chưa triển khai live)
Layer: L2_domain
Tx: owner
CLI: nhctl client continuity
Tool: none
Test File: tests/atoms/test_L2_client_continuity.py

## Contract

P10 dùng chung `effective_streams` theo cặp provider/leg cho CLI và REST, tính từ danh mục và hồ sơ cùng nguồn. Preview có `stream_preview`. Cảnh báo khi quy tắc quản trị thắng. Từ chối sửa trần quản trị qua client. Kiểm tra client và revision trong `rollback` trước khi khôi phục.

P09 nhận `configured_policy.stream` theo schema L0. Trường vắng giữ tương thích với dữ liệu cũ. Khi tắt hồ sơ mới, giữ dấu `direct` để vô hiệu hóa cờ provider. `inherit` xóa override. Xem trước hiển thị khác biệt từng tuyến. Chuyển đổi và khôi phục qua tham số riêng của hàm, dùng cùng phép kiểm revision trong transaction. Khi bỏ qua chuyển đổi, giữ revision và snapshot.

`get_continuity(conn, client_id, snapshot=None)` reports persisted revision, mode and sparse configured policy alongside the effective profile, source and derived time limits. `continuity_summaries(conn, snapshot=None)` reads all clients once. `preview_continuity(conn, client_id, body, snapshot=None)` evaluates a hypothetical replacement without writing. `save_continuity(db_path, client_id, body, store=None)` validates the same input and owns a serialized SQLite compare-and-set transaction, then refreshes the runtime snapshot when supplied.

`body` contains a mode (`inherit`, `enabled`, `disabled`), optional `configured_policy` object and a revision string required for writes. Disabled profiles accept only an explicit direct stream marker. Environment provider/leg caps always apply. No credentials, client workspace data, routing revision writes, network calls or changes to a running budget.

## Errors and verification

Invalid fields fail before writing. Unknown client and stale revision map to 404 / 409. Failed publication reports the committed revision and previous runtime separately, permitting a re-save with the new revision. Offline views project the DB and mark runtime synchronization unknown.
