# ATOM: L3_protocol_bridge/upstream_stream_outcome

Status: APPROVED
Layer: L3_protocol_bridge
Tx: owner
CLI: none | Tool: none
Test File: tests/atoms/test_L3_upstream_stream_outcome.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Xử lý kết quả 2xx cho non-stream (`handle_non_stream_success` gom `bs_res.warnings`) và stream (`handle_stream_success` đo tổng thời gian đọc `stream_consumer` vào `prov_t.latency_ms` & `total_ms`, bảo toàn `cres.wire_trace`, gắn `.code` từ `cres.terminal_error` lên `_SseTerminalError` & suy `error_wire_shape` từ `cres.terminal_error`, truyền `warnings` vào `OpenUpstreamStream`), cùng xử lý thất bại (`handle_attempt_failure`) phân loại lỗi (giữ `stream_started=False` cho `RC09` pre-byte failover), tính `error_wire_shape` & giữ `AttemptTrace.error_code` (gồm `"turn_limit_reached"` khi `cls.failure_kind == "turn_limit_reached"` và mã lỗi từ `_SseTerminalError.code`) trước khi sanitize `HTTP >= 400`, tuần tự hóa `AttemptTrace.warnings`, bước `ErrorScriptCursor`, và ghi mutation DB (`Tx: owner`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `handle_non_stream_success(...) -> UpstreamExecutionOutcome`
- `async handle_stream_success(...) -> tuple[bool, UpstreamExecutionOutcome | None, int, str, BaseException | None, Any, dict[str, Any] | None, float]`
- `handle_attempt_failure(...) -> tuple[ErrorScriptDecision, FailureClassification, str, int, AttemptTrace]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Đảm bảo đóng `OpenUpstreamStream` khi `stream_consumer` lỗi hoặc trả kết quả không thành công.
- `SsrfBlockedError` ép `force_next_leg=True` không retry trên cùng leg; bỏ qua `record_cred_failure` với `ssrf_blocked`, `turn_limit`, `client_not_allowed`, `provider_quota_exhausted` và client `4xx` không khớp `custom_rules`; phát sự kiện `NH_ES_CUSTOM_RULE_MATCHED` khi khớp custom rule.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_upstream_stream_outcome.py`
- Passed: `3/3` PASS (`2026-11-27`, `atom.py`: `247` lines)
