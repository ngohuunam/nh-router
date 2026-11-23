# ATOM: L3_protocol_bridge/stream_sse_consumer

Status: APPROVED
Layer: L3_protocol_bridge
Tx: owner
CLI: none | Tool: none
Test File: tests/atoms/test_L3_stream_sse_consumer.py
Verified At: 2026-11-23 06:32

## 1. Trách Nhiệm Nguyên Tử
Dịch phản hồi JSON non-stream (`translate_non_stream_response`, `RC07` unalias + `RC12` canonical usage), tiêu thụ stream SSE buffered (`consume_upstream_stream`, `RC08` stream-to-non-stream), và `_PrimedStreamIter` nạp trước chunk đầu.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `_PrimedStreamIter`, `translate_non_stream_response`, `consume_upstream_stream`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Luôn kiểm tra `tr.is_complete` và `tr.terminal_error is None` trước khi trả kết quả thành công; đóng `open_stream` trong `anyio.CancelScope(shield=True)`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_stream_sse_consumer.py`
- Passed: `2/2` PASS (`atom.py`: `165` lines)
