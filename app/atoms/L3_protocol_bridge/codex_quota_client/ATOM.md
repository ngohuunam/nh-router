# ATOM: L3_protocol_bridge/codex_quota_client

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: nhctl oauth chatgpt
Tool: none
Test File: tests/atoms/test_L3_codex_quota_client.py
Verified At: 2026-12-02
Passed: 2/2

## Contract
- Fetches ChatGPT `/backend-api/wham/usage` (`5h`/`7d` windows + `plan_type` + credits) and Codex `/models` with 60s TTL RAM cache.
