# ATOM: L3_protocol_bridge/stream_sse_consumer

Status: APPROVED
Layer: L3_protocol_bridge
Tx: owner
CLI: none | Tool: none
Test File: tests/atoms/test_L3_stream_sse_consumer.py
Verified At: 2026-12-06 19:15 Asia/Saigon

## 1. Trách Nhiệm Nguyên Tử
Dịch phản hồi JSON non-stream (`translate_non_stream_response`, truyền `warnings=resp_warnings`, `RC07` unalias + `RC12` canonical usage), re-export `consume_upstream_stream` từ `L3/stream_buffered_recovery` (`RC08` stream-to-non-stream và optional recovery budget; implementation tạo translator với `verify_outbound=True`, kiểm tra non-SSE content type, staging sidecar và giữ error metadata), hợp nhất cảnh báo & trạng thái `AttemptTrace` cho live SSE (`merge_live_attempt_traces` gồm `script_action`, `error_code`, `error_wire_shape`), giữ tương thích `finalize_live_sse_turn_state`, `_PrimedStreamIter` nạp trước chunk đầu và khôi phục `bind_log_context(self._ctx, collector=self._collector, active_secrets=self._secrets)` trong `aclose()` (idempotent và có guard `ag_running` / `RuntimeError("already running")` chống race đóng trùng), cùng các helper `encode_sse_lines` / `sse_frame_separator`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `_PrimedStreamIter`, `translate_non_stream_response`, `consume_upstream_stream`, `merge_live_attempt_traces`, `encode_sse_lines`, `sse_frame_separator`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Audit 0.7.6: SDK chưa có field `chat_response_envelope` dùng mặc định `none` cho accounting JSON chuẩn. Capability opt-in vẫn qua validator của SDK, không tự bật tính năng khi SDK chưa hỗ trợ.
- JSON gateway envelope là luồng tương thích ngoài chuẩn, chỉ khi upstream `openai`, capability `chat_response_envelope=data`, và không có top-level `choices`. SDK xác thực envelope trước; router lấy usage từ body `data` đã xác thực để billing không về 0. Mặc định `none`, response chuẩn và SSE giữ nguyên. Regression: `tests/atoms/test_L3_chat_response_envelope.py` (RED trước sửa).
- `consume_upstream_stream(open_stream: OpenUpstreamStream, *, src_proto: Any, session_id: str, sidecar: Any, client_caps: Any, bridge_to_json: bool, recovery: StreamRecoveryBudget | None = None) -> StreamConsumerResult` là async re-export, không có tham số public `verify_outbound`; xem [hợp đồng consumer](../stream_buffered_recovery/ATOM.md). Consumer kiểm `tr.is_complete` và `terminal_error is None`, staging sidecar tới EOF/close thành công; deadline/byte limits dùng chung khi có recovery, cleanup lỗi/cancel tối đa 1 giây, không trả partial chunks/usage khi lỗi.
- `_PrimedStreamIter.aclose()` an toàn idempotent khi gọi nhiều lần hoặc khi generator bên trong đang chạy (`ag_running`), không nuốt `RuntimeError` khác.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_stream_sse_consumer.py tests/atoms/test_L3_chat_response_envelope.py`
- Passed: `20/20` PASS (`2026-12-03`; accounting/envelope và legacy SDK regression plus existing stream consumer coverage; `atom.py`: `246` lines).
- Lịch sử 0.7.4, targeted router guard/design run: `101 passed, 1 deselected` (`test_b10_ui_untouched`), exit `0`.


## Buffered recovery verification (0.7.7)
Passed: `8/8`. Atom tests passed in the final 106-test owned regression run (2026-12-06); Final architecture guard: 9 passed, 1 deselected (B10 excluded for parent-authorized version/UI build), 30.48s at 2026-12-06 19:23 Asia/Saigon. Initial new-atom imports were RED before implementation. Synthetic streams, MockTransport and isolated SQLite only; no paid/live requests or process changes.
