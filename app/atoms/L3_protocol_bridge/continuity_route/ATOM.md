# ATOM: L3_protocol_bridge/continuity_route

Status: IMPLEMENTED

0.8.12: kiểm tra khả năng replay trong lookahead và cooldown trước gửi. Không giữ lượt cho nhánh không đủ lịch sử.
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_continuity_route.py
Verified At: 2026-12-15 17:51 Asia/Saigon
Passed: `18/18` (ngoại tuyến, gồm ca BUG-03, ba tham số BUG-04 và ca dự phòng cùng provider), `5/5` ca BUG-01 ở [turn_limit_recheck](../../../../tests/integration/test_turn_limit_recheck.py), `6/6` ca ở [continuity_incident](../../../../tests/integration/test_continuity_incident.py) và `6/6` ca hạn mức trong request ở [provider_quota_in_request](../../../../tests/integration/test_provider_quota_in_request.py). B1–B9 đạt ở 249 dòng, tối đa 133 cột; chờ kiểm lại [B10](../../../../docs/backend/ROUTING-FIX-STATUS-0.8.15.md#nhật-ký-bàn-giao) trên cây tích hợp sạch. Chưa thử trên upstream thật.

Honor pre-expanded gates and stop barriers while looking ahead for independent domains. Limit awaitable work before semantic output, avoid credential mutations for local timeouts and quarantine structured loops within this request. Preserve original attempt trace and native terminal cause.

Refresh the cache guard before entering a candidate, including backup checks, in case another request completed since selection.

BUG-02 · `eligible_candidate` và `has_backup` dùng chung cách chọn key theo issuer sau gate, hạn mức, danh sách loại và pause. Đồng bộ `initial_cred` với `credentials[0]` trước khi tạo cursor kể cả khi số key không đổi. Dò dự phòng chỉ xét key sẽ được chọn, không chiếm probe, ghi pause hay gửi HTTP. Giữ thứ tự leg, rào `turn_limit → stop` và chính sách replay.

BUG-01 · `resend_gate` kiểm lại hạn mức provider, cửa sổ leg và key đích ngay trước lần gửi lại sau backoff. Bị chặn thì ghi `gate_blocked` kèm `cred_id` đích, trả payload `session_turn_limit_exceeded` khi leg bật `stop`/`return_400` và để executor chuyển leg trong các trường hợp còn lại. Không trừ lượt gửi, không quay lại key đầu.

BUG-03 · `has_backup` duyệt theo thứ tự dây. Nếu một leg còn key sau gate nhưng tất cả đều đang pause, loại provider đó khỏi phần còn lại của lần dò. Leg bị gate chặn hoặc hết key do danh sách loại không làm mất những leg khác cùng provider. Vẫn xét `turn_limit → stop` trước khi bỏ qua provider, loại domain có loop và giữ quy tắc issuer. Dò dự phòng cho thời gian và lượt gửi cuối không thay đổi `replay.paused`, `delay`, lượt gửi hay quyền probe.

BUG-04 · `exclude` ghi provider vào tập `replay.quota_paused` khi `ErrorScriptDecision.failure_kind` là `provider_quota_exhausted`. `has_backup` và `eligible_candidate` đọc cùng tập đó nên bỏ qua mọi leg anh em của provider vừa hết hạn mức trong phần còn lại của request, kể cả leg chỉ có một key. Pause chỉ sống trong request: hạn mức đã lưu ở `providers.quota_exhausted_until` tự chặn request sau, nên không đọc lại thời hạn ở đây. Không phạt key, không đổi `AttemptFailure`, `loop_evidence`, thứ tự leg hay quyền probe.

0.8.32 · Dò dự phòng qua `can_backup()`/`context()` có thể dựng thử bản hạ cấp cold-resume của `replay_route` nhưng không phát `NH_REPLAY_DEGRADED`; sự kiện chỉ phát tại `prepare()` khi bản hạ cấp thật sự được gửi. Pause/quota của provider (BUG-03/04) vẫn loại trừ tuyến dự phòng như cũ, kể cả khi có payload hạ cấp.

P07 chỉ áp trần gửi riêng khi dùng `StreamRecoveryBudget` tương thích. `StreamBuffer` của hồ sơ mới không thay trần `RequestBudget`.

0.8.2 P04: reserve-aware primary cutoff respects the effective first-content and provider/leg cap. A too-short capped window fails before dispatch; no valid backup means no reserve subtraction.

0.8.3 P05: reserve the last stream dispatch for an eligible independent provider after a sticky retry. When only one additional send is possible, prioritize the first sticky retry and report the missing backup slot. Preserve stop barriers, issuer restrictions and time pressure.
