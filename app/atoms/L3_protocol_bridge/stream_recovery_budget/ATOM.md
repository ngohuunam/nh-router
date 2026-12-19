# stream_recovery_budget
Status: IMPLEMENTED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_stream_recovery_budget.py
Verified At: 2026-12-16 19:55 Asia/Saigon
Passed: `200/200` trong cụm classifier/engine/custom-rules/rules/budget/outcome/unified-errors/404-405/B1–B9/design tại0.8.38. B10 loại khi đồng bộ version UI bắt buộc, chờ cây tích hợp sạch; chưa rollout. Shared-clock regression is in `test_L3_continuity_route.py`.

## Contract
P07 dùng `StreamBuffer` cho hồ sơ mới. Chỉ đếm tổng byte upstream và output qua mọi attempt (mặc định 256 MiB từ 0.8.36), theo dõi byte công bố và lỗi giới hạn. Dùng chung `DEFAULT_BUFFER_MAX_BYTES` với policy/preview; bằng trần vẫn hợp lệ, vượt một byte trả `buffer_byte_limit`. `RequestBudget` và `RouteGuard` quản lý toàn bộ thời gian và số lần gửi. `StreamRecoveryBudget` kế thừa bộ đếm để giữ tương thích với policy cũ.

Request-wide `StreamRecoveryBudget` tracks monotonic deadline, cumulative upstream/translated bytes, dispatched attempts and one sticky retry per `(leg_id, cred_id)`. Typed IO (actual loose callback annotations retained):

```text
StreamRecoveryBudget(policy: StreamRecoveryPolicy, clock: Callable[[], float] | None = None)
resolve_stream_recovery(options: Any, client_id: str, selection: Any, enabled: bool) -> StreamBuffer | None
prepare_bounded_wire(prepare: Any, **kwargs: Any) -> Any
async bounded_send(send: Any, recovery: StreamBuffer | None, *args: Any, **kwargs: Any) -> Any
StreamRecoveryBudget.failure_policy(
    self, cls: Any, script: Any, *, lid: str, cid: str, st: int,
    message: str, exc: Any, retry_count: int = 0,
) -> tuple[Any, Any]
StagedSidecar(store: Any)
StagedSidecar.get_bytes(self, key: str) -> bytes | None
StagedSidecar.set_bytes(self, key: str, data: bytes, ttl_s: float = 3600.0) -> None
StagedSidecar.delete(self, key: str) -> None
StagedSidecar.apply(self) -> None
```

`options` is `ExecutionOptions`, `selection` is `RouteSelection`, and `enabled` is the streaming flag. Selection uses the first static/runtime-gated candidate with provider and usable credential, including a cache guard check. Explicit tuples override environment and profile settings. `()` disables recovery. With `None`, a matching environment policy has precedence, followed by the explicit `stream` profile. Only if both are absent does strict `provider.extra.buffered_stream_recovery is True` select 256 MiB, 240 seconds and one extra dispatch. `extra.buffered_stream_max_duration_s` overrides that duration with an integer from 1 to 3600. Missing or malformed legacy values use 240 seconds. `prepare` is `prepare_attempt_wire` and `send` is `send_upstream_attempt`, with its result tuple preserved. `cls`/`script` are `FailureClassification`/error-script data. `StagedSidecar` wraps a sidecar store or `None`, isolating parser writes until completion, EOF and close all succeed. [Full contract](../../../../docs/backend/STREAM-RECOVERY.md).

When a request continuity budget exists, `resolve_stream_recovery` passes its monotonic clock through to the buffered deadline, so both paths measure the same request timeline.

## Invariants
- HTTP `403 client_not_allowed` trước SSE giữ nguyên script đã lưu, như `404/405`. Adapter cũ không tự dừng/đổi leg/đổi key; `force_stop` và lỗi giới hạn vẫn thắng, không nới terminal SSE.
- HTTP `404/405` trước nội dung SSE giữ nguyên nhóm `4xx` và custom rules của leg; policy cũ không ép dừng hoặc thay chuỗi hành động. Vẫn kiểm giới hạn byte/thời gian/lượt gửi và `force_stop` trước đó.
- 0.8.12: ngoại lệ `openai_low_cache_paused` được chuyển leg trước commit trong trần hiện tại. Không nới trần hoặc đổi chế độ.
- P05: khi gắn với `RequestBudget`, `attempts` phản ánh số lần gửi chung. Trần cũ `1 + max_retries` chỉ kẹp trần tổng. `bounded_send` không trừ lượt trước khi có HTTP.
- Use scoped client/leg/provider policy, then explicit global default, then the strict provider toggle. Allow a sticky retry on recognized HTTP 400 relay errors. Exact loop skips sticky retry and uses only remaining fallback budget. Denials and limits always stop.
Never spill to live. `dispatch()` allows at most `1 + max_retries` dispatches. Retry and fallback share byte, deadline and dispatch budgets. `bounded_send` disables payload-changing RC11 with `recovery_fn=None`. With a bound request, `retried` reflects actual repeat sends from `RequestBudget`. The legacy `failure_policy` overrides the configured script for eligible transient failures with one retry per pair, then gated `next_leg`, with `auto_lock_keys=False`. Auth/quota/policy/invalid, established HTTP 4xx, limits and non-transient terminal errors force stop. Terminal evidence wins over a later timeout/transport failure. An explicit numeric 504 in the original structured terminal is positive transient evidence when no denial wins. An extractor-defaulted 502 for an unknown terminal does not enable retry. Cancellation discards staged writes and closes stream.

## Errors
StreamRecoveryLimit gives deterministic byte/time/retry error code. Failed/cancelled attempts never commit sidecar. Selected buffered recovery rejects synchronous Codex OAuth refresh with HTTP 400 buffer_unsupported_credential, and forced upstream JSON with HTTP 400 buffer_requires_upstream_stream, before any network call. Standard live/JSON paths keep their existing behavior.

## Chưa verify / limits
No real-provider traffic, runtime policy enablement or rollout/drain verified here. The byte limit counts upstream plus translated wire bytes, not total parser/canonical/sidecar RAM. Cooperative synchronous preparation can consume the deadline before dispatch; no hard CPU preemption is promised. Cleanup has at most 1 second grace, never additional dispatch time. Unsupported synchronous credential refresh and forced upstream JSON fail closed as above. This docs pass did not rerun tests; historical results remain below.

## Verification
- `0.8.38`: adapter cũ giữ script4xx/custom cho HTTP403 `client_not_allowed` trước SSE, không tự ghi stickyretry. Unit kiểm force_stop/byte-limit/terminal vẫn dừng. Cụm chính `200 passed,1 deselected in38.67s`; [biên nhận và giới hạn](../../../../docs/investigations/cases/INV-20261216-007-xing8-client-not-allowed.md).
- `0.8.34`: adapter cũ giữ kịch bản `4xx` cho HTTP `404/405` trước SSE. Cụm classifier/engine/outcome/budget/integration `120 passed in 7.13s`; caller và B1–B9 `175 passed, 1 deselected` (B10 loại do đồng bộ version UI bắt buộc). Chưa rollout, chưa ghi APPROVED trên cây dirty.
Copy-paste PowerShell command (offline):

```powershell
Set-Location .
python.exe -m pytest -q tests/atoms/test_L3_stream_recovery_budget.py
```

Initial imports and six observed HTTP 4xx plus TimeoutError conflicts were RED before implementation/fix. Budget, sidecar, effective-gate selection, expired deadline and unsupported credential/upstream regressions are GREEN; final architecture verification recorded below. No upstream or DB live calls.


## Exact-code recovery verification (0.7.8, 2026-12-07)
Passed: `18/18` budget cases in the three-file classifier/budget/live command documented in [stream_terminal_error](../stream_terminal_error/ATOM.md) → **109 passed in 6.57s**. Same command RED **13 failed, 96 passed in 10.81s**; two failures were exact/alternate read-error eligibility returning force_stop. No production edits to this budget: the shared classifier now enables the existing one-per-pair same-key retry; denials still stop, second failure offers only gated next_leg, and total dispatch/deadline/bytes limits remain unchanged. No runtime policy enabled.

## Buffered recovery verification (0.7.7 history)
Passed: `12/12`. Atom tests passed in the final 106-test owned regression run (2026-12-06); Final architecture guard: 9 passed, 1 deselected (B10 excluded for parent-authorized version/UI build), 30.48s at 2026-12-06 19:23 Asia/Saigon. Initial new-atom imports were RED before implementation. Synthetic streams, MockTransport and isolated SQLite only; no paid/live requests or process changes.

## Provider opt-in verification (0.7.15, 2026-12-11)
Passed: `29/29` (2026-12-11), `atom.py` 175 lines. 11 new cases: strict boolean `extra.buffered_stream_recovery` on dict and snapshot providers (True / False / "true" / 1 / None), first effectively eligible candidate only, non-stream disabled, and precedence (matching env policy > provider toggle, explicit `()` disables, explicit tuple overrides). RED before the resolver change: **3 failed** (toggle ignored; the precedence case first expected provider `false` to block a matching env policy, then was corrected to the chosen contract: env policy wins). Production change is the five-line fallback in `resolve_stream_recovery`; budgets, classifier and failure policy are unchanged. Offline only; no live policy enabled.
