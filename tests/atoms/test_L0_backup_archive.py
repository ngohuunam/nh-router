from __future__ import annotations

import io
import json
import stat
import zipfile

import pytest

from app.atoms.L0_foundation.backup_archive import (
    ArchiveError,
    ArchiveLimits,
    encode_archive,
    inspect_archive,
)


def _archive(payloads: dict[str, bytes] | None = None) -> bytes:
    return encode_archive(
        payloads or {"db/providers.json": '[{"name":"Máy ☃","n":null}]'.encode("utf-8")},
        producer_version="0.9.24",
        schema_fingerprint="sha256:" + "a" * 64,
        coverage={"server": "complete", "browser": "absent"},
        created_at="2026-12-23T00:00:00Z",
    )


def test_round_trip_unicode_and_empty_payloads():
    archive = _archive()
    result = inspect_archive(io.BytesIO(archive))
    assert result.payloads["db/providers.json"] == '[{"name":"Máy ☃","n":null}]'.encode("utf-8")
    assert result.archive_sha256 == __import__("hashlib").sha256(archive).hexdigest()
    empty = inspect_archive(_archive({"db/providers.json": b"[]"}))
    assert json.loads(empty.payloads["db/providers.json"]) == []
    truly_empty = inspect_archive(encode_archive({}, producer_version="0.9.24", schema_fingerprint="sha256:" + "a" * 64,
                                                coverage={"server": "complete", "browser": "absent"},
                                                created_at="2026-12-23T00:00:00Z"))
    assert truly_empty.payloads == {}


def test_reject_checksum_mismatch_and_truncated_archive():
    archive = _archive()
    with zipfile.ZipFile(io.BytesIO(archive)) as source:
        members = {name: source.read(name) for name in source.namelist()}
    members["db/providers.json"] = b"[]"
    altered = io.BytesIO()
    with zipfile.ZipFile(altered, "w", zipfile.ZIP_DEFLATED) as target:
        for name, data in members.items():
            target.writestr(name, data)
    with pytest.raises(ArchiveError) as mismatch:
        inspect_archive(altered.getvalue())
    assert mismatch.value.code == "checksum_mismatch"
    with pytest.raises(ArchiveError) as truncated:
        inspect_archive(archive[:-12])
    assert truncated.value.code == "archive_corrupt"


@pytest.mark.parametrize("name", ["../escape.json", "/absolute.json", "C:/drive.json", "db/../x.json", "db/REQUEST_LOGS.json"])
def test_reject_unsafe_or_non_allowlisted_names(name):
    with pytest.raises(ArchiveError):
        encode_archive({name: b"[]"}, producer_version="0.9.24", schema_fingerprint="sha256:" + "a" * 64,
                       coverage={"server": "complete", "browser": "absent"}, created_at="2026-12-23T00:00:00Z")


def test_reject_duplicate_zip_paths_case_alias_and_symlink():
    base = _archive()
    with zipfile.ZipFile(io.BytesIO(base)) as source:
        members = [(item.filename, source.read(item)) for item in source.infolist()]
    for extra in [("db/providers.json", b"[]"), ("DB/providers.json", b"[]")]:
        duplicate = io.BytesIO()
        with zipfile.ZipFile(duplicate, "w") as target:
            for name, data in members + [extra]:
                target.writestr(name, data)
        with pytest.raises(ArchiveError):
            inspect_archive(duplicate.getvalue())
    symlink = io.BytesIO()
    with zipfile.ZipFile(symlink, "w") as target:
        for name, data in members:
            info = zipfile.ZipInfo(name)
            if name == "db/providers.json":
                info.external_attr = (stat.S_IFLNK | 0o777) << 16
            target.writestr(info, data)
    with pytest.raises(ArchiveError) as rejected:
        inspect_archive(symlink.getvalue())
    assert rejected.value.code == "path_unsafe"


def test_reject_duplicate_json_keys_nonfinite_and_unknown_version():
    for payload in (b'[{"x":1,"x":2}]', b"[{\"x\":NaN}]"):
        with pytest.raises(ArchiveError):
            _archive({"db/providers.json": payload})
    archive = _archive()
    with zipfile.ZipFile(io.BytesIO(archive)) as source:
        members = {name: source.read(name) for name in source.namelist()}
    manifest = json.loads(members["manifest.json"])
    manifest["format_version"] = 2
    members["manifest.json"] = json.dumps(manifest).encode()
    changed = io.BytesIO()
    with zipfile.ZipFile(changed, "w", zipfile.ZIP_DEFLATED) as target:
        for name, data in members.items():
            target.writestr(name, data)
    with pytest.raises(ArchiveError) as version:
        inspect_archive(changed.getvalue())
    assert version.value.code == "unsupported_format"


def test_enforce_archive_entry_ratio_and_nesting_limits():
    payload = b"[]"
    with pytest.raises(ArchiveError) as entry:
        encode_archive({"db/providers.json": payload}, producer_version="0.9.24", schema_fingerprint="sha256:" + "a" * 64,
                       coverage={"server": "complete", "browser": "absent"}, created_at="2026-12-23T00:00:00Z",
                       limits=ArchiveLimits(max_entry_bytes=1))
    assert entry.value.code == "archive_too_large"
    archive = _archive({"db/providers.json": b"[" + b" " * 2000 + b"]"})
    with pytest.raises(ArchiveError) as ratio:
        inspect_archive(archive, limits=ArchiveLimits(max_ratio=2))
    assert ratio.value.code == "zip_ratio_exceeded"
    with pytest.raises(ArchiveError):
        _archive({"db/providers.json": b"[" * 70 + b"0" + b"]" * 70})


def test_portable_secret_entry_requires_matching_manifest_flag() -> None:
    payload = {"secrets/credentials.json": b'{"version":1,"entries":[]}'}
    with pytest.raises(ArchiveError):
        encode_archive(payload, producer_version="0.9.24", schema_fingerprint="sha256:" + "a" * 64,
                       coverage={"server": "complete"})

    portable = encode_archive(payload, producer_version="0.9.24", schema_fingerprint="sha256:" + "a" * 64,
                              coverage={"server": "complete"}, requires_same_key=False)
    assert inspect_archive(portable).manifest["requires_same_key"] is False

    with pytest.raises(ArchiveError):
        encode_archive({}, producer_version="0.9.24", schema_fingerprint="sha256:" + "a" * 64,
                       coverage={"server": "complete"}, requires_same_key=False)
