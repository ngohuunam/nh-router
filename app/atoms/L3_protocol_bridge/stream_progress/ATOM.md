# ATOM: L3_protocol_bridge/stream_progress

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_stream_progress.py
Verified At: 2026-12-14 (offline)

## 1. Trách Nhiệm Nguyên Tử
`observe_semantic` ghi thời điểm đầu thấy dữ liệu có nghĩa trước khi xả bộ đệm. Chỉ `LiveProgress.observe` trên đầu ra mới đặt mốc commit cho stream trực tiếp.
Classify translated SSE frames as semantic stream progress without changing their bytes.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `event_kinds(event: str, obj: Mapping[str, Any]) -> Iterable[str]` nhận tên event và dữ liệu đã giải mã.
- `semantic_kinds(lines: Iterable[str]) -> tuple[str, ...]`; kinds are `text`, `reasoning`, `tool`, `completion`.
- `LiveProgress` kiểm tra ngân sách trước khi phát frame, quản lý timeout đọc sau byte đầu và phân biệt timeout upstream với deadline router.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Phân loại tool trong `response.output_item.added` và `response.output_item.done` theo cùng điều kiện với shield. Ghi nhận phần nội dung thật trong `content_block_start` của Anthropic.
- Lifecycle metadata, empty deltas and heartbeats are not semantic progress.
- Text/reasoning/tool/completion classification uses structured SSE data only and never rewrites frames.

## 4. Kết Quả Kiểm Chứng
- 2026-12-14, `5/5` ca riêng và `31/31` ca shield đạt, bao gồm kiểm tra chéo thời điểm phát và loại nội dung của frame.
- Command: `python -m pytest -q tests/atoms/test_L3_stream_progress.py tests/atoms/test_L3_stream_live_sse.py tests/atoms/test_L3_stream_post_byte_outcome.py tests/atoms/test_arch_guard.py -k 'not test_b10_ui_untouched' --tb=short`
- Passed: `5/5` trong cụm `61 passed, 1 deselected` (B10 tách riêng vì đồng bộ UI). Gemini live `5 passed, 52 deselected` trong `tests/integration/test_continuity_protocol.py -k 'live and gemini'`.
- Chưa verify: live upstream/client behavior.
