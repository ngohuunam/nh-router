# ATOM: L3_protocol_bridge/stream_sse_consumer

Status: APPROVED
Layer: L3_protocol_bridge
Tx: owner
CLI: none | Tool: none
Test File: tests/atoms/test_L3_stream_sse_consumer.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Dịch phản hồi JSON non-stream (`translate_non_stream_response`, truyền `warnings=resp_warnings`, `RC07` unalias + `RC12` canonical usage), tiêu thụ stream SSE buffered (`consume_upstream_stream(..., verify_outbound=True)`, `RC08` stream-to-non-stream, kiểm tra `has_explicit_non_sse_content_type` trước `create_stream_translator` trả `502` + redacted `error_wire_shape`, bảo toàn `error_class`, redacted `terminal_error` & `wire_trace` khi lỗi), hợp nhất cảnh báo & trạng thái `AttemptTrace` cho live SSE (`merge_live_attempt_traces` gồm `script_action`, `error_code`, `error_wire_shape`), giữ tương thích `finalize_live_sse_turn_state`, `_PrimedStreamIter` nạp trước chunk đầu và khôi phục `bind_log_context(self._ctx, collector=self._collector, active_secrets=self._secrets)` trong `aclose()` (idempotent và có guard `ag_running` / `RuntimeError("already running")` chống race đóng trùng), cùng các helper `encode_sse_lines` / `sse_frame_separator`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `_PrimedStreamIter`, `translate_non_stream_response`, `consume_upstream_stream`, `merge_live_attempt_traces`, `encode_sse_lines`, `sse_frame_separator`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Luôn kiểm tra `tr.is_complete` và `tr.terminal_error is None` trước khi trả kết quả thành công; đóng `open_stream` trong `anyio.CancelScope(shield=True)`.
- `_PrimedStreamIter.aclose()` an toàn idempotent khi gọi nhiều lần hoặc khi generator bên trong đang chạy (`ag_running`), không nuốt `RuntimeError` khác.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_stream_sse_consumer.py`
- Passed: `8/8` PASS (`2026-11-27`, `atom.py`: `239` lines)
