"""[ATOM] L2_domain/backup_coordination — Coordinate restore admission, draining and process ownership
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: DB path, timeout -> Outputs: RestoreCoordinator
"""
from __future__ import annotations

import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.atoms.L1_persistence.sqlite_tx import DbPath, resolve_db_path


class CoordinationError(RuntimeError):
    """Exclusive restore ownership or request draining could not be obtained."""


class RestoreCoordinator:
    def __init__(self, db_path: DbPath, *, timeout_s: float = 5.0) -> None:
        target = resolve_db_path(db_path)
        if not isinstance(target, Path) or target == Path(":memory:"):
            raise CoordinationError("Restore coordination requires a file-backed database")
        self.lock_path = target.resolve().with_name(target.name + ".backup.lock")
        self.timeout_s = max(0.0, float(timeout_s))
        self._condition = threading.Condition()
        self._active = 0
        self._accepting = True
        self._exclusive = False
        self._lock_file = None

    def acquire_process_lock(self) -> None:
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        stream = self.lock_path.open("a+b")
        if os.name == "nt":
            import msvcrt
            stream.seek(0)
            if self.lock_path.stat().st_size == 0:
                stream.write(b"\0")
                stream.flush()
            stream.seek(0)
            mode = msvcrt.LK_NBLCK
            try:
                msvcrt.locking(stream.fileno(), mode, 1)
            except OSError as exc:
                stream.close()
                raise CoordinationError("restore_lock_conflict") from exc
        else:
            import fcntl
            try:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                stream.close()
                raise CoordinationError("restore_lock_conflict") from exc
        self._lock_file = stream

    def release_process_lock(self) -> None:
        stream, self._lock_file = self._lock_file, None
        if stream is None:
            return
        if os.name == "nt":
            import msvcrt
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
        stream.close()

    @contextmanager
    def process_lock(self) -> Iterator["RestoreCoordinator"]:
        self.acquire_process_lock()
        try:
            yield self
        finally:
            self.release_process_lock()

    @contextmanager
    def admit(self) -> Iterator[bool]:
        with self._condition:
            allowed = self._accepting
            if allowed:
                self._active += 1
        try:
            yield allowed
        finally:
            if allowed:
                with self._condition:
                    self._active -= 1
                    self._condition.notify_all()

    def quiesce(self, *, timeout_s: float | None = None) -> None:
        deadline = time.monotonic() + (self.timeout_s if timeout_s is None else max(0.0, timeout_s))
        with self._condition:
            if self._exclusive or not self._accepting:
                raise CoordinationError("restore_lock_conflict")
            self._accepting = False
            try:
                while self._active:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise CoordinationError("quiesce_timeout")
                    self._condition.wait(remaining)
            except BaseException:
                if not self._exclusive:
                    self._accepting = True
                    self._condition.notify_all()
                raise
            self._exclusive = True

    def resume(self) -> None:
        with self._condition:
            self._exclusive = False
            self._accepting = True
            self._condition.notify_all()

    @contextmanager
    def restore_exclusive(self, *, timeout_s: float | None = None) -> Iterator[None]:
        if self._lock_file is None:
            raise CoordinationError("offline_required")
        self.quiesce(timeout_s=timeout_s)
        try:
            yield
        finally:
            self.resume()
