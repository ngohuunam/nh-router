# ATOM: L4a_cli/cli_runtime

Status: APPROVED
Layer: L4a_cli
Tx: none
CLI: nhctl map|schema|doctor|serve | Tool: none
Test File: tests/atoms/test_L4a_cli_runtime.py
Verified At: 2026-11-23 09:15

## 1. Trách Nhiệm Nguyên Tử
Runtime cốt lõi của CLI Agent-First (`nhctl` / `python -m app.cli`):
- Chuẩn hóa JSON envelope (`{ok, command, data, error, next_suggested_commands}`), chế độ `--json` (ở bất kỳ vị trí arg nào) và `NH_OUTPUT=json`.
- Ánh xạ Semantic Exit Codes (`0, 2, 3, 4, 5, 6, 7`) và lọc bí mật qua `L0_foundation/crypto_aead.redact_secrets`.
- Khởi tạo `InvocationContext` từ `NH_CLI_DEFAULT_PRINCIPAL` (mặc định `ui_admin` với `csrf_verified=True`).
- Cung cấp `open_cli_db()` (hỗ trợ cả DB file và `:memory:` qua `L1_persistence/schema_ddl` & `sqlite_tx`) và `notify_daemon_reload()` (Dual-Mode `POST /api/internal/reload-snapshot` kèm `X-Daemon-Token`, timeout `1.5s`, offline không lỗi).
- Đăng ký các lệnh hệ thống (`map`, `schema`, `doctor`, `serve` via `"app.main:app"`) và nạp lười các module con `L4a_cli` (`cli_catalog`, `cli_clients`, `cli_routing_draft`, `cli_logs_ask`) không gây vòng lặp import và không import `L4b_http`/`app.main`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Hằng số exit code: `EXIT_OK=0`, `EXIT_VALIDATION=2`, `EXIT_NOT_FOUND=3`, `EXIT_CONFLICT=4`, `EXIT_AUTH=5`, `EXIT_NETWORK=6`, `EXIT_INTERNAL=7`.
- `CLI_ADMIN_CONTEXT: InvocationContext` và `get_cli_context() -> InvocationContext`.
- `CliCommandError(exit_code: int, code: str, message: str, *, details: Any = None)`
- `CliResult(data: Any, next_suggested_commands: Sequence[str] = (), text: str = "", command: str | None = None)`
- `make_envelope(ok: bool, command: str, data: Any = None, error: dict[str, Any] | None = None, next_suggested_commands: Sequence[str] = ()) -> dict[str, Any]`
- `is_json_mode(target: Sequence[str] | argparse.Namespace | None = None) -> bool`
- `map_exception_to_exit(exc: BaseException) -> tuple[int, str, str]`
- `open_cli_db(db_path: DbPath | None = None) -> sqlite3.Connection`
- `notify_daemon_reload(port: int | None = None, daemon_token: str | None = None, *, timeout_s: float = 1.5) -> dict[str, Any]`
- `register_cli_extension(fn: Callable[[Any, Any], None]) -> None`
- `build_parser() -> argparse.ArgumentParser`
- `run_cli(argv: Sequence[str] | None = None, *, emit: bool = True) -> tuple[int, dict[str, Any]]`
- `main(argv: Sequence[str] | None = None) -> int`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `map_exception_to_exit` kiểm tra `SsrfBlockedError` (và `exc.__cause__` là `SsrfBlockedError`) -> `6`, `CryptoError` -> `7` TRƯỚC `ValueError` -> `2`; `FileNotFoundError` -> `3` TRƯỚC `OSError`/`httpx.HTTPError`/`TimeoutError`/`ConnectionError` -> `6`; `SqliteTxError`/`sqlite3.Error` -> `7`; exception có `.cli_exit_code` -> giữ nguyên mã; mọi thông điệp lỗi đi qua `redact_secrets()`.
- `_NhArgumentParser` chuyển mọi lỗi cú pháp `argparse` thành `CliCommandError(2, "INVALID_ARGS", ...)` để `--json` luôn trả JSON envelope hợp lệ với exit `2`; đồng thời override `print_help()` ném `_HelpExit(self.format_help())` nên `--help --json` / `NH_OUTPUT=json --help` chỉ xuất JSON hợp lệ (`data.help`).
- `doctor` bọc kiểm tra SQLite trong `try ... except sqlite3.Error` (file DB 0-byte/chưa khởi tạo trả `exists: True, initialized: False, error: ...` với exit `0`) và dùng `httpx.Client(..., trust_env=False)` cho mọi kết nối control tới `127.0.0.1` (`notify_daemon_reload` & `doctor`).
- `NH_CLI_DEFAULT_PRINCIPAL` không thuộc `VALID_PRINCIPALS` -> exit `5` (`INVALID_PRINCIPAL`).
- `serve` chỉ gọi `uvicorn.run("app.main:app", host=..., port=...)` bằng chuỗi, tuyệt đối không import `L4b_http` hoặc `app.main` (`B4`).
- `Tx: none`: không gọi `.commit()`/`.rollback()` trực tiếp trong `cli_runtime` (`B6`).

## 4. Kết Quả Kiểm Chứng (Cập nhật tại Bước 5)
- Command: `python -m pytest -v tests/atoms/test_L4a_cli_runtime.py tests/atoms/test_arch_guard.py`
- Passed: `14/14` (`test_L4a_cli_runtime.py`) PASS (`atom.py`: `137` lines)
- Chưa verify: M3.2 submodules (`cli_routing_draft`, `cli_logs_ask`) và live daemon `L4b_http` chưa tồn tại ở M3.1 (kiểm bằng `httpx.MockTransport`).
