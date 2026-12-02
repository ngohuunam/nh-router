# ATOM: L4a_cli/cli_oauth_chatgpt

Status: APPROVED
Layer: L4a_cli
Tx: owner
CLI: nhctl oauth chatgpt
Tool: none
Test File: tests/atoms/test_L4a_cli_oauth_chatgpt.py
Verified At: 2026-12-02
Passed: 1/1

## Contract
- `nhctl oauth chatgpt login|import-codex|status|usage|models --json`.
- Persists AEAD-encrypted OAuth tokens to `leg_credentials` and never prints raw tokens to stdout.
