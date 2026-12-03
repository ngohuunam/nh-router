"""Unit tests for L1_persistence/sqlite_log_writer."""
from __future__ import annotations

import asyncio
import threading

import pytest
import app.atoms.L1_persistence.sqlite_log_writer.atom as writer_atom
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


def test_commit_ack_and_next_batch_are_independent_of_publication(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = tmp_path / 'publication.db'
    init_database(db)
    entered, release = threading.Event(), threading.Event()
    from app.atoms.L1_persistence.repo_logs_live import build_live_logged_event as original

    def slow_single(*args, **kwargs):
        entered.set()
        assert release.wait(5), 'test did not release snapshot builder'
        return original(*args, **kwargs)

    def slow_batch(path, requests):
        return [slow_single(path, pk, known_secrets=secrets) for pk, secrets in requests]

    monkeypatch.setattr(writer_atom, 'build_live_logged_event', slow_single, raising=False)
    monkeypatch.setattr(writer_atom, 'build_live_logged_events', slow_batch, raising=False)

    async def run() -> None:
        writer = AsyncSqliteLogWriter(db, batch_size=2)
        await writer.start()
        seen = []
        loop = asyncio.get_running_loop()
        first = [loop.create_future() for _ in range(2)]
        for i, fut in enumerate(first):
            assert writer.enqueue_request_bundle({'request_id': f'first-{i}', 'status_code': 200},
                                                 done_fut=fut, on_request_logged=seen.append)
        try:
            assert await asyncio.to_thread(entered.wait, 2)
            with read_connection(db) as conn:
                assert get_request_detail(conn, 'first-0') is not None
            assert all(f.done() for f in first), 'SQL committed but acknowledgement waits for snapshot'
            second = loop.create_future()
            assert writer.enqueue_request_bundle({'request_id': 'second', 'status_code': 200},
                                                 done_fut=second, on_request_logged=seen.append)
            assert isinstance(await asyncio.wait_for(asyncio.shield(second), 2), int)
            assert seen == []
        finally:
            release.set()
            await writer.flush_and_close()
        assert [ev['data']['request_id'] for ev in seen] == ['first-0', 'first-1', 'second']
        assert all(isinstance(f.result(), int) for f in first)

    asyncio.run(run())


@pytest.mark.parametrize('failure', ['sql', 'snapshot', 'callback'])
def test_publication_failure_resolves_futures_and_continues(tmp_path: Path, monkeypatch, failure: str) -> None:
    db = tmp_path / 'failures.db'
    init_database(db)
    original = writer_atom.build_live_logged_events
    builds = []

    def builder(path, items):
        builds.append(items)
        if failure == 'snapshot' and len(builds) == 1:
            raise RuntimeError('snapshot failure')
        return original(path, items)

    monkeypatch.setattr(writer_atom, 'build_live_logged_events', builder)

    async def run() -> None:
        writer = AsyncSqliteLogWriter(db, batch_size=1)
        await writer.start()
        seen = []
        first_built = asyncio.Event()

        def callback(event):
            first_built.set()
            if failure == 'callback':
                raise RuntimeError('callback failure')
            seen.append(event)

        bad = asyncio.get_running_loop().create_future()
        assert writer.enqueue_request_bundle({'request_id': 'bad', 'status_code': 200},
                                             attempts=[{'attempt_no': 'bad'}] if failure == 'sql' else [],
                                             done_fut=bad, on_request_logged=callback)
        pk = await asyncio.wait_for(bad, 2)
        assert (pk is None) == (failure == 'sql')
        # FIFO builder failure is consumed before the following publication on close.
        good = asyncio.get_running_loop().create_future()
        assert writer.enqueue_request_bundle({'request_id': 'good', 'status_code': 200},
                                             done_fut=good, on_request_logged=seen.append)
        assert isinstance(await asyncio.wait_for(good, 2), int)
        stats = await writer.flush_and_close()
        assert [ev['data']['request_id'] for ev in seen] == ['good']
        assert stats == {'flushed': 1 if failure == 'sql' else 2, 'dropped': 1 if failure == 'sql' else 0}
        assert writer._publisher_task.done()

    asyncio.run(run())


def test_publication_queue_is_bounded_and_close_drains_in_order(tmp_path: Path) -> None:
    db = tmp_path / 'bounded.db'
    init_database(db)

    async def run() -> None:
        writer = AsyncSqliteLogWriter(db, batch_size=1, maxsize=16)
        await writer.start()
        entered, release = asyncio.Event(), asyncio.Event()
        seen = []

        async def callback(event):
            entered.set()
            await release.wait()
            seen.append(event['data']['request_id'])

        for i in range(18):
            fut = asyncio.get_running_loop().create_future()
            assert writer.enqueue_request_bundle({'request_id': f'bounded-{i}', 'status_code': 200},
                                                 done_fut=fut, on_request_logged=callback)
            assert isinstance(await asyncio.wait_for(fut, 2), int)
            if i == 0:
                await asyncio.wait_for(entered.wait(), 2)
        assert writer._publications.maxsize == writer._publications.qsize() == 16
        assert seen == []
        release.set()
        assert await writer.flush_and_close() == {'flushed': 18, 'dropped': 0}
        assert seen == [f'bounded-{i}' for i in range(18)]
        assert writer._publications.empty() and writer._publisher_task.done()

    asyncio.run(run())


def test_close_deadline_cancels_blocked_publication_after_commit(tmp_path: Path) -> None:
    db = tmp_path / 'deadline.db'
    init_database(db)

    async def run() -> None:
        writer = AsyncSqliteLogWriter(db, batch_size=1)
        await writer.start()
        entered = asyncio.Event()

        async def callback(event):
            entered.set()
            await asyncio.Event().wait()

        fut = asyncio.get_running_loop().create_future()
        assert writer.enqueue_request_bundle({'request_id': 'committed', 'status_code': 200},
                                             done_fut=fut, on_request_logged=callback)
        assert isinstance(await asyncio.wait_for(fut, 2), int)
        await asyncio.wait_for(entered.wait(), 2)
        assert await writer.flush_and_close(timeout_s=0.1) == {'flushed': 1, 'dropped': 0}
        assert writer._publisher_task.cancelled()
        assert isinstance(fut.result(), int)
        assert writer._publications.empty()

    asyncio.run(run())

