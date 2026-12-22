from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest

from app.atoms.L1_persistence.model_check_job_store import (
    ModelCheckJobStore,
    StoreConflict,
    StoreGone,
    StoreNotFound,
    StoreQuotaExceeded,
)


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def owner(name: str) -> tuple[str, str]:
    return ("principal", name)


def preview(store: ModelCheckJobStore, who: tuple[str, str], **kwargs: object):
    return store.create_preview(
        who,
        {"scope": "leg_model", "revision": 3, "targets": [{"model_id": "m1"}]},
        **kwargs,
    )


def test_preview_owner_ttl_and_immutable_copy() -> None:
    clock = Clock()
    store = ModelCheckJobStore(clock=clock)
    item = preview(store, owner("a"))
    assert item.revision == 1
    assert store.get_preview(owner("a"), item.id).payload["targets"][0]["model_id"] == "m1"
    with pytest.raises(TypeError):
        item.payload["targets"][0]["model_id"] = "changed"
    with pytest.raises(StoreNotFound):
        store.get_preview(owner("b"), item.id)
    clock.now += 60
    with pytest.raises(StoreGone):
        store.get_preview(owner("a"), item.id)


def test_start_is_atomic_and_same_preview_yields_one_job() -> None:
    store = ModelCheckJobStore(clock=Clock())
    item = preview(store, owner("a"))
    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs = list(pool.map(lambda _: store.start_job(owner("a"), item.id, "run-1"), range(24)))
    assert len({job.id for job in jobs}) == 1
    assert store.list_jobs(owner("a")) == (jobs[0],)
    with pytest.raises(StoreConflict):
        store.start_job(owner("a"), item.id, "run-2")


def test_cross_owner_cannot_read_cancel_or_idempotently_claim_job() -> None:
    store = ModelCheckJobStore(clock=Clock())
    item = preview(store, owner("a"))
    job = store.start_job(owner("a"), item.id, "run-1")
    with pytest.raises(StoreNotFound):
        store.get_job(owner("b"), job.id)
    with pytest.raises(StoreNotFound):
        store.cancel_job(owner("b"), job.id)
    with pytest.raises(StoreNotFound):
        store.start_job(owner("b"), item.id, "run-1")


def test_start_rejects_stale_and_expired_preview() -> None:
    clock = Clock()
    store = ModelCheckJobStore(clock=clock)
    stale = preview(store, owner("a"))
    with pytest.raises(StoreConflict):
        store.start_job(owner("a"), stale.id, "run-stale", current_revision=5)
    expired = preview(store, owner("b"))
    clock.now += 61
    with pytest.raises(StoreGone):
        store.start_job(owner("b"), expired.id, "run-expired")


def test_active_job_is_not_evicted_when_global_capacity_is_full() -> None:
    store = ModelCheckJobStore(clock=Clock(), max_active_jobs=1)
    first = preview(store, owner("a"))
    job = store.start_job(owner("a"), first.id, "run-1")
    second = preview(store, owner("b"))
    with pytest.raises(StoreQuotaExceeded):
        store.start_job(owner("b"), second.id, "run-2")
    assert store.get_job(owner("a"), job.id).status == "queued"


def test_owner_cannot_admit_a_second_active_job() -> None:
    store = ModelCheckJobStore(clock=Clock(), max_active_jobs=4)
    first = preview(store, owner("a"))
    store.start_job(owner("a"), first.id, "run-1")
    second = preview(store, owner("a"))
    with pytest.raises(StoreQuotaExceeded):
        store.start_job(owner("a"), second.id, "run-2")


def test_secret_fields_are_rejected_and_terminal_capacity_respects_ttl() -> None:
    clock = Clock()
    store = ModelCheckJobStore(clock=clock, max_terminal_jobs=1)
    with pytest.raises(ValueError):
        store.create_preview(owner("a"), {"model_id": "m", "secret": "do-not-store"})
    first = preview(store, owner("a"))
    job = store.start_job(owner("a"), first.id, "run-1")
    done = store.finish_job(owner("a"), job.id, status="completed")
    assert done.revision > job.revision
    second = preview(store, owner("b"))
    with pytest.raises(StoreQuotaExceeded):
        store.start_job(owner("b"), second.id, "run-2")
    clock.now += 1800
    second = preview(store, owner("b"))
    assert store.start_job(owner("b"), second.id, "run-2").status == "queued"


def test_cancel_transitions_once_and_increments_revision() -> None:
    store = ModelCheckJobStore(clock=Clock())
    item = preview(store, owner("a"))
    job = store.start_job(owner("a"), item.id, "run-1")
    cancelled = store.cancel_job(owner("a"), job.id)
    assert cancelled.status == "cancelled"
    assert cancelled.revision > job.revision
    assert store.cancel_job(owner("a"), job.id) == cancelled


def test_running_cancel_waits_in_cancelling_until_cleanup_finishes() -> None:
    store = ModelCheckJobStore(clock=Clock())
    item = preview(store, owner("a"))
    job = store.start_job(owner("a"), item.id, "run-1")
    running = store.mark_running(owner("a"), job.id)
    cancelling = store.cancel_job(owner("a"), job.id)
    assert running.status == "running"
    assert cancelling.status == "cancelling"
    assert cancelling.revision > running.revision
    terminal = store.finish_job(owner("a"), job.id, status="cancelled")
    assert terminal.status == "cancelled"
    assert store.cancel_job(owner("a"), job.id) == terminal
    with pytest.raises(StoreConflict):
        store.mark_running(owner("a"), job.id)


def test_cancel_wins_atomic_race_with_worker_finish() -> None:
    store = ModelCheckJobStore(clock=Clock())
    item = preview(store, owner("a"))
    job = store.start_job(owner("a"), item.id, "run-1")
    store.mark_running(owner("a"), job.id)
    cancelling = store.cancel_job(owner("a"), job.id)

    # A worker finishing concurrently must not overwrite an accepted cancel.
    finished = store.finish_job(owner("a"), job.id, status="completed")
    assert finished.status == "cancelled"
    assert finished.revision > cancelling.revision
    assert finished.expires_at == 100.0 + 1800.0
    assert store.finish_job(owner("a"), job.id, status="timed_out") == finished


def test_terminal_capacity_rejects_without_mutating_preview() -> None:
    store = ModelCheckJobStore(clock=Clock(), max_terminal_jobs=1)
    first = preview(store, owner("a"))
    done = store.finish_job(owner("a"), store.start_job(owner("a"), first.id, "run-1").id)
    second = preview(store, owner("b"))
    with pytest.raises(StoreQuotaExceeded):
        store.start_job(owner("b"), second.id, "run-2")
    assert store.get_preview(owner("b"), second.id).job_id is None
    assert store.get_job(owner("a"), done.id).status == "completed"
