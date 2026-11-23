# ATOM: L3_protocol_bridge/upstream_exec_types

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_upstream_exec_types.py
Verified At: 2026-11-23 09:15

## 1. Trách Nhiệm Nguyên Tử
Định nghĩa kiểu dữ liệu thực thi upstream (`ExecutionOptions`, `AttemptTrace`, `OpenUpstreamStream`, `StreamConsumerResult`, `UpstreamExecutionOutcome`, `StreamConcurrencyError`) và semaphore điều phối luồng SSE đồng thời (`acquire_stream_slot`, `get_active_stream_count`, `reset_stream_semaphores`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `StreamConcurrencyError`, `ExecutionOptions`, `AttemptTrace`, `OpenUpstreamStream`, `StreamConsumerResult`, `UpstreamExecutionOutcome`
- `get_active_stream_count`, `reset_stream_semaphores`, `acquire_stream_slot`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `OpenUpstreamStream.aclose()` giải phóng stream và slot semaphore idempotent; timeout slot ném `StreamConcurrencyError` (`503`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_upstream_exec_types.py`
- Passed: `3/3` PASS (`atom.py`: `234` lines)
