# ATOM: L4a_cli/cli_system_commands

Status: APPROVED
Layer: L4a_cli
Tx: none
CLI: nhctl map|schema|doctor|serve | Tool: none
Test File: tests/atoms/test_L4a_cli_system_commands.py
Verified At: 2026-11-25 09:26

## 1. Trách Nhiệm Nguyên Tử
Các handler lệnh hệ thống cho `nhctl`: `map` (quét `app/atoms/*`), `schema` (xuất JSON schema & `skill_tools_22`), `doctor` (kiểm tra DB, `protocol_bridge` với 8 exports `LOGGER_NAME`/`summarize_wire_shape`/`redact_error_summary` + `exports_count`, AEAD, `ui/dist`, daemon health), và `serve` (khởi chạy `uvicorn.run("app.main:app", ...)` bằng chuỗi).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `_cmd_map(ns, ctx) -> CliResult`
- `_describe_parser(parser) -> dict[str, Any]`
- `_cmd_schema(root_parser) -> CliResult`
- `_cmd_doctor(ns, ctx) -> CliResult`
- `_cmd_serve(ns, ctx) -> CliResult`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `serve` không import `L4b_http` hay `app.main` (`B4`), và kiểm tra `host.strip()` khác rỗng cùng `1 <= port <= 65535` (chặn `bool`/ngoài biên với `EXIT_VALIDATION = 2`) trước khi sửa `os.environ` hoặc gọi `uvicorn.run`.
- `doctor` bọc kiểm tra SQLite trong `try ... except sqlite3.Error` và dùng `httpx.Client(trust_env=False)`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_system_commands.py`
- Passed: `4/4` PASS (`2026-11-25 09:26`, `atom.py`: `225` lines)
