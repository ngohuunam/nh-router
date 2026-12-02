# ATOM: L3_protocol_bridge/codex_token_refresh

Status: APPROVED
Layer: L3_protocol_bridge
Tx: owner
CLI: none
Tool: none
Test File: tests/atoms/test_L3_codex_token_refresh.py
Verified At: 2026-12-02
Passed: 7/7

## Contract
- Per-`cred_id` singleflight OAuth refresh respecting `skew_s=300.0` before expiration.
- `adapt_codex_responses_wire` normalizes Responses payloads (`store=False`, `stream=True`, non-empty `instructions`, drops `max_output_tokens`/`max_completion_tokens`) and adds `originator`/`User-Agent`/`ChatGPT-Account-ID`/`session_id`.

## Audit regression contract (2026-12-02)
- Refresh ownership loads current DB generation under a per-database credential lock, performs network outside SQLite transactions, persists rotation, and publishes the supplied SnapshotStore. Credential ID, key generation and fingerprint remain stable. Direct singleflight waiters share the current token generation. AGY-AUD-01/08.
- Snapshot-only callers use `ensure_fresh_codex_token` without DB loading; the outbound translator passes an explicit AEAD key when decrypting snapshot refresh ciphertext. Expired/fresh no-DB behavior is tested with MockTransport; DB-backed rotation is still tested separately.
- Command: `C:\Python314\python.exe -m pytest -q tests/atoms/test_L3_codex_token_refresh.py`
- Passed: `7/7`, verified 2026-12-02. Synthetic tokens, MockTransport and temporary DB only; live provider/browser not verified.
