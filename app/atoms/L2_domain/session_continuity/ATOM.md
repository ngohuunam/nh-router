# ATOM: L2_domain/session_continuity

Status: APPROVED

0.8.12: phân biệt thời gian headers upstream và commit xuống bridge. Với client trong danh sách replay, kẹp ngân sách về tối đa 600 giây và giữ thời gian cho backup hợp lệ.
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_session_continuity.py
Verified At: 2026-12-16 Asia/Saigon
Passed: `9/9` là baseline P08; bản vá replay kiểm severity trong cụm bước 5 `382 passed, 1 deselected`. Bước 7 trên `d07b114` (`0.8.34`) đạt `2840 passed, 1 deselected`, gồm test atom và B1–B9; B10 riêng `1 passed`. Bước 8 đối chiếu `171d8d9` (`0.8.35`): source/test atom không đổi từ `d07b114`, không chạy lại full suite; chưa kiểm live.

RequestBudget owns monotonic ingress, headers, first semantic content, idle and hard deadlines. Track attempts, reserve, heartbeat and cancellation independently. Dispatch count is unlimited by default; an explicit `max_dispatches` remains enforced. Only finite zero-content fields enter request correlation events. No IO or credential writes.

P08: `finish` chỉ phát một sự kiện cuối. Với hồ sơ stream hợp nhất, `recovery_outcome` phân biệt `script_stop`, explicit `dispatch_limit`, `router_deadline` và `buffer_byte_limit`. Giữ loại lỗi ở `last_failure`. Quyết định dừng của script dựa trên hành động thực tế, không suy từ status hay số lượt còn lại.

0.8.1: `for_client` resolves the frozen override from the supplied routing snapshot once at ingress. A subsequent publication cannot replace the policy on an in-flight budget.

0.8.2 P04: injectable monotonic clock is shared with buffered recovery. The primary cutoff is the earliest first-content/admin cap minus reserve only when an eligible independent backup exists; client transport margin has already reduced the first-content deadline during policy resolution.

0.8.3 P05: `RequestBudget` owns the effective dispatch cap and counts each send by provider and `(leg_id, cred_id)`. Keep historical `retry_count` for compatibility and expose dispatch, same-pair retry and route change totals separately. Never log credential IDs in these counters.

0.8.32: `event(self, code: str, *, severity: str = 'INFO', **fields) -> None` nhận thêm `severity` từ khóa truyền xuống dict sự kiện; mọi caller cũ giữ nguyên `INFO`. Dùng cho `NH_REPLAY_DEGRADED` (`WARNING`) của atom `replay_route`; `source=session_continuity`, `category=recovery`. Test `test_budget_event_severity_defaults_info_and_can_override` khóa cả mặc định và ghi đè; không đổi ngân sách hoặc số lần gửi.
