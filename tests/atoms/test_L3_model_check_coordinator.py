from __future__ import annotations

import asyncio
from typing import Any

import pytest

from app.atoms.L1_persistence.model_check_job_store import ModelCheckJobStore, StoreConflict
from app.atoms.L3_protocol_bridge.model_check_coordinator import run_model_check_job

OWNER = ("principal", "actor")


def _job(
    store: ModelCheckJobStore, items: list[dict[str, Any]], run: str = "r1",
    owner: tuple[str, str] = OWNER,
) -> str:
    preview = store.create_preview(owner, {"items": items})
    return store.start_job(owner, preview.id, run).id


def _items(count: int, provider: str = "p") -> list[dict[str, Any]]:
    return [{"status": "queued", "provider_id": provider, "model_id": f"m{i}"} for i in range(count)]


@pytest.mark.asyncio
async def test_job_runs_items_concurrently_with_shared_limit_and_records_timestamps() -> None:
    store = ModelCheckJobStore()
    job_id = _job(store, [{"status": "queued", "provider_id": f"p{i}", "model_id": f"m{i}"} for i in range(3)])
    active = 0
    max_active = 0
    calls: list[str] = []

    async def runner(item: dict[str, Any]) -> dict[str, Any]:
        nonlocal active, max_active
        active += 1
        max_active = max(max_active, active)
        calls.append(str(item["model_id"]))
        await asyncio.sleep(0)
        active -= 1
        return {"ok": True, "reply": "ok", "latency_ms": 2}

    await run_model_check_job(store, OWNER, job_id, runner)
    job = store.get_job(OWNER, job_id)
    assert job.status == "completed" and max_active == 2
    assert set(calls) == {"m0", "m1", "m2"}
    assert job.payload["total"] == job.payload["completed_count"] == 3
    assert job.payload["passed"] == 3 and job.payload["failed"] == 0
    assert job.payload["started_at"] == job.started_at
    assert isinstance(job.payload["execution_started_at"], float)
    assert isinstance(job.payload["finished_at"], float)
    assert all(isinstance(i.get("started_at"), float) and isinstance(i.get("finished_at"), float)
               for i in job.payload["items"])


@pytest.mark.asyncio
async def test_item_failure_continues_and_payload_updates_keep_current_fields() -> None:
    store = ModelCheckJobStore()
    job_id = _job(store, _items(2))

    async def runner(item: dict[str, Any]) -> dict[str, Any]:
        if item["model_id"] == "m0":
            raise RuntimeError("private upstream detail")
        return {"ok": True, "reply": "ok"}

    await run_model_check_job(store, OWNER, job_id, runner)
    job = store.get_job(OWNER, job_id)
    assert job.status == "completed"
    assert [item["status"] for item in job.payload["items"]] == ["failed", "passed"]
    assert job.payload["items"][0]["safe_message"] == "Model check failed"
    assert job.payload["completed_count"] == 2 and job.payload["passed"] == 1


@pytest.mark.asyncio
async def test_item_timeout_is_bounded_and_later_items_continue() -> None:
    store = ModelCheckJobStore()
    job_id = _job(store, _items(2))

    async def runner(item: dict[str, Any]) -> dict[str, Any]:
        if item["model_id"] == "m0":
            await asyncio.sleep(0.03)
        return {"ok": True, "reply": "ok"}

    await run_model_check_job(store, OWNER, job_id, runner, item_timeout_s=0.01)
    job = store.get_job(OWNER, job_id)
    assert job.status == "completed"
    assert [item["status"] for item in job.payload["items"]] == ["failed", "passed"]
    assert job.payload["items"][0]["error_code"] == "timeout"


@pytest.mark.asyncio
async def test_job_deadline_marks_unsent_items_skipped_without_dispatch() -> None:
    store = ModelCheckJobStore()
    job_id = _job(store, _items(4))
    calls = 0

    async def runner(item: dict[str, Any]) -> dict[str, Any]:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.2)
        return {"ok": True}

    await run_model_check_job(store, OWNER, job_id, runner, deadline_s=0.1)
    job = store.get_job(OWNER, job_id)
    assert job.status == "timed_out" and calls == 1
    assert [i["status"] for i in job.payload["items"]] == ["failed", "skipped", "skipped", "skipped"]
    assert all(i.get("error_code") == "job_deadline" for i in job.payload["items"][1:])
    assert job.payload["failed"] == 1 and job.payload["skipped"] == 3


@pytest.mark.asyncio
async def test_cancel_running_job_cancels_active_and_unsent_items() -> None:
    store = ModelCheckJobStore()
    job_id = _job(store, _items(3))
    entered = asyncio.Event()

    async def runner(item: dict[str, Any]) -> dict[str, Any]:
        entered.set()
        await asyncio.Event().wait()
        return {"ok": True}

    task = asyncio.create_task(run_model_check_job(store, OWNER, job_id, runner))
    await entered.wait()
    store.cancel_job(OWNER, job_id)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    job = store.get_job(OWNER, job_id)
    assert job.status == "cancelled"
    assert [i["status"] for i in job.payload["items"]] == ["cancelled", "cancelled", "cancelled"]
    assert job.payload["cancelled_count"] == 3 and job.payload["failed"] == 0


@pytest.mark.asyncio
async def test_cancel_before_runner_starts_finishes_cleanly() -> None:
    store = ModelCheckJobStore()
    job_id = _job(store, _items(2))
    store.cancel_job(OWNER, job_id)
    calls = 0

    async def runner(item: dict[str, Any]) -> dict[str, Any]:
        nonlocal calls
        calls += 1
        return {"ok": True}

    await run_model_check_job(store, OWNER, job_id, runner)
    assert calls == 0 and store.get_job(OWNER, job_id).status == "cancelled"


@pytest.mark.asyncio
async def test_queued_cancel_race_does_not_leak_store_conflict_or_dispatch() -> None:
    class RacingStore(ModelCheckJobStore):
        def mark_running(self, owner: tuple[str, str], job_id: str):
            self.cancel_job(owner, job_id)
            raise StoreConflict("cancel won admission race")

    store = RacingStore()
    job_id = _job(store, _items(1))
    calls = 0

    async def runner(item: dict[str, Any]) -> dict[str, Any]:
        nonlocal calls
        calls += 1
        return {"ok": True}

    await run_model_check_job(store, OWNER, job_id, runner)
    job = store.get_job(OWNER, job_id)
    assert job.status == "cancelled"
    assert calls == 0


@pytest.mark.asyncio
async def test_expired_before_admission_skips_all_items_and_finishes_timed_out() -> None:
    store = ModelCheckJobStore()
    job_id = _job(store, _items(2))
    calls = 0

    async def runner(item: dict[str, Any]) -> dict[str, Any]:
        nonlocal calls
        calls += 1
        return {"ok": True}

    await run_model_check_job(store, OWNER, job_id, runner, deadline_s=0)
    job = store.get_job(OWNER, job_id)
    assert job.status == "timed_out" and calls == 0
    assert [item["status"] for item in job.payload["items"]] == ["skipped", "skipped"]
    assert job.payload["skipped"] == 2 and job.payload["completed_count"] == 2


@pytest.mark.asyncio
async def test_cancellation_requested_before_result_wins_over_passed_outcome() -> None:
    store = ModelCheckJobStore()
    job_id = _job(store, _items(2))
    cancelled = False

    async def runner(item: dict[str, Any]) -> dict[str, Any]:
        nonlocal cancelled
        if not cancelled:
            cancelled = True
            store.cancel_job(OWNER, job_id)
        return {"ok": True, "reply": "must not publish as passed"}

    await run_model_check_job(store, OWNER, job_id, runner)
    job = store.get_job(OWNER, job_id)
    assert job.status == "cancelled"
    assert [item["status"] for item in job.payload["items"]] == ["cancelled", "cancelled"]
    assert job.payload["passed"] == 0 and job.payload["cancelled_count"] == 2


@pytest.mark.asyncio
async def test_provider_limit_is_shared_across_jobs() -> None:
    store = ModelCheckJobStore(max_active_jobs=4)
    owners = [("principal", f"actor-{i}") for i in range(3)]
    jobs = [_job(store, _items(1, "shared-provider"), f"run-{i}", owners[i]) for i in range(3)]
    active = 0
    max_active = 0
    started = 0

    async def runner(item: dict[str, Any]) -> dict[str, Any]:
        nonlocal active, max_active, started
        active += 1
        max_active = max(max_active, active)
        started += 1
        await asyncio.sleep(0.01)
        active -= 1
        return {"ok": True}

    await asyncio.gather(*(run_model_check_job(store, owners[i], job, runner)
                           for i, job in enumerate(jobs)))
    assert max_active == 1
    assert all(store.get_job(owners[i], job).status == "completed" for i, job in enumerate(jobs))


@pytest.mark.asyncio
async def test_global_limit_allows_two_providers_but_never_three() -> None:
    store = ModelCheckJobStore(max_active_jobs=4)
    owners = [("principal", f"global-{i}") for i in range(4)]
    jobs = [_job(store, _items(1, f"global-provider-{i}"), f"global-run-{i}", owners[i])
            for i in range(4)]
    active = 0
    max_active = 0
    two_entered = asyncio.Event()

    async def runner(item: dict[str, Any]) -> dict[str, Any]:
        nonlocal active, max_active
        active += 1
        max_active = max(max_active, active)
        if active == 2:
            two_entered.set()
        await asyncio.sleep(0.02)
        active -= 1
        return {"ok": True}

    await asyncio.gather(*(run_model_check_job(store, owners[i], jobs[i], runner)
                           for i in range(4)))
    assert two_entered.is_set() and max_active == 2
