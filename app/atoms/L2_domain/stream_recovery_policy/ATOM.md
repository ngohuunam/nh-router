# stream_recovery_policy
Status: IMPLEMENTED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_stream_recovery_policy.py
Verified At: 2026-12-16 Asia/Saigon
Passed: `119/119` trong cụm 7 file byte-policy/migration/buffered/bridge/telemetry (tập con của 174 ca PASS ở lần chạy tích hợp). 6 ca mới RED trên 8 MiB trước sửa. Chờ B10 trên cây tích hợp sạch sau đồng bộ version UI; chưa rollout.

## Contract
Typed IO (pure, no network/DB):

```text
StreamRecoveryPolicy(
    name: str, client_ids: tuple[str, ...] = (), leg_ids: tuple[str, ...] = (),
    max_bytes: int = 268435456, max_duration_s: float = 120.0, max_retries: int = 1,
    provider_ids: tuple[str, ...] = (), global_default: bool = False,
)
parse_stream_recovery_policies(raw: str) -> tuple[StreamRecoveryPolicy, ...]
select_stream_recovery_policy(
    policies: tuple[StreamRecoveryPolicy, ...], *, client_id: str, leg_id: str, provider_id: str = '',
) -> StreamRecoveryPolicy | None
```

`StreamRecoveryPolicy` is immutable. Parse `NH_STREAM_RECOVERY_POLICIES` JSON (default `[]`); empty configuration keeps live default. Selection returns the first matching policy, or `None`; exact client and leg selectors combine with AND when both are provided. Runtime gate/provider/usable-credential selection belongs to `stream_recovery_budget.resolve_stream_recovery`, not this pure selector. See [STREAM-RECOVERY](../../../../docs/backend/STREAM-RECOVERY.md).

P02 selector contract: each supplied provider/client/leg selector must match; a scoped match wins over the global fallback even when the global entry occurs first. Among scoped entries, configuration order is authoritative. Selection is pure and does not mutate either the parsed policy tuple or the JSON input. No selected policy means direct/live mode unless a later migration explicitly enables a legacy provider toggle.

## Invariants
- 0.8.36: `DEFAULT_BUFFER_MAX_BYTES = 256 * 1024 * 1024` dùng chung cho policy, hồ sơ và preview. 8 MiB cũ quá thấp vì byte tính envelope SSE hai phía; đây là giới hạn tài nguyên router, không phải chuẩn giao thức. Giá trị `max_bytes` tường minh vẫn được giữ nguyên.
- Add exact `provider_ids` combined with client and leg selectors. Explicit JSON `global: true` selects a default policy only if no scoped policy matches. At most one global entry, strict boolean, no selectors. Keep positional constructor and first scoped match order.
Reject unknown fields, duplicate names, wildcards, blank/duplicate/untrimmed IDs, missing scope without global opt-in, and bool/nonfinite/invalid budgets. `name` is a 1..64-character identifier. `max_bytes` is an integer in 1..268435456 and bounds cumulative upstream plus translated bytes. `max_duration_s` is finite in (0,3600] seconds for the shared request deadline. `max_retries` 0..4 bounds extra dispatches including fallback.

## Errors
Invalid configuration raises ValueError before dispatch.

## Chưa verify / limits
No live rollout, real-provider traffic or client/proxy header-wait acceptance is established here. Matching a policy does not bypass routing gates or prove recovery success; see [operational limits](../../../../docs/backend/STREAM-RECOVERY.md).

## Verification
Copy-paste PowerShell command (offline):

```powershell
Set-Location .
python.exe -m pytest -q tests/atoms/test_L2_stream_recovery_policy.py
```

Initial imports were RED before implementation. P02 focused verification: policy file `25/25`; combined continuity/recovery policy, architecture and contract regressions `137 passed`. No live calls.


## Buffered recovery verification (0.7.7)
Passed: `17/17`. Atom tests passed in the final 106-test owned regression run (2026-12-06); Final architecture guard: 9 passed, 1 deselected (B10 excluded for parent-authorized version/UI build), 30.48s at 2026-12-06 19:23 Asia/Saigon. Initial new-atom imports were RED before implementation. Synthetic streams, MockTransport and isolated SQLite only; no paid/live requests or process changes.
