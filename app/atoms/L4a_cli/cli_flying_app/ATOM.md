# ATOM: L4a_cli/cli_flying_app

Status: APPROVED
Layer: L4a_cli
Tx: none
CLI: nhctl flying-logs
Tool: none
Test File: tests/atoms/test_L4a_cli_flying_app.py
Verified At: 2026-12-03

## Contract
- `FlyingLogProcess(url: str | Callable[[], str])`: `show() -> bool` resolves and normalizes the current endpoint before deduplication. A live owned child is reused only for the same endpoint; endpoint changes close/reset the old owned child before launching the replacement. Dead children relaunch, failed launches leave empty ownership for retry. `close() -> None` only terminates owned child, waits 2 seconds then kills if needed, tolerates OS process-exit races.
- `run_flying_logs(url: str | None = None) -> int` launches Rust using cli_flying_native and waits for exit. Native owns endpoint mutex until exit; no Python mutex on the primary path.
- `register_commands(subs, common)`: `nhctl flying-logs [--url URL] [--json]`; daemon discovery/settings default. Exit 4 / FLYING_LOGS_ALREADY_OPEN for native exit1; exit7 / FLYING_LOGS_START_FAILED for sanitized launch failure or other nonzero exit.
- Explicit `--db` returns exit2 / FLYING_LOGS_DB_DEPRECATED; never coerces DB path to endpoint or opens SQLite.
- `app.cli.flying_logs.main` mirrors URL/deprecated-DB behavior; missing executable errors go to stderr, or native Win32 MessageBoxW for pythonw without stderr.

## Baseline preservation
- `run_legacy_flying_logs(db_path: Path | None = None) -> int` retains the 0.7.0 Tk runner for benchmark and baseline verification. It uses SHA256 canonical DB identity, read-only fetcher, and always releases the legacy guard.
- Legacy cli_flying_logs/platform/window atoms remain unchanged. Primary CLI/tray never invoke this runner.
- No server start/stop, DB write, secret decryption, secret argv or configuration file writes.

## Verification
- Actual RED: new native module absent (ModuleNotFoundError); endpoint callable rejected by old DB Path launcher (TypeError).
- Passed: `13/13` app tests, 2026-12-03; app/tray combined `21/21`. FL-AUD-04 regression RED: `3 failed, 18 deselected`, exit 1, covering endpoint replacement, replacement launch failure/retry and the real tray controller with mocked persistence/spawn. GREEN covers same endpoint deduplication, dead child relaunch, live endpoint replacement, failed launch recovery and quit cleanup. Architecture verification is recorded by root after concurrent scopes finish.
- Real Rust GUI integration and benchmark owned by root; no claim of interactive pystray validation.
