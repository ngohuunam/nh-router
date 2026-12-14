# ATOM: L3_protocol_bridge/stream_precommit_shield

Status: APPROVED
Layer: L3_protocol_bridge
Tx: owner
CLI: none | Tool: none
Test File: tests/atoms/test_L3_stream_precommit_shield.py
Verified At: 2026-12-14 Asia/Saigon
Passed: `31/31` (ngoại tuyến)

## 1. Trách Nhiệm Nguyên Tử
Lá chắn đệm SSE trước khi cam kết byte đầu tiên (`PreCommitSseShield`) cho luồng SSE trực tiếp 4 giao thức (`openai_responses`, `openai`, `anthropic`, `gemini_v1beta`), hỗ trợ cả `tap_mode=True` và `tap_mode=False`, kèm telemetry zero-content về lần release bộ đệm. Từ `0.7.5`, bộ kết thúc hậu-byte `finalize_post_byte_stream_outcome` đã tách sang atom `L3_protocol_bridge/stream_post_byte_outcome`.
- Đệm các frame vòng đời không nội dung (`response.created`, `response.in_progress`, `output_item.added`, `content_part.added`, `output_text.done`, `content_part.done`, `output_item.done`, `codex.rate_limits`, `codex.response.metadata`, `responsesapi.websocket_timing`, Anthropic `message_start`/`content_block_start`/`content_block_stop`/`ping`, OpenAI role-only/empty delta, Gemini empty candidate), delta rỗng/chỉ khoảng trắng, và delta văn bản mở đầu dạng JSON lỗi (`{"error"` / `{"code"`) trong giới hạn `max_frames`/`max_bytes`; giữ nguyên Anthropic `event: ping` trong `_buf` để bảo toàn byte-exact Tap Mode (`RC09`), còn các frame nhịp tim non-standard (`keepalive`, `heartbeat`) hoặc SSE comment `:...` thuần túy khi chưa commit được bỏ qua trực tiếp (trả `b""`, không lưu `_buf`, không tính vào `max_frames`/`max_bytes`).
- Xả ngay lập tức toàn bộ bộ đệm + frame hiện tại ở delta nội dung/reasoning/tool_call thật đầu tiên hoặc khi chạm ngưỡng đệm (độ trễ bằng 0 cho luồng khỏe mạnh); sau khi đã commit, `keepalive`/`heartbeat` được truyền thẳng nguyên vẹn.
- Cho phép giữ `bytes_yielded == 0` khi `response.failed` / `event: error` đến sau khúc dạo đầu không nội dung / `keepalive` / lỗi giả trong delta, kích hoạt `StreamPreByteFailure` để `upstream_http_executor` retry/failover sạch sẽ.
- Telemetry release (chỉ một lần cho mỗi shield): sự kiện `NH_STREAM_PRECOMMIT_COMMITTED` (`severity=INFO`, `category=stream_lifecycle`, `source=stream_precommit_shield`, `field=commit_reason`) mang `commit_reason` ∈ {`non_holdable`, `frame_limit`, `byte_limit`, `frame_and_byte_limit`, `eof_flush`} cùng số đếm và loại event, TUYỆT ĐỐI không chứa nội dung prompt/delta, token, id hay header.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `PreCommitSseShield(*, max_frames: int = DEFAULT_SHIELD_MAX_FRAMES, max_bytes: int = DEFAULT_SHIELD_MAX_BYTES, tap_mode: bool | None = None)` với `.committed`, `.buffered_count`, `.buffered_bytes`, `.set_tap_mode(tap_mode: bool) -> None`, `.accept(chunk: bytes) -> bytes`, `.flush() -> bytes`, `.discard() -> None`
- Hằng export: `EVENT_COMMIT`, `REASON_NON_HOLDABLE`, `REASON_FRAME_LIMIT`, `REASON_BYTE_LIMIT`, `REASON_BOTH_LIMITS`, `REASON_EOF_FLUSH`
- Context của `NH_STREAM_PRECOMMIT_COMMITTED`: `{commit_reason, tap_mode, buffered_frames, buffered_bytes, released_frames, released_bytes, held_event_types[:32], trigger_event_types[:16]}` — chỉ chuỗi/enum/số nguyên không âm.
- `is_holdable_sse_chunk(chunk: bytes, *, lead_text: str = "") -> tuple[bool, str]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Đệm metadata rỗng, usage đơn lẻ và delta rỗng đã nhận dạng trong trần cũ. Khi frame có tool thực, kể cả `response.output_item.done` đứng riêng, xả ngay. Không ghép stream mới vào byte đã phát.
- Audit 0.7.6: tên event telemetry chỉ thuộc tập hữu hạn; mọi kiểu/chuỗi lạ thành `unknown`, không stringify payload. Luôn ưu tiên context/collector đã capture dù context hiện tại thuộc request khác.
- Không bao giờ mất frame nội dung/vòng đời trên luồng 200 hợp lệ: `flush()` luôn trả toàn bộ frame còn trong đệm khi stream kết thúc sạch.
- Telemetry tuyệt đối không đổi byte phát ra, không đổi số đếm đệm ngưỡng, không phá tiền tố prompt cache; `_record_commit` chạy SAU khi đã tính `out` và chỉ phát một lần (`self._reported`).
- Khi `flush()` xảy ra muộn ngoài context gốc (EOF), event vẫn tới được collector đã capture lúc khởi tạo qua `bind_log_context(self._own_ctx, collector=self._own_col)`; không có collector thì im lặng, byte phát ra không đổi.
- `discard()` không phát event (luồng thất bại trước byte không commit).
- Không thay đổi DDL SQLite; toàn bộ burst cooldown chạy trong RAM qua `L2_domain/stream_health_guard`.
- Context loss đã biết: khi shield được tạo ngoài context có collector và không set `tap_mode`, `tap_mode` là `null` trong telemetry — `stream_live_sse` luôn truyền cờ suy ra từ `rb.up_proto == inbound.src_proto and not tx.tool_alias_map`.

## 4. Kết Quả Kiểm Chứng
- 2026-12-14, `31/31` ca của shield và `12/12` ca trong `tests/integration/test_sse_boundaries.py` đạt. Dùng stream giả lập, dịch trực tiếp và phát lại, SQLite tạm. Chưa kiểm chứng upstream thật.
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_stream_precommit_shield.py`
- Passed: `19/19` PASS (`2026-12-03`, `atom.py`: `247` lines; gồm 5 regression audit 0.7.6).
- Regression audit: foreign-context EOF giữ owner; bốn dạng `type` tùy ý qua live tap thành `unknown` trong telemetry và byte SSE giữ nguyên.
- Lịch sử 0.7.5, ghép cụm hậu-byte: `tests/atoms/test_L3_stream_precommit_shield.py + tests/atoms/test_L3_stream_post_byte_outcome.py` → `20/20` PASS trong `2.64s`.
- Regression telemetry: `test_precommit_commit_telemetry_reports_reason_counts_and_event_types`, `test_precommit_commit_telemetry_reports_limit_and_eof_reasons`, `test_precommit_commit_telemetry_never_changes_released_bytes`, `test_precommit_commit_telemetry_survives_late_eof_flush_and_skips_discard`, `test_precommit_shield_preserves_multibyte_utf8_bytes_split_mid_character`, `test_live_sse_commit_telemetry_labels_tap_and_translating_modes` (cả `tap_mode=True` và `tap_mode=False` thật qua `create_stream_translator`).
