# ATOM: L4b_http/http_backup_preflight

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_backup_preflight.py
Verified At: 2026-12-23
Passed: `1/1`

Validates a streamed upload capped at 256 MiB through the shared core and retains one exact-byte, 900-second, principal/actor-bound preflight per process. Admission is reserved before body receipt and released on errors/cancellation.
