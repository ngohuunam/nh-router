# ATOM: L3_protocol_bridge/upstream_stream_outcome

Status: APPROVED
Layer: L3_protocol_bridge
Tx: owner
CLI: none | Tool: none
Test File: tests/atoms/test_L3_upstream_stream_outcome.py
Verified At: 2026-11-23 21:52

## 1. Trách Nhiệm Nguyên Tử
Xử lý kết quả 2xx cho non-stream (`handle_non_stream_success` gom `bs_res.warnings`) và stream (`handle_stream_success` truyền `warnings` vào `OpenUpstreamStream`), cùng xử lý thất bại (`handle_attempt_failure`) phân loại lỗi, tính `error_wire_shape` & giữ `AttemptTrace.error_code` trước khi sanitize `HTTP >= 400`, tuần tự hóa `AttemptTrace.warnings`, bước `ErrorScriptCursor`, và ghi mutation DB (`Tx: owner`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `handle_non_stream_success(...) -> UpstreamExecutionOutcome`
- `async handle_stream_success(...) -> tuple[bool, UpstreamExecutionOutcome | None, int, str, BaseException | None, Any]`
- `handle_attempt_failure(...) -> tuple[ErrorScriptDecision, FailureClassification, str, int, AttemptTrace]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Đảm bảo đóng `OpenUpstreamStream` khi `stream_consumer` lỗi hoặc trả kết quả không thành công.
- `SsrfBlockedError` ép `force_next_leg=True` không retry trên cùng leg.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_upstream_stream_outcome.py`
- Passed: `2/2` PASS (`2026-11-23 21:52`, `atom.py`: `222` lines)
