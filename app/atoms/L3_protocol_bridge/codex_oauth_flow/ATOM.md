# ATOM: L3_protocol_bridge/codex_oauth_flow

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: nhctl oauth chatgpt
Tool: none
Test File: tests/atoms/test_L3_codex_oauth_flow.py
Verified At: 2026-12-02
Passed: 8/8

## Contract
- ChatGPT Codex PKCE S256 OAuth flow (`CodexOAuthManager`, single active background flow on `127.0.0.1:1455/auth/callback`) and `~/.codex/auth.json` importer (`lstat` symlink check, `<= 1 MiB` size limit, JWT claims extraction).
- Never leaks raw access/refresh tokens or PKCE verifier in `status()`.

## Audit regression contract (2026-12-02)
- Access-token expiry is independent of ID-token identity claims; opaque access tokens use expires_in. Callback bind failures clear verifier/state and report inactive; completion/cancel close the listener. AGY-AUD-14/15.
- Verified 2026-12-02: scoped atom suite 8/8 passed (combined seven-atom invocation: 64 passed, exit 0). Synthetic tokens, MockTransport and temporary DB only; live provider/browser not verified.
