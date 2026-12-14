# ATOM: L3_protocol_bridge/stream_live_sse

Status: APPROVED
Layer: L3_protocol_bridge
Tx: owner
CLI: none | Tool: none
Test File: tests/atoms/test_L3_stream_live_sse.py
Verified At: 2026-12-14 Asia/Saigon
Passed: `39/39` (P08, ngoại tuyến)

## 1. Trách Nhiệm Nguyên Tử
Generator SSE trực tiếp (`iter_live_sse_stream`, Tap Mode `RC09`): chụp `(own_ctx, own_col, own_secs)` ngay khi vào generator (khi `_prime_live` gọi `__anext__()` trong ngữ cảnh correlation của request) và luôn bind lại `bind_log_context(own_ctx, collector=own_col, active_secrets=own_secs)` kèm truyền tường minh `trace_id=own_ctx.trace_id` trong `finally:` để ngay cả khi bị GC gọi `aclose()` trực tiếp dưới ContextVar `None` hoặc của request khác cũng giữ đúng `trace_id`/`NH_WIRE_TRACE` và không đánh cắp collector request khác; kiểm tra `has_explicit_non_sse_content_type` trước `create_stream_translator(..., verify_outbound=True)` (đọc body, ném `StreamPreByteFailure` 502 kèm `sse_non_sse_content_type` và redacted `error_wire_shape`), tách từng dòng LF và đệm qua `PreCommitSseShield` trước byte đầu tiên (giữ các frame vòng đời không nội dung, bỏ qua nhịp tim `keepalive`/`heartbeat` trước commit không ngốn trần `max_frames`, delta rỗng/khoảng trắng và JSON lỗi mở đầu để `response.failed` giữ trạng thái pre-byte và failover sạch sẽ; xả ngay trên nội dung thật đầu tiên hoặc khi kết thúc sạch), giữ nguyên blank-line terminator `\n\n` trên `err_hit` và luôn chạy `tr.finalize()` kích hoạt 4-stage wire trace + SSE Self-Heal, bảo toàn ranh giới `\n\n` trước `format_terminal_sse_error` khi cắt cụt trên `pending`, ném `StreamPreByteFailure` (kèm `warnings=tuple(tr.warnings)` & `wire_trace`) khi `bytes_yielded == 0`, phát frame lỗi SSE đã redact secret nếu lỗi sau byte đầu, chạy `finalize_post_byte_stream_outcome(..., duration_s=...)` trong `finally:` (cập nhật reactive turn-limit, `step_error_script`, adaptive burst cooldown `NH_STREAM_BURST_COOLDOWN` nhận biết thời lượng luồng `< 60s`, và lấy `script_action`/`error_code`/`error_wire_shape`/`final_st` gồm `504` khi timeout), truyền `error_wire_shape` vào `record_wire_trace_event` & `merge_live_attempt_traces`, phát cảnh báo qua `emit_attempt_bridge_warnings`, và flush log qua `ShieldedLogFlusher` trong `CancelScope(shield=True)`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Với upstream Responses, kết thúc đọc sau ranh giới frame terminal hợp lệ. Chỉ phát `response.incomplete` khi đó là terminal của giao thức, không ghép thêm lỗi hay completion. Với các giao thức khác vẫn đọc đến tín hiệu kết thúc theo SDK.
- `async def iter_live_sse_stream(...) -> AsyncIterator[bytes]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Mỗi lần thử dùng `StagedSidecar` riêng. Chỉ ghi sidecar khi stream hoàn thành thành công và `open_stream.aclose()` đã trả về bình thường.
- Khi bộ dịch đã xác nhận `terminal_error`, dừng đọc upstream ngay cả khi còn thiếu dòng trống. Giữ `Retry-After` qua formatter và ghi lỗi tạm dừng cache bằng mã có cấu trúc. Nếu EOF chỉ còn dòng `event: error` dở dang thì chỉ phát một lỗi cắt ngang.
- P08: với hồ sơ stream mới, log sau commit chỉ giữ metadata lỗi. Không chép thông báo upstream vào log request và attempt. Giữ nguyên terminal SSE gửi client. Phân biệt hủy do hạn gửi của HTTP (504) với client ngắt (499).
- Ghi một mẫu `cache_hit_guard` từ usage khi stream hoàn tất thành công, kể cả khi không bật ghi log. Không ghi cho stream lỗi hoặc cắt ngang.
- `continuity` theo dõi byte đầu upstream và tiến độ thực trên dữ liệu sau dịch. Trước byte gửi đi, bridge quản lý timeout của lần thử. Sau byte đầu, chỉ nội dung, suy luận, tool và hoàn tất mới cập nhật tiến độ. Heartbeat và prelude vượt trần shield vẫn chịu deadline nội dung đầu tiên.
- Quá hạn sau byte đầu phải đóng upstream, phát đúng một lỗi SSE bản địa, ghi 504 trong context gốc, không phạt key. Không phát completion giả hay retry.
- Pre-byte status phân loại chỉ từ các field `code/type/status_code/status/http_status`, rồi fallback `extract_sse_error_status`. Không quét message: outer `upstream_error` với JSON `invalid_request_error` trong message giữ 502; explicit auth/quota/policy/invalid giữ 401/429/400. Message/cause đầy đủ vẫn được redact và lưu. Post-byte formatter và buffered policy giữ shared classifier đầy đủ.
- Post-byte terminal failures suppress bridge failed/error frames and finalize success tails, emitting exactly one native error via `stream_terminal_error`; preserve all prior reasoning/text deltas, redacted cause, original terminal log metadata and sequence warnings. Tap false/true obey the same contract. No stream replay after bytes are emitted.
- Cấm yield `tail` giả khi `not tr.is_complete`; mọi nhánh `bytes_yielded == 0` đều truyền đầy đủ `warnings=tuple(tr.warnings)`.
- Khi chunk đầu tiên chứa cả event nội dung lẫn `event: error` / `terminal_error`, bắt buộc phát các event nội dung trước (khiến `bytes_yielded > 0`), chặn `StreamPreByteFailure` failover và ghi `final_error` (`stream_error`, `total_tokens=0`).
- Luôn giữ cách ly `LogCorrelationContext` & `RequestEventCollector` theo đúng request gốc trong `finally:`, không bao giờ để `trace_id=""` hoặc ghi/rút nhầm sự kiện từ request đồng thời khác.

## 4. Kết Quả Kiểm Chứng
- 2026-12-14, `39/39` ca riêng và `12/12` ca trong `tests/integration/test_sse_boundaries.py` đạt. Kiểm tra lỗi sau tool với `Retry-After`, lỗi cắt dở, đóng upstream và sidecar khi giải phóng thất bại. Chưa kiểm chứng trên kết nối thật.
- Passed: `39/39` trong cụm `61 passed, 1 deselected` (B10 tách riêng vì đồng bộ UI). Lệnh tại [stream_progress](../stream_progress/ATOM.md). Đã kiểm tra tap/replay, chờ đọc treo sau nội dung, prelude vượt 4096 byte, heartbeat và hết hạn trước khi phát. Chưa kiểm chứng live.
- 0.7.9 (2026-12-07): `C:/Python314/python.exe -m pytest -q tests/atoms/test_L3_stream_precommit_shield.py tests/atoms/test_L3_stream_live_sse.py tests/atoms/test_L3_stream_terminal_error.py tests/atoms/test_L3_stream_recovery_budget.py` → **128 passed, 5.84s**. Giữ nguyên regression assertion 502 và explicit denial cases. Chưa verify: upstream/client live hoặc rollout.
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_stream_live_sse.py`
- Passed: `34/34` live cases in the three-file classifier/budget/live command documented in [stream_terminal_error](../stream_terminal_error/ATOM.md) → **109 passed in 6.57s** (2026-12-07). No production change in this atom for 0.7.8; shared classifier fixes exact top-level `event:error` in tap/replay. Tests retain reasoning +120 text deltas, original upstream_code/redacted cause, sequence warning and no `[DONE]`/completion. Added quota/invalid cause preservation after late ReadError, pre-byte and committed, both modes.
- Historical baseline `0.7.7`: `22/22` live and `40/40` terminal cases (`2026-12-06`, `atom.py`: `250` lines).
- RED before implementation: tap=false kept `upstream_error`; tap=true leaked raw `response.failed`. Full reasoning +120 text deltas, one failed terminal, redaction, no successful completion, final-error/zero-billing, and persisted sequence regression now pass for both modes.
- RED cleanup edge: 4/4 post-byte auth/policy +partial terminal+ReadError falsely became server; fixed by retaining confirmed cause. Pre-byte policy status RED 2/8 then classifier/helper retained 400 and metadata. Installed SDK independently verified SERVER/AUTH/QUOTA/INVALID_REQUEST mapping without modifying Harness/SDK.
- Limit: bridge `client_res` observer describes pre-router emitted frames; persisted upstream sequence warning and original redacted cause remain intact. Router normalized terminal is independently validated by offline SDK tests.
- Ghi chú `0.7.5`: tạo shield với `tap_mode=(rb.up_proto == inbound.src_proto) and not tx.tool_alias_map` để telemetry `NH_STREAM_PRECOMMIT_COMMITTED` gắn đúng nhánh tap/translate; `finalize_post_byte_stream_outcome` nay import từ `L3_protocol_bridge/stream_post_byte_outcome`.
