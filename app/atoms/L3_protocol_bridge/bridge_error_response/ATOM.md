# ATOM: L3_protocol_bridge/bridge_error_response

Status: APPROVED
Layer: L3_protocol_bridge
Tx: owner
CLI: none
Tool: none
Test File: tests/atoms/test_L3_bridge_error_response.py
Verified At: 2026-12-14 Asia/Saigon
Passed: `4/4` (P08, ngoại tuyến)

Emit one pre-commit bridge failure with existing wire diagnostics and shielded request logging. Normalize infrastructure errors for each protocol without returning provider internals.

P08: chuyển cờ `metadata_only` của hồ sơ stream vào bản ghi lỗi. Nội dung trả client độc lập với bản ghi SQLite.
