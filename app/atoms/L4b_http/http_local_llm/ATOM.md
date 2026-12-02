# ATOM: L4b_http/http_local_llm

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: nhctl catalog detect-local
Tool: none
Test File: tests/atoms/test_L4b_http_local_llm.py
Verified At: 2026-12-02
Passed: 1/1

## Contract
- `POST /api/catalog/detect-local` probes localhost LLM runtimes and optionally provisions `auth_optional` providers/legs with Antigravity export.
