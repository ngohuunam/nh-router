# ATOM: L4b_http/http_backup_apply

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_backup_apply.py
Verified At: 2026-12-23
Passed: `1/1`

Applies the exact retained preflight archive only after UI admin, principal/actor, digest, confirmation and target revision checks. Revalidates under shared restore coordinator, consumes the token to prevent replay, and emits metadata after persistence. Stale/expired binding errors map to HTTP 409; bounded streamed JSON body is capped at 16 KiB.
