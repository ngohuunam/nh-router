# ATOM: L4a_cli/cli_logs_diagnostics

Status: APPROVED
Layer: L4a_cli
Tx: none
CLI: nhctl logs trace|diagnostics|system | Tool: none
Test File: tests/atoms/test_L4a_cli_logs_diagnostics.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Cung cấp bộ lệnh CLI chỉ đọc chuẩn Agent-First (`nhctl logs trace <id>`, `nhctl logs diagnostics`, `nhctl logs system`) bằng kết nối `open_cli_ro_db()` với đầy đủ bộ lọc tương đương HTTP API `v0.5.0`, bao gồm `--limit`/`--compact`/`--full` trên `trace` và `--event-code` (alias `--code`), `--severity`, `--source`, `--leg-id`, `--provider-id`, `--client-id`, `--session-id`, `--turn-id`, `--q`, `--since`/`--until` trên `diagnostics`/`system`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `register_diag_commands(logs_sub, common)`
- Subcommands: `nhctl logs trace <target_id> [--min-severity] [--limit 200] [--compact|--full]`, `nhctl logs diagnostics [filters...]`, `nhctl logs system [filters...]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Yêu cầu quyền `Permission.LOGS_READ` (`proxy_client` -> exit `5`).
- `logs trace` trả `EXIT_NOT_FOUND` (`3`) khi không tìm thấy `request_id`/`trace_id`; `--compact` lược bỏ `wire_shape`/`context` nặng trừ khi có `--full`.
- `--since`/`--until` hỗ trợ epoch, ISO-8601 và relative durations (`15m`, `1h`, `24h`, `7d`); giá trị sai trả `EXIT_VALIDATION` (`2`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_logs_diagnostics.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `4/4` (`test_L4a_cli_logs_diagnostics.py`) PASS
