# ATOM: L4b_http/http_oauth_chatgpt

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: nhctl oauth chatgpt
Tool: none
Test File: tests/atoms/test_L4b_http_oauth_chatgpt.py
Verified At: 2026-12-02
Passed: 1/1

## Contract
- `POST /api/oauth/chatgpt/start|cancel|import-codex`, `GET /api/oauth/chatgpt/status|usage|models`.
- Enforces RBAC + CSRF, saves encrypted OAuth credentials, and never exposes raw tokens.
