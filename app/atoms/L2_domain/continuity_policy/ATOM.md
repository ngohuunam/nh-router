# ATOM: L2_domain/continuity_policy

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_continuity_policy.py
Verified At: 2026-12-14 07:47 Asia/Saigon
Passed: 33/33 (P09, ngoại tuyến)

0.8.12 áp trần 600 giây và dự phòng cho client replay trong `resolve_policy`, đồng nhất runtime, REST và CLI. Không thay override đã lưu.

P09 dùng chung `StreamDelivery` từ L0 với SQLite, giữ đường import cũ và hỗ trợ xuất object JSON qua `as_dict()`.

Parse strict NH_SESSION_CONTINUITY JSON into immutable client settings. Validate identifiers, finite positive deadlines, reserve, transport margin and optional explicit dispatch limits. No implicit dispatch ceiling is applied. Reject invalid data before IO.

0.8.1 contract: no matching environment profile defaults to disabled. `client_idle_timeout_s` may be null. A stored profile replaces client defaults without changing operator caps. `load_continuity_object` rejects non-object, duplicate keys and non-finite JSON without echoing input.

P02 selection contract: precedence is stored client override → environment client → environment default → system default. The returned source names that selected profile. Provider and leg ceilings remain independent operator-owned maps; `cap(provider, leg)` returns their minimum and they survive stored-profile replacement.

P07 phân biệt `stream` vắng mặt (tương thích cũ) với object tường minh (mặc định `mode=direct`). Chỉ `buffered` nhận `provider_ids` tùy chọn, gồm các ID chính xác, không trùng. Chốt danh sách bất biến tại ingress. `enabled=false` với `stream` tường minh tắt cả bảo vệ phiên và buffer theo provider.
