# ATOM: L4a_cli/cli_flying_app

Status: APPROVED
Layer: L4a_cli
Tx: none
CLI: nhctl flying-logs
Tool: none
Test File: tests/atoms/test_L4a_cli_flying_app.py
Verified At: 2026-12-21

## Contract
- `run_flying_logs() -> Path` opens `%APPDATA%/nh-logs/nh-logs.exe` through the shared OS path opener. It does not launch the removed Router-owned Rust window or pass configuration to NH Logs.
- `register_commands(subs, common)`: `nhctl flying-logs [--json]` opens NH Logs; a missing application or OS launch failure returns exit7 / FLYING_LOGS_START_FAILED with a sanitized message.
- Router no longer packages a separate flying-logs executable or exposes the `nh-router-flying-logs` GUI entrypoint.

## Verification
- 0.9.10 changes the CLI target to the same installed NH Logs executable used by System Tray.
- Passed: `4/4` (`test_L4a_cli_flying_app.py`)
