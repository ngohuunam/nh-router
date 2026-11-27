# ATOM: L4a_cli/cli_logs_sessions

Status: APPROVED
Layer: L4a_cli
Tx: owner
CLI: nhctl logs sessions|session-turns
Tool: none
Test File: tests/atoms/test_L4a_cli_logs_sessions.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Cung cấp lệnh CLI Agent-First `nhctl logs sessions --json` (tổng hợp phiên kèm bộ lọc thống nhất, sắp xếp, ngưỡng HAVING và `limit_usage`) và `nhctl logs session-turns <session_id> --json` (truy vấn các lượt prompt trong một phiên).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `register_session_commands(logs_subparsers, common) -> None`
  - `extract_session_opts(ns) -> dict[str, Any]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Kiểm tra `Permission.LOGS_READ` qua `require_permission`.
- Dùng `open_cli_ro_db()` + `read_transaction(conn)` (`Tx: owner` chỉ đọc).
- Tham số sai (`--page <= 0`, `--limit <= 0`, `--offset < 0`, `--sort-by` / `--sort-dir` / `--session-scope` / `--min-session-requests` / `--min-session-cost-vnd` không hợp lệ) ném `CliCommandError(EXIT_VALIDATION, ...)`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_logs_sessions.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `2/2` (`test_L4a_cli_logs_sessions.py`) PASS
