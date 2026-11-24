# ATOM: L4a_cli/cli_logs_diagnostics

Status: APPROVED
Layer: L4a_cli
Tx: none
CLI: nhctl logs trace|diagnostics|system | Tool: none
Test File: tests/atoms/test_L4a_cli_logs_diagnostics.py
Verified At: 2026-11-24 11:46

## 1. Trách Nhiệm Nguyên Tử
Cung cấp bộ lệnh CLI chỉ đọc chuẩn Agent-First (`nhctl logs trace <id>`, `nhctl logs diagnostics`, `nhctl logs system`) bằng kết nối `open_cli_ro_db()` để tra cứu toàn chuỗi `request + attempts + diagnostic_events` và `system_events` mà không khóa WAL của server.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `register_diag_commands(logs_sub, common)`
- Subcommands: `nhctl logs trace <target_id>`, `nhctl logs diagnostics`, `nhctl logs system`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Yêu cầu quyền `Permission.LOGS_READ` (`proxy_client` -> exit `5`).
- `logs trace` trả `EXIT_NOT_FOUND` (`3`) khi không tìm thấy `request_id`/`trace_id`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_logs_diagnostics.py tests/atoms/test_arch_guard.py`
- Passed: `2/2` (`test_L4a_cli_logs_diagnostics.py`) PASS (`atom.py`: `124` lines)
