# ATOM: L3_protocol_bridge/stream_live_sse

Status: APPROVED
Layer: L3_protocol_bridge
Tx: owner
CLI: none | Tool: none
Test File: tests/atoms/test_L3_stream_live_sse.py
Verified At: 2026-11-25

## 1. Trách Nhiệm Nguyên Tử
Generator SSE trực tiếp (`iter_live_sse_stream`, Tap Mode `RC09`): kiểm tra `has_explicit_non_sse_content_type` trước `create_stream_translator(..., verify_outbound=True)` (đọc body, ném `StreamPreByteFailure` 502 kèm `sse_non_sse_content_type` và redacted `error_wire_shape`), tách từng dòng LF và đệm theo event SSE hoàn chỉnh để không làm mất frame nội dung đứng trước `terminal_error` khi TCP gộp chunk (`aiter_bytes()`), giữ nguyên blank-line terminator `\n\n` trên `err_hit` và luôn chạy `tr.finalize()` kích hoạt 4-stage wire trace + SSE Self-Heal, bảo toàn ranh giới `\n\n` trước `format_sse_error_event` khi cắt cụt trên `pending`, ném `StreamPreByteFailure` (kèm `warnings=tuple(tr.warnings)` & `wire_trace`) chỉ khi `bytes_yielded == 0`, phát frame lỗi SSE đã redact secret nếu lỗi sau byte đầu, ghi HTTP `504` khi mid-stream `err_cls == "timeout"`, gộp `tr.warnings` & phát cảnh báo theo từng attempt qua `merge_live_attempt_traces` + `emit_attempt_bridge_warnings`, và flush log qua `ShieldedLogFlusher` trong `CancelScope(shield=True)`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `async def iter_live_sse_stream(...) -> AsyncIterator[bytes]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Cấm yield `tail` giả khi `not tr.is_complete`; mọi nhánh `bytes_yielded == 0` đều truyền đầy đủ `warnings=tuple(tr.warnings)`.
- Khi chunk đầu tiên chứa cả event nội dung lẫn `event: error` / `terminal_error`, bắt buộc phát các event nội dung trước (khiến `bytes_yielded > 0`), chặn `StreamPreByteFailure` failover và ghi `final_error` (`stream_error`, `total_tokens=0`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_stream_live_sse.py`
- Passed: `9/9` PASS (`2026-11-25`, `atom.py`: `240` lines)
