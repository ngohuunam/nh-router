# ATOM: L4a_cli/cli_flying_platform

Status: APPROVED
Layer: L4a_cli
Tx: none
CLI: nhctl flying-logs
Tool: none
Test File: tests/atoms/test_L4a_cli_flying_platform.py
Verified At: 2026-12-03 09:54 +07:00

## Responsibility and contract
Native workarea discovery and bounded background fetch transport for the flying window.
`window_bounds(workarea, expanded, scale=1.0)` returns width, height, x, y with a fixed bottom-right anchor and screen clamping.
`monitor_workarea(root)` returns monitor work rectangle excluding taskbars; portable Tk screen fallback.
`FetchPump(fetcher)` exposes request(tab, limit), drain(), close(). Requests have increasing generations; only one worker executes callbacks, waiting requests coalesce to the latest. Results contain generation, rows, error.

## Invariants and limits
No Tk calls from workers. ctypes HWND/HMONITOR signatures remain pointer-safe. Native positioning only touches our own HWND and uses no-activate flags. Close signals cancellation, clears pending work and joins briefly. Arbitrary Python callbacks cannot be forcibly interrupted: a blocked daemon callback may outlive close, but cannot touch Tk or publish after cancellation. Caller must bound I/O timeouts.

## Verification
Passed: 6/6
RED: missing exports produced two collection ImportErrors before implementation (exit 1).
GREEN: focused module 6 passed (exit 0), combined native tests 12 passed. Shared withdrawn session Tk fixture avoids repeated Tcl interpreter initialization; no retries or skipped tests.
Native preview verified rcWork (0,0,1920,1032), compact outer (1348,640,1908,1020), expanded outer (1348,370,1908,1020), 12px gap and fixed bottom/right. Win32 topmost styles 0x108 on / 0x100 off / 0x108 on. Pure geometry covers negative monitor coordinates, small screens and scale0.75..3.
Not verified: physical mixed-DPI/multiple-monitor hardware. Python cannot forcibly interrupt an arbitrary callback; blocked callbacks remain daemon-only until caller I/O timeout.
Architecture B1–B9 passed (`tests/atoms/test_arch_guard.py -k not test_b10_ui_untouched`, 9/9).
