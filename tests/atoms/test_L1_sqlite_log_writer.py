"""Unit tests for L1_persistence/sqlite_log_writer."""
from __future__ import annotations

import asyncio
from pathlib import Path

from app.atoms.L0_foundation.log_correlation import utc_iso_ms
from app.atoms.L1_persistence.repo_logs_diagnostics import query_diagnostic_events, query_system_events
from app.atoms.L1_persistence.repo_logs_query import get_request_detail
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_log_writer import (
    AsyncSqliteLogWriter,
    get_active_log_writer,
    register_loop_writer,
    run_wal_checkpoint_autocommit,
    write_system_event_sync,
)
from app.atoms.L1_persistence.sqlite_tx import read_connection


def test_async_writer_post_commit_sse_backpressure_and_registry(tmp_path: Path) -> None:
    db = tmp_path / "writer.db"
    init_database(db)

    async def _run() -> tuple[list[dict], int, int]:
        loop = asyncio.get_running_loop()
        writer = AsyncSqliteLogWriter(db, maxsize=20, batch_size=8, flush_interval_ms=40, known_secrets=("mysec99",))
        await writer.start()
        register_loop_writer(loop, writer)
        assert get_active_log_writer() is writer

        seen_sse: list[dict] = []
        committed_on_cb: list[bool] = []

        def _on_logged(ev: dict) -> None:
            seen_sse.append(ev)
            with read_connection(db) as rconn:
                row = get_request_detail(rconn, ev["data"]["request_id"])
                committed_on_cb.append(row is not None and row["id"] == ev["data"]["id"])

        ok_req = writer.enqueue_request_bundle(
            {"request_id": "req-w1", "trace_id": "trc-w1", "session_id": "s1", "turn_id": "t1", "status_code": 200},
            attempts=[{"attempt_no": 1, "attempt_uid": "req-w1:a1", "leg_id": "L1", "status_code": 200}],
            diagnostic_events=[{
                "ts_utc": utc_iso_ms(), "severity": "WARNING", "category": "response_drift",
                "event_code": "response_unexpected_shape", "source": "pb", "request_id": "req-w1",
                "trace_id": "trc-w1", "attempt_no": 1, "message_redacted": "leak mysec99",
            }],
            on_request_logged=_on_logged,
        )
        assert ok_req is True
        fut = loop.create_future()
        assert writer.enqueue_request_bundle(
            {"request_id": "req-w2", "trace_id": "trc-w2", "session_id": "s1", "turn_id": "t2", "status_code": 200},
            done_fut=fut,
        ) is True
        pk2 = await asyncio.wait_for(fut, timeout=2.0)
        assert isinstance(pk2, int) and pk2 > 0
        with read_connection(db) as rconn:
            assert get_request_detail(rconn, "req-w2") is not None
        writer.enqueue_system_event({
            "severity": "INFO", "category": "lifecycle", "event_code": "NH_SYS_STARTUP", "component": "main"
        })

        stats = await writer.flush_and_close(timeout_s=5.0)
        register_loop_writer(loop, None)
        assert get_active_log_writer() is None
        assert committed_on_cb == [True]
        return seen_sse, stats["flushed"], stats["dropped"]

    sse_events, flushed, dropped = asyncio.run(_run())
    assert len(sse_events) == 1 and sse_events[0]["data"]["id"] > 0
    assert flushed >= 2 and dropped == 0

    with read_connection(db) as rconn:
        diags = query_diagnostic_events(rconn, request_id="req-w1")
        assert diags["total"] == 1
        assert "mysec99" not in diags["items"][0]["message_redacted"]
        assert diags["items"][0]["request_attempt_id"] is not None
        assert query_system_events(rconn, event_code="NH_SYS_STARTUP")["total"] == 1


def test_async_writer_backpressure_and_sqlite_error_non_fatal(tmp_path: Path) -> None:
    db = tmp_path / "bp.db"
    init_database(db)

    async def _run() -> int:
        writer = AsyncSqliteLogWriter(db, maxsize=16, batch_size=16, flush_interval_ms=5000)
        await writer.start()
        # Fill 13 of 16 slots with WARNING (85% of 16 = 13 -> DEBUG/INFO drop, WARNING accepted until full)
        for i in range(13):
            assert writer.enqueue_system_event({"severity": "WARNING", "event_code": f"W{i}", "component": "t"}) is True
        assert writer.enqueue_diagnostic_event({"severity": "DEBUG", "event_code": "D_DROP", "source": "t"}) is False
        assert writer.dropped_count == 1
        await writer.flush_and_close(timeout_s=5.0)
        return writer.dropped_count

    assert asyncio.run(_run()) == 1

    # Sync helper & non-fatal failure on invalid DB path
    assert write_system_event_sync(db, {"severity": "ERROR", "event_code": "NH_TRAY_CRASH", "component": "tray"}) is True
    assert write_system_event_sync(tmp_path / "missing_dir_xyz" / "bad" / "\0bad.db", {"event_code": "X"}) is False

    chk = run_wal_checkpoint_autocommit(db, mode="TRUNCATE")
    assert len(chk) == 3 and chk[0] == 0


def test_flush_and_close_full_queue_and_cancelled_worker_resolves_futures(tmp_path: Path) -> None:
    db = tmp_path / "full_q.db"
    init_database(db)

    async def _run_full() -> tuple[dict[str, int], bool]:
        w = AsyncSqliteLogWriter(db, maxsize=16, batch_size=4, flush_interval_ms=50)
        await w.start()
        for i in range(16):
            assert w.enqueue_system_event({"severity": "ERROR", "event_code": f"E{i}", "component": "t"}) is True
        assert w._queue is not None and w._queue.qsize() == 16
        stats = await w.flush_and_close(timeout_s=5.0)
        cancelled = w._worker_task is not None and w._worker_task.cancelled()
        return stats, cancelled

    stats, was_cancelled = asyncio.run(_run_full())
    assert was_cancelled is False
    assert stats["flushed"] == 16 and stats["dropped"] == 0
    with read_connection(db) as rconn:
        assert query_system_events(rconn)["total"] == 16

    async def _run_cancel_drain() -> tuple[bool, int | None]:
        loop = asyncio.get_running_loop()
        w = AsyncSqliteLogWriter(db, maxsize=16, batch_size=4, flush_interval_ms=50)
        await w.start()
        fut = loop.create_future()
        assert w.enqueue_request_bundle({"request_id": "req-cancel-fut", "status_code": 200}, done_fut=fut) is True
        assert w._worker_task is not None
        w._worker_task.cancel()
        await w.flush_and_close(timeout_s=0.5)
        return fut.done(), fut.result() if fut.done() else -1

    done, res = asyncio.run(_run_cancel_drain())
    assert done is True and res is None

    async def _run_abnormal_exit() -> tuple[bool, int | None]:
        loop = asyncio.get_running_loop()
        w = AsyncSqliteLogWriter(db, maxsize=16, batch_size=4, flush_interval_ms=50)
        await w.start()

        async def _boom(batch: list[tuple[str, dict]]) -> None:
            raise RuntimeError("boom")

        w._flush_batch = _boom  # type: ignore[method-assign]
        fut1 = loop.create_future()
        fut2 = loop.create_future()
        w.enqueue_request_bundle({"request_id": "req-err-1", "status_code": 200}, done_fut=fut1)
        w.enqueue_request_bundle({"request_id": "req-err-2", "status_code": 200}, done_fut=fut2)
        await asyncio.sleep(0.05)
        assert w._worker_task is not None and w._worker_task.done()
        try:
            w._worker_task.exception()
        except Exception:
            pass
        await w.flush_and_close(timeout_s=0.5)
        return (fut1.done() and fut2.done()), (fut1.result() or fut2.result())

    ab_done, ab_res = asyncio.run(_run_abnormal_exit())
    assert ab_done is True and ab_res is None

