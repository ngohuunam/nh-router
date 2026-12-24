"""[ATOM] L3_protocol_bridge/model_check_coordinator — Run bounded concurrent model-check jobs
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: job store, owner, job, async item runner -> Outputs: terminal-safe job
"""
from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from app.atoms.L1_persistence.model_check_job_store import ModelCheckJobStore, StoreConflict

_GLOBAL_LIMIT: asyncio.Semaphore | None = None
_GLOBAL_LIMIT_LOOP: Any = None
_PROVIDER_LOCKS: dict[str, tuple[Any, asyncio.Lock]] = {}


def _global_limit() -> asyncio.Semaphore:
    global _GLOBAL_LIMIT, _GLOBAL_LIMIT_LOOP
    loop = asyncio.get_running_loop()
    if _GLOBAL_LIMIT is None or _GLOBAL_LIMIT_LOOP is not loop:
        _GLOBAL_LIMIT = asyncio.Semaphore(2)
        _GLOBAL_LIMIT_LOOP = loop
    return _GLOBAL_LIMIT


def _provider_lock(provider_id: str) -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    current = _PROVIDER_LOCKS.get(provider_id)
    if current is None or current[0] is not loop:
        lock = asyncio.Lock()
        _PROVIDER_LOCKS[provider_id] = (loop, lock)
        return lock
    return current[1]


def _summary(items: list[dict[str, Any]]) -> dict[str, int]:
    terminal = {"passed", "failed", "skipped", "unsupported", "cancelled"}
    return {
        "total": len(items),
        "completed_count": sum(item.get("status") in terminal for item in items),
        "passed": sum(item.get("status") == "passed" for item in items),
        "failed": sum(item.get("status") == "failed" for item in items),
        "skipped": sum(item.get("status") == "skipped" for item in items),
        "unsupported": sum(item.get("status") == "unsupported" for item in items),
        "cancelled_count": sum(item.get("status") == "cancelled" for item in items),
    }


def _publish(
    store: ModelCheckJobStore, owner: tuple[str, str], job_id: str,
    items: list[dict[str, Any]], **extra: Any,
) -> None:
    current = store.get_job(owner, job_id)
    if current.status in {"cancelled", "completed", "timed_out"}:
        return
    payload = dict(current.payload)
    payload.update(extra)
    payload.update(items=items, **_summary(items))
    store.update_payload(owner, job_id, payload)


def _close_queued(items: list[dict[str, Any]], status: str, *, error_code: str | None = None) -> None:
    now = time.time()
    for item in items:
        if item.get("status") == "queued":
            item.update(status=status, finished_at=now)
            if error_code:
                item["error_code"] = error_code


async def run_model_check_job(
    store: ModelCheckJobStore, owner: tuple[str, str], job_id: str,
    runner: Callable[[Mapping[str, Any]], Awaitable[Mapping[str, Any]]], *,
    deadline_s: float = 600.0,
    item_timeout_s: float = 30.0,
) -> None:
    """Execute frozen items; runner must resolve current credential immediately before one send."""
    if item_timeout_s <= 0:
        raise ValueError("item_timeout_s must be positive")
    initial = store.get_job(owner, job_id)
    if initial.status in {"cancelled", "completed", "timed_out"}:
        return
    if initial.status == "cancelling":
        items = [dict(item) for item in initial.payload.get("items", ())]
        _close_queued(items, "cancelled")
        _publish(store, owner, job_id, items, finished_at=time.time())
        store.finish_job(owner, job_id, status="cancelled")
        return
    # Admission can race with a queued cancellation.  Re-read the atomic
    # transition result instead of leaking StoreConflict to the task caller.
    if deadline_s - (time.monotonic() - initial.started_at) <= 0:
        items = [dict(item) for item in initial.payload.get("items", ())]
        _close_queued(items, "skipped", error_code="job_deadline")
        _publish(store, owner, job_id, items, finished_at=time.time())
        store.finish_job(owner, job_id, status="timed_out")
        return
    try:
        job = store.mark_running(owner, job_id)
    except StoreConflict:
        current = store.get_job(owner, job_id)
        if current.status in {"cancelled", "completed", "timed_out"}:
            return
        if current.status == "cancelling":
            items = [dict(item) for item in current.payload.get("items", ())]
            _close_queued(items, "cancelled")
            _publish(store, owner, job_id, items, finished_at=time.time())
            store.finish_job(owner, job_id, status="cancelled")
            return
        raise
    items = [dict(item) for item in job.payload.get("items", ())]
    # JobRecord.started_at is the accepted-start monotonic timestamp, so queue time counts.
    started = job.started_at
    wall_started = time.time()
    terminal = "completed"
    _publish(store, owner, job_id, items, started_at=job.started_at, execution_started_at=wall_started)
    terminal_state = {"status": terminal}

    async def run_item(item: dict[str, Any]) -> None:
        """Run one probe; sibling items may run concurrently under shared limits."""
        if item.get("status") != "queued":
            return
        remaining = deadline_s - (time.monotonic() - started)
        if remaining <= 0:
            terminal_state["status"] = "timed_out"
            item.update(status="skipped", error_code="job_deadline",
                        safe_message="Job deadline exceeded before dispatch", finished_at=time.time())
            return
        provider_id = str(item.get("provider_id") or "")
        provider_lock = _provider_lock(provider_id)
        sent = False
        try:
            async with asyncio.timeout(remaining):
                async with _global_limit():
                    async with provider_lock:
                        current = store.get_job(owner, job_id)
                        if current.status in {"cancelled", "cancelling"}:
                            terminal_state["status"] = "cancelled"
                            item.update(status="cancelled", finished_at=time.time())
                            return
                        remaining = deadline_s - (time.monotonic() - started)
                        if remaining <= 0:
                            raise TimeoutError
                        item.update(status="running", started_at=time.time())
                        _publish(store, owner, job_id, items)
                        sent = True
                        result = await asyncio.wait_for(runner(item), min(remaining, item_timeout_s))
            current = store.get_job(owner, job_id)
            if current.status in {"cancelled", "cancelling"}:
                terminal_state["status"] = "cancelled"
                item.update(status="cancelled", finished_at=time.time())
                return
            ok = bool(result.get("ok"))
            error = str(result.get("error") or "")
            item.update(
                status="passed" if ok else (
                    "unsupported" if error.startswith("unsupported_probe:") else "failed"
                ),
                latency_ms=result.get("latency_ms"),
                safe_reply=str(result.get("reply") or "")[:200],
                safe_message=error[:300],
                finished_at=time.time(),
            )
        except asyncio.CancelledError:
            if item.get("status") in {"queued", "running"}:
                item.update(status="cancelled", finished_at=time.time())
            terminal_state["status"] = "cancelled"
            raise
        except TimeoutError:
            if sent:
                item.update(status="failed", error_code="timeout", safe_message="Probe timed out",
                             finished_at=time.time())
            else:
                item.update(status="skipped", error_code="job_deadline",
                            safe_message="Job deadline exceeded before dispatch", finished_at=time.time())
            if deadline_s - (time.monotonic() - started) <= 0:
                terminal_state["status"] = "timed_out"
        except Exception:
            item.update(status="failed", error_code="check_failed", safe_message="Model check failed",
                        finished_at=time.time())
        finally:
            _publish(store, owner, job_id, items)

    tasks = [asyncio.create_task(run_item(item)) for item in items if item.get("status") == "queued"]
    try:
        await asyncio.gather(*tasks)
        terminal = terminal_state["status"]
        if terminal != "cancelled" and deadline_s - (time.monotonic() - started) <= 0:
            terminal = "timed_out"
            _close_queued(items, "skipped", error_code="job_deadline")
        current = store.get_job(owner, job_id)
        if current.status == "cancelling":
            terminal = "cancelled"
            _close_queued(items, "cancelled")
    except asyncio.CancelledError:
        # Cancellation is a lifecycle outcome, never an item failure; publish cleanup then propagate.
        current = store.get_job(owner, job_id)
        if current.status != "cancelling":
            store.cancel_job(owner, job_id)
        terminal = "cancelled"
        _close_queued(items, "cancelled")
        raise
    finally:
        current = store.get_job(owner, job_id)
        if current.status not in {"completed", "cancelled", "timed_out"}:
            if terminal == "cancelled":
                _close_queued(items, "cancelled")
            _publish(store, owner, job_id, items, finished_at=time.time())
            store.finish_job(owner, job_id, status=terminal)


async def cancel_model_check_task(task: asyncio.Task[Any] | None) -> None:
    if task is None or task.done():
        return
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
