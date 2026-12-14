# ATOM: L3_protocol_bridge/continuity_route

Status: APPROVED

0.8.12: kiểm tra khả năng replay trong lookahead và cooldown trước gửi. Không giữ lượt cho nhánh không đủ lịch sử.
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_continuity_route.py
Verified At: 2026-12-14 Asia/Saigon
Passed: `8/8` (P07, ngoại tuyến)

Honor pre-expanded gates and stop barriers while looking ahead for independent domains. Limit awaitable work before semantic output, avoid credential mutations for local timeouts and quarantine structured loops within this request. Preserve original attempt trace and native terminal cause.

Refresh the cache guard before entering a candidate, including backup checks, in case another request completed since selection.

P07 chỉ áp trần gửi riêng khi dùng `StreamRecoveryBudget` tương thích. `StreamBuffer` của hồ sơ mới không thay trần `RequestBudget`.

0.8.2 P04: reserve-aware primary cutoff respects the effective first-content and provider/leg cap. A too-short capped window fails before dispatch; no valid backup means no reserve subtraction.

0.8.3 P05: reserve the last stream dispatch for an eligible independent provider after a sticky retry. When only one additional send is possible, prioritize the first sticky retry and report the missing backup slot. Preserve stop barriers, issuer restrictions and time pressure.
