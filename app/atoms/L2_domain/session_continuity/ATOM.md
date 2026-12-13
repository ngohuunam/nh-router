# ATOM: L2_domain/session_continuity

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_session_continuity.py
Verified At: 2026-12-13 15:17 Asia/Saigon
Passed: `4/4` (offline only, no rollout)

RequestBudget owns monotonic ingress, headers, first semantic content, idle and hard deadlines. Track attempts, reserve, heartbeat and cancellation independently. Only finite zero-content fields enter request correlation events. No IO or credential writes.

0.8.1: `for_client` resolves the frozen override from the supplied routing snapshot once at ingress. A subsequent publication cannot replace the policy on an in-flight budget.
