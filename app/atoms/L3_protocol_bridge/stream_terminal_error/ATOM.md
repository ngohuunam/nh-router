# ATOM: L3_protocol_bridge/stream_terminal_error

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_stream_terminal_error.py
Verified At: 2026-12-14 Asia/Saigon
Passed: `66/66` (offline only, no rollout)

## 1. Responsibility
Pure classification and protocol formatting for a failed live stream after content was committed. The bridge's original terminal cause and warnings remain available for logging; the router emits one redacted failed terminal and never a successful completion.

## 2. Contract
- `classify_terminal_stream_error(terminal_error=None, *, message='', error_class='stream_error') -> tuple[int, str]`: status and wire code. Auth (401), quota/rate (429), policy/invalid (400) take precedence over server/transport hints. Only explicit server/transient/transport evidence gets 502/server_error, timeout gets 504/server_error. Unknown gets 0/stream_error.
- `format_terminal_sse_error(src_proto, terminal_error=None, *, message='', error_class='stream_error', known_secrets=(), headers=None) -> bytes`: Responses `event: error` with top-level type/code/message/param; other protocols use their native error envelope. Numeric canonical status leads the message to preserve unchanged SDK classification. `upstream_code` retains the redacted original code when available.
- Với `openai_low_cache_paused` đã xác nhận, thay nội dung upstream bằng thông báo cố định, giữ mã lỗi, loại lỗi gốc của giao thức và `retry_after` theo giây từ `Retry-After` hoặc thời hạn tạm dừng mặc định.

## 3. Invariants and errors
- Delegate to shared L2 evidence classifier. Preserve outer and nested denial signals. Exact loop is a server error after commit and retains the original code on wire.
- No network, persistence, retry, context mutation, completion frame, or warning suppression.
- Denied classes override misleading 5xx text or server_error labels; causes redact known and active secrets before emission.
- SSE frames end with a blank line and JSON escapes embedded newlines.
- INV-20261207-001 patch contract (2026-12-07): exact `code=upstream_stream_read_error` is positive transient evidence (502/server_error), independent of message wording. Auth/quota/policy/invalid evidence still wins. Unknown codes or generic error/interrupted text alone remain non-retryable; no shield/SDK/network semantics change.

## 4. Verification
- RED: missing public classifier/formatter import; then native Anthropic/Gemini envelope expectations failed 2/4; conflicting 5xx + invalid/policy status failed 2/15.
- Passed: `57/57` terminal cases in `C:\Python314\python.exe -m pytest -q tests/atoms/test_L3_stream_terminal_error.py tests/atoms/test_L3_stream_recovery_budget.py tests/atoms/test_L3_stream_live_sse.py` → **109 passed in 6.57s** (2026-12-07). Same three-file command before the exact-code source fix → **13 failed, 96 passed in 10.81s**. Covers exact/alternate/empty message, explicit denial/status precedence, unknown/prefixed codes and code mentioned only in a message, redaction across four protocol formatters, and unchanged bridge parser acceptance.
- Historical 0.7.7 evidence below is retained separately; it does not verify this exact read-error patch. Live ZCode/upstream/runtime rollout remain unverified.
- Combined terminal/live/architecture/SDK/integration: 104 passed, 2 failed, 1 deselected (2026-12-06 19:16). All 62 terminal/live tests and 12 installed SDK tests passed. Failures outside this atom: pending http_proxy/http_proxy_wait metadata counts; loaded integration time-budget request-count expectation.
- `atom.py`: 85 lines after the 0.7.8 condition; proper three-file atom, explicit exports, four-line header, no warning suppression. Architecture run 2026-12-07: **9 passed, 1 failed in 30.41s**; sole failure B10 lists only authorized UI version/docs manifests (`ui/AGENTS.md`, package/lock). Guard unchanged.
- SDK agent independently reran unchanged installed parser plus integration: 35 passed in 42.58s. No live paid calls, Harness edits, or protocol-bridge edits.
