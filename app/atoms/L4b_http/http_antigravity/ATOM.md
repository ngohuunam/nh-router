# ATOM: L4b_http/http_antigravity

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: nhctl antigravity
Tool: none
Test File: tests/atoms/test_L4b_http_antigravity.py
Verified At: 2026-12-02
Passed: 1/1

## Contract
- `GET /api/antigravity/status`, `POST /api/antigravity/sync`, `POST /api/antigravity/unsync` control-plane endpoints.
- Sync accepts the explicit reserved default client ID on a fresh DB and creates it exactly once; arbitrary missing custom clients remain HTTP 404.
- Preserves RBAC (`CATALOG_READ`/`CATALOG_MUTATE`), writes audit logs, refreshes snapshot cache, and never leaks client token in HTTP JSON responses.
