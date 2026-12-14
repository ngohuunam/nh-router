# ATOM: L3_protocol_bridge/stream_post_byte_outcome

Status: APPROVED
Layer: L3_protocol_bridge
Tx: owner
CLI: none | Tool: none
Test File: tests/atoms/test_L3_stream_post_byte_outcome.py
Verified At: 2026-12-14 (offline)

## 1. Trách Nhiệm Nguyên Tử
Bộ kết thúc hậu-byte (`finalize_post_byte_stream_outcome`) cho luồng SSE trực tiếp đã commit byte đầu tiên trên 4 giao thức (`openai_responses`, `openai`, `anthropic`, `gemini_v1beta`). Atom được tách khỏi `L3_protocol_bridge/stream_precommit_shield` (0.7.5) để lá chắn đệm thuần túy giữ trần `B1` `250` dòng:
- Khi `stream_ok=True`: ghi nhận thành công credential (`persist_credential_success`), lượt (`note_turn_success`) và `record_mid_stream_success(..., duration_s=...)` — tool-call ngắn `< 60s` không xóa lịch sử rớt long-stream; trả `("", "", None, 200)`.
- Khi client tự ngắt (`aborted=True`): trả `("", "", None, 499)`, không phạt key, không ghi `record_mid_stream_failure`.
- Khi router hết ngân sách (`err_cls="router_deadline"`), trả `("stop", "router_deadline", None, 504)` và giữ nguyên trạng thái credential, turn-limit và burst.
- Khi terminal xác nhận `openai_low_cache_paused`, tạm dừng đúng thế hệ credential trong RAM, trả `stop`/429, không tăng streak hoặc burst. Probe chỉ được xác nhận thành công sau khi stream hoàn tất.
- Nếu `classify_evidence` xác nhận vòng lặp định tuyến upstream, giữ lỗi terminal, dừng sau commit và bỏ qua streak/burst của key.
- Khi lỗi giữa luồng: chạy reactive turn-limit (`classify_and_record_turn_failure` với `sse_terminal=True`), ghép `classify_upstream_failure`, khớp `custom_rules` (`match_custom_error_rule`) và thực thi `step_error_script` (`persist_script_mutations` — không retry luồng đã commit), ghi cửa sổ trượt `record_mid_stream_failure` (phát `NH_STREAM_BURST_COOLDOWN` khi chạm ngưỡng), rồi trả `(script_action, error_code, error_wire_shape, final_status)` cho `AttemptTrace` & `NH_WIRE_TRACE`.
- Thứ tự ưu tiên mã trạng thái: `504` khi `err_cls == "timeout"`, ngược lại lấy `extract_sse_error_status(terminal_error)` nếu trong `400..599`, còn lại `502`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `finalize_post_byte_stream_outcome(open_stream: OpenUpstreamStream, *, session_id: str, turn_id: str, turn_source: str, db_path: DbPath | None, stream_ok: bool, aborted: bool = False, err_cls: str = "stream_error", terminal_error: Mapping[str, Any] | None = None, err_msg: str = "", ts: float | None = None, duration_s: float | None = None) -> tuple[str, str, Any, int]`
- Trả 4-tuple `(script_action, error_code, error_wire_shape, final_status)`; `error_wire_shape` là dict phẳng từ `summarize_upstream_error` (có `body_kind`, `body_len`, `dst_proto`, `error_code`, …).

## 3. Bất Biến & Các Trường Hợp Lỗi
- Không bao giờ gửi lại (retry) một luồng đã commit byte đầu; chỉ áp error script và quyết định `next_leg` / `stop` cho lượt kế tiếp.
- `sanitize_error_message(..., known_secrets=open_stream.known_secrets)` chạy trước mọi đường ghi log/DB/wire shape → zero-secret.
- Sự kiện chẩn đoán phát ở atom này mang `source="stream_post_byte_outcome"` (`NH_ES_CUSTOM_RULE_MATCHED`, `NH_STREAM_BURST_COOLDOWN`) để phân biệt với sai lệch trước byte.
- Không thay đổi DDL SQLite; burst cooldown chạy trong RAM qua `L2_domain/stream_health_guard`.

## 4. Kết Quả Kiểm Chứng
- Passed: `8/8` trong cụm `61 passed, 1 deselected` (B10 tách riêng vì đồng bộ UI). Lệnh tại [stream_progress](../stream_progress/ATOM.md). Ba lần liên tiếp hết hạn hoặc nhận `request_loop_detected` không gây cooldown hay tăng streak. Chưa kiểm chứng live.
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_stream_post_byte_outcome.py`
- Passed: `6/6` PASS (`2026-12-03`, `atom.py`: `91` lines)
- Ghép cụm: `tests/atoms/test_L3_stream_post_byte_outcome.py + tests/atoms/test_L3_stream_precommit_shield.py` → `20/20` PASS trong `2.64s`.
