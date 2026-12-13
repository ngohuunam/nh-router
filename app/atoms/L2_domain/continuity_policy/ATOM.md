# ATOM: L2_domain/continuity_policy

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_continuity_policy.py
Verified At: 2026-12-13 Asia/Saigon
Passed: `19/19` (offline only, no rollout)

Parse strict NH_SESSION_CONTINUITY JSON into immutable client settings. Validate identifiers, finite positive deadlines, reserve, transport margin and dispatch limits. Provider and leg attempt caps only tighten a request. Reject invalid data before IO.

0.8.1 contract: no matching environment profile defaults to disabled. `client_idle_timeout_s` may be null. A stored profile replaces client defaults without changing operator caps. `load_continuity_object` rejects non-object, duplicate keys and non-finite JSON without echoing input.
