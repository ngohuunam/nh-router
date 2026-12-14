# ATOM: L2_domain/chain_hook_policy

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_chain_hook_policy.py
Verified At: 2026-12-07

## Responsibility
Maintain immutable hook context and evaluate the hook scope bound to an expanded leg, shared by live candidate selection and simulation.

## Contract
- `ChainHookContext`: cumulative UA/header context plus pending `time_locks` and `cache_guard_ids`.
- `apply_hook_to_context(ctx, hook) -> ChainHookContext`: cumulative UA/headers; append time locks without interpreting invalid drafts.
- `consume_leg_hooks(ctx) -> ChainHookContext`: remove pending locks and cache guards, retain cumulative headers/UA.
- The optional `cache_guard` is evaluated after time locks and before turn and credential gates.
- `evaluate_chain_leg_gate(leg, provider, profile, at_utc=None, *, time_locks=(), short_cooldown_wait_s=15.0, turn_usage=None, chain_enabled=True) -> GateResult`.

## Invariants
- Hook windows union within each lock; consecutive locks AND. Invalid locks fail closed.
- Disabled legs retain their existing skipped semantics. A lock denial precedes turn-limit policy and has no credential mutation.
- Header handling remains case insensitive, strips credentials/hop headers, and preserves prior UA precedence.
- Copy hook JSON mappings/sequences recursively, including snapshot `mappingproxy` windows; preserve malformed raw values so validation and fail-closed evaluation remain authoritative.

## Verification
- Command: `C:/Python314/python.exe -m pytest -q tests/atoms/test_L2_chain_hook_policy.py tests/atoms/test_L2_chain_expander.py tests/atoms/test_L2_routing_selector.py tests/atoms/test_L3_time_lock_routing.py`.
- No live upstream or database verification.
- Passed: `4/4` (`tests/atoms/test_L2_chain_hook_policy.py`), 2026-12-07; atom.py 98 lines.
- RED: import failure before implementation; frozen snapshot regression reproduced `TypeError: cannot pickle 'mappingproxy' object` before recursive JSON copying.
- Final combined runtime/caller/HTTP run: 130/130 functional cases and 8/9 selected architecture checks passed; the sole B9 failure read the prior 3/3 count while this document was being updated. Corrected B9 rerun: 1 passed, 9 deselected (6.88s). B1-B9 therefore pass; B10 excluded for concurrent authorized UI/version work.
