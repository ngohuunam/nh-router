from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.atoms.L1_persistence.backup_journal import JournalError, mark_recovery_required, read_journal, write_journal


def _record(state: str = "prepared") -> dict[str, object]:
    return {"version": 1, "operation_id": "op-1", "archive_sha256": "sha256:abc",
            "target_revision": "sha256:def", "principal_id": "local", "updated_at": 1.0,
            "state": state}


def test_journal_round_trip_and_recovery_marker(tmp_path: Path) -> None:
    path = tmp_path / "journal.json"
    write_journal(path, _record())
    assert read_journal(path) == _record()
    mark_recovery_required(path, "db_commit_uncertain")
    recovered = read_journal(path)
    assert recovered is not None
    assert recovered["state"] == "recovery_required"
    assert recovered["recovery_reason"] == "db_commit_uncertain"
    assert list(tmp_path.iterdir()) == [path]


def test_invalid_oversized_and_unknown_journals_fail_closed(tmp_path: Path) -> None:
    path = tmp_path / "journal.json"
    with pytest.raises(JournalError):
        write_journal(path, {**_record(), "state": "done"})
    path.write_text(json.dumps({**_record(), "unexpected": "field"}), encoding="utf-8")
    with pytest.raises(JournalError):
        read_journal(path)
    path.write_bytes(b" " * 65537)
    with pytest.raises(JournalError):
        read_journal(path)
    assert read_journal(tmp_path / "missing.json") is None


def test_write_failure_preserves_existing_journal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "journal.json"
    write_journal(path, _record())
    original = path.read_bytes()
    real_replace = __import__("os").replace

    def fail_replace(src: object, dst: object) -> None:
        raise OSError("simulated replace failure")

    monkeypatch.setattr("app.atoms.L1_persistence.backup_journal.atom.os.replace", fail_replace)
    with pytest.raises(JournalError):
        write_journal(path, {**_record(), "state": "applying"})
    monkeypatch.setattr("app.atoms.L1_persistence.backup_journal.atom.os.replace", real_replace)
    assert path.read_bytes() == original
    assert len(list(tmp_path.iterdir())) == 1


def test_duplicate_json_keys_fail_closed(tmp_path: Path) -> None:
    path = tmp_path / "journal.json"
    path.write_text('{"version":1,"version":1}', encoding="utf-8")
    with pytest.raises(JournalError, match="cannot be read"):
        read_journal(path)


def test_non_finite_timestamp_fails_closed(tmp_path: Path) -> None:
    path = tmp_path / "journal.json"
    raw = json.dumps(_record()).replace('"updated_at": 1.0', '"updated_at": NaN')
    path.write_text(raw, encoding="utf-8")
    with pytest.raises(JournalError, match="timestamp"):
        read_journal(path)
