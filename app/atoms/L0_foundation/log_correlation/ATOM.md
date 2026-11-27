# ATOM: L0_foundation/log_correlation

Status: APPROVED
Layer: L0_foundation
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L0_log_correlation.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Cung cấp mô hình correlation ID chuẩn (`request_id`, `trace_id`, `attempt_no`, `attempt_uid`, `leg_id`, `provider_id`, `session_id`, `turn_id`, `client_id`, `stage`), cách ly ngữ cảnh đa nhiệm bất đồng bộ bằng `contextvars` (`_LOG_CTX`, `_EVENT_COLLECTOR`, `_ACTIVE_SECRETS`), và bộ đệm sự kiện theo request `RequestEventCollector` an toàn đa luồng (`threading.Lock`) có giới hạn dung lượng (`64` sự kiện, giữ `4` slot cuối cho `ERROR`), deduplication 4-tuple và tự phát `NH_EVENT_CAP_REACHED` khi tràn.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `MAX_EVENTS_PER_REQUEST`, `ERROR_RESERVE_SLOTS`, `MAX_WIRE_SHAPE_BYTES`, `MAX_ERROR_MSG_CHARS`, `MAX_EVENT_DETAIL_BYTES`
  - `utc_iso_ms(ts: float | None = None) -> str`
  - `parse_time_bound(value, *, now_ts=None, allow_negative=False) -> float` & `parse_utc_timestamp(...)` (hỗ trợ epoch, ISO-8601 UTC, và relative duration `^\d+(s|m|h|d|w)$`)
  - `sanitize_trace_id(raw: str | None, *, fallback_request_id: str = "") -> str`
  - `LogCorrelationContext` (`with_attempt(...)`, `with_fields(...)`)
  - `RequestEventCollector` (`append(...)`, `snapshot()`, `drain_with_cap_summary(...)`)
  - `bind_log_context(...)`, `get_log_context()`, `get_event_collector()`, `get_active_secrets()`, `record_context_event(...)`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `bind_log_context()` luôn reset mọi `ContextVar` trong khối `finally:` để không rò rỉ ngữ cảnh hoặc secrets giữa các coroutine/task tái sử dụng worker.
- `_ACTIVE_SECRETS` chỉ tồn tại trong bộ nhớ ngữ cảnh thực thi tạm thời, tuyệt đối không được serialize vào SQLite hay JSON log.
- `RequestEventCollector` bảo vệ toàn bộ mutation/read bằng `threading.Lock` để an toàn khi handler logging chạy từ `asyncio.to_thread(...)`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L0_log_correlation.py tests/atoms/test_arch_guard.py`
- Passed: 5/5 (`test_L0_log_correlation.py`) PASS
