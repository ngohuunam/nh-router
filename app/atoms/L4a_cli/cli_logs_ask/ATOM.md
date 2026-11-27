# ATOM: L4a_cli/cli_logs_ask

Status: APPROVED
Layer: L4a_cli
Tx: owner
CLI: nhctl logs|dashboard|ask | Tool: none
Test File: tests/atoms/test_L4a_cli_logs_ask.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Nhóm lệnh CLI tra cứu nhật ký request/turn, facets (`nhctl logs facets`), request trong turn (`nhctl logs turn-requests`), gắn/gỡ nhãn log, xuất báo cáo (`requests|turns|diagnostics|system` ở định dạng `jsonl|csv|json`), đọc chỉ số Dashboard và hỏi trợ lý ngôn ngữ tự nhiên (`nhctl ask`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `register_commands(subparsers, common_parser) -> None` (`__all__ = ["register_commands"]`).
- Các subcommand:
  - `nhctl logs requests [--limit 50] [--page 1] [filters...] [--sort-by] [--sort-dir] [--no-summary]`
  - `nhctl logs turns [--limit 20] [--page 1] [filters...] [--turn-scope] [--min-turn-requests] [--min-turn-cost-vnd]`
  - `nhctl logs facets [--top-n 50] [filters...]`
  - `nhctl logs turn-requests <session_id> <turn_id> [--offset 0] [--limit 10] [filters...]`
  - `nhctl logs show <request_id>`
  - `nhctl logs tag <request_id> --tag <label> [--remove] [--target-type request|turn]`
  - `nhctl logs export [--format jsonl|csv|json] [--view requests|turns|diagnostics|system] [--max-rows 10000] [--out <file>] [filters...]`
  - `nhctl dashboard metrics [--window 86400]`
  - `nhctl ask <prompt...>`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 250` dòng (`Rule B1`), `Tx: owner` (`Rule B6`), dùng `open_cli_ro_db()` + `read_transaction` cho các lệnh chỉ đọc.
- RBAC: `LOGS_READ` cho `requests|turns|facets|turn-requests|show`, `LOGS_TAG` cho `tag`, `LOGS_EXPORT` cho `export`, `DASHBOARD_READ` cho `dashboard metrics`, `ASSISTANT_ASK` cho `ask`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_logs_ask.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `7/7` (`test_L4a_cli_logs_ask.py`) PASS
