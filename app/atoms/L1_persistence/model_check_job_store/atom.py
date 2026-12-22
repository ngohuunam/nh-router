"""[ATOM] L1_persistence/model_check_job_store — Own bounded in-memory model-check previews and jobs
Layer: L1_persistence
CLI: none | Tool: none
Tx: none | Inputs: owner, immutable-safe metadata -> Outputs: owned preview/job records
"""
from __future__ import annotations

import copy
import threading
import time
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Callable


class StoreNotFound(LookupError):
    pass
class StoreGone(LookupError):
    pass
class StoreConflict(RuntimeError):
    pass
class StoreQuotaExceeded(RuntimeError):
    pass
class StoreForbidden(PermissionError):
    pass

Owner = tuple[str, str]
_SECRET_PARTS = ("secret", "token", "cipher", "authorization", "headers", "raw_body")
_TERMINAL = frozenset({"completed", "cancelled", "timed_out"})
_ACTIVE = frozenset({"queued", "running", "cancelling"})


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({str(k): _freeze(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(v) for v in value)
    if isinstance(value, set):
        return frozenset(_freeze(v) for v in value)
    return copy.deepcopy(value)


def _check_safe(value: Any) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            normalized = str(key).lower().replace("-", "_")
            if any(part in normalized for part in _SECRET_PARTS):
                raise ValueError("secret-bearing fields cannot be stored")
            _check_safe(child)
    elif isinstance(value, (list, tuple, set)):
        for child in value:
            _check_safe(child)

@dataclass(frozen=True, slots=True)
class PreviewRecord:
    id: str
    owner: Owner
    revision: int
    created_at: float
    expires_at: float
    payload: Mapping[str, Any]
    job_id: str | None = None

@dataclass(frozen=True, slots=True)
class JobRecord:
    id: str
    owner: Owner
    preview_id: str
    client_run_id: str
    status: str
    revision: int
    started_at: float
    updated_at: float
    expires_at: float | None
    payload: Mapping[str, Any]

class ModelCheckJobStore:
    """Thread-safe RAM-only store; ownership and transitions are atomic."""
    def __init__(
        self, *, clock: Callable[[], float] = time.monotonic, preview_ttl_s: float = 60.0,
        terminal_ttl_s: float = 1800.0, max_active_jobs: int = 4, max_terminal_jobs: int = 20,
    ) -> None:
        if min(preview_ttl_s, terminal_ttl_s) <= 0 or min(max_active_jobs, max_terminal_jobs) < 1:
            raise ValueError("TTLs and capacities must be positive")
        self._clock = clock
        self._preview_ttl = float(preview_ttl_s)
        self._terminal_ttl = float(terminal_ttl_s)
        self._max_active = int(max_active_jobs)
        self._max_terminal = int(max_terminal_jobs)
        self._lock = threading.RLock()
        self._previews: dict[str, PreviewRecord] = {}
        self._jobs: dict[str, JobRecord] = {}
        self._runs: dict[tuple[Owner, str], str] = {}
    def _cleanup(self, now: float) -> None:
        self._previews = {key: val for key, val in self._previews.items() if val.expires_at > now}
        self._jobs = {
            key: val for key, val in self._jobs.items()
            if val.status not in _TERMINAL or (val.expires_at is not None and val.expires_at > now)
        }
        self._runs = {key: jid for key, jid in self._runs.items() if jid in self._jobs}

    @staticmethod
    def _owned(record: PreviewRecord | JobRecord, owner: Owner) -> None:
        if record.owner != owner:
            raise StoreNotFound("record not found")
    def create_preview(
        self, owner: Owner, payload: Mapping[str, Any], *, current_revision: int | str | None = None,
    ) -> PreviewRecord:
        if len(owner) != 2 or not all(isinstance(part, str) and part for part in owner):
            raise ValueError("owner must be a non-empty principal/actor pair")
        _check_safe(payload)
        frozen = _freeze(dict(payload))
        source_revision = frozen.get("revision")
        if current_revision is not None and source_revision != current_revision:
            raise StoreConflict("stale preview source revision")
        with self._lock:
            now = self._clock()
            self._cleanup(now)
            record = PreviewRecord(uuid.uuid4().hex, owner, 1, now, now + self._preview_ttl, frozen)
            self._previews[record.id] = record
            return record
    def get_preview(self, owner: Owner, preview_id: str) -> PreviewRecord:
        with self._lock:
            self._cleanup(self._clock())
            record = self._previews.get(preview_id)
            if record is None:
                raise StoreGone("preview expired or not found")
            self._owned(record, owner)
            return record
    def start_job(
        self, owner: Owner, preview_id: str, client_run_id: str, *,
        current_revision: int | str | None = None,
    ) -> JobRecord:
        if not client_run_id or len(client_run_id) > 200:
            raise ValueError("client_run_id is invalid")
        with self._lock:
            now = self._clock()
            self._cleanup(now)
            idem_key = (owner, client_run_id)
            previous_id = self._runs.get(idem_key)
            if previous_id is not None:
                previous = self._jobs[previous_id]
                if previous.preview_id != preview_id:
                    raise StoreConflict("client_run_id already used for another preview")
                return previous
            preview = self._previews.get(preview_id)
            if preview is None:
                raise StoreGone("preview expired or not found")
            self._owned(preview, owner)
            if preview.job_id is not None:
                raise StoreConflict("preview already started")
            if current_revision is not None and preview.payload.get("revision") != current_revision:
                raise StoreConflict("stale preview")
            active = [job for job in self._jobs.values() if job.status in _ACTIVE]
            if len(active) >= self._max_active or any(job.owner == owner for job in active):
                raise StoreQuotaExceeded("active job quota exceeded")
            terminal = [job for job in self._jobs.values() if job.status in _TERMINAL]
            if len(terminal) >= self._max_terminal:
                raise StoreQuotaExceeded("terminal job capacity reached")
            job = JobRecord(uuid.uuid4().hex, owner, preview_id, client_run_id, "queued", 1,
                            now, now, None, preview.payload)
            self._jobs[job.id] = job
            self._runs[idem_key] = job.id
            self._previews[preview_id] = PreviewRecord(
                preview.id, preview.owner, preview.revision + 1, preview.created_at,
                preview.expires_at, preview.payload, job.id,
            )
            return job
    def get_job(self, owner: Owner, job_id: str) -> JobRecord:
        with self._lock:
            self._cleanup(self._clock())
            job = self._jobs.get(job_id)
            if job is None:
                raise StoreNotFound("job not found")
            self._owned(job, owner)
            return job
    def list_jobs(self, owner: Owner, *, active_only: bool = False) -> tuple[JobRecord, ...]:
        with self._lock:
            self._cleanup(self._clock())
            return tuple(job for job in self._jobs.values()
                         if job.owner == owner and (not active_only or job.status in _ACTIVE))
    def _replace_status(self, owner: Owner, job_id: str, status: str) -> JobRecord:
        with self._lock:
            self._cleanup(self._clock())
            job = self._jobs.get(job_id)
            if job is None:
                raise StoreNotFound("job not found")
            self._owned(job, owner)
            if job.status in _TERMINAL:
                return job
            now = self._clock()
            expiry = now + self._terminal_ttl if status in _TERMINAL else None
            updated = JobRecord(job.id, job.owner, job.preview_id, job.client_run_id, status,
                                job.revision + 1, job.started_at, now, expiry, job.payload)
            self._jobs[job_id] = updated
            return updated
    def mark_running(self, owner: Owner, job_id: str) -> JobRecord:
        with self._lock:
            job = self.get_job(owner, job_id)
            if job.status == "running":
                return job
            if job.status != "queued":
                raise StoreConflict("only queued jobs can start running")
            return self._replace_status(owner, job_id, "running")
    def cancel_job(self, owner: Owner, job_id: str) -> JobRecord:
        with self._lock:
            job = self.get_job(owner, job_id)
            if job.status in _TERMINAL or job.status == "cancelling":
                return job
            target = "cancelled" if job.status == "queued" else "cancelling"
            return self._replace_status(owner, job_id, target)
    def finish_job(self, owner: Owner, job_id: str, *, status: str = "completed") -> JobRecord:
        if status not in _TERMINAL:
            raise ValueError("finish status must be terminal")
        with self._lock:
            job = self.get_job(owner, job_id)
            # Cancellation wins if it was accepted before worker completion.
            if job.status == "cancelling" and status != "cancelled":
                status = "cancelled"
            if job.status in _TERMINAL:
                return job
            now = self._clock()
            updated = JobRecord(
                job.id, job.owner, job.preview_id, job.client_run_id, status,
                job.revision + 1, job.started_at, now, now + self._terminal_ttl, job.payload,
            )
            self._jobs[job_id] = updated
            return updated
    def update_payload(self, owner: Owner, job_id: str, payload: Mapping[str, Any]) -> JobRecord:
        """Atomically replace safe public job data and advance its revision."""
        _check_safe(payload)
        with self._lock:
            job = self.get_job(owner, job_id)
            if job.status in _TERMINAL:
                return job
            now = self._clock()
            updated = JobRecord(
                job.id, job.owner, job.preview_id, job.client_run_id, job.status,
                job.revision + 1, job.started_at, now, job.expires_at, _freeze(dict(payload)),
            )
            self._jobs[job_id] = updated
            return updated
