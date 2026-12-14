# ATOM: L4a_cli/cli_client_continuity

Status: APPROVED
Layer: L4a_cli
Tx: owner
CLI: nhctl client continuity
Tool: none
Test File: tests/atoms/test_L4a_cli_client_continuity.py
Verified At: 2026-12-14 08:04 Asia/Saigon

## 1. Trách nhiệm
Đăng ký nhóm `continuity` dưới `nhctl client`. Chuyển tham số sang hợp đồng chung `L2_domain/client_continuity`, dùng JSON envelope và mã thoát của `cli_runtime`.

## 2. Hợp đồng
- P10 trả `effective_streams` cho từng tuyến theo môi trường CLI, trả `null` nếu ghi xong nhưng reload lỗi. Dùng kiểm tra rollback chung của L2.
- `register_continuity(subparsers, common: argparse.ArgumentParser) -> None`.
- `get <client_id>` đọc cấu hình lưu, policy dự kiến từ DB và môi trường CLI, nguồn, deadline, cảnh báo và `revision` dạng chuỗi.
- `validate <client_id> --mode inherit|enabled|disabled [--policy-json '{}'] [--revision <rev>]` trả bản xem trước. `set` cùng cú pháp nhưng bắt buộc `--revision`.
- `enable|disable|reset <client_id> --revision <rev>` lần lượt bật (giữ cấu hình khi đã bật), tắt (xóa cấu hình riêng) và trở về kế thừa.
- `--policy-json` là object chỉ có các trường người dùng cấu hình, không gồm `enabled`. `--json` hỗ trợ trước/sau subcommand.
- P09 cho phép `stream` trong `--policy-json`. `validate|set` chọn một trong `--mode`, `--migrate-stream` hoặc `--restore-json` (object `rollback` từ lần ghi). Chuyển đổi tự động khi ghi cần thêm `--catalog-revision` của bản xem trước. Nếu giữ cấu hình cũ hoặc đã chuyển thì không đổi revision hay gửi reload. Khi khôi phục, đối chiếu cả client và revision của lần ghi.

## 3. Bất biến và lỗi
- `get` và `validate` yêu cầu `CLIENTS_READ_MASKED` và chỉ đọc. Cả hai không gửi reload. Bốn lệnh ghi yêu cầu `CLIENT_MUTATE`.
- Lệnh ghi khởi tạo và nâng cấp schema bằng `init_database()` trước khi L2 ghi và đối chiếu revision. Với DB cũ, `get` và `validate` trả exit `4`, `MIGRATION_REQUIRED`, hướng dẫn chạy `nhctl client list --json` rồi đọc lại.
- Khi đã commit, CLI gọi `notify_daemon_reload()` một lần. `persisted=true` xác nhận lưu. `daemon_synced=true` xác nhận daemon đã nạp lại. `runtime_synced` và `effective_revision` vẫn là `null` vì CLI không biết revision trong RAM. `policy_view=local_projection` cho `get` và ghi có reload thành công, `preview` cho `validate`. Nếu reload lỗi, `runtime_synced=false`, `policy_view=unknown` và các trường mô tả policy đang chạy là `null`.
- Exit `2` khi tham số/policy sai, `3` khi thiếu client, `4` khi revision cũ, `5` khi không đủ quyền. Không in token, không sửa routing.

## 4. Kiểm chứng
- Command: `C:\Python314\python.exe -m pytest -q tests/atoms/test_L4a_cli_client_continuity.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `9/9` ca CLI. Kiểm tra chuyển đổi và hoàn tác qua ASGI trong `tests/integration/test_unified_recovery_cli.py` và đối chiếu REST trong `tests/integration/test_unified_recovery_rest.py`.
- Chưa kiểm chứng daemon live.
