# ATOM: L2_domain/error_script_evidence

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L2_error_script_evidence.py
Verified At: 2026-12-14 06:20 Asia/Saigon
Passed: `23/23` (offline only, no rollout)

## Contract
P06: `confirmed_inactive(body)` chỉ xác nhận `code` đúng `USER_INACTIVE` ở gốc, `error` hoặc `response.error` khi không có mã, trạng thái hay loại lỗi mâu thuẫn. Không suy từ message, type hoặc JSON lỗi. Caller kiểm tra nguồn HTTP 401 hoặc terminal SSE.

`classify_evidence(body, *, http_status=0, message='', error_class='stream_error') -> ErrorEvidence` reads an HTTP error envelope or structured SSE terminal. The result carries canonical status, wire code and exact loop / transient relay flags. No body or secret is retained. `allow_rc11(status_code, body)` permits ordinary 400 recovery and excludes route loops.

Auth, quota, policy and genuine invalid request evidence win over transient labels. HTTP 400 loop classification requires exact `error.code=request_loop_detected`. No lookup inside free text or JSON embedded in messages. A generic invalid_request_error wrapper alone can accompany an exact loop. Unknown, malformed or contradictory 400 evidence stays non-retryable. No mutation, I/O or credential access.

`legacy_pool_mismatch(body_text: str) -> bool` retains narrow live handling for Responses-only account mismatch and encrypted content verification failures after denial checks. Buffered HTTP 400 requires structured evidence.

## Verification
`C:/Python314/python.exe -m pytest tests/atoms/test_L2_error_script_evidence.py tests/integration/test_continuity_relay.py` runs synthetic requests and isolated SQLite. Focused run across seven atoms, integration, RC11 regression and architecture guard passed 189 tests in 52.52 s. B10 was deselected for the version build.
