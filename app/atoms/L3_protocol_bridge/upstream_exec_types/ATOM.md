# ATOM: L3_protocol_bridge/upstream_exec_types

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_upstream_exec_types.py
Verified At: 2026-12-14 06:20 Asia/Saigon
Passed: `4/4` (offline only, no rollout)

## 1. Trách Nhiệm Nguyên Tử
ExecutionOptions.continuity giữ chung RequestBudget xuyên các lần replace, mặc định None cho caller cũ.
Định nghĩa kiểu dữ liệu thực thi upstream (`ExecutionOptions`, `AttemptTrace` kèm `warnings`, `error_code` & `error_wire_shape`, `OpenUpstreamStream`, `StreamConsumerResult` kèm `error_wire_shape`, `wire_trace`, `error_class` & `terminal_error`, `UpstreamExecutionOutcome` kèm `error_wire_shape` & `stream_wire_trace`, `StreamConcurrencyError`) và semaphore điều phối luồng SSE đồng thời (`acquire_stream_slot`, `get_active_stream_count`, `reset_stream_semaphores`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `ExecutionOptions.unified_stream_errors: bool = False` là lựa chọn nội bộ dành cho stream của hồ sơ mới. P06 chưa thay selector, cấu hình hoặc mặc định của bridge.
- `StreamConcurrencyError`, `ExecutionOptions`, `AttemptTrace`, `OpenUpstreamStream`, `StreamConsumerResult`, `UpstreamExecutionOutcome`
- `get_active_stream_count`, `reset_stream_semaphores`, `acquire_stream_slot`

- `ExecutionOptions.snapshot_store` optional (`0.6.1`) carries the request's snapshot publisher through execution to credential refresh; default `None` preserves synthetic callers.
- `ExecutionOptions.stream_recovery_policies: tuple[Any, ...] | None = None` (mỗi phần tử phải là `StreamRecoveryPolicy` đã validate): `None` đọc `NH_STREAM_RECOVERY_POLICIES` (mặc định `[]`); `()` vô hiệu hóa policy cho caller này. Policy chọn theo client/leg đầu đủ gate/provider/usable credential và chỉ bật cho streaming.
- `ExecutionOptions.stream_recovery_budget: Any = None` mang `StreamRecoveryBudget | None` nội bộ, do bridge tạo một lần và truyền qua `replace(opts, ...)` cho toàn bộ attempts; không tạo budget mới khi retry/fallback. Budget tồn tại thì force buffering, tắt RC11 và áp deadline/byte/dispatch limits; `None` giữ đường live/JSON thông thường. Xem [STREAM-RECOVERY](../../../../docs/backend/STREAM-RECOVERY.md).

## 3. Bất Biến & Các Trường Hợp Lỗi
- `OpenUpstreamStream.aclose()` giải phóng stream và slot semaphore idempotent; timeout slot ném `StreamConcurrencyError` (`503`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_upstream_exec_types.py`
- Passed: `4/4` PASS (`2026-11-25`, `atom.py`: `247` lines)


## Buffered recovery verification (0.7.7)
Passed: `4/4`. Atom tests passed in the final 106-test owned regression run (2026-12-06); Final architecture guard: 9 passed, 1 deselected (B10 excluded for parent-authorized version/UI build), 30.48s at 2026-12-06 19:23 Asia/Saigon. Initial new-atom imports were RED before implementation. Synthetic streams, MockTransport and isolated SQLite only; no paid/live requests or process changes.
