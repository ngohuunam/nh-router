"""[ATOM] L2_domain/client_continuity — Shared client policy commands, preview and publication
Layer: L2_domain
CLI: nhctl client continuity | Tool: none
Tx: owner | Inputs: DB, client ID, policy envelope, optional store -> Outputs: zero-secret policy view
"""
from __future__ import annotations

from dataclasses import fields
from sqlite3 import Connection
from typing import Any

from app.atoms.L1_persistence.repo_client_continuity import get_client_continuity, list_client_continuity, set_client_continuity
from app.atoms.L1_persistence.repo_row_codec import CatalogConflictError as RevisionConflict, CatalogValidationError
from app.atoms.L1_persistence.snapshot_ram_cache import RoutingSnapshot, SnapshotStore
from app.atoms.L1_persistence.sqlite_tx import DbPath, transaction
from app.atoms.L2_domain.chain_expander import expand_template_chain
from app.atoms.L2_domain.continuity_policy import ContinuityPolicy, resolve_policy
from app.config import get_settings

_PUBLIC = tuple(f.name for f in fields(ContinuityPolicy) if f.name not in ('providers', 'legs'))


def _replacement(body: dict, *, writing: bool) -> dict | None:
    if not isinstance(body, dict) or body.keys() - {'mode', 'configured_policy', 'revision'}:
        raise CatalogValidationError('Dữ liệu cấu hình không hợp lệ.')
    revision = body.get('revision')
    if writing or 'revision' in body:
        if not isinstance(revision, str) or not revision.strip():
            raise CatalogValidationError('Cần phiên bản cấu hình hiện tại.')
    mode = body.get('mode')
    if mode not in ('inherit', 'enabled', 'disabled'):
        raise CatalogValidationError('Hãy chọn chế độ bảo vệ phiên.')
    cfg = body.get('configured_policy', {})
    if not isinstance(cfg, dict) or 'enabled' in cfg or (mode != 'enabled' and cfg):
        raise CatalogValidationError('Chỉ nhập thông số khi bật riêng cho Client.')
    if mode == 'inherit':
        return None
    return {'enabled': mode == 'enabled', **cfg}


def _mode(override: dict | None) -> str:
    if override is None:
        return 'inherit'
    return 'enabled' if override['enabled'] else 'disabled'


def _has_multiple_providers(snapshot: RoutingSnapshot, client_id: str) -> bool:
    # A static upper bound only. Runtime gates, issuer and credential state can further restrict eligibility.
    client = snapshot.clients_by_id[client_id]
    for tid in set(client.assignments.values()) - {None}:
        chain = expand_template_chain(tid, snapshot.templates_by_id)
        providers = set()
        for step in chain.steps:
            leg = snapshot.legs_by_id.get(step.leg_id)
            if step.enabled and leg and leg.enabled:
                provider = snapshot.providers_by_id.get(leg.provider_id)
                if provider and provider.status == 'active':
                    providers.add(provider.id)
        if len(providers) > 1:
            return True
    return False


def _deadlines(p: ContinuityPolicy) -> dict:
    reserve = p.independent_provider_reserve_s
    margin = p.transport_margin_s if p.client_idle_timeout_s is not None else 0
    return dict(primary_s=p.first_content_deadline_s - reserve, reserve_s=reserve, margin_s=margin,
                first_s=p.first_content_deadline_s, header_s=p.header_deadline_s, hard_s=p.hard_deadline_s, idle_s=p.idle_s)


def _warnings(p: ContinuityPolicy, snapshot: RoutingSnapshot | None, cid: str) -> list[str]:
    warnings = []
    if p.enabled:
        if p.independent_provider_reserve_s and snapshot and cid in snapshot.clients_by_id and not _has_multiple_providers(snapshot, cid):
            warnings.append('Chưa có dây nào của Client có hai nhà cung cấp đang hoạt động để dùng phần dự phòng.')
        if p.max_dispatches == 1:
            warnings.append('Giới hạn một lần gửi sẽ không cho phép thử lại hoặc chuyển nhà cung cấp.')
        if p.header_deadline_s < p.first_content_deadline_s:
            warnings.append(f'Nếu chưa mở kết nối HTTP, hạn nhận tiêu đề là {p.header_deadline_s:g} giây.')
        if p.providers or p.legs:
            warnings.append('Giới hạn riêng của nhà cung cấp hoặc tuyến có thể rút ngắn từng lần thử.')
    return warnings


def _view(row: dict, snapshot: RoutingSnapshot | None, raw: str, *, preview: bool = False, summary: bool = False) -> dict:
    cid, saved, rev = row['client_id'], row['override'], row['revision']
    active = snapshot.clients_by_id.get(cid) if snapshot else None
    active_rev = active.continuity_revision if active else None
    synced = None if preview or snapshot is None else active_rev == rev
    effective = saved if preview or snapshot is None else getattr(active, 'continuity_override', None)
    missing = snapshot is not None and active is None and not preview
    p, source = resolve_policy(raw, cid, effective)
    result = dict(mode=_mode(saved), effective_enabled=None if missing else p.enabled, runtime_synced=synced)
    if summary:
        return result
    warnings = _warnings(p, snapshot, cid) if not missing else []
    if synced is False:
        warnings.append('Bản đã lưu chưa đồng bộ với Router. Hãy tải lại và lưu lại để áp dụng.')
    return dict(**result, client_id=cid, revision=rev, effective_revision=None if preview else active_rev,
                configured_policy={k: v for k, v in (saved or {}).items() if k != 'enabled'},
                effective_policy=None if missing else {k: getattr(p, k) for k in _PUBLIC},
                policy_source=None if missing else source, derived_deadlines=None if missing else _deadlines(p),
                validation_warnings=warnings)


def continuity_summaries(conn: Connection, snapshot: RoutingSnapshot | None = None) -> dict[str, dict]:
    raw = get_settings().session_continuity_json
    return {row['client_id']: _view(row, snapshot, raw, summary=True) for row in list_client_continuity(conn)}


def get_continuity(conn: Connection, client_id: str, snapshot: RoutingSnapshot | None = None) -> dict:
    return _view(get_client_continuity(conn, client_id), snapshot, get_settings().session_continuity_json)


def preview_continuity(conn: Connection, client_id: str, body: dict, snapshot: RoutingSnapshot | None = None) -> dict:
    override = _replacement(body, writing=False)
    row = get_client_continuity(conn, client_id)
    if 'revision' in body and body['revision'] != row['revision']:
        raise RevisionConflict('Cấu hình đã thay đổi. Hãy tải lại trước khi chỉnh sửa.')
    return _view({**row, 'override': override}, snapshot, get_settings().session_continuity_json, preview=True)


def save_continuity(db_path: DbPath, client_id: str, body: dict[str, Any], store: SnapshotStore | None = None) -> dict:
    override = _replacement(body, writing=True)
    raw = get_settings().session_continuity_json
    resolve_policy(raw, client_id, override)
    with transaction(db_path) as tx:
        row = set_client_continuity(tx, client_id, override, expected_revision=body['revision'])
    if store is None:
        return _view(row, None, raw)
    try:
        # Publication lock encloses the DB read. An older writer cannot publish an earlier snapshot over a newer one.
        snapshot = store.refresh_snapshot_from_db(db_path, force=True)
    except Exception:
        # Commit already succeeded. Report the actual snapshot without disclosing database/exception details.
        snapshot = store.get_current_snapshot()
    return _view(row, snapshot, raw)
