# ATOM: L1_persistence/sqlite_log_writer

Status: APPROVED
Layer: L1_persistence
Tx: owner
CLI: none | Tool: none
Test File: tests/atoms/test_L1_sqlite_log_writer.py
Verified At: 2026-11-25 00:44

## 1. Trách Nhiệm Nguyên Tử
Hàng đợi ghi nền không chặn (`AsyncSqliteLogWriter` dùng `asyncio.Queue` + `asyncio.to_thread`), hỗ trợ group-commit qua `done_fut: asyncio.Future[int | None]` để đảm bảo read-your-writes ngay tức thì khi vừa xong proxy request, gom lô ghi 1 transaction SQLite (`BEGIN IMMEDIATE`), phát callback SSE `request_logged` **strictly post-commit**, quản lý backpressure ở ngưỡng `85%`, đăng ký writer theo event loop bằng `WeakKeyDictionary` (không dùng `ContextVar`), kèm helper đồng bộ `write_system_event_sync` và `run_wal_checkpoint_autocommit` chạy ngoài `transaction()`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `AsyncSqliteLogWriter`
  - `register_loop_writer`, `get_active_log_writer`
  - `write_system_event_sync`, `run_wal_checkpoint_autocommit`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: owner`: chỉ mở `transaction(db_path)` trong luồng nền hoặc `write_system_event_sync`; `run_wal_checkpoint_autocommit` luôn chạy `PRAGMA wal_checkpoint(...)` trên kết nối autocommit ngoài `transaction()`.
- Lỗi SQLite không bao giờ làm hỏng phản hồi HTTP `200 OK` (ghi fallback ra logger và đếm `dropped_count`).
- Callback `on_request_logged` chỉ được gọi sau khi transaction SQLite đã commit thành công kèm `id = log_pk` thật.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_sqlite_log_writer.py tests/atoms/test_arch_guard.py`
- Passed: 3/3 (`test_L1_sqlite_log_writer.py`) PASS (`249` lines)
- Ghi chú: `flush_and_close` chờ tối đa đến `deadline` khi hàng đợi đầy trước khi đẩy sentinel `None`; `_resolve_pending_futs` giải phóng toàn bộ `done_fut` còn lại về `None` khi worker bị hủy hoặc thoát bất thường.
