# ATOM: L3_protocol_bridge/upstream_stream_outcome

Status: APPROVED
Layer: L3_protocol_bridge
Tx: owner
CLI: none | Tool: none
Test File: tests/atoms/test_L3_upstream_stream_outcome.py
Verified At: 2026-12-15 Asia/Saigon
Passed: `8/8` (offline only, no rollout)

## 1. Trách Nhiệm Nguyên Tử
Xử lý kết quả 2xx cho non-stream (`handle_non_stream_success` gom `bs_res.warnings`) và stream (`handle_stream_success` đo tổng thời gian đọc `stream_consumer` vào `prov_t.latency_ms` & `total_ms`, bảo toàn `cres.wire_trace`, gắn `.code` từ `cres.terminal_error` lên `_SseTerminalError` & suy `error_wire_shape` từ `cres.terminal_error`, truyền `warnings` vào `OpenUpstreamStream`), cùng xử lý thất bại (`handle_attempt_failure`) phân loại lỗi (giữ `stream_started=False` cho `RC09` pre-byte failover), tính `error_wire_shape` & giữ `AttemptTrace.error_code` (gồm `"turn_limit_reached"` khi `cls.failure_kind == "turn_limit_reached"` và mã lỗi từ `_SseTerminalError.code`) trước khi sanitize `HTTP >= 400`, tuần tự hóa `AttemptTrace.warnings`, bước `ErrorScriptCursor`, và ghi mutation DB (`Tx: owner`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `handle_non_stream_success(...) -> UpstreamExecutionOutcome`
- `async handle_stream_success(...) -> tuple[bool, UpstreamExecutionOutcome | None, int, str, BaseException | None, Any, dict[str, Any] | None, float]`
- `handle_attempt_failure(...) -> tuple[ErrorScriptDecision, FailureClassification, str, int, AttemptTrace]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- BUG-07 (`0.8.26`): `handle_attempt_failure` nhận `failure_ts` (thời điểm nhận lỗi) từ executor; dùng mốc này cho bước Error Script (`now=`), cache-pause `record_rate_limit(now=…)` và `persist_script_mutations`, để `cooldown_until`/`Retry-After` tính từ lúc lỗi tới. Mốc đầu request `ts` giữ cho `AttemptTrace`, phân loại quota theo ngày và gate; không truyền thì `failure_ts` mặc định theo `ts`.
- `openai_low_cache_paused` đã xác nhận từ HTTP 429, gateway 502 hoặc terminal SSE giữ status gốc trong attempt và trả 429 cho client. Cập nhật thời gian tạm dừng theo thế hệ key khi nhận lỗi, chuẩn hóa `retry-after` trước khi trả executor. Không tăng streak và không lưu nội dung lỗi riêng của upstream. 429 thường cũng trả 429 và vẫn áp dụng Error Script.
- P06: khi `unified_stream_errors` bật cho stream, kiểm tra bằng chứng đã khử bí mật trước khi cắt log, dùng một bước Error Script chung cho live trước commit và buffered. Không gọi `failure_policy` cũ, không tăng streak cho lỗi bị buộc dừng hay lỗi riêng của leg. Giữ giới hạn buffer và gate của executor. Quy tắc ghi đè của buffer dưới đây chỉ áp dụng cho đường cũ.
- Preserve raw HTTP 400 on attempted loop or relay, map exhaustion to 502 and keep typed `request_loop_detected` cause. Loop never increments a credential streak. Classification reads complete bounded error evidence before truncation for logs.
- Đảm bảo đóng `OpenUpstreamStream` khi `stream_consumer` lỗi hoặc trả kết quả không thành công.
- Khi `opts.stream_recovery_budget` tồn tại, `handle_attempt_failure` gọi `budget.failure_policy(...)` sau shared classification và trước `step_error_script`, truyền `cur.key_retry_count`: thay script bằng một retry cùng `(leg_id, cred_id)` cho transient đủ điều kiện, rồi `next_leg` qua gate trong budget chung; auth/quota/policy/invalid, limit và lỗi ngoài phạm vi ép `force_stop`. Không `next_key`/cooldown từ override này, không RC11 làm đổi payload. [Hợp đồng](../../../../docs/backend/STREAM-RECOVERY.md).
- Bản vá `0.7.9` (`2026-12-07`): `handle_stream_success` giữ `_SseTerminalError` và `.code` khi có `cres.terminal_error` trước chuyển timeout. Với recovery budget, terminal evidence thắng cả numeric `504`; caller không recovery vẫn giữ chuyển `TimeoutError` khi `cres.error_class == 'timeout'` hoặc status `504`. `_SseTerminalError.terminal_error` giữ nguyên structured terminal đã redact cho budget, kể cả explicit numeric status khi không có code; không đưa status 502 mặc định của extractor vào bằng chứng. Terminal khác giữ metadata/warnings/wire trace. Shared classifier không để timeout lấn HTTP `400..499` đã xác định; buffered outward status giữ 4xx cả khi auth/quota không có `is_client_4xx`.
- `SsrfBlockedError` ép `force_next_leg=True` không retry trên cùng leg; bỏ qua `record_cred_failure` với `ssrf_blocked`, `turn_limit`, `client_not_allowed`, `provider_quota_exhausted` và client `4xx` không khớp `custom_rules`; phát sự kiện `NH_ES_CUSTOM_RULE_MATCHED` khi khớp custom rule.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_upstream_stream_outcome.py`
- Passed: `3/3` PASS (`2026-11-27`, `atom.py`: `247` lines)


## Buffered recovery verification (0.7.7)
Passed: `3/3`. Atom tests passed in the final 106-test owned regression run (2026-12-06); Final architecture guard: 9 passed, 1 deselected (B10 excluded for parent-authorized version/UI build), 30.48s at 2026-12-06 19:23 Asia/Saigon. Initial new-atom imports were RED before implementation. Synthetic streams, MockTransport and isolated SQLite only; no paid/live requests or process changes.
