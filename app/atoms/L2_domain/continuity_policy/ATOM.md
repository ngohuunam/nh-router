# ATOM: L2_domain/continuity_policy

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_continuity_policy.py
Verified At: 2026-12-13 15:17 Asia/Saigon
Passed: `12/12` (offline only, no rollout)

Parse strict NH_SESSION_CONTINUITY JSON into immutable client settings. Validate identifiers, finite positive deadlines, reserve, transport margin and dispatch limits. Provider and leg attempt caps only tighten a request. Reject invalid data before IO.
