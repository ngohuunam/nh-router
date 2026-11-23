# ATOM: L4a_cli/cli_runtime_core

Status: APPROVED
Layer: L4a_cli
Tx: owner
CLI: none | Tool: none
Test File: tests/atoms/test_L4a_cli_runtime_core.py
Verified At: 2026-11-23 09:15

## 1. Trách Nhiệm Nguyên Tử
Thành phần lõi của CLI runtime: định nghĩa hằng số Semantic Exit Codes (`0,2,3,4,5,6,7`), `CliCommandError`, `CliResult`, `_NhArgumentParser`, chuẩn hóa JSON envelope (`make_envelope`), `is_json_mode`, `get_cli_context`, `map_exception_to_exit`, `open_cli_db` (`Tx: owner`), `_discover_daemon_port`, và Dual-Mode `notify_daemon_reload`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Hằng số exit code: `EXIT_OK=0`, `EXIT_VALIDATION=2`, `EXIT_NOT_FOUND=3`, `EXIT_CONFLICT=4`, `EXIT_AUTH=5`, `EXIT_NETWORK=6`, `EXIT_INTERNAL=7`.
- `CLI_ADMIN_CONTEXT: InvocationContext`, `get_cli_context() -> InvocationContext`.
- `CliCommandError`, `CliResult`, `_HelpExit`, `_NhArgumentParser`, `make_envelope`, `is_json_mode`, `map_exception_to_exit`, `open_cli_db`, `_discover_daemon_port`, `notify_daemon_reload`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `map_exception_to_exit` lọc toàn bộ thông điệp qua `redact_secrets()`.
- `open_cli_db()` hỗ trợ `:memory:` (apply/migrate/seed trong `transaction(conn)`) và DB file qua `init_database`.
- `notify_daemon_reload` dùng `httpx.Client(trust_env=False)` tới `127.0.0.1` với fallback `daemon.json`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_runtime_core.py`
- Passed: `2/2` PASS (`atom.py`: `216` lines)
