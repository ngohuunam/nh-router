# ATOM: L3_protocol_bridge/sse_event_hub

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_sse_event_hub.py
Verified At: 2026-11-23 06:32

## 1. Trách Nhiệm Nguyên Tử
Hub phát sóng SSE an toàn đa luồng & đa event-loop (`ALLOWED_SSE_EVENTS`: `connected`, `snapshot_reloaded`, `routing_committed`, `request_logged`), hàng đợi drop-oldest khi đầy, keep-alive `10s`, và đóng sạch (`SseHub.close()`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `ALLOWED_SSE_EVENTS`, `SSE_KEEPALIVE_SEC`, `SseHub` (`subscribe`, `unsubscribe`, `broadcast`, `close`, `stream_events`)

## 3. Bất Biến & Các Trường Hợp Lỗi
- Event ngoài `ALLOWED_SSE_EVENTS` ném `ValueError`.
- `close()` đánh dấu `_closed = True` và gửi `None` đánh thức tất cả subscriber.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_sse_event_hub.py`
- Passed: `2/2` PASS (`atom.py`: `112` lines)
