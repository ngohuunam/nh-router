"""[ATOM] L0_foundation/backup_archive — Bounded logical ZIP JSON archive codec
Layer: L0_foundation
CLI: none | Tool: none
Tx: none | Inputs: JSON payload mapping -> Outputs: bytes, BackupInspection
"""
from __future__ import annotations
import hashlib
import io
import json
import math
import re
import stat
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO, Mapping
_TABLES = frozenset({
    "providers", "legs", "leg_credentials", "wallet_snapshots", "templates",
    "template_legs", "template_items", "clients", "client_assignments",
    "routing_state_meta", "routing_drafts", "routing_versions", "antigravity_settings",
})
_FIXED = frozenset({"sidecars/ui_users.json", "sidecars/tray_config.json", "browser/state.json",
                     "secrets/credentials.json"})
_ENTRY_KINDS = {"db/": "table", "sidecars/": "sidecar", "secrets/": "secret"}
class ArchiveError(ValueError):
    """Invalid or unsafe backup archive, with a stable public error code."""
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
@dataclass(frozen=True)
class ArchiveLimits:
    max_entries: int = 64
    max_compressed_bytes: int = 256 * 1024 * 1024
    max_uncompressed_bytes: int = 512 * 1024 * 1024
    max_entry_bytes: int = 64 * 1024 * 1024
    max_ratio: int = 100
    max_rows: int = 10_000_000
    max_nesting: int = 64
DEFAULT_LIMITS = ArchiveLimits()
@dataclass(frozen=True)
class BackupInspection:
    manifest: dict
    payloads: dict[str, bytes]
    archive_sha256: str
def _fail(code: str, message: str) -> None:
    raise ArchiveError(code, message)
def _pairs(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            _fail("archive_corrupt", "Duplicate JSON object key")
        result[key] = value
    return result
def _constant(_: str) -> None:
    _fail("archive_corrupt", "Non-finite JSON number")
def _json(data: bytes, limits: ArchiveLimits) -> object:
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
    except ArchiveError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise ArchiveError("archive_corrupt", "Invalid UTF-8 JSON") from exc
    if _depth(value, limits.max_nesting) > limits.max_nesting:
        _fail("archive_too_large", "JSON nesting limit exceeded")
    return value
def _depth(value: object, cap: int, depth: int = 0) -> int:
    if depth > cap:
        return depth
    if isinstance(value, dict):
        return max([depth] + [_depth(v, cap, depth + 1) for v in value.values()])
    if isinstance(value, list):
        return max([depth] + [_depth(v, cap, depth + 1) for v in value])
    if isinstance(value, float) and not math.isfinite(value):
        _fail("archive_corrupt", "Non-finite JSON number")
    return depth
def _allowed(path: str) -> bool:
    return path in _FIXED or (path.startswith("db/") and path.endswith(".json") and path[3:-5] in _TABLES)
def _entry_kind(path: str) -> str:
    return next((kind for prefix, kind in _ENTRY_KINDS.items() if path.startswith(prefix)), "browser")
def _validate_path(path: str) -> None:
    parts = path.split("/")
    if (not path or "\\" in path or path.startswith("/") or path.startswith("//")
            or re.match(r"^[A-Za-z]:", path) or any(part in ("", ".", "..") for part in parts)):
        _fail("path_unsafe", "Unsafe archive entry path")
    if path.casefold() == "manifest.json":
        return
    if not _allowed(path):
        _fail("unknown_entry", "Entry is outside the backup allowlist")
def encode_archive(
    payloads: Mapping[str, bytes], *, producer_version: str, schema_fingerprint: str,
    coverage: Mapping[str, str], created_at: str | None = None,
    limits: ArchiveLimits = DEFAULT_LIMITS, requires_same_key: bool = True,
) -> bytes:
    if not isinstance(payloads, Mapping):
        _fail("archive_corrupt", "Payloads must be a mapping")
    names: set[str] = set()
    entries = []
    normalized: dict[str, bytes] = {}
    total = 0
    rows = 0
    for path, raw in payloads.items():
        if not isinstance(path, str):
            _fail("path_unsafe", "Entry path must be text")
        _validate_path(path)
        key = path.casefold()
        if key == "manifest.json" or key in names:
            _fail("duplicate_entry", "Duplicate normalized archive path")
        names.add(key)
        if not isinstance(raw, bytes) or len(raw) > limits.max_entry_bytes:
            _fail("archive_too_large", "Entry size limit exceeded")
        value = _json(raw, limits)
        is_table = path.startswith("db/")
        if is_table and not isinstance(value, list):
            _fail("archive_corrupt", "Database entry must be a JSON array")
        if is_table:
            rows += len(value)
        total += len(raw)
        if total > limits.max_uncompressed_bytes or rows > limits.max_rows:
            _fail("archive_too_large", "Archive payload limit exceeded")
        normalized[path] = raw
        kind = _entry_kind(path)
        entries.append({"path": path, "kind": kind,
                        "row_count": len(value) if is_table else None, "bytes": len(raw),
                        "sha256": hashlib.sha256(raw).hexdigest()})
    if len(normalized) + 1 > limits.max_entries:
        _fail("archive_too_large", "Entry count limit exceeded")
    has_portable = "secrets/credentials.json" in normalized
    if has_portable != (not requires_same_key):
        _fail("archive_corrupt", "Portable credential entry and manifest key mode disagree")
    timestamp = created_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    manifest = {"format_version": 1, "producer": {"app": "nh-router", "version": producer_version},
                "created_at": timestamp, "schema_family": "nh-router-sqlite",
                "schema_fingerprint": schema_fingerprint, "coverage": dict(coverage),
                "managed_tables": sorted(p[3:-5] for p in normalized if p.startswith("db/")),
                "excluded": ["sessions", "request_logs", "request_attempts", "log_tags", "diagnostic_events",
                             "system_events", "key_reveal_logs", "schema_migrations"],
                 "entries": sorted(entries, key=lambda entry: entry["path"]), "omissions": [],
                 "requires_same_key": bool(requires_same_key)}
    output = io.BytesIO()
    try:
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, allow_nan=False,
                                                         separators=(",", ":")).encode("utf-8"))
            for path in sorted(normalized):
                archive.writestr(path, normalized[path])
    except (ValueError, OSError, zipfile.BadZipFile) as exc:
        raise ArchiveError("archive_corrupt", "Could not encode archive") from exc
    result = output.getvalue()
    if len(result) > limits.max_compressed_bytes:
        _fail("archive_too_large", "Compressed archive limit exceeded")
    return result
def inspect_archive(source: Path | BinaryIO | bytes, *, limits: ArchiveLimits = DEFAULT_LIMITS) -> BackupInspection:
    if isinstance(source, bytes):
        raw_archive = source
        stream: BinaryIO = io.BytesIO(source)
    elif isinstance(source, Path):
        try:
            if source.stat().st_size > limits.max_compressed_bytes:
                _fail("archive_too_large", "Compressed archive limit exceeded")
            raw_archive = source.read_bytes()
        except ArchiveError:
            raise
        except OSError as exc:
            raise ArchiveError("archive_corrupt", "Archive could not be read") from exc
        stream = io.BytesIO(raw_archive)
    else:
        try:
            raw_archive = source.read(limits.max_compressed_bytes + 1)
        except (OSError, AttributeError) as exc:
            raise ArchiveError("archive_corrupt", "Archive could not be read") from exc
        if not isinstance(raw_archive, bytes) or len(raw_archive) > limits.max_compressed_bytes:
            _fail("archive_too_large", "Compressed archive limit exceeded")
        stream = io.BytesIO(raw_archive)
    if len(raw_archive) > limits.max_compressed_bytes:
        _fail("archive_too_large", "Compressed archive limit exceeded")
    try:
        with zipfile.ZipFile(stream, "r") as archive:
            infos = archive.infolist()
            if len(infos) > limits.max_entries:
                _fail("archive_too_large", "Entry count limit exceeded")
            seen: set[str] = set()
            total = 0
            contents: dict[str, bytes] = {}
            for info in infos:
                _validate_path(info.filename)
                folded = info.filename.casefold()
                if folded in seen:
                    _fail("duplicate_entry", "Duplicate normalized archive path")
                seen.add(folded)
                mode = info.external_attr >> 16
                file_type = stat.S_IFMT(mode)
                if file_type in {stat.S_IFLNK, stat.S_IFCHR, stat.S_IFBLK, stat.S_IFIFO, stat.S_IFSOCK}:
                    _fail("path_unsafe", "Special ZIP entry type is forbidden")
                if info.is_dir() or info.file_size > limits.max_entry_bytes:
                    _fail("archive_too_large", "Entry size/type limit exceeded")
                total += info.file_size
                if total > limits.max_uncompressed_bytes:
                    _fail("archive_too_large", "Uncompressed archive limit exceeded")
                if info.file_size and (not info.compress_size or info.file_size > info.compress_size * limits.max_ratio):
                    _fail("zip_ratio_exceeded", "Compression ratio limit exceeded")
                try:
                    data = archive.read(info)
                except (RuntimeError, zipfile.BadZipFile, EOFError) as exc:
                    raise ArchiveError("archive_corrupt", "ZIP entry failed integrity checks") from exc
                if len(data) != info.file_size:
                    _fail("archive_corrupt", "ZIP entry length mismatch")
                contents[info.filename] = data
    except ArchiveError:
        raise
    except (zipfile.BadZipFile, OSError, ValueError, EOFError) as exc:
        raise ArchiveError("archive_corrupt", "Invalid ZIP archive") from exc
    if "manifest.json" not in contents:
        _fail("archive_corrupt", "Manifest is missing")
    manifest = _json(contents.pop("manifest.json"), limits)
    if not isinstance(manifest, dict):
        _fail("archive_corrupt", "Manifest must be an object")
    if manifest.get("format_version") != 1:
        _fail("unsupported_format", "Unsupported archive format version")
    entries = manifest.get("entries")
    if not isinstance(entries, list) or {entry.get("path") for entry in entries if isinstance(entry, dict)} != set(contents):
        _fail("archive_corrupt", "Manifest entry list does not match ZIP")
    if len(entries) != len(contents):
        _fail("duplicate_entry", "Duplicate manifest entry")
    has_portable = "secrets/credentials.json" in contents
    if has_portable != (manifest.get("requires_same_key") is False):
        _fail("archive_corrupt", "Portable credential entry and manifest key mode disagree")
    rows = 0
    payloads = {}
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            _fail("archive_corrupt", "Manifest entry is invalid")
        path = entry["path"]
        expected_kind = _entry_kind(path)
        if entry.get("kind") != expected_kind:
            _fail("archive_corrupt", "Manifest entry kind is invalid")
        data = contents[path]
        if entry.get("bytes") != len(data) or entry.get("sha256") != hashlib.sha256(data).hexdigest():
            _fail("checksum_mismatch", "Entry checksum or length mismatch")
        value = _json(data, limits)
        if path.startswith("db/"):
            if not isinstance(value, list) or entry.get("row_count") != len(value):
                _fail("archive_corrupt", "Database row count mismatch")
            rows += len(value)
        payloads[path] = data
    if rows > limits.max_rows:
        _fail("archive_too_large", "JSON row limit exceeded")
    return BackupInspection(manifest, payloads, hashlib.sha256(raw_archive).hexdigest())
