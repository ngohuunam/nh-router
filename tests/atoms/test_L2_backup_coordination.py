from __future__ import annotations

import multiprocessing
import threading
import time
from pathlib import Path

import pytest

from app.atoms.L2_domain.backup_coordination import CoordinationError, RestoreCoordinator


def _hold_lock(db: str, ready: multiprocessing.synchronize.Event, release: multiprocessing.synchronize.Event) -> None:
    coordinator = RestoreCoordinator(Path(db))
    with coordinator.process_lock():
        ready.set()
        release.wait(5)


def test_two_processes_cannot_own_the_same_restore_lock(tmp_path: Path) -> None:
    db = tmp_path / "router.db"
    ctx = multiprocessing.get_context("spawn")
    ready, release = ctx.Event(), ctx.Event()
    process = ctx.Process(target=_hold_lock, args=(str(db), ready, release))
    process.start()
    try:
        assert ready.wait(5)
        contender = RestoreCoordinator(db)
        with pytest.raises(CoordinationError, match="restore_lock_conflict"):
            contender.acquire_process_lock()
    finally:
        release.set()
        process.join(5)
    assert process.exitcode == 0
    contender.acquire_process_lock()
    contender.release_process_lock()


def test_quiesce_blocks_new_requests_and_drains_existing_request(tmp_path: Path) -> None:
    coordinator = RestoreCoordinator(tmp_path / "router.db", timeout_s=1)
    coordinator.acquire_process_lock()
    entered, leave = threading.Event(), threading.Event()

    def active_request() -> None:
        with coordinator.admit() as allowed:
            assert allowed
            entered.set()
            leave.wait(2)

    worker = threading.Thread(target=active_request)
    worker.start()
    assert entered.wait(1)
    acquired = threading.Event()

    def restore() -> None:
        with coordinator.restore_exclusive(timeout_s=1):
            acquired.set()
            with coordinator.admit() as allowed:
                assert allowed is False

    restore_worker = threading.Thread(target=restore)
    restore_worker.start()
    time.sleep(0.03)
    assert not acquired.is_set()
    leave.set()
    worker.join(2)
    restore_worker.join(2)
    assert acquired.is_set()
    with coordinator.admit() as allowed:
        assert allowed
    coordinator.release_process_lock()


def test_quiesce_timeout_reopens_admission_and_lock_releases_on_owner_exit(tmp_path: Path) -> None:
    coordinator = RestoreCoordinator(tmp_path / "router.db")
    coordinator.acquire_process_lock()
    with coordinator.admit() as allowed:
        assert allowed
        with pytest.raises(CoordinationError, match="quiesce_timeout"):
            coordinator.quiesce(timeout_s=0)
    with coordinator.admit() as allowed:
        assert allowed
    coordinator.release_process_lock()
    next_owner = RestoreCoordinator(tmp_path / "router.db")
    next_owner.acquire_process_lock()
    next_owner.release_process_lock()


def test_quiesce_cancellation_reopens_admission(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    coordinator = RestoreCoordinator(tmp_path / "router.db")
    coordinator.acquire_process_lock()
    with coordinator.admit() as allowed:
        assert allowed
        monkeypatch.setattr(coordinator._condition, "wait", lambda timeout: (_ for _ in ()).throw(KeyboardInterrupt()))
        with pytest.raises(KeyboardInterrupt):
            coordinator.quiesce(timeout_s=1)
    with coordinator.admit() as allowed:
        assert allowed
    coordinator.release_process_lock()


def test_restore_requires_process_ownership(tmp_path: Path) -> None:
    coordinator = RestoreCoordinator(tmp_path / "router.db")
    with pytest.raises(CoordinationError, match="offline_required"):
        with coordinator.restore_exclusive():
            pytest.fail("restore slot opened without process ownership")
    coordinator.acquire_process_lock()
    with coordinator.restore_exclusive():
        with coordinator.admit() as allowed:
            assert not allowed
    coordinator.release_process_lock()
