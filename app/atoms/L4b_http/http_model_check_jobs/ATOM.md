# ATOM: L4b_http/http_model_check_jobs

Status: IMPLEMENTED
Layer: L4b_http
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L4b_http_model_checks.py
Verified At: 2026-12-22

## Responsibility
Shared bounded model-check job helpers for the HTTP adapter. This atom owns
request-scoped store installation, routing-plan snapshots, safe job execution,
and public job serialization; endpoint registration remains in
`http_model_checks`.
