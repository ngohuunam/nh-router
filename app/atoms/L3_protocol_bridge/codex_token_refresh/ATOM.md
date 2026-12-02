# ATOM: L3_protocol_bridge/codex_token_refresh

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_codex_token_refresh.py
Verified At: 2026-12-02
Passed: 3/3

## Contract
- Per-`cred_id` singleflight OAuth refresh respecting `skew_s=300.0` before expiration.
- `adapt_codex_responses_wire` normalizes Responses payloads (`store=False`, `stream=True`, non-empty `instructions`, drops `max_output_tokens`/`max_completion_tokens`) and adds `originator`/`User-Agent`/`ChatGPT-Account-ID`/`session_id`.
