# ATOM: L4a_cli/cli_logs_ask

Status: APPROVED
Layer: L4a_cli
Tx: owner
CLI: nhctl logs|dashboard|ask | Tool: none
Test File: tests/atoms/test_L4a_cli_logs_ask.py
Verified At: 2026-11-25 09:26

## 1. Trách Nhiệm Nguyên Tử
Nhóm lệnh CLI tra cứu nhật ký request/turn, gắn/gỡ nhãn log, xuất báo cáo (`jsonl`/`csv`/`json`), đọc chỉ số Dashboard và hỏi trợ lý ngôn ngữ tự nhiên (`nhctl ask`):
- `logs requests|turns`: ủy quyền `repo_logs_metrics.query_request_logs` / `query_turn_logs` với đầy đủ bộ lọc (`--q`, `--outcome`, `--leg-id`/`--leg`, `--cache-status`, `--request-type`/`--type`, `--client`/`--client-id`, `--tag`) và phân trang (`--limit`, `--page`).
- `logs show <request_id>`: ủy quyền `get_request_detail` (trả exit `3` nếu không tồn tại).
- `logs tag <request_id> --tag <label> [--remove]`: kiểm tra tồn tại khi `target_type == "request"`, sau đó gọi `add_log_tag` hoặc `remove_log_tag` trong `transaction(conn)`.
- `logs export`: gọi `export_logs` với `--format` (`jsonl|csv|json`), `--view` (`requests|turns`), `--max-rows`, bộ lọc (không truyền `page`/`page_size`), và tùy chọn `--out <file>`.
- `dashboard metrics [--window 86400]`: gọi `query_dashboard_metrics`.
- `ask <prompt...>`: gọi `assistant_ask_nl.ask_natural_language(conn, prompt, ctx=ctx)` ngoài transaction; không bao giờ auto-commit hoặc gọi `notify_daemon_reload()`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `register_commands(subparsers, common_parser) -> None` (re-export qua `__init__.py` với `__all__ = ["register_commands"]`).
- Các subcommand:
  - `nhctl logs requests [--limit 50] [--page 1] [filters...]`
  - `nhctl logs turns [--limit 20] [--page 1] [filters...]`
  - `nhctl logs show <request_id>`
  - `nhctl logs tag <request_id> --tag <label> [--remove] [--target-type request|turn]`
  - `nhctl logs export [--format jsonl|csv|json] [--view requests|turns] [--max-rows 10000] [--out <file>] [filters...]`
  - `nhctl dashboard metrics [--window 86400]`
  - `nhctl ask <prompt...>`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: owner`: dùng `with closing(open_cli_db()) as conn:`, `read_transaction(conn)` cho `logs requests|turns|show|export` & `dashboard metrics`, `transaction(conn)` cho `logs tag`, và truyền `conn` ngoài transaction cho `ask_natural_language`; không gọi `.commit()`/`.rollback()` trực tiếp (`Rule B6`).
- RBAC (`principal_auth`):
  - `logs requests|turns|show` -> `Permission.LOGS_READ` (`proxy_client` -> exit `5`).
  - `logs tag` -> `Permission.LOGS_TAG` (`ui_admin` có CSRF; `external_agent`/`internal_assistant`/`proxy_client` -> exit `5`).
  - `logs export` -> `Permission.LOGS_EXPORT` (`internal_assistant`/`proxy_client` -> exit `5`).
  - `dashboard metrics` -> `Permission.DASHBOARD_READ` (`proxy_client` -> exit `5`).
  - `ask` -> `Permission.ASSISTANT_ASK` (`proxy_client` -> exit `5`).
- Validation & Not Found:
  - `--limit <= 0`, `--page <= 0`, `--max-rows <= 0`, `--window <= 0`, `--cache-status` ngoài `{"", "hit", "miss"}`, `--since < 0` / non-finite / ISO trước 1970, `--tag` rỗng, `ask` prompt rỗng -> exit `2`.
  - `logs show` hoặc `logs tag` (`target_type="request"`) với `request_id` không tồn tại -> exit `3`.
  - `logs export` không có `--json` và không có `--out` khi dữ liệu rỗng trả `text="\n"` để không rò metadata JSON ra stdout.

## 4. Kết Quả Kiểm Chứng (Cập nhật tại Bước 5)
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_logs_ask.py tests/atoms/test_arch_guard.py`
- Passed: `6/6` (`test_L4a_cli_logs_ask.py`) PASS (`atom.py`: `245` lines)
- Chưa verify: Tương tác với Daemon live `L4b_http` và live LLM/proxy traffic logs.
