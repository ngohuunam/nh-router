# ATOM: L3_protocol_bridge/stream_precommit_shield

Status: APPROVED
Layer: L3_protocol_bridge
Tx: owner
CLI: none | Tool: none
Test File: tests/atoms/test_L3_stream_precommit_shield.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Lá chắn đệm SSE trước khi cam kết byte đầu tiên (`PreCommitSseShield`) và bộ kết thúc hậu-byte (`finalize_post_byte_stream_outcome`) cho luồng SSE trực tiếp 4 giao thức (`openai_responses`, `openai`, `anthropic`, `gemini_v1beta`), hỗ trợ cả `tap_mode=True` và `tap_mode=False`:
- Đệm các frame vòng đời không nội dung (`response.created`, `response.in_progress`, `output_item.added`, `content_part.added`, `output_text.done`, `content_part.done`, `output_item.done`, `codex.rate_limits`, `codex.response.metadata`, `responsesapi.websocket_timing`, Anthropic `message_start`/`content_block_start`/`content_block_stop`/`ping`, OpenAI role-only/empty delta, Gemini empty candidate), delta rỗng/chỉ khoảng trắng, và delta văn bản mở đầu dạng JSON lỗi (`{"error"` / `{"code"`) trong giới hạn `max_frames`/`max_bytes`; giữ nguyên Anthropic `event: ping` trong `_buf` để bảo toàn byte-exact Tap Mode (`RC09`), còn các frame nhịp tim non-standard (`keepalive`, `heartbeat`) hoặc SSE comment `:...` thuần túy khi chưa commit được bỏ qua trực tiếp (trả `b""`, không lưu `_buf`, không tính vào `max_frames`/`max_bytes`).
- Xả ngay lập tức toàn bộ bộ đệm + frame hiện tại ở delta nội dung/reasoning/tool_call thật đầu tiên hoặc khi chạm ngưỡng đệm (độ trễ bằng 0 cho luồng khỏe mạnh); sau khi đã commit, `keepalive`/`heartbeat` được truyền thẳng nguyên vẹn.
- Cho phép giữ `bytes_yielded == 0` khi `response.failed` / `event: error` đến sau khúc dạo đầu không nội dung / `keepalive` / lỗi giả trong delta, kích hoạt `StreamPreByteFailure` để `upstream_http_executor` retry/failover sạch sẽ.
- Với luồng hậu-byte (`finalize_post_byte_stream_outcome(..., duration_s=...)`), khi `stream_ok=True` truyền `duration_s` xuống `record_mid_stream_success` (tool-call ngắn `< 60s` không xóa lịch sử rớt long-stream); khi `stream_ok=False` chạy reactive turn-limit, thực thi `step_error_script` (`custom_rules` / `stream_error`) & lưu biến đổi key qua `persist_script_mutations` (không retry luồng đã commit), ghi nhận cửa sổ trượt `record_mid_stream_failure` (phát `NH_STREAM_BURST_COOLDOWN` khi vượt ngưỡng), và trả `(script_action, error_code, error_wire_shape, final_status)` đầy đủ cho `AttemptTrace` & `NH_WIRE_TRACE`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `PreCommitSseShield(max_frames: int = 16, max_bytes: int = 4096)` với `.committed`, `.buffered_count`, `.accept(chunk: bytes) -> bytes`, `.flush() -> bytes`, `.discard() -> None`
- `finalize_post_byte_stream_outcome(..., duration_s: float | None = None) -> tuple[str, str, Any, int]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Không bao giờ mất frame nội dung/vòng đời trên luồng 200 hợp lệ: `flush()` luôn trả toàn bộ frame còn trong đệm khi stream kết thúc sạch.
- Client tự ngắt (`aborted=True`, HTTP `499`) không phạt key và không ghi nhận `record_mid_stream_failure`.
- Không thay đổi DDL SQLite; toàn bộ burst cooldown chạy trong RAM qua `L2_domain/stream_health_guard`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_stream_precommit_shield.py`
- Passed: `8/8` PASS (`2026-11-27`, `atom.py`: `248` lines)
