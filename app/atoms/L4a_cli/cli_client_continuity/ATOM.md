# ATOM: L4a_cli/cli_client_continuity

Status: APPROVED
Layer: L4a_cli
Tx: owner
CLI: nhctl client continuity
Tool: none
Test File: tests/atoms/test_L4a_cli_client_continuity.py
Verified At: 2026-12-13 18:30

## 1. Trách nhiệm
Đăng ký nhóm `continuity` dưới `nhctl client`. Chuyển tham số sang hợp đồng chung `L2_domain/client_continuity`, dùng JSON envelope và mã thoát của `cli_runtime`.

## 2. Hợp đồng
- `register_continuity(subparsers, common: argparse.ArgumentParser) -> None`.
- `get <client_id>` đọc cấu hình lưu, policy dự kiến từ DB và môi trường CLI, nguồn, deadline, cảnh báo và `revision` dạng chuỗi.
- `validate <client_id> --mode inherit|enabled|disabled [--policy-json '{}'] [--revision <rev>]` trả bản xem trước. `set` cùng cú pháp nhưng bắt buộc `--revision`.
- `enable|disable|reset <client_id> --revision <rev>` lần lượt bật (giữ cấu hình khi đã bật), tắt (xóa cấu hình riêng) và trở về kế thừa.
- `--policy-json` là object chỉ có các trường người dùng cấu hình, không gồm `enabled`. `--json` hỗ trợ trước/sau subcommand.

## 3. Bất biến và lỗi
- `get` và `validate` yêu cầu `CLIENTS_READ_MASKED` và chỉ đọc. Cả hai không gửi reload. Bốn lệnh ghi yêu cầu `CLIENT_MUTATE`.
- Lệnh ghi khởi tạo và nâng cấp schema bằng `init_database()` trước khi L2 ghi và đối chiếu revision. Với DB cũ, `get` và `validate` trả exit `4`, `MIGRATION_REQUIRED`, hướng dẫn chạy `nhctl client list --json` rồi đọc lại.
- Khi đã commit, CLI gọi `notify_daemon_reload()` một lần. `persisted=true` xác nhận lưu. `daemon_synced=true` xác nhận daemon đã nạp lại. `runtime_synced` và `effective_revision` vẫn là `null` vì CLI không biết revision trong RAM. `policy_view=local_projection` cho `get` và ghi có reload thành công, `preview` cho `validate`. Nếu reload lỗi, `runtime_synced=false`, `policy_view=unknown` và các trường mô tả policy đang chạy là `null`.
- Exit `2` khi tham số/policy sai, `3` khi thiếu client, `4` khi revision cũ, `5` khi không đủ quyền. Không in token, không sửa routing.

## 4. Kiểm chứng
- Command: `C:\Python314\python.exe -m pytest -q tests/atoms/test_L4a_cli_client_continuity.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `6/6` (`atom.py` 92 dòng). RED lần đầu 5 lỗi thiếu lệnh. RED kiểm toán 4 lỗi phần hiển thị đồng bộ và schema cũ. GREEN trong bộ CLI + HTTP + B1–B9 đạt 29 PASS, 1 deselected vì phiên này có thay đổi UI.
- Chưa kiểm chứng daemon live.
