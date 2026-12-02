# ATOM: L4a_cli/cli_oauth_chatgpt

Status: APPROVED
Layer: L4a_cli
Tx: owner
CLI: nhctl oauth chatgpt
Tool: none
Test File: tests/atoms/test_L4a_cli_oauth_chatgpt.py
Verified At: 2026-12-02
Passed: 3/3

## Contract
- `nhctl oauth chatgpt login|import-codex|status|usage|models --json`.
- Persists AEAD-encrypted OAuth tokens to `leg_credentials` and never prints raw tokens to stdout.

## Audit regression contract (2026-12-02)
- Login always keeps its process waiting through completion, error, cancellation or timeout; --wait remains a compatibility flag. Timeout/interrupt cleanup cancels the manager. No nonblocking local callback flow. AGY-AUD-07/15.
- Verified 2026-12-02: scoped atom suite 3/3 passed (combined seven-atom invocation: 64 passed, exit 0). Synthetic tokens, MockTransport and temporary DB only; live provider/browser not verified.
