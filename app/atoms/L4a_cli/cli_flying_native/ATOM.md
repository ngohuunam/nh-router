# ATOM: L4a_cli/cli_flying_native

Status: APPROVED
Layer: L4a_cli
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4a_cli_flying_native.py
Verified At: 2026-12-03

## Contract
- `resolve_router_url(url: str | None = None) -> str`: explicit HTTP(S) base URL wins; otherwise reuse daemon discovery (environment host/port, daemon metadata, settings). Normalize wildcard bind hosts to loopback and bracket IPv6. Reject non-root paths/credentials/query/fragment with a fixed, non-sensitive error.
- `launch_native(url: str | None = None) -> subprocess.Popen`: launch `NH_FLYING_LOGS_EXE` or `ROOT_DIR/desktop/flying-logs/target/release/nh-flying-logs.exe`, argv `[exe, --config-stdin]`, cwd ROOT_DIR, no shell/console, stdout/stderr DEVNULL.
- Send exactly one UTF-8 JSON object `{url: string, admin_token: string}` plus newline to PIPE, then close stdin. Read NH_ADMIN_TOKEN only from environment in memory; omit it from child environment, argv, diagnostics and files. Native executable owns endpoint singleton for its full lifetime.
- `NativeLaunchError`: fixed useful messages for missing executable, invalid endpoint and launch/config pipe failure, never raw subprocess exceptions. Clean up owned child on pipe failure. No SQLite or server lifecycle calls.

## Verification
Passed: `12/12` native tests; actual RED ModuleNotFoundError before implementation, GREEN native/app/tray + architecture `39 passed, 1 deselected` (B10 dirty UI), 2026-12-03. Real Rust UI integration owned by root.
