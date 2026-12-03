# ATOM: L1_persistence/sqlite_log_writer

Status: APPROVED
Layer: L1_persistence
Tx: owner
CLI: none | Tool: none
Test File: tests/atoms/test_L1_sqlite_log_writer.py
Passed: 9/9
Verified At: 2026-12-03 14:45

## 1. Trách Nhiệm Nguyên Tử
Bounded asynchronous SQLite logging with group commit, read-your-writes acknowledgement and ordered post-commit publication. Registry uses event-loop `WeakKeyDictionary`; DEBUG/INFO backpressure starts at 85%. Exported synchronous helpers support best-effort system logging and WAL checkpoint outside transactions.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `AsyncSqliteLogWriter(db_path, *, maxsize=None, batch_size=64, flush_interval_ms=200, known_secrets=())` exposes start, enqueue methods and `flush_and_close(timeout_s=5.0)`.
- `done_fut: asyncio.Future[int | None]` receives committed request PK immediately after SQL completion, before snapshot construction or callback invocation; failed persistence receives `None`.
- Exports: `AsyncSqliteLogWriter`, `register_loop_writer`, `get_active_log_writer`, `write_system_event_sync`, `run_wal_checkpoint_autocommit`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- SQLite owner transactions run in the executor; request callback work is admitted only after successful commit. Item salvage preserves valid items and does not publish failed rows.
- One FIFO publisher calls `build_live_logged_events` once per committed callback batch, then invokes callbacks in request order. The read-model atom uses one consistent revision/read transaction and caches shared aggregates per batch.
- Publication queue holds at most `maxsize` batches, each containing at most `batch_size` callback references, plus one active publication and one SQL batch awaiting admission. Saturation applies explicit backpressure after persistence acknowledgement; there is no task per request. Later SQL batches proceed while capacity remains.
- Snapshot/callback failures are logged without sensitive exception content, do not change committed acknowledgements and do not stop subsequent publications. Publication is best effort: a failed snapshot or callback is not replayed.
- Normal close drains SQL and ordered publication. Close deadline cancels the publisher and discards pending publication references, preserving already delivered commit results. Pending/uncommitted futures resolve `None` after worker cancellation/abnormal exit.
- A canceled `asyncio.to_thread` await cannot terminate its already-running SQLite read thread; its eventual return does not invoke a callback after publisher cancellation. The existing SQL executor wait remains capped separately at 0.5s after cancellation.

## 4. Kết Quả Kiểm Chứng
- RED before source fix: `C:\Python314\python.exe -m pytest -q tests/atoms/test_L1_sqlite_log_writer.py -k commit_ack` → **1 failed, 3 deselected**, exit 1, 5.63s. Assertion: `SQL committed but acknowledgement waits for snapshot`.
- GREEN: `C:\Python314\python.exe -m pytest -q tests/atoms/test_L1_sqlite_log_writer.py tests/atoms/test_arch_guard.py tests/integration/test_flying_live_contract.py tests/atoms/test_L3_stream_log_flusher.py tests/atoms/test_bugfix_0_3_8.py -k "not test_b10_ui_untouched"` → **38 passed, 1 deselected**, exit 0, 22.27s. Writer: **9/9**; architecture: **9/9**, `atom.py` **250 lines**. B10 excludes pre-existing/root-owned UI dirtiness.
- New regressions: barrier-blocked builder while SQL acknowledgement/next batch proceeds; SQL/snapshot/callback failure isolation; bounded FIFO saturation; every ordered request callback on normal drain; close deadline with a blocked async callback.
- Reproducible benchmark: `C:\Python314\python.exe scripts/benchmark-flying-log-publication.py --history 20000 --batch 64 --label before` / `--label after`, both exit 0. Python 3.14.3, Windows 11, isolated temporary SQLite, one session/turn, no limit rules or subscribers. Before: ack **27.0311231s**, publication + close **27.0312330s**. After: ack **0.0392795s**, publication + close **0.4345960s**. Both runs: **64 events / 64 flushed / 0 dropped**; ordered IDs and monotonic revisions asserted.
- Benchmark combines writer acknowledgement separation with the shared batch read-model optimization. This synthetic result is not a production SLA. No live DB, provider request, GUI launch or commit was used.
