# ATOM: L2_domain/session_continuity

Status: APPROVED

0.8.12: phân biệt thời gian headers upstream và commit xuống bridge. Với client trong danh sách replay, kẹp ngân sách về tối đa 600 giây và giữ thời gian cho backup hợp lệ.
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_session_continuity.py
Verified At: 2026-12-14 Asia/Saigon
Passed: `9/9` (P08, ngoại tuyến)

RequestBudget owns monotonic ingress, headers, first semantic content, idle and hard deadlines. Track attempts, reserve, heartbeat and cancellation independently. Only finite zero-content fields enter request correlation events. No IO or credential writes.

P08: `finish` chỉ phát một sự kiện cuối. Với hồ sơ stream hợp nhất, `recovery_outcome` phân biệt `script_stop` với `dispatch_limit`, `router_deadline` và `buffer_byte_limit`. Giữ loại lỗi ở `last_failure`. Quyết định dừng của script dựa trên hành động thực tế, không suy từ status hay số lượt còn lại.

0.8.1: `for_client` resolves the frozen override from the supplied routing snapshot once at ingress. A subsequent publication cannot replace the policy on an in-flight budget.

0.8.2 P04: injectable monotonic clock is shared with buffered recovery. The primary cutoff is the earliest first-content/admin cap minus reserve only when an eligible independent backup exists; client transport margin has already reduced the first-content deadline during policy resolution.

0.8.3 P05: `RequestBudget` owns the effective dispatch cap and counts each send by provider and `(leg_id, cred_id)`. Keep historical `retry_count` for compatibility and expose dispatch, same-pair retry and route change totals separately. Never log credential IDs in these counters.

0.8.32: `event(code, *, severity='INFO', **fields)` nhận thêm `severity` từ khóa truyền xuống dict sự kiện; mọi caller cũ giữ nguyên `INFO`. Dùng cho `NH_REPLAY_DEGRADED` (`WARNING`) của atom `replay_route`.
