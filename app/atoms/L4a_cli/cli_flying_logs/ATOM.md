# ATOM: L4a_cli/cli_flying_logs

Status: APPROVED
Layer: L4a_cli
Tx: owner
CLI: nhctl flying-logs
Tool: none
Test File: tests/atoms/test_L4a_cli_flying_logs.py
Verified At: 2026-12-03 09:53 Asia/Saigon

## 1. Atomic responsibility
Read recent request, prompt-turn, or session metadata for the floating desktop log window.

## 2. Contract
- `read_recent_logs(db_path: str | Path, tab: str = 'req', limit: int = 15) -> list[dict[str, str]]`.
- Tabs: `req`, `prompt`, `session`; integer limit in `1..15`, otherwise `ValueError` before opening DB.
- Exact row keys: `time` (local HH:MM:SS), `summary`, `detail`, `status` (`ok`, `error`, `warning`).
- Newest request timestamp / latest turn or session activity first. Empty database returns `[]`.

## 3. Invariants and errors
- Existing repository queries, `include_summary=False`, read-only consistent transaction, 1s lock timeout.
- No creation, initialization, migration or writes. Missing/unavailable/schema-invalid DB raises `OSError` with a safe recoverable message.
- Allowlisted metadata only: IDs, model/client, status, token/cache counters. Never display prompt, body, raw errors or tags.
- Redact recognizable secrets, strip Unicode control/format characters, collapse whitespace and bound displayed text.
- One metadata query over at most 15 selected aggregates recovers latest activity and counts errors excluding client cancellations. Mixed real failures still render error.
- SQLite progress handler checks a monotonic 2s query deadline every 1000 VM steps; interrupts become recoverable OSError. This is a cooperative query budget, separate from the 1s lock timeout.

## 4. Verification
- Passed: `26/26` focused tests; `9/9` architecture checks, B10 deselected for root-owned version/UI build.
- Command: `C:\Python314\python.exe -m pytest -q tests/atoms/test_L4a_cli_flying_logs.py tests/atoms/test_arch_guard.py -k 'not test_b10_ui_untouched'` -> `35 passed, 1 deselected`, exit 0.
- RED: initial missing interface ImportError; deadline regression DID NOT RAISE; real final_error/499 cancellation failed prompt/session status before correction.
- Source: 107 lines, maximum 126 columns. Scoped whitespace check exit 0.
- Live desktop and live database deliberately not exercised; root owns CLI/tray integration and shared version/docs.
