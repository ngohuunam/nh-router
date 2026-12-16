# stream_buffered_recovery
Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_stream_buffered_recovery.py
Verified At: 2026-12-16 Asia/Saigon
Passed: `7/7` trong file test consumer (tập con cụm119ca). Hai ca mới xác nhận stream công cụ có rawSSE>8MiB hoàn tất, giữ đúng tham số4MiB qua tap/replay, usage và release; không đổi production consumer. Chưa rollout.

## Contract
`first_observed_semantic_ms` đo nội dung thấy trong bộ đệm mà không gia hạn deadline và không đánh dấu semantic commit.
P07 nhận `recovery: StreamBuffer | None` và `continuity: RequestBudget | None`. Chỉ `StreamRecoveryBudget` cũ có timer riêng. Với hồ sơ mới, timeout đọc upstream theo Error Script, còn hết hạn request thuộc `RouteGuard`. Kiểm tra thời gian sau khi đóng trước khi công bố sidecar.
Optional continuity checks first byte and validates the request deadline before sidecar apply, including after close.
Typed IO (re-exported by `stream_sse_consumer`):

```python
async def consume_upstream_stream(
    open_stream: OpenUpstreamStream, *, src_proto: Any, session_id: str,
    sidecar: Any, client_caps: Any, bridge_to_json: bool,
    recovery: StreamBuffer | None = None, continuity: RequestBudget | None = None,
) -> StreamConsumerResult:
    ...
```

`src_proto`/`client_caps` are the client protocol/capabilities; `sidecar` is a sidecar store or `None`. Parse full upstream SSE with `verify_outbound=True`, stage sidecar per attempt, return translated `chunks: tuple[bytes, ...]` and usage only after completion, EOF and successful close; preserve warnings/wire trace on failure as well. `bridge_to_json=True` also builds `body` from canonical response (`RC08`); `False` retains SSE chunks. `recovery=None` preserves ordinary buffered/JSON bridging; a shared `StreamRecoveryBudget` adds cumulative byte/deadline enforcement. Failures return `StreamConsumerResult(ok=False, status_code=..., error_message=..., warnings=..., error_class=..., terminal_error=..., wire_trace=...)` without partial chunks/usage. See [STREAM-RECOVERY](../../../../docs/backend/STREAM-RECOVERY.md).

## Invariants
Khi bộ dịch đã xác nhận terminal lỗi, đóng upstream ngay, không chờ thêm byte hoặc EOF. Chỉ nhánh thành công mới yêu cầu EOF để công bố nội dung và sidecar.
Byte/time exhaustion never returns partial chunks/usage or commits sidecar. All paths close upstream socket and release slot. Upstream bytes and released client bytes measured independently.

## Errors
Terminal/incomplete/transport/limit errors return failed StreamConsumerResult without content. Version `0.7.9` classifies terminal causes with shared `classify_terminal_stream_error` before extractor fallback, both at EOF and after later read/timeout failure; original auth/quota/policy/invalid evidence wins and retains its HTTP 4xx. Unknown terminal remains non-transient. `upstream_stream_outcome` preserves terminal exception metadata for recovery even if status is 504, while ordinary non-recovery timeout conversion stays compatible. No network retry occurs inside this consumer; executor/budget owns eligibility and retry/fallback. Cancellation propagates after shielded cleanup bounded to one second. Successful EOF and close must finish within the original deadline before sidecar apply.

## Chưa verify / limits
No real upstream socket, paid traffic, client/proxy header-wait acceptance or production rollout is verified by this doc pass. Buffering delays headers/content until completion and can incur upstream charges for discarded attempts. Wire-byte limits exclude parser/canonical/sidecar RAM overhead. Codex OAuth synchronous refresh and forced upstream non-stream are rejected before HTTP by the recovery preparation path; this consumer does not enable those cases. No tests were rerun in this documentation-only pass; results below are historical.

## Verification
2026-12-14, `5/5` ca riêng và `12/12` ca trong `tests/integration/test_sse_boundaries.py` đạt. Kiểm thử chặn đọc sau terminal chạy ở cả hai chế độ tap và replay.

Copy-paste PowerShell command (offline):

```powershell
Set-Location .
python.exe -m pytest -q tests/atoms/test_L3_stream_buffered_recovery.py tests/integration/test_stream_recovery_contract.py
```

Initial import and three forbidden terminal errors followed by ReadError were RED before implementation/fix. Content-free byte overflow, socket/slot release and auth/policy/quota preservation regressions are GREEN. Independent SDK/integration acceptance: 35/35; final architecture verification recorded below. Synthetic streams only.


## Buffered recovery verification (0.7.7)
Passed: `4/4`. Atom tests passed in the final 106-test owned regression run (2026-12-06); Final architecture guard: 9 passed, 1 deselected (B10 excluded for parent-authorized version/UI build), 30.48s at 2026-12-06 19:23 Asia/Saigon. Initial new-atom imports were RED before implementation. Synthetic streams, MockTransport and isolated SQLite only; no paid/live requests or process changes.
