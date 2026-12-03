# ATOM: L3_protocol_bridge/stream_live_sse

Status: APPROVED
Layer: L3_protocol_bridge
Tx: owner
CLI: none | Tool: none
Test File: tests/atoms/test_L3_stream_live_sse.py
Verified At: 2026-12-02

## 1. Trách Nhiệm Nguyên Tử
Generator SSE trực tiếp (`iter_live_sse_stream`, Tap Mode `RC09`): chụp `(own_ctx, own_col, own_secs)` ngay khi vào generator (khi `_prime_live` gọi `__anext__()` trong ngữ cảnh correlation của request) và luôn bind lại `bind_log_context(own_ctx, collector=own_col, active_secrets=own_secs)` kèm truyền tường minh `trace_id=own_ctx.trace_id` trong `finally:` để ngay cả khi bị GC gọi `aclose()` trực tiếp dưới ContextVar `None` hoặc của request khác cũng giữ đúng `trace_id`/`NH_WIRE_TRACE` và không đánh cắp collector request khác; kiểm tra `has_explicit_non_sse_content_type` trước `create_stream_translator(..., verify_outbound=True)` (đọc body, ném `StreamPreByteFailure` 502 kèm `sse_non_sse_content_type` và redacted `error_wire_shape`), tách từng dòng LF và đệm qua `PreCommitSseShield` trước byte đầu tiên (giữ các frame vòng đời không nội dung, bỏ qua nhịp tim `keepalive`/`heartbeat` trước commit không ngốn trần `max_frames`, delta rỗng/khoảng trắng và JSON lỗi mở đầu để `response.failed` giữ trạng thái pre-byte và failover sạch sẽ; xả ngay trên nội dung thật đầu tiên hoặc khi kết thúc sạch), giữ nguyên blank-line terminator `\n\n` trên `err_hit` và luôn chạy `tr.finalize()` kích hoạt 4-stage wire trace + SSE Self-Heal, bảo toàn ranh giới `\n\n` trước `format_sse_error_event` khi cắt cụt trên `pending`, ném `StreamPreByteFailure` (kèm `warnings=tuple(tr.warnings)` & `wire_trace`) khi `bytes_yielded == 0`, phát frame lỗi SSE đã redact secret nếu lỗi sau byte đầu, chạy `finalize_post_byte_stream_outcome(..., duration_s=...)` trong `finally:` (cập nhật reactive turn-limit, `step_error_script`, adaptive burst cooldown `NH_STREAM_BURST_COOLDOWN` nhận biết thời lượng luồng `< 60s`, và lấy `script_action`/`error_code`/`error_wire_shape`/`final_st` gồm `504` khi timeout), truyền `error_wire_shape` vào `record_wire_trace_event` & `merge_live_attempt_traces`, phát cảnh báo qua `emit_attempt_bridge_warnings`, và flush log qua `ShieldedLogFlusher` trong `CancelScope(shield=True)`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `async def iter_live_sse_stream(...) -> AsyncIterator[bytes]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Cấm yield `tail` giả khi `not tr.is_complete`; mọi nhánh `bytes_yielded == 0` đều truyền đầy đủ `warnings=tuple(tr.warnings)`.
- Khi chunk đầu tiên chứa cả event nội dung lẫn `event: error` / `terminal_error`, bắt buộc phát các event nội dung trước (khiến `bytes_yielded > 0`), chặn `StreamPreByteFailure` failover và ghi `final_error` (`stream_error`, `total_tokens=0`).
- Luôn giữ cách ly `LogCorrelationContext` & `RequestEventCollector` theo đúng request gốc trong `finally:`, không bao giờ để `trace_id=""` hoặc ghi/rút nhầm sự kiện từ request đồng thời khác.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_stream_live_sse.py`
- Passed: `12/12` PASS (`2026-12-03`, `atom.py`: `250` lines)
- Ghi chú `0.7.5`: tạo shield với `tap_mode=(rb.up_proto == inbound.src_proto) and not tx.tool_alias_map` để telemetry `NH_STREAM_PRECOMMIT_COMMITTED` gắn đúng nhánh tap/translate; `finalize_post_byte_stream_outcome` nay import từ `L3_protocol_bridge/stream_post_byte_outcome`.
