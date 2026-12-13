# ATOM: L3_protocol_bridge/upstream_attempt_io

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_upstream_attempt_io.py
Verified At: 2026-11-25

## 1. Trách Nhiệm Nguyên Tử
Chuẩn bị ngữ cảnh correlation kèm `active_secrets` đã giải mã (`bind_attempt_log_context`), đồng bộ lại `attempt_no` / `attempt_uid` sau khi `ExitStack` của `send_upstream_attempt` thoát (`sync_attempt_log_context`), chuẩn bị wire request cho từng attempt (`prepare_attempt_wire` cho cả chat 4x4 và media passthrough), phân tích phản hồi JSON non-stream (`handle_non_stream_response`) với `redact_nested_secrets` & `summarize_upstream_error`, đồng thời quản lý trạng thái & log turn limit theo prompt ở L3 (`resolve_turn_opts`, `check_cand_turn_gate` ghi `NH_TURN_LIMIT_BLOCKED` + JSONL khi bị chặn lúc failover, `note_turn_success`, `classify_and_record_turn_failure` ghi `NH_TURN_LIMIT_REACTIVE` + `LOGGER.warning`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `bind_attempt_log_context(attempt_no, leg_id, provider_id, cred, aead_key, secrets) -> Iterator[LogCorrelationContext]`
- `sync_attempt_log_context(attempt_no) -> Iterator[LogCorrelationContext | None]`
- `prepare_attempt_wire(...) -> tuple[OutboundTranslation | None, str, dict, dict, bool, str, dict, str]`
- `handle_non_stream_response(...) -> tuple[bool, dict | None, StreamConsumerResult | None, int, str, BaseException | None, dict | None]`
- `resolve_turn_opts(opts, inbound) -> ExecutionOptions`
- `check_cand_turn_gate(cand, opts, ts) -> tuple[bool, str]`
- `note_turn_success(opts, *, provider_id, leg_id, cred_id, key_fingerprint, ts) -> None`
- `classify_and_record_turn_failure(*, cand, cid, st, clean_err, net_exc, ctype, ts, opts) -> FailureClassification`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Caller nội bộ không có profile được đo theo chế độ telemetry tùy chọn, không cản prepare/refresh.
- JSON lỗi, non-object, hoặc thiếu container (`InvalidProtocolPayloadError`) trả `502` cùng `wire_shape` để failover.
- `classify_and_record_turn_failure` không bao giờ tạo cooldown/dead mutation cho key khi gặp lỗi turn limit upstream; chỉ đánh dấu `mark_turn_exhausted` trong RAM cho đúng `(session_id, turn_id)`.

- AGY-AUD-01 (`0.6.1`): `prepare_attempt_wire` chuyển tiếp `opts.db_path`/`opts.snapshot_store` cho Codex refresh owner; không dùng DB ngầm cho synthetic callers.

- `0.7.14`: `prepare_attempt_wire` ghi zero-content VISION `client_req` ngay trước và `upstream_req` ngay sau `translate_for_attempt`. Đây là snapshot chuẩn bị, chưa xác nhận network dispatch; payload sau RC11 không nằm trong phép đo. Không thay `tx`, cache identity hay xử lý lỗi. [Hợp đồng](../../../../docs/backend/VISION-REQUEST-TELEMETRY.md).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_upstream_attempt_io.py tests/atoms/test_L3_upstream_http_executor.py`
- Passed: `8/8` (`test_L3_upstream_attempt_io.py`) + `23/23` (`test_L3_upstream_http_executor.py`) PASS (`2026-11-25`, `atom.py`: `236` lines)
