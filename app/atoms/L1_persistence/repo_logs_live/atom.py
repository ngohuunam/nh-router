"""[ATOM] L1_persistence/repo_logs_live — Committed metadata snapshots from shared API read models
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: DbPath or connection, log_pk -> Outputs: request_logged event or None
"""
from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from typing import Any

from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L0_foundation.log_correlation import utc_iso_ms
from app.atoms.L1_persistence.logs_filter_spec import build_request_logged_sse_data, cache_pct
from app.atoms.L1_persistence.repo_logs_export_facets import fetch_tags_map
from app.atoms.L1_persistence.repo_logs_query import query_turn_logs
from app.atoms.L1_persistence.repo_logs_write import _rows
from app.atoms.L1_persistence.repo_logs_limit_usage import enrich_request_limit_usage
from app.atoms.L1_persistence.repo_logs_sessions import query_session_logs
from app.atoms.L1_persistence.sqlite_tx import DbPath, read_transaction

REQUEST_FIELDS = (
    'id request_id trace_id session_id turn_id session_source turn_source timestamp client_id client_label '
    'provider_id leg_id model_id request_type src_proto protocol path_summary config_version status_code '
    'outcome_category final_error_class final_error_message input_tokens output_tokens cached_tokens cache_write_tokens '
    'reasoning_tokens total_tokens cache_pct billing_certainty cost_vnd official_cost_vnd saved_vnd latency_ms '
    'warning_count drift_count limit_usage tags'
).split()
GROUP_FIELDS = (
    'session_id started_at last_at client_id client_label request_count request_types src_proto protocol input_tokens '
    'cached_tokens cache_write_tokens reasoning_tokens output_tokens total_tokens cost_vnd latency_ms warning_count '
    'drift_count error_classes recovered_count gate_blocked_count client_4xx_count unassigned_count client_disabled_count '
    'disconnected_count cache_pct limit_usage models providers legs tags'
).split()
LIMIT_FIELDS = ('level', 'scope', 'target_id', 'target_label', 'used', 'allow', 'max', 'exceeded')
IDENTITY_FIELDS = frozenset('request_id trace_id session_id turn_id client_id provider_id leg_id target_id providers legs'.split())


def _project(row: dict[str, Any], fields: list[str], revision: int, *, request: bool = False) -> dict[str, Any]:
    out = {k: row[k] for k in fields}
    limits = [{k: entry[k] for k in LIMIT_FIELDS} for entry in row['limit_usage']]
    out['limit_usage'], out['revision'] = limits, revision
    primary = next((e for e in limits if e['level'] == 'leg' and e['target_id'] == row.get('leg_id')), None) if request else None
    out['primary_limit'] = primary or (limits[0] if limits else None)
    return out


def _group_meta(conn: sqlite3.Connection, sid: str, tid: str | None = None) -> dict[str, Any]:
    where, args = 'session_id = ?', [sid]
    if tid is not None:
        where += ' AND turn_id = ?'
        args.append(tid)
    out = {'last_at': conn.execute(f'SELECT MAX(timestamp) FROM request_logs WHERE {where}', args).fetchone()[0]}
    for col, key in (('model_id', 'models'), ('provider_id', 'providers'), ('leg_id', 'legs')):
        out[key] = [r[0] for r in conn.execute(
            f"SELECT DISTINCT {col} FROM request_logs WHERE {where} AND {col} != '' ORDER BY {col}", args)]
    return out


def _redact(value: Any, secrets: tuple[str, ...]) -> Any:
    if isinstance(value, str):
        return redact_secrets(value, known_secrets=secrets)
    if isinstance(value, list):
        return [_redact(v, secrets) for v in value]
    if isinstance(value, dict):
        return {k: v if k in IDENTITY_FIELDS else _redact(v, secrets)
                for k, v in value.items()}
    return value


def build_live_logged_events(
    db_path: DbPath | sqlite3.Connection, requests: Iterable[tuple[int, Iterable[str]]],
) -> list[dict[str, Any] | None]:
    pending = [(pk, tuple(secrets)) for pk, secrets in requests]
    if not pending or (isinstance(db_path, sqlite3.Connection) and db_path.in_transaction):
        return [None for _ in pending]
    with read_transaction(db_path) as conn:
        revision = int(conn.execute('SELECT COALESCE(MAX(id), 0) FROM request_logs').fetchone()[0])
        rows = []
        ids = list(dict.fromkeys(pk for pk, _ in pending))
        for start in range(0, len(ids), 200):
            chunk = ids[start:start + 200]
            rows.extend(_rows(conn.execute(
                f"SELECT * FROM request_logs WHERE id IN ({','.join('?' * len(chunk))})", chunk)))
        for row in rows:
            row['cache_pct'] = cache_pct(row['cached_tokens'], row['input_tokens'])
        enrich_request_limit_usage(conn, rows)
        request_tags = fetch_tags_map(conn, 'request', [str(r['request_id']) for r in rows])
        for row in rows:
            row['tags'] = request_tags.get(str(row['request_id']), [])
        by_id = {row['id']: row for row in rows}
        sessions, prompts, events = {}, {}, []
        for pk, secrets in pending:
            row = by_id.get(pk)
            if row is None:
                events.append(None)
                continue
            sid, tid = row['session_id'], row['turn_id']
            if sid and sid not in sessions:
                sr = query_session_logs(conn, exact_session_id=sid, include_summary=False)['items']
                session_row = {**sr[0], **_group_meta(conn, sid), 'tags': []} if sr else None
                sessions[sid] = _project(
                    session_row,
                    GROUP_FIELDS + ['turn_count', 'ok_request_count', 'session_source', 'session_status'], revision) if sr else None
            if sid and tid and (sid, tid) not in prompts:
                pr = query_turn_logs(conn, exact_session_id=sid, exact_turn_id=tid, include_summary=False)['items']
                prompts[sid, tid] = _project(
                    {**pr[0], **_group_meta(conn, sid, tid)}, GROUP_FIELDS + ['turn_id', 'turn_status'], revision) if pr else None
            data = {**build_request_logged_sse_data(row, log_pk=pk), 'schema_version': 1, 'published_at': utc_iso_ms(),
                    'request': _project(row, REQUEST_FIELDS, revision, request=True),
                    'prompt': prompts.get((sid, tid)), 'session': sessions.get(sid)}
            events.append({'event': 'request_logged', 'data': _redact(data, secrets)})
        return events


def build_live_logged_event(
    db_path: DbPath | sqlite3.Connection, log_pk: int, *, known_secrets: Iterable[str] = (),
) -> dict[str, Any] | None:
    return build_live_logged_events(db_path, [(log_pk, known_secrets)])[0]
