# ATOM: L3_protocol_bridge/codex_oauth_flow

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: nhctl oauth chatgpt
Tool: none
Test File: tests/atoms/test_L3_codex_oauth_flow.py
Verified At: 2026-12-02
Passed: 3/3

## Contract
- ChatGPT Codex PKCE S256 OAuth flow (`CodexOAuthManager`, single active background flow on `127.0.0.1:1455/auth/callback`) and `~/.codex/auth.json` importer (`lstat` symlink check, `<= 1 MiB` size limit, JWT claims extraction).
- Never leaks raw access/refresh tokens or PKCE verifier in `status()`.
