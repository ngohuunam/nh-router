"""[ATOM] L1_persistence/sqlite_log_writer — Bounded async queue and batched background SQLite log writer
Layer: L1_persistence
CLI: none | Tool: none
Tx: owner | Inputs: db_path, log bundles, and events -> Outputs: async enqueue status and flushed batches
"""
from __future__ import annotations
import asyncio, inspect, json, logging, sqlite3, threading, time
from collections.abc import Callable, Iterable, Mapping, Sequence
from contextlib import suppress
from typing import Any
from weakref import WeakKeyDictionary
from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L0_foundation.log_correlation import utc_iso_ms
from app.atoms.L1_persistence.repo_logs_live import build_live_logged_events
from app.atoms.L1_persistence.repo_logs_diagnostics import fetch_attempt_id_map, insert_diagnostic_events, insert_system_events
from app.atoms.L1_persistence.repo_logs_tags_wallet import run_wal_checkpoint_autocommit
from app.atoms.L1_persistence.repo_logs_write import record_request_log
from app.atoms.L1_persistence.sqlite_tx import DbPath, SqliteTxError, transaction
from app.config import get_settings
LOGGER = logging.getLogger("app.sqlite_log_writer")
_REGISTRY_LOCK = threading.Lock()
_LOOP_WRITERS: WeakKeyDictionary[asyncio.AbstractEventLoop, AsyncSqliteLogWriter] = WeakKeyDictionary()
def register_loop_writer(loop: asyncio.AbstractEventLoop, writer: AsyncSqliteLogWriter | None) -> None:
    with _REGISTRY_LOCK:
        _LOOP_WRITERS.pop(loop, None) if writer is None else _LOOP_WRITERS.__setitem__(loop, writer)
def get_active_log_writer() -> AsyncSqliteLogWriter | None:
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return None
    with _REGISTRY_LOCK:
        return _LOOP_WRITERS.get(loop)
def _flush_span(
    conn: sqlite3.Connection, span: Sequence[tuple[str, dict[str, Any]]], default_secrets: tuple[str, ...],
) -> tuple[list[tuple[Any, tuple[int, tuple[str, ...]]]], list[tuple[asyncio.Future[int | None], int | None]]]:
    callbacks, futs, diag_items, sys_items = [], [], [], []
    for kind, payload in span:
        if kind == "request_bundle":
            secs = payload["known_secrets"] or default_secrets
            pk = record_request_log(conn, (ld := payload["log_data"]), payload["attempts"], known_secrets=secs)
            if diags := payload["diagnostic_events"]:
                insert_diagnostic_events(conn, diags, request_log_id=pk, attempt_id_map=fetch_attempt_id_map(conn, pk), known_secrets=secs)
            if (cb := payload.get("on_request_logged")) is not None:
                callbacks.append((cb, (pk, (*default_secrets, *secs))))
            if (df := payload.get("done_fut")) is not None:
                futs.append((df, pk))
        elif kind == "diagnostic_event":
            diag_items.append(payload["event"])
        elif kind == "system_event":
            sys_items.append(payload["event"])
    if diag_items:
        insert_diagnostic_events(conn, diag_items, known_secrets=default_secrets)
    if sys_items:
        insert_system_events(conn, sys_items, known_secrets=default_secrets)
    return callbacks, futs
def _flush_batch_sync(
    db_path: DbPath, batch: Sequence[tuple[str, dict[str, Any]]], default_secrets: tuple[str, ...],
) -> tuple[list[tuple[Any, tuple[int, tuple[str, ...]]]], list[tuple[asyncio.Future[int | None], int | None]], int, int, bool]:
    all_futs = [p["done_fut"] for k, p in batch if k == "request_bundle" and p.get("done_fut") is not None]
    try:
        with transaction(db_path) as conn:
            cbs, fts = _flush_span(conn, batch, default_secrets)
        return cbs, fts, len(batch), 0, True
    except Exception as exc:
        msg = redact_secrets(f"{type(exc).__name__}: {exc}", known_secrets=default_secrets)
        LOGGER.error(json.dumps({"event": "NH_SYS_SQLITE_FLUSH_FAILED", "batch_size": len(batch), "error": msg}, ensure_ascii=False))
    cb_i, fut_i, ok_n, fail_n = [], [], 0, 0
    try:
        with transaction(db_path) as conn:
            for item in batch:
                try:
                    with transaction(conn):
                        c2, f2 = _flush_span(conn, (item,), default_secrets)
                    cb_i.extend(c2)
                    fut_i.extend(f2)
                    ok_n += 1
                except Exception as item_exc:
                    fail_n += 1
                    if item[0] == "request_bundle" and (df := item[1].get("done_fut")) is not None:
                        fut_i.append((df, None))
                    em = redact_secrets(f"{type(item_exc).__name__}: {item_exc}", known_secrets=default_secrets)
                    LOGGER.error(json.dumps({"event": "NH_SYS_SQLITE_FLUSH_ITEM_FAILED", "kind": item[0], "error": em}, ensure_ascii=False))
        return cb_i, fut_i, ok_n, fail_n, ok_n > 0
    except Exception:
        return [], [(df, None) for df in all_futs], 0, len(batch), False
class AsyncSqliteLogWriter:
    def __init__(self, db_path: DbPath, *, maxsize: int | None = None, batch_size: int = 64,
                 flush_interval_ms: int = 200, known_secrets: Iterable[str] = ()) -> None:
        self.db_path = db_path
        self.maxsize = max(16, int(maxsize if maxsize is not None else get_settings().log_queue_maxsize))
        self.batch_size, self.flush_interval_ms = max(1, int(batch_size)), max(10, int(flush_interval_ms))
        self.known_secrets = tuple(s for s in known_secrets if s)
        self.dropped_count, self.flushed_count, self._dropped_since_report, self._closing = 0, 0, 0, False
        self._queue: asyncio.Queue[tuple[str, dict[str, Any]] | None] | None = None
        self._worker_task: asyncio.Task[None] | None = None
        self._inflight: asyncio.Future[Any] | None = None
        self._publications: asyncio.Queue[Any]
        self._publisher_task: asyncio.Task[None] | None = None
    async def start(self) -> None:
        if self._worker_task is not None and not self._worker_task.done():
            return
        self._closing, self._queue = False, asyncio.Queue(maxsize=self.maxsize)
        self._publications = asyncio.Queue(maxsize=self.maxsize)
        self._publisher_task = asyncio.create_task(self._publish_loop())
        self._worker_task = asyncio.create_task(self._worker_loop())
    def _record_drop(self, kind: str, reason: str, payload_hint: str = "") -> None:
        self.dropped_count += 1
        self._dropped_since_report += 1
        h = redact_secrets(payload_hint, known_secrets=self.known_secrets)[:256]
        LOGGER.warning(json.dumps({"event": "NH_SYS_LOG_WRITER_DROPPED", "kind": kind, "reason": reason, "hint": h}, ensure_ascii=False))
    def _enqueue(self, kind: str, payload: dict[str, Any], *, severity: str = "INFO", critical: bool = False) -> bool:
        if self._queue is None or self._closing:
            return False
        if not critical and severity in ("DEBUG", "INFO") and self._queue.qsize() >= max(1, int(self.maxsize * 0.85)):
            self._record_drop(kind, "backpressure_85pct", str(payload.get("event", {}).get("event_code", "")))
            return False
        try:
            self._queue.put_nowait((kind, payload))
            return True
        except asyncio.QueueFull:
            self._record_drop(kind, "queue_full", str(payload.get("log_data", {}).get("request_id", "")))
            return False
    def enqueue_request_bundle(
        self, log_data: Mapping[str, Any], attempts: Sequence[Mapping[str, Any]] = (),
        diagnostic_events: Sequence[Mapping[str, Any]] = (), *, known_secrets: Iterable[str] = (),
        on_request_logged: Callable[[dict[str, Any]], Any] | None = None, done_fut: asyncio.Future[int | None] | None = None,
    ) -> bool:
        return self._enqueue("request_bundle", {
            "log_data": dict(log_data), "attempts": [dict(a) for a in attempts], "done_fut": done_fut,
            "diagnostic_events": [dict(d) for d in diagnostic_events],
            "known_secrets": tuple(s for s in known_secrets if s), "on_request_logged": on_request_logged,
        }, severity="ERROR", critical=True)
    def enqueue_diagnostic_event(self, event: Mapping[str, Any]) -> bool:
        return self._enqueue("diagnostic_event", {"event": dict(event)}, severity=str(event.get("severity") or "INFO").upper())
    def enqueue_system_event(self, event: Mapping[str, Any]) -> bool:
        sev = str(event.get("severity") or "INFO").upper()
        return self._enqueue("system_event", {"event": dict(event)}, severity=sev, critical=(sev in ("WARNING", "ERROR")))
    async def _flush_batch(self, batch: list[tuple[str, dict[str, Any]]]) -> None:
        assert self._queue is not None
        if (delta := self._dropped_since_report) > 0:
            self._dropped_since_report = 0
            batch.append(("system_event", {"event": {
                "ts_utc": utc_iso_ms(), "severity": "WARNING", "category": "log_pipeline", "component": "sqlite_log_writer",
                "event_code": "NH_SYS_LOG_WRITER_DROPPED", "message_redacted": f"Dropped {delta} log items due to queue saturation",
                "details": {"dropped_delta": delta, "dropped_total": self.dropped_count, "queue_size": self._queue.qsize()},
            }}))
        self._inflight = ft = asyncio.get_running_loop().run_in_executor(None, _flush_batch_sync, self.db_path, batch, self.known_secrets)
        callbacks, futs, flushed_n, failed_n, ok_any = await asyncio.shield(ft)
        self._inflight = None
        if not ok_any and delta > 0:
            self._dropped_since_report += delta
        self.flushed_count, self.dropped_count = self.flushed_count + flushed_n, self.dropped_count + failed_n
        for fut, res_pk in futs:
            if not fut.done():
                fut.set_result(res_pk)
        if callbacks:
            await self._publications.put(callbacks)
    async def _publish_loop(self) -> None:
        while (callbacks := await self._publications.get()) is not None:
            try:
                events = await asyncio.to_thread(build_live_logged_events, self.db_path, [item for _, item in callbacks])
            except Exception:
                LOGGER.warning("Post-commit snapshot failed", exc_info=False)
                continue
            for (cb, _), ev in zip(callbacks, events, strict=True):
                if ev is None:
                    continue
                try:
                    res = cb(ev)
                    if inspect.isawaitable(res):
                        await res
                except Exception:
                    LOGGER.warning("Post-commit on_request_logged failed", exc_info=False)
    def _resolve_pending_futs(self, extra: Sequence[tuple[str, dict[str, Any]]] = ()) -> None:
        while self._queue is not None and not self._queue.empty():
            if (rem := self._queue.get_nowait()) is not None:
                extra = (*extra, rem)
        for kind, payload in extra:
            if kind == "request_bundle" and (fut := payload.get("done_fut")) is not None and not fut.done():
                fut.set_result(None)
    async def _worker_loop(self) -> None:
        assert self._queue is not None
        pending: list[tuple[str, dict[str, Any]]] = []
        try:
            while True:
                if (item := await self._queue.get()) is None:
                    break
                pending, stop_after = [item], False
                await asyncio.sleep(0)
                deadline = time.monotonic() + self.flush_interval_ms / 1000.0
                while len(pending) < self.batch_size:
                    if not self._queue.empty():
                        nxt = self._queue.get_nowait()
                    elif any(k == "request_bundle" and p.get("done_fut") is not None for k, p in pending):
                        break
                    else:
                        try:
                            nxt = await asyncio.wait_for(self._queue.get(), max(0, deadline - time.monotonic()))
                        except TimeoutError:
                            break
                    if nxt is None:
                        stop_after = True
                        break
                    pending.append(nxt)
                await self._flush_batch(pending)
                pending = []
                if stop_after:
                    break
        finally:
            self._resolve_pending_futs(pending)
    async def flush_and_close(self, timeout_s: float = 5.0) -> dict[str, int]:
        self._closing = True
        if self._queue is None or self._worker_task is None:
            return {"flushed": self.flushed_count, "dropped": self.dropped_count}
        deadline = time.monotonic() + max(0.1, float(timeout_s))
        try:
            async with asyncio.timeout(max(0.05, deadline - time.monotonic())):
                if not self._worker_task.done():
                    await self._queue.put(None)
                    await self._worker_task
        except TimeoutError:
            self._worker_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._worker_task
        except asyncio.CancelledError:
            if not self._worker_task.cancelled():
                raise
        if self._inflight is not None and not self._inflight.done():
            with suppress(BaseException):
                await asyncio.wait_for(asyncio.shield(self._inflight), timeout=0.5)
        self._resolve_pending_futs()
        if self._publisher_task is not None:
            try:
                async with asyncio.timeout(max(0.05, deadline - time.monotonic())):
                    await self._publications.put(None)
                    await self._publisher_task
            except TimeoutError:
                self._publisher_task.cancel()
                with suppress(asyncio.CancelledError):
                    await self._publisher_task
            while not self._publications.empty():
                self._publications.get_nowait()
        return {"flushed": self.flushed_count, "dropped": self.dropped_count}
def write_system_event_sync(db_path: DbPath, event: Mapping[str, Any], *, known_secrets: Iterable[str] = ()) -> bool:
    try:
        with transaction(db_path) as conn:
            insert_system_events(conn, [event], known_secrets=known_secrets)
        return True
    except (sqlite3.Error, SqliteTxError, OSError, ValueError):
        return False
