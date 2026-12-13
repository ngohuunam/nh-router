# stream_recovery_policy
Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_stream_recovery_policy.py
Verified At: 2026-12-13 15:24 Asia/Saigon
Passed: `24/24` (offline only, no rollout)

## Contract
Typed IO (pure, no network/DB):

```text
StreamRecoveryPolicy(
    name: str, client_ids: tuple[str, ...] = (), leg_ids: tuple[str, ...] = (),
    max_bytes: int = 8388608, max_duration_s: float = 120.0, max_retries: int = 1,
    provider_ids: tuple[str, ...] = (), global_default: bool = False,
)
parse_stream_recovery_policies(raw: str) -> tuple[StreamRecoveryPolicy, ...]
select_stream_recovery_policy(
    policies: tuple[StreamRecoveryPolicy, ...], *, client_id: str, leg_id: str, provider_id: str = '',
) -> StreamRecoveryPolicy | None
```

`StreamRecoveryPolicy` is immutable. Parse `NH_STREAM_RECOVERY_POLICIES` JSON (default `[]`); empty configuration keeps live default. Selection returns the first matching policy, or `None`; exact client and leg selectors combine with AND when both are provided. Runtime gate/provider/usable-credential selection belongs to `stream_recovery_budget.resolve_stream_recovery`, not this pure selector. See [STREAM-RECOVERY](../../../../docs/backend/STREAM-RECOVERY.md).

## Invariants
- Add exact `provider_ids` combined with client and leg selectors. Explicit JSON `global: true` selects a default policy only if no scoped policy matches. At most one global entry, strict boolean, no selectors. Keep positional constructor and first scoped match order.
Reject unknown fields, duplicate names, wildcards, blank/duplicate/untrimmed IDs, missing scope without global opt-in, and bool/nonfinite/invalid budgets. `name` is a 1..64-character identifier. `max_bytes` is an integer in 1..268435456 and bounds cumulative upstream plus translated bytes. `max_duration_s` is finite in (0,3600] seconds for the shared request deadline. `max_retries` 0..4 bounds extra dispatches including fallback.

## Errors
Invalid configuration raises ValueError before dispatch.

## Chưa verify / limits
No live rollout, real-provider traffic or client/proxy header-wait acceptance is established here. Matching a policy does not bypass routing gates or prove recovery success; see [operational limits](../../../../docs/backend/STREAM-RECOVERY.md). This documentation-only pass did not run tests; results below are historical.

## Verification
Copy-paste PowerShell command (offline):

```powershell
Set-Location D:/Code/nh-router
C:/Python314/python.exe -m pytest -q tests/atoms/test_L2_stream_recovery_policy.py
```

Initial imports were RED before implementation. Policy validation and selector tests are GREEN; final architecture verification recorded below. No live calls.


## Buffered recovery verification (0.7.7)
Passed: `17/17`. Atom tests passed in the final 106-test owned regression run (2026-12-06); Final architecture guard: 9 passed, 1 deselected (B10 excluded for parent-authorized version/UI build), 30.48s at 2026-12-06 19:23 Asia/Saigon. Initial new-atom imports were RED before implementation. Synthetic streams, MockTransport and isolated SQLite only; no paid/live requests or process changes.
