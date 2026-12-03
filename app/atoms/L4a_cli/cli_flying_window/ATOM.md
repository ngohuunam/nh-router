# ATOM: L4a_cli/cli_flying_window

Status: APPROVED
Layer: L4a_cli
Tx: none
CLI: nhctl flying-logs
Tool: none
Test File: tests/atoms/test_L4a_cli_flying_window.py
Verified At: 2026-12-03 09:54 +07:00

## Responsibility and contract
`run_flying_window(fetcher, *, version: str) -> int` opens a native Tkinter log window, returns 0 after close. Fetcher receives tab req/prompt/session and limit 5 compact or 15 expanded, returning newest-first dict rows with time, summary, detail and status ok/error/warning. `FlyingWindow(root, fetcher, *, version)` permits withdrawn-root native tests.

## Invariants
Tabs Req / Prompt / Session, explicit Expand / Collapse and Always on top (default on). Version title, refresh timestamp, loading/empty/error/timeout states. Workarea bottom-right anchoring grows upward, clamps to small monitors, respects Tk DPI scaling. One worker coalesces requests; stale generations are ignored. All widget operations and scheduled callbacks stay on Tk thread. Refresh never calls focus/lift/deiconify. Closing cancels after callbacks and worker transport before destroying root. Detail selection is read-only. No dependencies or HTML/JS.

## Verification
Passed: 6/6
RED: missing exports caused ImportError before implementation (exit 1).
GREEN: focused window module 6 passed (exit 0); combined native modules 12 passed using one session Tk interpreter and withdrawn Toplevels. Covers controls/version, DPI font metrics, tabs/expansion, worker-thread fetch/render/detail, stale generation rejection, errors/timeouts and timer/close cleanup.
Visible demo QA: compact 560x380 and expanded 560x650, 5/15 rows fully fit including refresh footer, stable 12px workarea margin. Screenshots: reports/flying-logs-compact.png and reports/flying-logs-expanded.png. Topmost Win32 extended-style bit verified on/off/on without focus activation.
Architecture B1–B9 passed (`tests/atoms/test_arch_guard.py -k not test_b10_ui_untouched`, 9/9). Not verified: physical mixed-DPI/multiple-monitor hardware; geometry fallback and scaling tested.
